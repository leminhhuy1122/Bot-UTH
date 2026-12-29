# -*- coding: utf-8 -*-
"""
UTH AI Multi-Provider Gateway & Token Optimization Engine
Tích hợp: FableAI, OpenAI, Groq, Google Gemini và Python NLP Fallback.
Cơ chế bảo vệ:
1. Token Optimization Engine (Cắt ngắn context, giới hạn max_tokens, nén prompt).
2. Circuit Breaker (Ngắt mạch tự động khi lỗi/429 Quota Exceeded, chống spam token hàng loạt).
3. Zero-Token In-Memory Cache (Cache câu trả lời lặp lại, tiết kiệm 100% token).
4. Request Debouncing (Chống click spam liên tục).
"""

import os
import time
from contextvars import ContextVar
import hashlib
import logging
import asyncio
from typing import Optional, AsyncGenerator, List, Dict, Any
import httpx
from backend.app.core.config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

# Cấu hình Providers từ biến môi trường
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip()
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()

CANDIDATE_GEMINI_MODELS = [
    os.getenv('GEMINI_MODEL', '').strip() or 'gemini-3.5-flash-lite',
    'gemini-3.5-flash',
    'gemini-flash-latest'
]
# Alias tương thích ngược cho admin.py và các module khác
CANDIDATE_MODELS = CANDIDATE_GEMINI_MODELS

# Khởi tạo Gemini Client nếu có key
_gemini_client = None
if GEMINI_API_KEY:
    try:
        from google import genai
        _gemini_client = genai.Client(api_key=GEMINI_API_KEY)
        logger.info("Google GenAI Client đã được khởi tạo thành công.")
    except Exception as e:
        logger.warning(f"Không thể khởi tạo Google GenAI Client: {e}")

# ==============================================================================
# 1. CIRCUIT BREAKER CHỐNG KẸT VÀ CẠN TOKEN (RUNAWAY / RETRY STORM PROTECTION)
# ==============================================================================
class CircuitBreaker:
    """
    Cơ chế ngắt mạch tự động:
    Nếu OpenAI gặp lỗi 429 (Hết Quota/Rate Limit) hoặc lỗi liên tiếp >= 3 lần:
    Ngắt mạch trong 60 giây, chuyển thẳng sang Gemini hoặc Fallback nội bộ.
    Tuyệt đối không gửi request hàng loạt làm kẹt và hết sạch token.
    """
    def __init__(self, failure_threshold: int = 3, recovery_time_seconds: float = 60.0):
        self.failure_threshold = failure_threshold
        self.recovery_time = recovery_time_seconds
        self.failure_count = 0
        self.state = "CLOSED"  # "CLOSED" (Bình thường), "OPEN" (Đang ngắt mạch), "HALF_OPEN" (Thử nghiệm)
        self.last_failure_time = 0.0

    def can_execute(self) -> bool:
        now = time.time()
        if self.state == "OPEN":
            if now - self.last_failure_time > self.recovery_time:
                logger.info("[CircuitBreaker] Hết thời gian ngắt mạch. Chuyển sang HALF_OPEN để thăm dò...")
                self.state = "HALF_OPEN"
                return True
            return False
        return True

    def record_success(self):
        if self.state in ["HALF_OPEN", "OPEN"] or self.failure_count > 0:
            logger.info("[CircuitBreaker] Provider hoạt động bình thường trở lại. Đặt lại mạch về CLOSED.")
        self.failure_count = 0
        self.state = "CLOSED"

    def record_failure(self, is_quota_exceeded: bool = False):
        self.failure_count += 1
        self.last_failure_time = time.time()
        if is_quota_exceeded or self.failure_count >= self.failure_threshold:
            self.state = "OPEN"
            logger.warning(
                f"[CircuitBreaker] CẢNH BÁO: Phát hiện lỗi provider (Quota/Lỗi liên tiếp {self.failure_count}). "
                f"Tự động NGẮT MẠCH trong {self.recovery_time}s để bảo vệ token! Chuyển sang dự phòng."
            )



# ==============================================================================
# 2. ZERO-TOKEN RESPONSE CACHE (TIẾT KIỆM 100% TOKEN CHO CÂU HỎI LẶP LẠI)
# ==============================================================================
# Cache bộ nhớ RAM nội bộ: Lưu các câu hỏi trùng lặp trong vòng 3 phút (180s)
_response_cache: Dict[str, tuple] = {}
CACHE_TTL_SECONDS = 180.0

def _get_cache_key(prompt: str, role: str, cache_scope: str = "general") -> str:
    norm = " ".join(prompt.strip().lower().split())
    return hashlib.md5(f"{role}:{cache_scope}:{norm}".encode("utf-8")).hexdigest()

def get_cached_response(prompt: str, role: str = "student", cache_scope: str = "general") -> Optional[str]:
    key = _get_cache_key(prompt, role, cache_scope)
    if key in _response_cache:
        timestamp, reply = _response_cache[key]
        if time.time() - timestamp < CACHE_TTL_SECONDS:
            logger.info("[ZeroTokenCache] HIT! Trả lời từ RAM Cache (0 token tiêu hao).")
            return reply
        del _response_cache[key]
    return None

def set_cached_response(prompt: str, reply: str, role: str = "student", cache_scope: str = "general"):
    if not reply or len(reply.strip()) < 10:
        return
    key = _get_cache_key(prompt, role, cache_scope)
    # Giới hạn kích thước cache tối đa 500 mục
    if len(_response_cache) > 500:
        oldest_key = min(_response_cache.keys(), key=lambda k: _response_cache[k][0])
        _response_cache.pop(oldest_key, None)
    _response_cache[key] = (time.time(), reply.strip())

# ==============================================================================
# 3. TOKEN OPTIMIZER (BỘ NÉN CONTEXT & GIỚI HẠN OUTPUT)
# ==============================================================================
def _optimize_history(history: Optional[List[Dict[str, str]]]) -> List[Dict[str, str]]:
    """
    Tối ưu hóa token lịch sử hội thoại cho trò chuyện dài:
    - Giữ tối đa 12 tin nhắn sạch gần nhất (6 cặp hỏi-đáp).
    - Cắt ngắn từng tin nhắn cũ tối đa 350 ký tự.
    - Loại bỏ tin nhắn lỗi mạng, tin nhắn bị chặn bảo mật hoặc tin nhắn rỗng.
    """
    if not history:
        return []

    skip_markers = (
        "kết nối ai đang tạm thời gián đoạn",
        "vi phạm chính sách an toàn thông tin",
        "vì lý do bảo mật thông tin sinh viên uth",
        "ngôn từ của bạn chưa phù hợp",
        "tấn công kỹ thuật",
    )

    compacted = []
    for item in history[-(6 * 2):]:
        text = (item.get("text") or item.get("content") or "").strip()
        if not text:
            continue
        lower_t = text.lower()
        if any(m in lower_t for m in skip_markers):
            continue
        truncated_text = text[:350] + "..." if len(text) > 350 else text
        role = item.get("role", "user")
        compacted.append({
            "role": "assistant" if role in ["model", "assistant", "bot"] else "user",
            "content": truncated_text
        })
    return compacted[-6:]

def _build_openai_payload(
    prompt: str,
    system_instruction: str = "",
    history: Optional[List[Dict[str, str]]] = None,
    stream: bool = False,
    max_tokens: int = 220,
    temperature: float = 0.3
) -> dict:
    """Tạo payload OpenAI chuẩn hóa, súc tích và tiết kiệm token tối đa."""
    messages = []
    if system_instruction:
        # Cắt gọt system prompt tránh dài dòng
        messages.append({"role": "system", "content": system_instruction.strip()})
    
    # Gắn lịch sử đã được tối ưu hóa
    messages.extend(_optimize_history(history))
    
    # Gắn câu hỏi hiện tại
    messages.append({"role": "user", "content": prompt.strip()})

    return {
        "model": OPENAI_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,  # Khống chế chặt chẽ số token sinh ra
        "stream": stream
    }

FABLE_URL = "https://api.fableaiapi.com"
FABLE_MODEL = os.getenv("ANTHROPIC_MODEL", "").strip() or "claude-sonnet-5-6"
# Do not forward credentials from unrelated Anthropic configurations.
FABLE_TOKEN = (os.getenv("ANTHROPIC_AUTH_TOKEN", "").strip()
               if os.getenv("ANTHROPIC_BASE_URL", "").strip().rstrip("/") == FABLE_URL else "")
DEFAULT_ORDER = ("fable", "openai", "gemini", "groq")
breakers = {name: CircuitBreaker() for name in DEFAULT_ORDER}
last_model = ContextVar("last_model", default="none")
# Process-local aggregates only. Never retain prompts, student identities or keys.
_usage = {}


def _count(provider, model, usage=None, failed=False):
    row = _usage.setdefault((provider, model), dict(provider=provider, model=model, calls=0,
        failures=0, inputTokens=0, outputTokens=0, reported=0, costUsd=0., billed=0))
    row["calls"] += 1
    row["failures"] += int(failed)
    if not isinstance(usage, dict):
        return
    inp = usage.get("input_tokens", usage.get("prompt_tokens", usage.get("prompt_token_count")))
    out = usage.get("output_tokens", usage.get("completion_tokens", usage.get("candidates_token_count")))
    if isinstance(inp, int) and isinstance(out, int):
        row["inputTokens"] += inp
        row["outputTokens"] += out
        row["reported"] += 1
    if isinstance(usage.get("cost_usd"), (float, int)):
        row["costUsd"] += usage["cost_usd"]
        row["billed"] += 1


def metrics():
    return {"order": provider_order(), "models": [dict(row) for row in _usage.values()]}



def provider_order():
    order = [item.strip() for item in os.getenv("AI_PROVIDER_PRIORITY", "").lower().split(",")]
    names = list(dict.fromkeys(name for name in order if name in DEFAULT_ORDER))
    enabled = {"fable": FABLE_TOKEN, "openai": OPENAI_API_KEY,
               "gemini": _gemini_client is not None and GEMINI_API_KEY, "groq": GROQ_API_KEY}
    return [name for name in (names or DEFAULT_ORDER) if enabled[name]]


def is_ai_available() -> bool:
    return bool(provider_order())


async def _request(provider, model, prompt, system, history, temperature, limit):
    if provider == "gemini":
        contents = [("Người dùng: " if h["role"] == "user" else "UTH Assistant: ") + h["content"]
                    for h in _optimize_history(history)]
        contents.append("Người dùng: " + prompt.strip())
        result = await asyncio.to_thread(
            _gemini_client.models.generate_content, model=model, contents=contents,
            config={"system_instruction": system, "temperature": temperature, "max_output_tokens": limit})
        usage = getattr(result, "usage_metadata", None)
        if any("MAX_TOKENS" in str(getattr(c, "finish_reason", "")) for c in getattr(result, "candidates", []) or []):
            return "", None
        return (result.text or "").strip(), usage.model_dump() if hasattr(usage, "model_dump") else None

    if provider == "fable":
        url = FABLE_URL + "/v1/messages"
        headers = {"Authorization": "Bearer " + FABLE_TOKEN, "anthropic-version": "2023-06-01"}
        messages = _optimize_history(history)
        while messages and messages[0]["role"] != "user":
            messages.pop(0)
        messages.append({"role": "user", "content": prompt.strip()})
        body = {"model": model, "messages": messages, "max_tokens": limit}
        if system.strip():
            body["system"] = system.strip()
    else:
        url, key = (("https://api.openai.com/v1/chat/completions", OPENAI_API_KEY)
                    if provider == "openai" else ("https://api.groq.com/openai/v1/chat/completions", GROQ_API_KEY))
        headers = {"Authorization": "Bearer " + key}
        body = _build_openai_payload(prompt, system, history, False, limit, temperature)
        body["model"] = model

    async with httpx.AsyncClient(timeout=12 if provider == "fable" else 10, follow_redirects=False) as client:
        response = await client.post(url, json=body, headers=headers)
        response.raise_for_status()
        data = response.json()
    if provider == "fable":
        if data.get("stop_reason") == "max_tokens":
            return "", data.get("usage")
        return "\n".join(block["text"] for block in data["content"] if block.get("type") == "text").strip(), data.get("usage")
    if data["choices"][0].get("finish_reason") == "length":
        return "", data.get("usage")
    return data["choices"][0]["message"]["content"].strip(), data.get("usage")


async def generate_response(
    prompt: str, system_instruction: str = "", history: Optional[List[Dict[str, str]]] = None,
    temperature: float = 0.3, max_tokens: int = 220, role: str = "student",
    cache_scope: str = "general", use_cache: bool = True
) -> Optional[str]:
    last_model.set("none")
    use_cache = use_cache and not history
    if use_cache:
        cached = get_cached_response(prompt, role, cache_scope)
        if cached:
            return cached

    models = {"fable": [FABLE_MODEL], "openai": [OPENAI_MODEL],
              "groq": [GROQ_MODEL], "gemini": list(dict.fromkeys(CANDIDATE_GEMINI_MODELS))}
    order = provider_order()
    for i, provider in enumerate(order):
        breaker = breakers[provider]
        if not breaker.can_execute():
            continue
        for model in models[provider]:
            try:
                timeout = 12 if provider == "fable" else 5 if i + 1 < len(order) else 10
                reply, usage = await asyncio.wait_for(
                    _request(provider, model, prompt, system_instruction, history, temperature, max_tokens),
                    timeout=timeout)
                if not reply:
                    _count(provider, model, usage, failed=True)
                    breaker.record_failure()
                    break
            except asyncio.CancelledError:
                _count(provider, model, failed=True)
                raise
            except Exception as exc:
                _count(provider, model, failed=True)
                status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
                logger.warning("AI %s failed: %s", provider, status or type(exc).__name__)
                if (status == 404 or type(exc).__name__ == "ClientError" and getattr(exc,"code",0) == 404) and model != models[provider][-1]:
                    continue
                breaker.record_failure(is_quota_exceeded=status in (401, 402, 403, 429))
                break
            _count(provider, model, usage)
            breaker.record_success()
            last_model.set(model)
            logger.info("AI response: %s / %s", provider, model)
            if use_cache:
                set_cached_response(prompt, reply, role, cache_scope)
            return reply
    return None


async def generate_stream_response(
    prompt: str, system_instruction: str = "", history: Optional[List[Dict[str, str]]] = None,
    temperature: float = 0.3, max_tokens: int = 220, role: str = "student",
    cache_scope: str = "general", use_cache: bool = True
) -> AsyncGenerator[str, None]:
    """Buffer before emitting chunks so fallbacks cannot mix providers."""
    answer = await generate_response(prompt, system_instruction, history, temperature,
                                     max_tokens, role, cache_scope, use_cache)
    if answer:
        for start in range(0, len(answer), 64):
            yield answer[start:start + 64]


is_gemini_available = is_ai_available
