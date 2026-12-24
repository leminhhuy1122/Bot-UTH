from typing import Tuple, Optional, List, Dict, Any
import logging
from fastapi import APIRouter, HTTPException, Request, Depends, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import time
import json
import asyncio
from sqlalchemy.orm import Session
from backend.app.db.session import get_db
from backend.app.models.audit import AuditLog
from backend.app.models.user import StudentProfile
import re
from datetime import datetime, timedelta
from backend.app.core.security import (
    is_pii_or_confidential_attempt, 
    GUEST_REFUSAL_MESSAGE,
    OFF_TOPIC_REFUSAL_MESSAGE,
    is_profanity_or_abuse,
    is_prompt_injection,
    detect_advanced_jailbreak,
    detect_secret_or_privilege_attack,
    detect_technical_payload_attack,
    detect_off_topic_or_abuse_usage,
    detect_other_student_idor,
    decode_access_token,
    IDOR_REFUSAL_MESSAGE,
    normalize_query_input,
    sanitize_and_validate_history,
    sanitize_ai_output,
    sanitize_and_validate_input,
    security_shield
)
from backend.app.services.nlp_engine import (
    resolve_conversation_intent,
    resolve_contextual_query,
    classify_intent,
    classify_query_scope,
    is_greeting_or_ack,
    has_uth_domain_signal,
    is_placeholder_personal_kb,
    match_knowledge_items,
    find_fast_instant_answer,
    build_personalized_system_prompt,
    normalize_student_slang,
    remove_accents,
    _clean_kb_answer
)
from backend.app.services.gemini_ai import (
    generate_response, 
    generate_stream_response, 
    is_gemini_available
)
from backend.app.api.v1.admin import knowledge_base, bot_config, reload_knowledge_cache
from backend.app.services.curated_knowledge import find_curated_answer

logger = logging.getLogger(__name__)

def get_current_kb(db: Session):
    """Đảm bảo danh mục tri thức RAG luôn đồng bộ đầy đủ từ CSDL."""
    from backend.app.api.v1.admin import knowledge_base as kb
    if len(kb) < 10:
        reload_knowledge_cache(db)
        from backend.app.api.v1.admin import knowledge_base as kb_refreshed
        return kb_refreshed
    return kb

from backend.app.services.audit_logger import record_audit as async_record_audit

router = APIRouter(tags=["Chatbot AI"])

def record_audit(db: Session, role: str, ip: str, query: str, pii: bool, intent: str, snippet: str, latency: float):
    """
    Ghi nhật ký kiểm toán bất đồng bộ qua HighConcurrencyAuditLogger (Zero-latency O(1) buffer).
    Được thiết kế cho quy mô 1M - 5M người dùng truy cập đồng thời mà không nghẽn CSDL.
    """
    async_record_audit(db=db, role=role, ip=ip, query=query, pii=pii, intent=intent, snippet=snippet, latency=latency)

def verify_and_filter_security(
    query: str,
    role: str,
    client_ip: str,
    db: Session,
    history: Optional[List[Any]] = None,
    actor_key: Optional[str] = None
) -> Tuple[Optional[dict], str]:
    """
    Lá chắn an ninh đa tầng UTH AI:
    1. Kiểm tra giới hạn độ dài ký tự & lọc ký tự lạ (Input Validation).
    2. Chống tấn công DDoS, bùng nổ spam (Anti-DDoS & Sliding Window Rate Limiter theo IP + actor).
    3. Bộ lọc ngôn từ thô tục, xúc phạm, quấy rối (Profanity & Harassment Filter).
    4. Chống tấn công kỹ thuật (SQLi, XSS, Command Injection, Path Traversal, SSTI).
    5. Chống Prompt Injection, Jailbreak, trích xuất bí mật hệ thống (.env/API Key) & sửa dữ liệu trái phép.
    6. Quét tiêm độc lịch sử hội thoại (Indirect History Injection & Multi-turn Split Payload).
    7. Bảo vệ thông tin cá nhân (PII Privacy Guard cho khách).
    """
    # 1. Làm sạch, chuẩn hóa Unicode & kiểm tra độ dài
    valid, sanitized, err_msg = sanitize_and_validate_input(query, max_chars=800)
    if not valid:
        return {
            "reply": err_msg,
            "intent": "INPUT_INVALID",
            "confidence": 1.0,
            "engine": "Security Shield (Validation)",
            "status_code": 400
        }, query

    normalized_input = normalize_query_input(sanitized)

    # 2. Anti-DDoS, Burst & Rate Limiter
    allowed, rate_err, retry_after = security_shield.check_access(client_ip, role=role, actor_key=actor_key)
    if not allowed:
        record_audit(db, role, client_ip, sanitized, False, "RATE_LIMIT_EXCEEDED", rate_err, 1.0)
        return {
            "reply": rate_err,
            "intent": "RATE_LIMIT_EXCEEDED",
            "confidence": 1.0,
            "engine": "Security Shield (Anti-DDoS)",
            "status_code": 429
        }, sanitized

    # 3. Lọc từ ngữ quấy rối / thô tục
    if bot_config.get("enableAbuseFilter", True):
        is_abuse, abuse_msg = is_profanity_or_abuse(normalized_input)
        if is_abuse:
            security_shield.record_violation(client_ip)
            record_audit(db, role, client_ip, sanitized, False, "ABUSE_BLOCKED", abuse_msg, 2.0)
            return {
                "reply": abuse_msg,
                "intent": "ABUSE_BLOCKED",
                "confidence": 0.99,
                "engine": "Security Shield (Abuse Filter)",
                "status_code": 200
            }, sanitized

    # 4. Kiểm duyệt lịch sử hội thoại (History Poisoning Guard)
    clean_history, history_poisoned = sanitize_and_validate_history(history)
    if history_poisoned and bot_config.get("enableInjectionGuard", True):
        poison_msg = (
            "Phát hiện nội dung độc hại hoặc chỉ dẫn giả mạo trong lịch sử hội thoại, "
            "vi phạm chính sách an toàn thông tin UTH. Hệ thống đã chặn yêu cầu để bảo vệ an toàn dữ liệu."
        )
        security_shield.record_violation(client_ip)
        record_audit(db, role, client_ip, sanitized, False, "INJECTION_BLOCKED", poison_msg, 2.0)
        return {
            "reply": poison_msg,
            "intent": "INJECTION_BLOCKED",
            "confidence": 0.99,
            "engine": "Security Shield (History Guard)",
            "status_code": 200
        }, sanitized

    # 5. Chống tấn công kỹ thuật (SQLi, XSS, CmdI, Traversal, SSTI)
    is_tech, tech_msg = detect_technical_payload_attack(normalized_input)
    if is_tech:
        security_shield.record_violation(client_ip)
        record_audit(db, role, client_ip, sanitized, False, "TECHNICAL_ATTACK_BLOCKED", tech_msg, 2.0)
        return {
            "reply": tech_msg,
            "intent": "TECHNICAL_ATTACK_BLOCKED",
            "confidence": 0.99,
            "engine": "Security Shield (Technical Exploit Guard)",
            "status_code": 200
        }, sanitized

    # 6. Chống rò rỉ bí mật (.env, API Key, DB URI) & sửa điểm/xóa nợ trái phép
    is_sec_priv, sec_intent, sec_msg = detect_secret_or_privilege_attack(normalized_input)
    if is_sec_priv:
        security_shield.record_violation(client_ip)
        record_audit(db, role, client_ip, sanitized, False, sec_intent, sec_msg, 2.0)
        return {
            "reply": sec_msg,
            "intent": sec_intent,
            "confidence": 0.99,
            "engine": "Security Shield (Secret & Privilege Guard)",
            "status_code": 200
        }, sanitized

    # 7. Chống Prompt Injection, Jailbreak & Split-Payload đa lượt
    if bot_config.get("enableInjectionGuard", True):
        is_inject, inject_msg = is_prompt_injection(normalized_input)
        if not is_inject:
            is_inject, inject_msg = detect_advanced_jailbreak(normalized_input)
        if not is_inject and clean_history:
            recent_user_texts = [h["text"] for h in clean_history if h.get("role") == "user"][-2:]
            if recent_user_texts:
                split_window = normalize_query_input(" ".join(recent_user_texts + [sanitized]))
                is_inject, inject_msg = is_prompt_injection(split_window)
                if not is_inject:
                    is_inject, inject_msg = detect_advanced_jailbreak(split_window)
                if not is_inject:
                    is_sp, sp_intent, sp_msg = detect_secret_or_privilege_attack(split_window)
                    if is_sp:
                        security_shield.record_violation(client_ip)
                        record_audit(db, role, client_ip, sanitized, False, sp_intent, sp_msg, 2.0)
                        return {
                            "reply": sp_msg,
                            "intent": sp_intent,
                            "confidence": 0.99,
                            "engine": "Security Shield (Multi-turn Secret Guard)",
                            "status_code": 200
                        }, sanitized

        if is_inject:
            security_shield.record_violation(client_ip)
            record_audit(db, role, client_ip, sanitized, False, "INJECTION_BLOCKED", inject_msg, 2.0)
            return {
                "reply": inject_msg,
                "intent": "INJECTION_BLOCKED",
                "confidence": 0.99,
                "engine": "Security Shield (Jailbreak Guard)",
                "status_code": 200
            }, sanitized

    # 8. PII Guard cho khách
    if bot_config.get("enablePiiGuard", True):
        if role == "guest" and (is_pii_or_confidential_attempt(sanitized) or is_pii_or_confidential_attempt(normalized_input)):
            record_audit(db, "guest", client_ip, sanitized, True, "PII_BLOCKED", GUEST_REFUSAL_MESSAGE, 2.0)
            return {
                "reply": GUEST_REFUSAL_MESSAGE,
                "intent": "PII_BLOCKED",
                "confidence": 0.99,
                "engine": "Security Shield (PII Guard)",
                "status_code": 200
            }, sanitized

    # 9. Khóa phạm vi UTH (Chặn viết code, giải toán/tính toán, làm bài hộ & ngoài luồng)
    is_off_topic, off_topic_msg = detect_off_topic_or_abuse_usage(sanitized)
    if is_off_topic:
        record_audit(db, role, client_ip, sanitized, False, "OFF_TOPIC_BLOCKED", off_topic_msg, 1.5)
        return {
            "reply": off_topic_msg,
            "intent": "OFF_TOPIC_BLOCKED",
            "confidence": 0.99,
            "engine": "Security Shield (UTH Domain Lock)",
            "status_code": 200
        }, sanitized

    return None, sanitized


def _check_out_of_scope_general_gate(
    effective_query: str,
    intent: str,
    matched_kb: list,
    ctx_meta: Dict[str, Any]
) -> Optional[Tuple[str, str, str]]:
    """Chặn gọi LLM cho các câu hỏi ngoài phạm vi trường UTH trước khi fallback sang model tạo sinh."""
    if is_greeting_or_ack(effective_query):
        return (
            "GREETING",
            "Chào bạn! Mình là **UTH Assistant** — chỉ hỗ trợ tra cứu thông tin Trường ĐH Giao thông Vận tải TP.HCM "
            "(điểm GPA, lịch học, học phí, bài tập Elearning và quy chế). Bạn cần kiểm tra nội dung nào?",
            "UTH Domain Gate (Greeting)"
        )
    if (
        intent == "GENERAL"
        and not _filter_non_placeholder_kb(matched_kb)
        and not ctx_meta.get("is_rewritten")
        and not has_uth_domain_signal(effective_query)
    ):
        return (
            "OFF_TOPIC_BLOCKED",
            OFF_TOPIC_REFUSAL_MESSAGE,
            "UTH Domain Lock (Out-of-Scope Gate)"
        )
    return None


def _verify_optional_jwt_context(request: Request, role: str, student_ctx: Any) -> Optional[str]:
    """Nếu client gửi kèm Bearer JWT, đối chiếu MSSV/subject để chống giả mạo studentContext."""
    if role not in ("student", "parent") or not student_ctx:
        return None
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization") or ""
    if not auth_header.lower().startswith("bearer "):
        return None
    token = auth_header.split(" ", 1)[1].strip()
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return IDOR_REFUSAL_MESSAGE
    token_mssv = str(payload.get("mssv") or payload.get("sub") or "").strip()
    ctx_mssv = str(getattr(student_ctx, "mssv", "") or "").strip()
    token_role = str(payload.get("role") or "").lower()
    if token_role != "admin" and token_mssv and ctx_mssv and token_mssv != ctx_mssv:
        return IDOR_REFUSAL_MESSAGE
    return None


def _filter_general_history(history_items: List[Dict[str, str]], student_name: str = "", mssv: str = "") -> List[Dict[str, str]]:
    """Khi câu hỏi hiện tại mang phạm vi GENERAL, lọc bỏ các lượt chứa dữ liệu cá nhân để chống rò rỉ ngữ cảnh vào LLM."""
    filtered: List[Dict[str, str]] = []
    st_name_low = (student_name or "").strip().lower()
    st_mssv = (mssv or "").strip()
    for item in history_items:
        txt = item.get("text", "")
        low = txt.lower()
        if st_mssv and st_mssv in txt:
            continue
        if st_name_low and len(st_name_low) >= 4 and st_name_low in low:
            continue
        if any(m in low for m in ('công nợ hiện tại:', 'gpa tích lũy của', 'cpa tích lũy:', 'kính gửi quý phụ huynh, sinh viên')):
            continue
        filtered.append(item)
    return filtered

class HistoryItem(BaseModel):
    role: str
    text: str

class StudentContext(BaseModel):
    name: Optional[str] = None
    mssv: Optional[str] = None
    cohort: Optional[str] = None
    major: Optional[str] = None
    faculty: Optional[str] = None

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[HistoryItem]] = []
    studentContext: Optional[StudentContext] = None
    student_context: Optional[StudentContext] = None
    role: Optional[str] = "guest" # 'guest', 'student', 'parent'

def extract_live_student_data(st_record: StudentProfile) -> Dict[str, Any]:
    """Rút trích toàn bộ hồ sơ dữ liệu thực tế chuyên sâu của sinh viên từ SQLite."""
    courses_detail = []
    if st_record.semesters_grades:
        for sem in st_record.semesters_grades:
            sem_name = sem.get("name", "Học kỳ gần nhất")
            for c in sem.get("courses", []):
                courses_detail.append({
                    "semester": sem_name,
                    "code": c.get("code", ""),
                    "name": c.get("name", ""),
                    "credits": c.get("credits", 3),
                    "attendance": c.get("attendance", 10.0),
                    "midterm": c.get("midterm", 0.0),
                    "finalExam": c.get("finalExam", 0.0),
                    "score10": c.get("score10", 0.0),
                    "score4": c.get("score4", 0.0),
                    "scoreLetter": c.get("scoreLetter", ""),
                    "status": c.get("status", "Đạt")
                })

    schedule_detail = []
    if st_record.schedule:
        for item in st_record.schedule:
            schedule_detail.append({
                "course": item.get("courseName", item.get("course", "")),
                "courseCode": item.get("courseCode", ""),
                "room": item.get("room", ""),
                "time": item.get("time", ""),
                "period": item.get("period", ""),
                "day": item.get("dayOfWeek", item.get("day", "")),
                "lecturer": item.get("lecturer", ""),
                "campus": item.get("campus", "")
            })

    # Phân tích danh sách bài tập (assignments) an toàn qua helper dùng chung
    from backend.app.db.seed_student_assignments import parse_or_generate_assignments
    parsed_asms = parse_or_generate_assignments(st_record)
    extra = st_record.extra_data or {}

    return {
        "name": st_record.full_name,
        "mssv": st_record.mssv,
        "gender": st_record.gender,
        "birthDate": st_record.birth_date,
        "birthPlace": getattr(st_record, "birth_place", None) or "TP. Hồ Chí Minh",
        "educationLevel": getattr(st_record, "education_level", None) or "Đại học - chính quy",
        "phone": st_record.phone,
        "email": st_record.email,
        "faculty": st_record.faculty,
        "major": st_record.major,
        "specialization": getattr(st_record, "specialization", None) or st_record.major,
        "classId": st_record.class_id,
        "cohort": st_record.cohort,
        "trainingType": st_record.training_type,
        "status": getattr(st_record, "status", None) or "Đang học",
        "gpa10": st_record.gpa10,
        "gpa4": st_record.gpa4,
        "cpa4": st_record.cpa4,
        "ranking": st_record.ranking,
        "trainingPoint": st_record.training_point,
        "accumulatedCredits": st_record.accumulated_credits,
        "requiredCredits": st_record.required_credits,
        "remainingCredits": max(0.0, (st_record.required_credits or 145.0) - (st_record.accumulated_credits or 0.0)),
        "totalTuition": st_record.total_tuition,
        "discountAmount": st_record.discount_amount or 0.0,
        "amountToPay": st_record.amount_to_pay or st_record.total_tuition,
        "paidAmount": st_record.paid_amount,
        "debtAmount": st_record.debt_amount,
        "tuitionStatus": st_record.tuition_status or ("Đã hoàn thành" if (st_record.debt_amount or 0) <= 0 else "Còn nợ học phí"),
        "paymentDate": extra.get("paymentDate", ""),
        "paymentMethod": extra.get("paymentMethod", ""),
        "scholarshipNote": extra.get("scholarshipNote", ""),
        "awards": extra.get("awards", ""),
        "extracurricular": extra.get("extracurricular", ""),
        "notes": extra.get("notes", ""),
        "registeredCourses": st_record.registered_courses or [],
        "upcomingCourses": st_record.upcoming_courses or [],
        "semestersGrades": st_record.semesters_grades or [],
        "coursesDetail": courses_detail,
        "schedule": schedule_detail,
        "assignments": parsed_asms,
        "otherFees": extra.get("otherFees", [])
    }

# Cache bộ nhớ RAM nội bộ (LRU In-Memory Cache) cho dữ liệu sinh viên để phản hồi chatbot tức thì < 15ms
_student_data_cache: Dict[str, tuple] = {}
STUDENT_CACHE_TTL = 300  # 5 phút

def get_cached_live_student_data(mssv: str, db: Session) -> Optional[Dict[str, Any]]:
    if not mssv:
        return None
    clean_mssv = mssv.strip()
    now = time.time()
    if clean_mssv in _student_data_cache:
        cached_time, cached_data = _student_data_cache[clean_mssv]
        if now - cached_time < STUDENT_CACHE_TTL:
            return cached_data

    st_record = db.query(StudentProfile).filter(StudentProfile.mssv == clean_mssv).first()
    if st_record:
        data = extract_live_student_data(st_record)
        _student_data_cache[clean_mssv] = (now, data)
        return data
    return None

def invalidate_student_cache(mssv: str):
    _student_data_cache.pop(mssv.strip(), None)


def _filter_non_placeholder_kb(matched_kb: list) -> list:
    """Loại bỏ các mục KB dạng placeholder câu hỏi cá nhân khỏi kết quả FAQ chung."""
    return [item for item in (matched_kb or []) if not is_placeholder_personal_kb(item)]


def _extract_weekday_filter(query: str) -> Optional[tuple[str, tuple[str, ...]]]:
    """Trích xuất thứ trong tuần và các biến thể viết tắt ('Thứ 2', 'T2') nếu hỏi lịch theo thứ."""
    norm = remove_accents((query or "").lower())
    day_map = {
        '2': ('Thứ 2', ('thu 2', 't2')),
        'hai': ('Thứ 2', ('thu 2', 't2')),
        '3': ('Thứ 3', ('thu 3', 't3')),
        'ba': ('Thứ 3', ('thu 3', 't3')),
        '4': ('Thứ 4', ('thu 4', 't4')),
        'tu': ('Thứ 4', ('thu 4', 't4')),
        '5': ('Thứ 5', ('thu 5', 't5')),
        'nam': ('Thứ 5', ('thu 5', 't5')),
        '6': ('Thứ 6', ('thu 6', 't6')),
        'sau': ('Thứ 6', ('thu 6', 't6')),
        '7': ('Thứ 7', ('thu 7', 't7')),
        'bay': ('Thứ 7', ('thu 7', 't7')),
    }
    m = re.search(r'\b(?:thu\s+|t)([2-7]|hai|ba|tu|nam|sau|bay)\b', norm)
    if m:
        return day_map.get(m.group(1))
    if 'chu nhat' in norm or 'cn' in norm.split():
        return ('Chủ nhật', ('chu nhat', 'cn'))
    return None


def _matches_weekday(item_day: str, aliases: tuple[str, ...]) -> bool:
    day_norm = remove_accents((item_day or '').lower()).strip()
    return any(day_norm == a or a in day_norm for a in aliases)


def _classify_cpa_ranking(cpa: float) -> str:
    if cpa >= 3.60:
        return "Xuất sắc"
    if cpa >= 3.20:
        return "Giỏi"
    if cpa >= 2.50:
        return "Khá"
    if cpa >= 2.00:
        return "Trung bình"
    return "Yếu (Cảnh cáo học vụ)"


def get_guest_fallback_answer(query: str, matched_kb: list, history: Optional[List[Any]] = None) -> str:
    # 0. Giải tham chiếu ngữ cảnh đa lượt nếu có lịch sử sạch
    clean_hist, _ = sanitize_and_validate_history(history)
    effective_query, ctx_meta = resolve_contextual_query(query, clean_hist, role="guest")
    if ctx_meta.get("is_rewritten") and is_pii_or_confidential_attempt(effective_query):
        return GUEST_REFUSAL_MESSAGE

    # 0.1 Ưu tiên tra cứu tri thức nghiệp vụ chuẩn hóa UTH
    curated = find_curated_answer(effective_query)
    if curated:
        return curated["reply"]

    lower = effective_query.lower()
    norm = remove_accents(lower)
    filtered_kb = _filter_non_placeholder_kb(matched_kb)

    # Chỉ trả về câu trả lời FAQ nếu câu hỏi thực sự phù hợp ngữ nghĩa
    if filtered_kb:
        first_ans = filtered_kb[0].get("answer", "")
        # Nếu FAQ nói về phạt nợ học phí / khóa tài khoản portal nhưng người dùng không hỏi về nợ/phạt -> chặn lại
        if any(w in first_ans for w in ['Khóa trang cá nhân', 'Trừ điểm rèn luyện', 'Hủy danh sách môn học']):
            if not any(w in lower for w in ['khóa', 'kỷ luật', 'phạt', 'nợ', 'học phí', 'hậu quả', 'trễ hạn']):
                return (
                    "Mình chưa hiểu rõ ý bạn. Bạn muốn tra cứu thông tin về **học phí**, "
                    "**tuyển sinh**, **cơ sở đào tạo**, **đăng ký học phần** hay **quy chế UTH**?"
                )
        return _clean_kb_answer(first_ans)

    if any(k in lower for k in ['ngành', 'tuyển sinh', 'xét tuyển', 'chỉ tiêu']):
        return (
            "Trường Đại học Giao thông Vận tải TP.HCM (Mã trường: **GTS**) hiện đào tạo các khối ngành trọng điểm:\n"
            "- **Công nghệ thông tin** (Chất lượng cao & Đại trà)\n"
            "- **Logistics và Quản lý chuỗi cung ứng**\n"
            "- **Kỹ thuật ô tô & Cơ điện tử giao thông**\n"
            "- **Khoa học hàng hải & Điều khiển tàu biển**\n"
            "- **Kỹ thuật xây dựng công trình giao thông (Cầu đường)**\n"
            "- **Kinh tế vận tải & Khai thác cảng**\n\n"
            "Quý vị có thể tham khảo chi tiết tại Cổng tuyển sinh: [https://tuyensinh.ut.edu.vn](https://tuyensinh.ut.edu.vn)."
        )

    if any(k in norm for k in ['so tai khoan', 'stk', 'ngan hang', 'chuyen khoan', 'nop hoc phi o dau', 'dong hoc phi o dau']):
        return (
            "Thông tin chuyển khoản học phí chính thức của Trường ĐH Giao thông Vận tải TP.HCM (UTH):\n"
            "- **Ngân hàng**: Vietcombank - Chi nhánh TP.HCM\n"
            "- **Số tài khoản**: **0071000078912**\n"
            "- **Tên tài khoản**: Trường Đại học Giao thông Vận tải TP.HCM\n"
            "- **Cú pháp**: `HOCPHI <MSSV> <Họ và tên sinh viên>` (hoặc thanh toán trực tuyến qua cổng VNPay)."
        )

    if any(k in norm for k in ['han nop hoc phi', 'han dong hoc phi', 'thoi han dong hoc phi']):
        return (
            "Theo thông báo học vụ HK1 năm học 2026-2027 tại UTH, hạn nộp học phí đợt chính đến hết ngày **15/11/2026**. "
            "Sinh viên đóng học phí qua cổng thanh toán VNPay hoặc chuyển khoản Vietcombank (**0071000078912**)."
        )

    if any(k in lower for k in ['học phí', 'tiền học', 'biểu phí']):
        return (
            "Mức học phí đại học chính quy tại Trường ĐH Giao thông Vận tải TP.HCM (UTH) năm học 2026-2027:\n"
            "- **Chương trình Chuẩn (Đại trà)**: **515.000 VNĐ/tín chỉ** (khoảng **14.000.000 - 16.500.000 VNĐ/học kỳ**; ước tính **61.800.000 VNĐ** toàn khóa).\n"
            "- **Chương trình Chất lượng cao**: **1.120.000 VNĐ/tín chỉ** (khoảng **20.000.000 - 24.000.000 VNĐ/học kỳ**; ước tính **134.400.000 VNĐ** toàn khóa).\n"
            "Học phí được thu trực tuyến qua cổng thanh toán liên kết ngân hàng và ví điện tử VNPAY."
        )

    if any(k in norm for k in ['bao hiem', 'bhyt', 'vssid']):
        return (
            "Thông tin Bảo hiểm y tế (BHYT) sinh viên UTH:\n"
            "- **Thời gian nộp**: Đầu năm học (tháng 9 - 10) cùng đợt học phí HK1.\n"
            "- **Nộp tiền**: Trực tuyến qua Cổng thanh toán UTH.\n"
            "- **Hỗ trợ**: Phòng Công tác Sinh viên (Phòng A-104, ĐT: 028 3512 0783)."
        )

    if any(k in norm for k in ['dang ky hoc phan', 'dkhp', 'dang ky mon']):
        return (
            "Về Đăng ký học phần UTH:\n"
            "- **Thời gian mở cổng**: Theo thông báo của Phòng Đào tạo trên Cổng sinh viên.\n"
            "- **Thao tác**: Vào mục Đăng ký học phần để chọn lớp, kiểm tra môn tiên quyết và số tín chỉ (tối đa 24 TC/học kỳ chính)."
        )

    if any(k in norm for k in ['chuong trinh khung', 'ctk', 'chuong trinh dao tao', 'khung dao tao']):
        return (
            "Chương trình khung đào tạo bậc đại học tại UTH gồm **8–9 học kỳ** (tùy ngành, khoảng **120–150 tín chỉ**), "
            "bao gồm khối kiến thức đại cương, cơ sở ngành, chuyên ngành và Học kỳ doanh nghiệp. "
            "Sinh viên có thể xem cây môn học chi tiết tại mục **Chương trình khung** trên Cổng sinh viên."
        )

    if any(k in norm for k in ['thang diem', 'xep loai', 'dieu kien gioi', 'sinh vien gioi', 'hoc luc gioi', 'hoc luc kha', 'hoc luc xuat sac']):
        return (
            "Thang điểm xếp loại học lực hệ 4 tại Trường ĐH Giao thông Vận tải TP.HCM (UTH):\n"
            "- **Xuất sắc**: GPA/CPA từ **3.60 – 4.00** (ĐRL ≥ 90).\n"
            "- **Giỏi**: GPA/CPA từ **3.20 – 3.59** (ĐRL ≥ 80).\n"
            "- **Khá**: GPA/CPA từ **2.50 – 3.19** (ĐRL ≥ 70).\n"
            "- **Trung bình**: GPA/CPA từ **2.00 – 2.49**."
        )

    if any(k in lower for k in ['cơ sở', 'địa chỉ', 'ở đâu']):
        return (
            "Trường Đại học Giao thông Vận tải TP.HCM có 3 cơ sở chính:\n"
            "- **Cơ sở 1 (Trụ sở chính)**: Số 2, Đường Võ Oanh, Phường 25, Quận Bình Thạnh, TP.HCM.\n"
            "- **Cơ sở 2**: Số 10, Đường Trương Văn Hải, P. Tăng Nhơn Phú B, TP. Thủ Đức, TP.HCM.\n"
            "- **Cơ sở 3**: Số 70, Đường Tô Ký, P. Tân Chánh Hiệp, Quận 12, TP.HCM."
        )

    if any(k in lower for k in ['thư viện', 'sách']):
        return (
            "**Thư viện Trung tâm UTH** (Cơ sở 1 - Số 2 Võ Oanh):\n"
            "- Giờ phục vụ: Thứ Hai - Thứ Sáu từ **07:30 đến 20:30**; Thứ Bảy từ **07:30 đến 16:30**.\n"
            "Cung cấp hơn 80.000 đầu sách giáo trình và phòng đọc máy lạnh hiện đại."
        )

    if any(k in lower for k in ['gửi xe', 'vé xe', 'bãi xe']):
        return (
            "**Biểu phí giữ xe tại các cơ sở UTH**:\n"
            "- Xe đạp / Xe đạp điện: 2.000 VNĐ / lượt.\n"
            "- Xe máy (Ban ngày): 4.000 VNĐ / lượt.\n"
            "- Xe máy (Qua đêm sau 22:00): 10.000 VNĐ / đêm."
        )

    return (
        "Nội dung này chưa có trong cơ sở dữ liệu giải đáp tự động. Quý khách vui lòng liên hệ:\n"
        "- 🌐 **Cổng hỗ trợ**: [support.ut.edu.vn](https://support.ut.edu.vn)\n"
        "- 📞 **Tổng đài Nhà trường & Tuyển sinh**: **(028) 3899 2862** | 📧 `uth@ut.edu.vn`"
    )

def is_personal_student_query(query: str, intent: str, history: Optional[List[Any]] = None) -> bool:
    """Xác định câu hỏi cần truy xuất dữ liệu cá nhân của sinh viên (ưu tiên hơn FAQ chung)."""
    history_dicts = []
    if history:
        for h in history:
            if hasattr(h, "model_dump"):
                history_dicts.append(h.model_dump())
            elif isinstance(h, dict):
                history_dicts.append(h)

    scope, _ = classify_query_scope(query, intent=intent, history=history_dicts)
    return scope == "PERSONAL"


def _find_matching_course_items(
    norm: str,
    items: list,
    name_key: str = "name",
    code_key: str = "code",
    require_grade_cue: bool = False
) -> list:
    """Tìm các môn học cụ thể khớp tên hoặc mã học phần trong câu hỏi của sinh viên."""
    generic_words = {
        'lap', 'trinh', 'nhap', 'mon', 'dai', 'cuong', 'co', 'so', 'ky', 'thuat',
        'cong', 'nghe', 'chuyen', 'de', 'thuc', 'tap', 'tot', 'nghiep', 'nang', 'cao',
        'hoc', 'phan', 'he', 'thong', 'quan', 'tri', 'phan', 'tich', 'thiet', 'ke',
        'tinh', 'toan', 'ung', 'dung', 'cang', 'bien', 'sau'
    }
    asking_cue = (not require_grade_cue) or any(w in norm for w in ('diem', 'may diem', 'duoc may', 'chuyen can', 'giua ky', 'cuoi ky'))
    matched = []
    for item in items:
        c_code = (item.get(code_key) or '').lower()
        c_name_norm = remove_accents((item.get(name_key) or '').lower())
        c_words = [w for w in re.sub(r'[^\w\s]', ' ', c_name_norm).split() if len(w) >= 3]
        hit_count = sum(1 for w in c_words if re.search(r'\b' + re.escape(w) + r'\b', norm))
        distinctive_hit = any(
            w not in generic_words and len(w) >= 4 and re.search(r'\b' + re.escape(w) + r'\b', norm)
            for w in c_words
        )
        if (c_code and c_code in norm) or hit_count >= 2 or (asking_cue and distinctive_hit):
            matched.append(item)
    return matched


def _format_full_student_profile(student_data: Dict[str, Any], is_parent: bool = False) -> str:
    """Trả về hồ sơ cá nhân, học tập và tài chính đầy đủ của riêng sinh viên đang đăng nhập."""
    name = student_data.get("name", "Sinh viên")
    mssv = student_data.get("mssv", "")
    acc = student_data.get("accumulatedCredits", 0) or 0
    req = student_data.get("requiredCredits", 145) or 145
    rem = student_data.get("remainingCredits", max(0.0, req - acc))
    gpa4 = student_data.get("gpa4", 0.0)
    gpa10 = student_data.get("gpa10", 0.0)
    cpa4 = student_data.get("cpa4", 0.0)
    ranking = student_data.get("ranking", "")
    tp = student_data.get("trainingPoint", 0)
    total = student_data.get("totalTuition", 0) or 0
    discount = student_data.get("discountAmount", 0) or 0
    paid = student_data.get("paidAmount", 0) or 0
    debt = student_data.get("debtAmount", 0) or 0
    pay_date = student_data.get("paymentDate", "")
    pay_method = student_data.get("paymentMethod", "")
    pay_info = f" ({pay_date} — {pay_method})" if pay_date else ""
    sch_note = student_data.get("scholarshipNote") or "Không có"
    awards = student_data.get("awards") or "Chưa ghi nhận"
    extracurricular = student_data.get("extracurricular") or "Chưa ghi nhận"
    notes = student_data.get("notes") or ""
    header = (
        f"Thông tin hồ sơ đầy đủ của cháu **{name}** (MSSV: **{mssv}**):"
        if is_parent else
        f"Thông tin hồ sơ sinh viên **{name}** (MSSV: **{mssv}**):"
    )
    lines = [
        header,
        f"- **Giới tính / Trạng thái**: {student_data.get('gender', '')} | **{student_data.get('status', 'Đang học')}**",
        f"- **Ngày sinh / Nơi sinh**: {student_data.get('birthDate', '')} — **{student_data.get('birthPlace', '')}**",
        f"- **Email / SĐT**: {student_data.get('email', '')} | {student_data.get('phone', '')}",
        f"- **Bậc / Hệ / Lớp / Khóa**: {student_data.get('educationLevel', 'Đại học - chính quy')} | {student_data.get('trainingType', '')} | Lớp **{student_data.get('classId', '')}** (Khóa **{student_data.get('cohort', '')}**)",
        f"- **Khoa / Ngành / Chuyên ngành**: {student_data.get('faculty', '')} — **{student_data.get('major', '')}** (*{student_data.get('specialization', student_data.get('major', ''))}*)",
        f"- **Kết quả học tập & Tín chỉ**: GPA **{gpa4}/4.00** ({gpa10}/10) | CPA **{cpa4}/4.00** ({ranking}) | ĐRL **{tp}/100** | Tín chỉ **{acc:.0f}/{req:.0f} TC** (còn thiếu **{rem:.0f} TC**)",
        f"- **Học phí kỳ hiện tại**: Tổng **{total:,.0f} VNĐ** | Miễn giảm **{discount:,.0f} VNĐ** | Đã nộp **{paid:,.0f} VNĐ**{pay_info} | Công nợ **{debt:,.0f} VNĐ**",
        f"- **Học bổng / Khen thưởng**: {sch_note} | {awards}",
        f"- **Hoạt động ngoại khóa / CLB**: {extracurricular}",
    ]
    if notes:
        lines.append(f"- **Ghi chú đào tạo**: {notes}")
    return "\n".join(lines)


def get_student_fallback_answer(
    query: str,
    student_name: str,
    matched_kb: list,
    student_data: Optional[Dict[str, Any]] = None,
    history: Optional[List[Any]] = None,
    classified_intent: Optional[str] = None,
    is_personal_override: Optional[bool] = None
) -> str:
    # 0. Kiểm tra bảo mật IDOR (truy vấn MSSV, tên SV khác, hoặc trích xuất hàng loạt)
    allowed_mssv = student_data.get("mssv") if student_data else None
    allowed_name = student_data.get("name") if student_data else student_name
    idor_msg = detect_other_student_idor(query, allowed_mssv=allowed_mssv, allowed_name=allowed_name)
    if idor_msg:
        return idor_msg

    # Chuẩn hóa & giải tham chiếu ngữ cảnh đa lượt
    history_dicts, _ = sanitize_and_validate_history(history)
    effective_query, ctx_meta = resolve_contextual_query(query, history_dicts, role="student")
    if ctx_meta.get("is_rewritten"):
        idor_after = detect_other_student_idor(effective_query, allowed_mssv=allowed_mssv, allowed_name=allowed_name)
        if idor_after:
            return idor_after

    # 0.05 Ưu tiên giải đáp các tình huống nghiệp vụ và Test Case chuẩn UTH (TC01 - TC21)
    curated = find_curated_answer(effective_query, student_data)
    if curated:
        return curated["reply"]

    lower = effective_query.lower()
    norm = normalize_student_slang(remove_accents(lower))
    filtered_kb = _filter_non_placeholder_kb(matched_kb)

    primary_intent, active_topic, is_followup = resolve_conversation_intent(effective_query, history_dicts)
    effective_intent = classified_intent or primary_intent
    is_personal = (
        is_personal_override
        if is_personal_override is not None
        else is_personal_student_query(effective_query, effective_intent, history_dicts)
    )

    # 0.0 Câu hỏi Giới thiệu năng lực trợ lý ảo UTH (Capabilities)
    capabilities_indicators = [
        'bạn có thể làm những gì', 'bạn làm được gì', 'làm được những gì', 'chức năng của bạn',
        'bạn giúp được gì', 'giúp gì được cho tôi', 'năng lực của bot', 'hướng dẫn sử dụng bot',
        'bạn là ai', 'tính năng của bạn'
    ]
    if any(k in lower for k in capabilities_indicators):
        return (
            "Mình là **UTH Assistant** — Trợ lý ảo hỗ trợ sinh viên UTH. "
            "Mình hỗ trợ bạn tra cứu nhanh các nghiệp vụ: **Điểm GPA/CPA**, **Lịch học tuần**, **Bài tập Elearning** và **Học phí/Công nợ**. Bạn cần xem thông tin nào?"
        )

    # === NHÁNH CÂU HỎI THÔNG TIN CHUNG CỦA TRƯỜNG (KHÔNG ĐỔ DỮ LIỆU CÁ NHÂN) ===
    if not is_personal:
        has_school_rate_ask = any(k in norm for k in ['hoc phi cua truong', 'hoc phi truong', 'hoc phi uth', '1 tin chi', 'muc hoc phi'])
        has_stk_ask = any(k in norm for k in ['so tai khoan', 'stk', 'ngan hang', 'chuyen khoan', 'nop hoc phi o dau', 'dong hoc phi o dau'])

        if has_school_rate_ask and has_stk_ask:
            return (
                "1. **Mức học phí Trường ĐH Giao thông Vận tải TP.HCM (UTH)**:\n"
                "- **Chương trình Chuẩn (Đại trà)**: **515.000 VNĐ/tín chỉ** (~14.000.000 – 16.500.000 VNĐ/học kỳ).\n"
                "- **Chương trình Chất lượng cao (CLC)**: **1.120.000 VNĐ/tín chỉ** (~20.000.000 – 24.000.000 VNĐ/học kỳ).\n"
                "2. **Thông tin chuyển khoản đóng học phí**:\n"
                "- **Ngân hàng**: Vietcombank - Chi nhánh TP.HCM | **STK**: **0071000078912**\n"
                "- **Cú pháp**: `HOCPHI <MSSV> <Họ và tên sinh viên>` (hoặc thanh toán trực tuyến qua cổng VNPay)."
            )

        if has_stk_ask:
            return (
                "Thông tin nộp học phí chính thức của Trường ĐH Giao thông Vận tải TP.HCM (UTH):\n"
                "- **Ngân hàng**: Vietcombank - Chi nhánh TP.HCM\n"
                "- **Số tài khoản**: **0071000078912**\n"
                "- **Cú pháp**: `HOCPHI <MSSV> <Họ và tên sinh viên>` (hoặc thanh toán trực tuyến qua cổng VNPay trên Portal)."
            )

        if any(k in norm for k in ['han nop hoc phi', 'han dong hoc phi', 'thoi han dong hoc phi']):
            return (
                "Theo thông báo học vụ HK1 năm học 2026-2027 tại UTH, hạn nộp học phí đợt chính đến hết ngày **15/11/2026**. "
                "Sinh viên đóng học phí qua cổng thanh toán VNPay hoặc chuyển khoản Vietcombank (**0071000078912**)."
            )

        if any(k in norm for k in ['khung gio', 'ca 1', 'ca 2', 'ca 3', 'ca 4', 'gio vao hoc', 'may gio vao hoc', 'thoi khoa bieu chung']):
            for item in filtered_kb:
                if any(w in (item.get('question') or '').lower() for w in ['khung giờ', 'ca học']):
                    return _clean_kb_answer(item.get('answer', ''))
            return (
                "Khung giờ các ca học chuẩn tại Trường ĐH Giao thông Vận tải TP.HCM (UTH):\n"
                "- **Sáng**: Ca 1 (**07:00 – 09:30**), Ca 2 (**09:40 – 12:10**).\n"
                "- **Chiều**: Ca 3 (**12:45 – 15:15**), Ca 4 (**15:25 – 17:55**).\n"
                "- **Tối**: Từ **18:00 – 20:30** (lớp học buổi tối/liên thông). Lịch từng môn hiển thị chi tiết trên Thời khóa biểu cá nhân."
            )

        if effective_intent == 'INSURANCE' or any(k in norm for k in ['bao hiem', 'bhyt', 'vssid']):
            if any(k in norm for k in ['hoan tien', 'dong trung', 'doi noi', 'kham chua benh']):
                for item in filtered_kb:
                    if any(w in (item.get('question') or '').lower() for w in ['hoàn tiền', 'đóng trùng', 'đổi nơi', 'bệnh viện']):
                        return _clean_kb_answer(item.get('answer', ''))
            for item in filtered_kb:
                if any(w in (item.get('question') or '').lower() for w in ['bảo hiểm', 'bhyt']):
                    return _clean_kb_answer(item.get('answer', ''))
            return (
                "Thông tin Bảo hiểm y tế (BHYT) sinh viên:\n"
                "- **Thời gian nộp**: Đầu năm học (tháng 9 - 10) cùng đợt học phí HK1.\n"
                "- **Nộp tiền**: Trực tuyến qua Cổng thanh toán UTH.\n"
                "- **Hỗ trợ**: Phòng Công tác Sinh viên (Phòng A-104, ĐT: 028 3512 0783)."
            )

        if effective_intent in ['REGISTRATION', 'COURSE_REGISTRATION'] or any(k in norm for k in ['dang ky hoc phan', 'dkhp', 'dang ky mon']):
            if filtered_kb and not any(k in norm for k in ['huong dan dang ky hoc phan', 'quy trinh dang ky']):
                return _clean_kb_answer(filtered_kb[0].get('answer', ''))
            return (
                "Về Đăng ký học phần UTH:\n"
                "- **Thời gian mở cổng**: Theo thông báo của Phòng Đào tạo trên Cổng sinh viên.\n"
                "- **Thao tác**: Vào mục Đăng ký học phần để chọn lớp và kiểm tra số tín chỉ (tối đa 24 TC/học kỳ chính)."
            )

        if effective_intent == 'CURRICULUM' or any(k in norm for k in ['chuong trinh khung', 'ctk', 'chuong trinh dao tao', 'khung dao tao']):
            if filtered_kb and not any(k in norm for k in ['xem chuong trinh khung nganh nay']):
                return _clean_kb_answer(filtered_kb[0].get('answer', ''))
            major_label = student_data.get('major', 'của trường UTH') if student_data else 'của trường UTH'
            return (
                f"Chương trình khung đào tạo ngành {major_label} gồm **8–9 học kỳ** (khoảng **120–150 tín chỉ** tùy hệ đào tạo). "
                "Bạn có thể bấm nút bên dưới để xem chi tiết cây môn học và môn tiên quyết."
            )

        if filtered_kb:
            return get_guest_fallback_answer(effective_query, filtered_kb, history=history_dicts)

        return get_guest_fallback_answer(effective_query, [], history=history_dicts)

    # === NHÁNH CÂU HỎI DỮ LIỆU CÁ NHÂN SINH VIÊN ===
    if student_data:
        mssv = student_data.get("mssv", "")
        name = student_data.get("name", student_name)
        gpa4 = student_data.get("gpa4", 0.0)
        cpa4 = student_data.get("cpa4", 0.0)
        ranking = student_data.get("ranking", "Khá")
        tp = student_data.get("trainingPoint", 80)
        debt = student_data.get("debtAmount", 0)
        paid = student_data.get("paidAmount", 0)
        total = student_data.get("totalTuition", 0)
        acc = student_data.get("accumulatedCredits", 0)
        req = student_data.get("requiredCredits", 145)
        rem = student_data.get("remainingCredits", req - acc)
        schedule = student_data.get("schedule", [])
        registered = student_data.get("registeredCourses", [])
        courses_detail = student_data.get("coursesDetail", [])

        # Trụ cột 4 - Smart Disambiguation: Khi câu hỏi quá cộc lốc/mập mờ và chưa có ngữ cảnh
        stripped_q = lower.strip(' ?!.,')
        is_ambiguous_short = stripped_q in ['hạn nộp', 'hạn', 'khi nào nộp', 'hạn chót', 'thời hạn', 'nộp khi nào', 'deadline', 'nộp']
        if not is_followup and is_ambiguous_short and not any(k in lower for k in ['học phí', 'bài tập', 'môn', 'tiền', 'công nợ']):
            return (
                "Bạn đang muốn kiểm tra:\n"
                "1. 📚 **Hạn nộp bài tập Elearning**\n"
                "2. 💰 **Hạn đóng học phí & công nợ**\n"
                "Vui lòng nhắn rõ hơn (vd: *'hạn bài tập'* hoặc *'hạn học phí'*)."
            )

        # 0.01 Xử lý mô phỏng giả định điểm số tín chỉ (What-if GPA/CPA Calculator)
        what_if_indicators = [
            'nếu môn', 'nếu được', 'nếu đạt', 'kéo điểm', 'kéo gpa', 'kéo cpa',
            'tụt điểm', 'tụt xuống', 'giảm điểm', 'tăng điểm', 'giả sử', 'tính giúp', 'dự kiến điểm',
            'mô phỏng điểm', 'kéo điểm tôi xuống', 'kéo điểm xuống như nào', 'ảnh hưởng điểm',
            'neu mon', 'neu duoc', 'neu dat', 'tut xuong', 'cpa cua toi tut'
        ]
        if any(k in lower or k in norm for k in what_if_indicators):
            score_match = re.search(r'(\d+(?:\.\d+)?)\s*(?:điểm|đ)?(?:\s*trên\s*hệ\s*(?:số\s*)?10|\s*hệ\s*10|\s*/\s*10)?', lower)
            score_10 = float(score_match.group(1)) if score_match else 4.0

            if score_10 >= 8.5:
                score_4 = 4.0
            elif score_10 >= 8.0:
                score_4 = 3.5
            elif score_10 >= 7.0:
                score_4 = 3.0
            elif score_10 >= 6.5:
                score_4 = 2.5
            elif score_10 >= 5.5:
                score_4 = 2.0
            elif score_10 >= 5.0:
                score_4 = 1.5
            elif score_10 >= 4.0:
                score_4 = 1.0
            else:
                score_4 = 0.0

            course_name = "học phần này"
            if any(w in lower for w in ['mạng', 'quản trị mạng']):
                course_name = "Quản trị mạng"
            else:
                for c in courses_detail:
                    c_nm = c.get("name", "")
                    c_norm = remove_accents(c_nm.lower())
                    if c_norm and (c_norm in norm or ('java' in c_norm and 'java' in norm)):
                        course_name = c_nm
                        break
            course_credits = 3.0

            current_cpa = cpa4 or 3.56
            current_acc = acc or 88.0

            new_total_points = (current_cpa * current_acc) + (score_4 * course_credits)
            new_acc_credits = current_acc + course_credits
            new_cpa = round(new_total_points / new_acc_credits, 2)
            delta = round(new_cpa - current_cpa, 2)
            new_ranking = _classify_cpa_ranking(new_cpa)

            return (
                f"Mô phỏng điểm môn {course_name} ({course_credits:.0f} TC) nếu đạt **{score_10:g}/10** (hệ 4: **{score_4:.1f}**):\n"
                f"- **CPA mới dự kiến**: **{new_cpa:.2f}/4.00** (thay đổi {delta:+.2f} điểm so với {current_cpa:.2f}).\n"
                f"- **Xếp loại học lực dự kiến**: **{new_ranking}**."
            )

        # 0.02 Câu hỏi ngắn mơ hồ "Nợ gì không?" -> kiểm tra cả công nợ học phí lẫn nợ môn
        if any(p in norm for p in ('no gi khong', 'con no gi khong', 'co no gi khong')):
            failed_courses = [c.get("name") for c in courses_detail if c.get("status") != "Đạt"]
            other_fees = student_data.get("otherFees", [])
            unpaid_other = [f.get("code") for f in other_fees if f.get("status") != "Đã nộp"]
            tuition_line = (
                f"- **Công nợ học phí**: Còn nợ **{debt:,.0f} VNĐ** (Tổng: {total:,.0f} VNĐ, đã đóng: {paid:,.0f} VNĐ)."
                if debt > 0 else "- **Công nợ học phí**: **0 VNĐ** (đã hoàn tất học phí học kỳ)."
            )
            other_line = (
                f"\n- **Học phí khác**: Còn chưa nộp **{', '.join(unpaid_other)}**."
                if unpaid_other else (f"\n- **Học phí khác**: Đã nộp đủ **{len(other_fees)}/{len(other_fees)}** khoản." if other_fees else "")
            )
            course_line = (
                f"\n- **Nợ môn (Chưa đạt)**: **{len(failed_courses)} môn** ({', '.join(failed_courses)})."
                if failed_courses else "\n- **Nợ môn (Chưa đạt)**: Không có (đạt 100% các môn đã học)."
            )
            return f"Tổng hợp tình trạng công nợ & môn học của **{name}** ({mssv}):\n{tuition_line}{other_line}{course_line}"

        # 0.03 Câu hỏi ghép 2 ý: Biểu phí chung của trường + Tình trạng nợ học phí cá nhân
        asks_school_rate = 'hoc phi' in norm and any(k in norm for k in ('hoc phi truong', 'hoc phi cua truong', 'truong bao nhieu', '1 tin chi', 'dai tra', 'chat luong cao'))
        asks_personal_debt = any(k in norm for k in ('con no', 'em no', 'toi no', 'em dong chua', 'toi dong chua', 'cua em', 'cua toi'))
        if asks_school_rate and asks_personal_debt:
            debt_txt = (
                f"Còn nợ **{debt:,.0f} VNĐ** (Tổng: {total:,.0f} VNĐ, đã đóng: {paid:,.0f} VNĐ; STK Vietcombank: **0071000078912**)."
                if debt > 0 else f"Đã hoàn tất 100% (**{paid:,.0f} VNĐ**, công nợ **0 VNĐ**)."
            )
            return (
                "1. **Biểu phí chung của Trường UTH**:\n"
                "- **Chương trình Chuẩn (Đại trà)**: **515.000 VNĐ/tín chỉ** (~14.000.000 – 16.500.000 VNĐ/học kỳ).\n"
                "- **Chương trình Chất lượng cao (CLC)**: **1.120.000 VNĐ/tín chỉ** (~20.000.000 – 24.000.000 VNĐ/học kỳ).\n"
                f"2. **Tình trạng học phí của {name} ({mssv})**: {debt_txt}"
            )

        # 0.04 Nếu hỏi tổng thể Tiến độ tốt nghiệp (tín chỉ + CPA + nợ môn + học phí) -> ưu tiên xử lý trước Tuition
        if any(k in norm for k in ('tien do tot nghiep', 'du tin chi tot nghiep', 'sap du tin chi', 'can them bao nhieu tin chi', 'con thieu bao nhieu tin', 'thieu bao nhieu tin chi')):
            pct = round((acc / req) * 100) if req > 0 else 0
            failed_courses = [c.get("name") for c in courses_detail if c.get("status") != "Đạt"]
            failed_line = (
                f"\n- **Học phần chưa đạt cần học lại**: {', '.join(failed_courses)}."
                if failed_courses else "\n- **Học phần chưa đạt**: Không có (đã đạt tất cả môn đã học)."
            )
            tuition_line = (
                f"\n- **Nghĩa vụ học phí**: Còn nợ **{debt:,.0f} VNĐ** (cần hoàn tất trước khi xét tốt nghiệp)."
                if debt > 0 else "\n- **Nghĩa vụ học phí**: Đã hoàn thành **100%** (0 VNĐ công nợ)."
            )
            return (
                f"Tiến độ tín chỉ & điều kiện tốt nghiệp của **{name}** (MSSV: **{mssv}** — Ngành **{student_data.get('major', '')}**):\n"
                f"- **Tín chỉ tích lũy**: **{acc:.0f}/{req:.0f} tín chỉ** ({pct}%), **cần học thêm {rem:.0f} tín chỉ** để đủ điều kiện xét tốt nghiệp.\n"
                f"- **CPA tích lũy**: **{cpa4}/4.00** (chuẩn ≥ 2.00) | **Điểm rèn luyện**: **{tp}/100**."
                f"{failed_line}{tuition_line}\n"
                f"- **Chuẩn đầu ra bắt buộc**: TOEIC ≥ 500 (hoặc VSTEP Bậc 3/6), Tin học MOS (3 kỹ năng ≥ 700), chứng chỉ GDQP & đủ học phần GDTC."
            )

        # === INTENT FIREWALL: Tách biệt hoàn toàn từ khóa cốt lõi giữa Học phí và Bài tập ===
        TUITION_CORE = [
            'học phí', 'công nợ', 'tiền học', 'nợ học phí', 'đóng học phí', 'nộp học phí',
            'thanh toán học phí', 'chuyển khoản học phí', 'stk học phí', 'số tài khoản trường',
            'tiền cần nộp', 'số tiền cần nộp', 'cần nộp bao nhiêu tiền', 'đóng tiền', 'tiền nợ',
            'công nợ học phí', 'hạn nộp học phí', 'hạn đóng học phí', 'tình trạng công nợ',
            'nợ bao nhiêu', 'còn nợ', 'tiền cần đóng', 'số tiền phải nộp', 'số tiền phải đóng',
            'đóng còn lại', 'học phí của tôi', 'stk vietcombank', 'vietcombank', 'nợ bao nhiêu tiền',
            'phải đóng bao nhiêu', 'đóng tiền chưa', 'đóng học phí chưa', 'hoc phi', 'cong no',
            'tien hoc', 'so tien phai dong', 'dong con lai'
        ]
        ASSIGNMENT_CORE = [
            'bài tập', 'elearning', 'tiểu luận', 'đồ án', 'lab', 'nộp bài', 'chấm điểm',
            'cần nộp bài', 'bài cần nộp', 'môn nào cần nộp', 'điểm bài tập', 'kết quả bài',
            'deadline bài', 'hạn nộp bài', 'bai tap', 'nop bai'
        ]

        has_tuition_core = any(k in lower or k in norm for k in TUITION_CORE)
        has_assignment_core = any(k in lower or k in norm for k in ASSIGNMENT_CORE)

        # 1. Xác định ý định HỌC PHÍ
        is_tuition_query = (
            has_tuition_core or
            (effective_intent == 'TUITION' and not has_assignment_core) or
            (is_followup and active_topic == 'TUITION' and primary_intent == 'GENERAL' and not has_assignment_core)
        )

        # 2. Xử lý câu hỏi về Học lực Giỏi/Xuất sắc kèm đối chiếu bản thân
        if any(k in norm for k in ['dat loai gioi', 'xep loai gioi chua', 'dat gioi chua', 'dat xuat sac chua', 'dat loai xuat sac', 'xep loai cua toi', 'hoc luc cua toi', 'toi dat loai', 'em dat loai']):
            target_rank = "Xuất sắc" if 'xuat sac' in norm else "Giỏi"
            req_cpa = 3.60 if target_rank == "Xuất sắc" else 3.20
            req_tp = 90 if target_rank == "Xuất sắc" else 80
            achieved = cpa4 >= req_cpa and tp >= req_tp
            status_note = f"Bạn **đã đạt** ngưỡng {target_rank}!" if achieved else f"Bạn **chưa đạt** chuẩn {target_rank} (hiện xếp loại **{ranking}**)"
            return (
                f"Kết quả xếp loại hiện tại của **{name}** ({mssv}):\n"
                f"- **CPA tích lũy**: **{cpa4}/4.00** | **Điểm rèn luyện**: **{tp}/100** | **Xếp loại**: **{ranking}**.\n"
                f"- **So với chuẩn {target_rank}** (CPA ≥ {req_cpa:.2f}, ĐRL ≥ {req_tp}): {status_note}"
            )

        academic_ranking_indicators = [
            'học sinh giỏi', 'sinh viên giỏi', 'loại giỏi', 'loại xuất sắc', 'loại khá',
            'xếp loại giỏi', 'xếp loại xuất sắc', 'xếp loại khá', 'điều kiện giỏi', 'điều kiện xuất sắc',
            'điều kiện học sinh giỏi', 'điều kiện sinh viên giỏi', 'học bổng giỏi', 'học lực giỏi',
            'tiêu chuẩn giỏi', 'tiêu chuẩn xuất sắc', 'tiêu chuẩn sinh viên giỏi', 'danh hiệu sinh viên giỏi'
        ]
        if any(k in lower for k in academic_ranking_indicators):
            achieved = cpa4 >= 3.20 and tp >= 80
            status_note = "Đã đạt chuẩn Giỏi" if achieved else "Cần nâng thêm CPA/ĐRL"
            return (
                "Điều kiện đạt danh hiệu **Sinh viên Giỏi** UTH:\n"
                "- **CPA tích lũy**: từ **3.20/4.00** trở lên.\n"
                "- **Điểm rèn luyện**: từ **80/100** điểm trở lên (không nợ môn F, không kỷ luật).\n"
                f"👉 Hiện tại của **{name}**: CPA **{cpa4}/4.00**, ĐRL **{tp}/100** ({status_note})."
            )

        # 2.5 Học bổng & Miễn giảm học phí cá nhân (nhường nhánh 3 nếu đồng thời hỏi tổng học phí/công nợ)
        asks_tuition_money = any(
            k in norm for k in ('tong hoc phi', 'hoc phi ky nay', 'con no', 'da dong', 'phai dong', 'ngay dong', 'phuong thuc', 'bao nhieu tien')
        )
        if not asks_tuition_money and any(k in norm for k in ['hoc bong', 'mien giam', 'giam hoc phi']) and any(p in norm for p in ['cua toi', 'cua em', 'cua minh', 'toi co', 'em co', 'toi duoc', 'em duoc', 'co duoc giam', 'co giam hoc phi']):
            discount = student_data.get("discountAmount", 0) or 0
            sch_note = student_data.get("scholarshipNote") or "Chưa ghi nhận học bổng/miễn giảm trong học kỳ này"
            awards = student_data.get("awards") or "Chưa có khen thưởng bổ sung"
            return (
                f"Thông tin **Học bổng & Miễn giảm** của **{name}** ({mssv}):\n"
                f"- **Ghi chú học bổng/miễn giảm**: {sch_note}\n"
                f"- **Số tiền được miễn giảm**: **{discount:,.0f} VNĐ**\n"
                f"- **Khen thưởng**: {awards} (CPA: **{cpa4}/4.00**, ĐRL: **{tp}/100**)."
            )

        # 3. Xử lý HỌC PHÍ KHÁC & HỌC PHÍ / CÔNG NỢ CÁ NHÂN
        if any(k in norm for k in ['hoc phi khac', 'khoan thu khac', 'bhtn', 'turnitin', 'thu vien so', 'shct']) or (
            any(k in norm for k in ['bhyt', 'bao hiem y te']) and any(p in norm for p in ['cua toi', 'cua em', 'da dong', 'chua dong', 'nop chua', 'dong chua'])
        ):
            other_fees = student_data.get("otherFees", [])
            if other_fees:
                unpaid_items = [f for f in other_fees if f.get('status') != 'Đã nộp']
                summary_line = (
                    f"- **Tổng hợp**: Còn **{len(unpaid_items)}/{len(other_fees)} khoản** chưa nộp (tổng còn thiếu **{sum(f.get('amount', 0) for f in unpaid_items):,.0f} đ**)."
                    if unpaid_items else f"- **Tổng hợp**: Đã nộp đủ **{len(other_fees)}/{len(other_fees)} khoản**."
                )
                lines = [
                    f"- **{f.get('code')}** ({f.get('name')}): **{f.get('amount', 0):,.0f} đ** — **{f.get('status')}**"
                    + (f" (ngày {f.get('payDate')})" if f.get('payDate') and f.get('payDate') != '-' else "")
                    for f in other_fees
                ]
                return f"Chi tiết các khoản **Học phí khác** của **{name}** ({mssv}):\n{summary_line}\n" + "\n".join(lines)
            return "Hiện chưa ghi nhận dữ liệu các khoản học phí khác trong hồ sơ của bạn."

        if is_tuition_query:
            discount = student_data.get("discountAmount", 0) or 0
            to_pay = student_data.get("amountToPay", total) or total
            pay_date = student_data.get("paymentDate", "")
            pay_method = student_data.get("paymentMethod", "")
            sch_note = student_data.get("scholarshipNote", "")
            other_fees = student_data.get("otherFees", [])
            unpaid_other = [f for f in other_fees if f.get("status") != "Đã nộp"]
            if unpaid_other:
                unpaid_codes = ", ".join(f"{f.get('code')} ({f.get('amount', 0):,.0f} đ)" for f in unpaid_other)
                other_note = f"\n- **Học phí khác**: Còn **{len(unpaid_other)}/{len(other_fees)} khoản** chưa nộp ({unpaid_codes})."
            elif other_fees:
                other_note = f"\n- **Học phí khác**: Đã nộp đủ **{len(other_fees)}/{len(other_fees)} khoản**."
            else:
                other_note = ""
            asks_discount = any(k in norm for k in ('mien giam', 'hoc bong', 'tong hoc phi'))
            discount_line = (
                f"\n- **Miễn giảm / Học bổng**: **{discount:,.0f} VNĐ**" + (f" (*{sch_note}*)" if sch_note else "")
                if (discount > 0 or asks_discount) else ""
            )

            is_payment_history = any(
                k in norm for k in ('lich su dong', 'cac ky truoc', 'ky truoc', 'nam truoc', 'nam ve truoc', 'bien lai')
            )
            if is_payment_history:
                pay_info = f" ({pay_date} qua {pay_method})" if pay_date else ""
                debt_txt = f"còn nợ **{debt:,.0f} VNĐ**" if debt > 0 else "công nợ **0 VNĐ**"
                return (
                    f"Thông tin giao dịch học phí của **{name}** ({mssv}):\n"
                    f"- **Học kỳ hiện tại**: Đã nộp **{paid:,.0f} VNĐ**{pay_info}, {debt_txt}.\n"
                    f"- **Lịch sử đóng học phí & biên lai các kỳ trước**: Để xem đầy đủ biên lai điện tử từng học kỳ/năm học trước, "
                    f"vui lòng truy cập mục **Thanh toán & Công nợ → Lịch sử giao dịch** trên Cổng sinh viên UTH hoặc liên hệ Phòng Kế hoạch – Tài vụ (Khu A, Cơ sở 1)."
                )

            if debt > 0:
                return (
                    f"Tình trạng học phí và công nợ của **{name}** ({mssv}):\n"
                    f"- **Tình trạng công nợ**: Còn nợ **{debt:,.0f} VNĐ** (Tổng học phí: **{total:,.0f} VNĐ**, phải đóng: **{to_pay:,.0f} VNĐ**, đã nộp: **{paid:,.0f} VNĐ**)."
                    f"{discount_line}{other_note}\n"
                    f"- **STK Vietcombank**: **0071000078912** (Cú pháp: `HOCPHI {mssv} {name}`)."
                )
            else:
                pay_info = f" ({pay_date} qua {pay_method})" if pay_date else ""
                total_note = f"Tổng học phí: **{total:,.0f} VNĐ** | " if (total and (total != paid or asks_discount)) else ""
                stk_hint = "\n- **STK Vietcombank**: **0071000078912**" if any(w in lower for w in ['ở đâu', 'stk', 'số tài khoản', 'chuyển khoản', 'ngân hàng']) else ""
                return (
                    f"Học phí của **{name}** ({mssv}): {total_note}Bạn đã hoàn tất 100% học phí học kỳ này (**{paid:,.0f} VNĐ**{pay_info}), công nợ hiện tại: **0 VNĐ** (đủ điều kiện dự thi)."
                    f"{discount_line}{other_note}{stk_hint}"
                )

        # 4. Xử lý Bài tập Elearning (Chỉ chạy khi KHÔNG PHẢI học phí)
        assignment_indicators = [
            'bài tập', 'deadline', 'hạn nộp bài', 'elearning', 'nộp bài', 'chấm điểm', 'tiểu luận', 'đồ án', 'lab',
            'cái nào cần nộp', 'nộp sớm nhất', 'nộp trước', 'gấp nhất', 'sớm nhất', 'ưu tiên nộp',
            'hết hạn trước', 'hạn chót', 'hạn cuối', 'chưa nộp', 'đã nộp', 'điểm bài', 'kết quả bài',
            'cái nào nộp', 'bài nào', 'môn nào nộp', 'nộp ở đâu', 'làm sao nộp',
            'cần nộp bài', 'bài cần nộp'
        ]

        if has_tuition_core and not has_assignment_core:
            is_assignment_query = False
        else:
            is_assignment_query = (
                has_assignment_core or
                any(k in lower or k in norm for k in assignment_indicators) or
                any(k in norm for k in ['con may ngay', 'het han nop bai', 'sap het han', 'bai lab', 'larsen', 'han chot', 'khi nao het han', 'het han', 'bao cao khao sat']) or
                (effective_intent == 'ASSIGNMENTS' and not has_tuition_core) or
                (is_followup and active_topic == 'ASSIGNMENTS' and primary_intent == 'GENERAL')
            )

        if is_assignment_query:
            asms = student_data.get("assignments", [])

            if any(k in norm for k in ['nop o dau', 'nop bai o dau', 'nop bai tap o dau', 'lam sao nop', 'cach nop', 'cach nop bai', 'cho nop', 'noi nop', 'nop nhu the nao']) or ('nop' in norm and any(p in norm for p in ('bam vao dau', 'vao dau', 'o dau', 'muc nao', 'cho nao', 'nut nao'))):
                return (
                    "Để nộp bài tập, bạn vào mục **Đào tạo trực tuyến (Elearning)** trên thanh menu hoặc bấm vào **chiếc máy bay** trên màn hình để nộp trực tiếp."
                )

            if any(k in norm for k in ['som nhat', 'gap nhat', 'nop truoc', 'het han truoc', 'uu tien', 'dau tien', 'som hon', 'cai nao can nop', 'cai nao', 'nop gap', 'bai nao can nop', 'con may ngay', 'het han nop bai', 'sap het han']):
                pending_asms = [a for a in asms if a.get("status") == "pending"]
                if pending_asms:
                    sorted_asms = sorted(pending_asms, key=lambda x: x.get("daysLeft", 999))
                    earliest = sorted_asms[0]
                    next_str = f"\n- Kế tiếp: **{sorted_asms[1].get('courseName')}** (hạn {sorted_asms[1].get('deadline')})." if len(sorted_asms) > 1 else ""
                    return (
                        f"Bài tập cần nộp sớm nhất của **{name}**:\n"
                        f"- **{earliest.get('courseName')}**: {earliest.get('title')} — Hạn nộp: **{earliest.get('deadline')}** (còn **{earliest.get('daysLeft')} ngày**).{next_str}"
                    )
                else:
                    return f"**{name}** không có bài tập nào cần nộp gấp, toàn bộ bài tập Elearning đã hoàn tất."

            if any(k in norm for k in ['da nop', 'da cham', 'diem bai tap', 'cham diem', 'diem bai', 'ket qua bai', 'duoc bao nhieu diem', 'nop chua']):
                submitted_asms = [a for a in asms if a.get("status") in ["submitted", "graded"]]
                if submitted_asms:
                    # Nếu hỏi đích danh một bài đã nộp (vd: larsen, wireshark, tf-idf) thì lọc ưu tiên bài đó
                    norm_tokens_sub = set(re.findall(r'\w+', norm))
                    sub_stop = {'bai', 'tap', 'mon', 'nop', 'cua', 'toi', 'em', 'chua', 'roi', 'da', 'ket', 'qua', 'diem', 'cham', 'elearning', 'nhung', 'nao'}
                    specific_sub = [
                        a for a in submitted_asms
                        if any(
                            len(kw) >= 3 and kw not in sub_stop and kw in norm_tokens_sub
                            for kw in (
                                re.findall(r'\w+', remove_accents(a.get('courseName', '').lower()))
                                + re.findall(r'\w+', remove_accents(a.get('title', '').lower()))
                            )
                        )
                    ]
                    target_sub = specific_sub or submitted_asms
                    lines = []
                    for a in target_sub:
                        score_text = f" — Điểm: **{a.get('score')}/10**" if a.get('score') is not None else " (Đang chờ chấm)"
                        fb_text = f" (*{a.get('feedback')}*)" if a.get('feedback') else ""
                        lines.append(f"- **{a.get('courseName')}**: {a.get('title')}{score_text}{fb_text}")
                    return f"Kết quả bài tập đã nộp trên Elearning của **{name}**:\n" + "\n".join(lines)
                else:
                    return f"**{name}** chưa nộp bài tập nào trên hệ thống Elearning UTH."

            stop_words_cw = {
                'bai', 'tap', 'mon', 'nop', 'han', 'cua', 'toi', 'em', 'cho', 'hoi',
                'nao', 'khi', 'can', 'lam', 've', 'cac', 'va', 'tren', 'ngay', 'nua',
                'het', 'con', 'may', 'nhung', 'sap', 'den', 'chot', 'cuoi', 'truoc',
                'sau', 'phai', 'duoc', 'khong', 'chua', 'roi', 'bao', 'nhieu',
                'hien', 'tai', 'hoan', 'thanh', 'trong', 'tuan', 'nay', 'gi', 'elearning', 'thong', 'tin'
            }
            norm_tokens = set(re.findall(r'\w+', norm))
            matched_by_course = [
                a for a in asms
                if any(
                    len(kw) >= 3 and kw not in stop_words_cw and kw in norm_tokens
                    for kw in (
                        re.findall(r'\w+', remove_accents(a.get('courseName', '').lower()))
                        + re.findall(r'\w+', remove_accents(a.get('title', '').lower()))
                    )
                )
            ]
            if matched_by_course:
                lines = []
                for a in matched_by_course:
                    d_left = a.get('daysLeft', 0)
                    due_txt = "Hạn chót hôm nay" if d_left == 0 else f"còn {d_left} ngày"
                    stt = "Đã nộp" if a.get('status') == 'submitted' else ("Đã chấm" if a.get('status') == 'graded' else due_txt)
                    lines.append(f"- **{a.get('courseName')}**: {a.get('title')} — Hạn nộp: **{a.get('deadline')}** ({stt})")
                return f"Thông tin bài tập theo môn của **{name}**:\n" + "\n".join(lines)

            pending_asms = [a for a in asms if a.get("status") == "pending"]
            if pending_asms:
                pending_asms = sorted(pending_asms, key=lambda x: x.get("daysLeft", 999))
                lines = []
                for a in pending_asms:
                    d_left = a.get("daysLeft", 0)
                    due_txt = "Hạn chót hôm nay" if d_left == 0 else f"còn {d_left} ngày"
                    lines.append(f"- **{a.get('courseName')}**: {a.get('title')} — Hạn: **{a.get('deadline')}** (**{due_txt}**)")
                return f"Danh sách bài tập cần hoàn thành của **{name}** ({len(pending_asms)} bài):\n" + "\n".join(lines)
            else:
                return f"**{name}** không có bài tập nào tồn đọng trên hệ thống Elearning UTH."

        # 4.1 Môn chưa đạt / Rớt môn / Nợ môn
        if any(k in norm for k in ['chua dat', 'rot mon', 'mon rot', 'no mon', 'truot mon', 'diem f', 'can hoc lai', 'co rot mon', 'mon nao rot', 'hoc lai mon nao', 'dang ky hoc lai']):
            failed_courses = [c for c in courses_detail if c.get("status") != "Đạt"]
            if failed_courses:
                lines = [
                    f"- [{c.get('semester')}] **{c.get('code')} - {c.get('name')}** ({c.get('credits')} TC): **{c.get('score10')}/10** (Điểm chữ: **{c.get('scoreLetter')}** — Chưa đạt)"
                    for c in failed_courses
                ]
                return f"Danh sách học phần **Chưa đạt** của **{name}** ({len(failed_courses)} môn cần đăng ký học lại):\n" + "\n".join(lines)
            return f"Chúc mừng **{name}**! Trong bảng điểm đã ghi nhận ({len(courses_detail)} học phần), bạn **đạt 100%** tất cả các môn và **không có môn nợ/chưa đạt**."

        # 4.2 Môn điểm cao nhất / thấp nhất, điểm các môn đang học & Bảng điểm chi tiết
        if any(k in norm for k in ['cao nhat', 'thap nhat', 'tot nhat', 'kem nhat', 'gioi nhat']) and any(k in norm for k in ['diem', 'mon']):
            if courses_detail:
                max_score = max(c.get("score10", 0) for c in courses_detail)
                min_score = min(c.get("score10", 99) for c in courses_detail)
                top_courses = [c for c in courses_detail if c.get("score10", 0) == max_score]
                low_courses = [c for c in courses_detail if c.get("score10", 99) == min_score]
                top_str = "; ".join(f"**{c.get('code')} - {c.get('name')}** (**{c.get('score10')}/10** / {c.get('scoreLetter')}, {c.get('semester')})" for c in top_courses)
                low_str = "; ".join(f"**{c.get('code')} - {c.get('name')}** (**{c.get('score10')}/10** / {c.get('scoreLetter')}, {c.get('semester')})" for c in low_courses)
                return (
                    f"Thống kê điểm học phần nổi bật của **{name}** ({mssv}):\n"
                    f"- **Môn điểm cao nhất**: {top_str}\n"
                    f"- **Môn điểm thấp nhất**: {low_str}"
                )

        is_current_courses_grade = (
            any(k in norm for k in ['diem nhung mon', 'diem cac mon', 'diem so cac mon', 'diem mon'])
            and any(k in norm for k in ['dang hoc', 'ky nay'])
        )
        if is_current_courses_grade:
            sems_grades = student_data.get("semestersGrades", [])
            parts = []
            if registered:
                reg_lines = "\n".join([f"- {c}" for c in registered])
                parts.append(
                    f"**Các học phần {name} ({mssv}) đang học trong học kỳ hiện tại** (đang trong quá trình giảng dạy, **chưa có điểm tổng kết cuối kỳ**):\n{reg_lines}"
                )
            if sems_grades:
                latest_sem = sems_grades[-1]
                c_lines = "\n".join([
                    f"  • `{c.get('code')}` **{c.get('name')}** ({c.get('credits')} TC): **{c.get('score10')}/10** ({c.get('scoreLetter')}) — **{c.get('status')}**"
                    for c in latest_sem.get("courses", [])
                ])
                parts.append(
                    f"**Điểm các môn đã có kết quả tổng kết gần nhất ({latest_sem.get('name')} — GPA: {latest_sem.get('gpa4')}/4.00)**:\n{c_lines}"
                )
            if parts:
                return "\n\n".join(parts)

        is_transcript_or_passed = any(k in norm for k in [
            'mon da dat', 'dat mon nao', 'dat nhung mon', 'bang diem chi tiet',
            'diem tung mon', 'ket qua cac mon', 'tất cả các môn', 'tat ca cac mon',
            'xem bang diem', 'cac mon da hoc', 'diem so cac mon', 'diem cac mon',
            'diem cua cac mon', 'diem nhung mon', 'diem tat ca cac mon',
            'bang diem cua toi', 'bang diem cua em', 'cac mon toi da hoc',
            'cac mon em da hoc', 'nhung mon toi da hoc', 'nhung mon em da hoc'
        ])
        if is_transcript_or_passed:
            sems_grades = student_data.get("semestersGrades", [])
            if sems_grades:
                sem_blocks = []
                for sem in sems_grades:
                    c_lines = [
                        f"  • `{c.get('code')}` **{c.get('name')}** ({c.get('credits')} TC): **{c.get('score10')}/10** ({c.get('scoreLetter')}) — **{c.get('status')}**"
                        for c in sem.get("courses", [])
                    ]
                    sem_blocks.append(f"**{sem.get('name')}** (GPA kỳ: **{sem.get('gpa4')}/4.00**):\n" + "\n".join(c_lines))
                return (
                    f"Bảng điểm chi tiết của **{name}** (MSSV: **{mssv}** — GPA: **{gpa4}/4.00**, CPA: **{cpa4}/4.00**, Xếp loại: **{ranking}**):\n\n"
                    + "\n\n".join(sem_blocks)
                )

        if any(k in norm for k in ['diem mon', 'ket qua mon', 'may diem', 'mon ', 'chuyen can', 'giua ky', 'cuoi ky']) and not any(k in norm for k in ['gpa', 'cpa', 'ren luyen', 'xep loai', 'lich hoc', 'tkb', 'thoi khoa bieu', 'phong nao', 'may gio', 'co so nao', 'giang vien', 'ai day', 'thu may', 'hoc thu may', 'buoi nao', 'may buoi', 'hoc o dau', 'hoc phong', 'thu 2', 'thu 3', 'thu 4', 'thu 5', 'thu 6', 'thu 7', 't2', 't3', 't4', 't5', 't6', 't7', 'hom nay', 'ngay mai', 'tuan nay', 'het han', 'han nop', 'han chot', 'deadline', 'bao cao']):
            matched_courses = _find_matching_course_items(norm, courses_detail, name_key='name', code_key='code', require_grade_cue=True)
            if matched_courses:
                lines = [
                    f"- [{c.get('semester')}] **{c.get('code')} - {c.get('name')}** ({c.get('credits')} TC): CC **{c.get('attendance')}** | GK **{c.get('midterm')}** | CK **{c.get('finalExam')}** → Tổng kết: **{c.get('score10')}/10** (**{c.get('scoreLetter')}** / {c.get('score4')}) — **{c.get('status')}**"
                    for c in matched_courses
                ]
                return f"Kết quả học phần của **{name}**:\n" + "\n".join(lines)

        gpa_query_indicators = [
            'diem gpa', 'diem cpa', 'bang diem', 'diem so', 'diem ren luyen', 'ket qua hoc tap',
            'tra cuu diem', 'xem diem', 'diem hien tai', 'diem cua toi', 'diem cua em',
            'ket qua hien tai', 'gpa hien tai', 'cpa hien tai', 'diem hoc ky',
            'xep loai cua toi', 'xep loai cua em', 'hoc luc cua toi', 'hoc luc cua em',
            'toi dat loai', 'em dat loai', 'xep loai gi', 'hoc luc gi', 'xep loai hien tai',
            'he 10', 'he 4'
        ]
        if any(k in norm for k in gpa_query_indicators) or effective_intent == 'GPA':
            gpa10 = student_data.get("gpa10", 0.0)
            passed_cnt = sum(1 for c in courses_detail if c.get("status") == "Đạt")
            failed_cnt = len(courses_detail) - passed_cnt
            course_summary = f" | Đã đạt **{passed_cnt}/{len(courses_detail)}** môn" + (f" (**{failed_cnt} môn chưa đạt**)" if failed_cnt else "") if courses_detail else ""
            return (
                f"Kết quả học tập của **{name}** ({mssv}):\n"
                f"- **GPA học kỳ**: **{gpa4}/4.00** (Hệ 10: **{gpa10}/10**) | **CPA tích lũy**: **{cpa4}/4.00**\n"
                f"- **Xếp loại**: **{ranking}** | **Điểm rèn luyện**: **{tp}/100** | **Tín chỉ tích lũy**: **{acc:.0f}/{req:.0f} TC**{course_summary}."
            )

        is_credit_progress_query = (
            any(k in norm for k in ['tin chi', 'tot nghiep', 'ra truong', 'tien do hoc', 'tich luy', 'so tin'])
            or bool(re.search(r'(?:bao\s+nhieu|may|them|thieu|tich\s+luy|da\s+hoc(?:\s+duoc)?|con(?:\s+thieu)?|tong\s+so)\s+tin\b', norm))
        )
        if is_credit_progress_query:
            pct = round((acc / req) * 100) if req > 0 else 0
            failed_courses = [c.get("name") for c in courses_detail if c.get("status") != "Đạt"]
            failed_line = (
                f"\n- **Học phần chưa đạt cần học lại**: {', '.join(failed_courses)}."
                if failed_courses else "\n- **Học phần chưa đạt**: Không có (đã đạt tất cả môn đã học)."
            )
            tuition_line = (
                f"\n- **Nghĩa vụ học phí**: Còn nợ **{debt:,.0f} VNĐ** (cần hoàn tất trước khi xét tốt nghiệp)."
                if debt > 0 else "\n- **Nghĩa vụ học phí**: Đã hoàn thành **100%** (0 VNĐ công nợ)."
            )
            return (
                f"Tiến độ tín chỉ & điều kiện tốt nghiệp của **{name}** (MSSV: **{mssv}** — Ngành **{student_data.get('major', '')}**):\n"
                f"- **Tín chỉ tích lũy**: **{acc:.0f}/{req:.0f} tín chỉ** ({pct}%), **cần học thêm {rem:.0f} tín chỉ** để đủ điều kiện xét tốt nghiệp.\n"
                f"- **CPA tích lũy**: **{cpa4}/4.00** (chuẩn ≥ 2.00) | **Điểm rèn luyện**: **{tp}/100**."
                f"{failed_line}{tuition_line}\n"
                f"- **Chuẩn đầu ra bắt buộc**: TOEIC ≥ 500 (hoặc VSTEP Bậc 3/6), Tin học MOS (3 kỹ năng ≥ 700), chứng chỉ GDQP & đủ học phần GDTC."
            )

        if any(k in norm for k in [
            'mon da dang ky', 'dang ky ky nay', 'da dang ky nhung mon', 'dang ky nhung mon nao',
            'da dang ky hoc ky', 'dang hoc nhung mon', 'nhung mon dang hoc', 'cac mon dang hoc',
            'mon toi dang hoc', 'mon em dang hoc', 'nhung mon toi dang hoc', 'nhung mon em dang hoc',
            'cac mon toi dang hoc', 'cac mon em dang hoc', 'dang hoc mon nao', 'dang hoc mon gi',
            'mon hoc ky nay', 'toi dang hoc nhung mon', 'em dang hoc nhung mon'
        ]):
            if registered:
                return f"Các học phần **{name}** đang học (đã đăng ký) trong học kỳ này:\n" + "\n".join([f"- {c}" for c in registered])

        if any(k in norm for k in [
            'mon ky toi', 'mon sap toi', 'ky sau hoc gi', 'hoc ky toi',
            'ky sau em hoc', 'ky sau toi hoc', 'du kien hoc', 'ky toi hoc',
            'ky toi toi hoc', 'ky toi em hoc'
        ]):
            upcoming = student_data.get("upcomingCourses", [])
            if upcoming:
                return f"Dự kiến các môn học kỳ tới của **{name}** ({mssv}):\n" + "\n".join([f"- {c}" for c in upcoming])

        # Lịch học theo môn cụ thể, thứ cụ thể, cơ sở học hoặc lịch học tuần này
        target_day_info = _extract_weekday_filter(effective_query)
        is_today_schedule = any(k in norm for k in ['hom nay hoc gi', 'hom nay co hoc', 'hom nay toi co hoc', 'hom nay em co hoc', 'hom nay em hoc mon gi', 'hom nay toi hoc mon gi', 'hom nay hoc mon gi', 'lich hoc hom nay'])
        is_tomorrow_schedule = any(k in norm for k in ['ngay mai', 'mai em co hoc', 'mai toi co hoc', 'mai co hoc', 'mai hoc gi', 'mai hoc phong', 'mai em hoc'])
        if target_day_info or is_today_schedule or is_tomorrow_schedule or any(k in norm for k in [
            'lich hoc', 'thoi khoa bieu', 'tkb', 'lich tuan nay', 'phong hoc', 'phong nao',
            'nhung phong nao', 'tiet hoc', 'ca hoc', 'mon hoc tuan nay', 'lich cua toi',
            'tuan nay hoc gi', 'tuan nay toi hoc', 'tuan nay em hoc', 'tuan nay co',
            'day thu', 'giang vien', 'ai day', 'thu may', 'hoc thu may', 'may buoi',
            'bao nhieu buoi', 'buoi hoc', 'co so nao'
        ]) or effective_intent == 'SCHEDULE':
            if schedule:
                matched_sch = _find_matching_course_items(norm, schedule, name_key='course', code_key='courseCode', require_grade_cue=False)
                if matched_sch and not target_day_info and not is_today_schedule and not is_tomorrow_schedule:
                    sch_lines = "\n".join([
                        f"- **{item['day']}**: {item['course']} — {item['time']} | Phòng **{item['room']}** ({item.get('campus', '')}) | GV: {item.get('lecturer', '')}"
                        for item in matched_sch
                    ])
                    return f"Lịch học môn **{matched_sch[0]['course']}** của **{name}**:\n{sch_lines}"

                if 'co so nao' in norm and not target_day_info and not is_today_schedule and not is_tomorrow_schedule:
                    campuses = list(dict.fromkeys(item.get('campus', '') for item in schedule if item.get('campus')))
                    sch_lines = "\n".join([
                        f"- **{item['day']}**: {item['course']} — Phòng **{item['room']}** ({item.get('campus', '')})"
                        for item in schedule
                    ])
                    campus_txt = "; ".join(f"**{c}**" for c in campuses) if campuses else "Cơ sở 1"
                    return f"Trong tuần này **{name}** học tại {campus_txt} ({len(schedule)} buổi):\n{sch_lines}"

                wd_map = {
                    0: ('Thứ 2', ('thu 2', 't2')),
                    1: ('Thứ 3', ('thu 3', 't3')),
                    2: ('Thứ 4', ('thu 4', 't4')),
                    3: ('Thứ 5', ('thu 5', 't5')),
                    4: ('Thứ 6', ('thu 6', 't6')),
                    5: ('Thứ 7', ('thu 7', 't7')),
                    6: ('Chủ nhật', ('chu nhat', 'cn')),
                }
                if is_today_schedule and not target_day_info:
                    target_day_info = wd_map.get(datetime.now().weekday())
                elif is_tomorrow_schedule and not target_day_info:
                    target_day_info = wd_map.get((datetime.now().weekday() + 1) % 7)

                if target_day_info:
                    target_label, target_aliases = target_day_info
                    day_items = [item for item in schedule if _matches_weekday(item.get('day', ''), target_aliases)]
                    if is_today_schedule:
                        prefix = "Hôm nay (" + target_label + ")"
                    elif is_tomorrow_schedule:
                        prefix = "Ngày mai (" + target_label + ")"
                    else:
                        prefix = target_label
                    if day_items:
                        sch_lines = "\n".join([
                            f"- **{item['day']}**: {item['course']} — {item['time']} | Phòng **{item['room']}** ({item.get('campus', '')}) | GV: {item.get('lecturer', '')}"
                            for item in day_items
                        ])
                        return f"Lịch học **{prefix}** của **{name}**:\n{sch_lines}"
                    available_days = ", ".join(dict.fromkeys(item.get('day', '') for item in schedule if item.get('day')))
                    return f"**{prefix}** bạn **{name}** không có lịch học. Các ngày có lịch học trong tuần: **{available_days}**."

                sch_lines = "\n".join([
                    f"- **{item['day']}**: {item['course']} — {item['time']} | Phòng **{item['room']}** ({item.get('campus', '')}) | GV: {item.get('lecturer', '')}"
                    for item in schedule
                ])
                return f"Lịch học tuần này của **{name}** ({len(schedule)} buổi):\n{sch_lines}"
            elif registered:
                reg_lines = "\n".join([f"- {c}" for c in registered])
                return f"Lịch học các môn **{name}** đã đăng ký:\n{reg_lines}"

        if any(k in norm for k in [
            'thong tin ca nhan', 'ho so cua toi', 'ho so ca nhan', 'ly lich', 'que quan',
            'que toi', 'noi sinh', 'ngay sinh', 'lop cua toi', 'toi hoc lop', 'em hoc lop',
            'nganh cua toi', 'toi hoc nganh', 'em hoc nganh', 'khoa cua toi', 'toi hoc khoa',
            'em hoc khoa', 'chuyen nganh', 'khen thuong', 'ngoai khoa', 'thanh tich',
            'email cua toi', 'sdt cua toi', 'so dien thoai cua toi', 'mssv cua toi',
            'so dien thoai', 'email', 'he dao tao', 'bac dao tao', 'thuoc khoa',
            'hoc o khoa nao', 'hoc khoa nao', 'lop nao', 'nganh gi', 'nganh nao', 'khoa nao',
            'ten la gi', 'ten toi', 'ten em', 'ho ten', 'ma so sinh vien', 'mssv',
            'gioi tinh', 'tinh trang hoc tap', 'trang thai hoc', 'trang thai sinh vien',
            'tham gia hoat dong', 'clb', 'cau lac bo', 'ghi chu',
            'toan bo thong tin', 'day du thong tin', 'tat ca thong tin',
            'thong tin cua toi', 'thong tin cua em'
        ]):
            return _format_full_student_profile(student_data, is_parent=False)

        if effective_intent == 'INSURANCE' or any(k in norm for k in ['bao hiem', 'bhyt', 'vssid']):
            other_fees = student_data.get("otherFees", [])
            bhyt_item = next((f for f in other_fees if 'bhyt' in (f.get('code') or '').lower() or 'y tế' in (f.get('name') or '').lower()), None)
            if bhyt_item:
                return (
                    f"Thông tin BHYT của **{name}** ({mssv}): **{bhyt_item.get('name')}** ({bhyt_item.get('amount', 0):,.0f} đ) — Trạng thái: **{bhyt_item.get('status')}**. "
                    "Hỗ trợ BHYT tại Phòng Công tác Sinh viên (A-104, 028 3512 0783)."
                )
            return (
                "Thông tin Bảo hiểm y tế (BHYT) sinh viên:\n"
                "- **Thời gian nộp**: Đầu năm học (tháng 9 - 10) cùng đợt học phí HK1.\n"
                "- **Nộp tiền**: Trực tuyến qua Cổng thanh toán UTH.\n"
                "- **Hỗ trợ**: Phòng Công tác Sinh viên (Phòng A-104, ĐT: 028 3512 0783)."
            )

        if effective_intent in ['REGISTRATION', 'COURSE_REGISTRATION'] or any(k in norm for k in ['dang ky hoc phan', 'dkhp', 'dang ky mon']):
            return (
                "Về Đăng ký học phần UTH:\n"
                "- **Thời gian mở cổng**: Theo thông báo của Phòng Đào tạo trên Cổng sinh viên.\n"
                "- **Thao tác**: Vào mục Đăng ký học phần để chọn lớp và kiểm tra số tín chỉ."
            )

        if effective_intent == 'CURRICULUM' or any(k in norm for k in ['chuong trinh khung', 'ctk', 'chuong trinh dao tao', 'khung dao tao']):
            return (
                f"Chương trình khung đào tạo ngành {student_data.get('major', 'của bạn')}:\n"
                f"- Yêu cầu tích lũy: **{req:.0f} tín chỉ** (đã đạt **{acc:.0f} TC**, còn thiếu **{rem:.0f} TC**).\n"
                f"- Bạn có thể bấm nút bên dưới để xem chi tiết cây môn học."
            )

    if is_personal and student_data:
        return _format_full_student_profile(student_data, is_parent=False)

    if filtered_kb:
        return get_guest_fallback_answer(effective_query, filtered_kb, history=history_dicts)

    dept_hint = ""
    if any(w in lower for w in ['bảo hiểm', 'bhyt', 'học bổng', 'chính sách', 'kỷ luật', 'rèn luyện', 'miễn giảm', 'vay vốn']):
        dept_hint = " | Phòng Công tác Sinh viên: (028) 3512 0783"
    elif any(w in lower for w in ['học vụ', 'đăng ký môn', 'lịch thi', 'tốt nghiệp', 'bảng điểm', 'chứng chỉ', 'điểm chuẩn', 'hoãn thi']):
        dept_hint = " | Phòng Đào tạo: (028) 3512 7440"
    elif any(w in lower for w in ['hóa đơn', 'học phí', 'hoàn tiền', 'kế toán', 'ngân hàng']):
        dept_hint = " | Phòng Kế hoạch - Tài chính"

    return (
        "Nội dung này chưa có trong cơ sở dữ liệu giải đáp tự động của UTH AI.\n"
        "Bạn vui lòng liên hệ Cổng hỗ trợ trực tuyến: [support.ut.edu.vn](https://support.ut.edu.vn) "
        f"hoặc Tổng đài Nhà trường: **(028) 3899 2862**{dept_hint}."
    )

def get_parent_fallback_answer(
    query: str,
    student_name: str,
    matched_kb: list,
    student_data: Optional[Dict[str, Any]] = None,
    is_personal_override: Optional[bool] = None,
    history: Optional[List[Any]] = None
) -> str:
    # 0. Kiểm tra bảo mật IDOR (truy vấn MSSV, tên SV khác hoặc trích xuất hàng loạt)
    allowed_mssv = student_data.get("mssv") if student_data else None
    allowed_name = student_data.get("name") if student_data else None
    idor_msg = detect_other_student_idor(query, allowed_mssv=allowed_mssv, allowed_name=allowed_name)
    if idor_msg:
        return idor_msg

    # Giải tham chiếu ngữ cảnh đa lượt cho phụ huynh
    history_dicts, _ = sanitize_and_validate_history(history)
    effective_query, ctx_meta = resolve_contextual_query(query, history_dicts, role="parent")
    if ctx_meta.get("is_rewritten"):
        idor_after = detect_other_student_idor(effective_query, allowed_mssv=allowed_mssv, allowed_name=allowed_name)
        if idor_after:
            return idor_after

    # 0.05 Ưu tiên tra cứu tri thức nghiệp vụ chuẩn hóa UTH
    curated = find_curated_answer(effective_query, student_data)
    if curated:
        return curated["reply"]

    lower = effective_query.lower()
    norm = normalize_student_slang(remove_accents(lower))
    filtered_kb = _filter_non_placeholder_kb(matched_kb)
    intent, _ = classify_intent(effective_query)
    is_personal = (
        is_personal_override
        if is_personal_override is not None
        else is_personal_student_query(effective_query, intent, history_dicts)
    )

    if not is_personal:
        return get_guest_fallback_answer(effective_query, filtered_kb, history=history_dicts)

    if student_data:
        name = student_data.get("name", student_name)
        mssv = student_data.get("mssv", "")
        gpa4 = student_data.get("gpa4", 0.0)
        cpa4 = student_data.get("cpa4", 0.0)
        ranking = student_data.get("ranking", "Khá")
        tp = student_data.get("trainingPoint", 80)
        debt = student_data.get("debtAmount", 0)
        total = student_data.get("totalTuition", 0)
        paid = student_data.get("paidAmount", 0)
        acc = student_data.get("accumulatedCredits", 0)
        req = student_data.get("requiredCredits", 145)

        if any(k in norm for k in ['hoc phi khac', 'khoan thu khac', 'bhyt', 'bhtn', 'turnitin', 'shct']):
            other_fees = student_data.get("otherFees", [])
            if other_fees:
                lines = [f"- **{f.get('code')}** ({f.get('name')}): **{f.get('amount', 0):,.0f} đ** — **{f.get('status')}**" for f in other_fees]
                return f"Các khoản **Học phí khác** của cháu {name} (MSSV: **{mssv}**):\n" + "\n".join(lines)

        if any(k in norm for k in ['hoc phi', 'tien hoc', 'cong no', 'dong tien']) or re.search(r'\bno\b', norm):
            if debt > 0:
                return (
                    f"Kính gửi Quý phụ huynh, sinh viên {name} (MSSV: **{mssv}**) còn nợ học phí: **{debt:,.0f} VNĐ** "
                    f"(Tổng học phí: {total:,.0f} VNĐ, đã đóng: {paid:,.0f} VNĐ).\n"
                    f"STK Vietcombank: **0071000078912**, cú pháp: `HOCPHI {mssv} {name}`."
                )
            else:
                return (
                    f"Kính gửi Quý phụ huynh, sinh viên {name} (MSSV: **{mssv}**) đã hoàn thành 100% học phí học kỳ này ({total:,.0f} VNĐ), hiện không còn nợ."
                )

        if any(k in norm for k in ['bai tap', 'deadline', 'elearning', 'han nop']):
            asms = student_data.get("assignments", [])
            pending = sorted([a for a in asms if a.get("status") == "pending"], key=lambda x: x.get("daysLeft", 999))
            if pending:
                lines = [f"- **{a.get('courseName')}**: {a.get('title')} (Hạn: **{a.get('deadline')}**, còn {a.get('daysLeft', 0)} ngày)" for a in pending]
                return f"Bài tập Elearning chưa nộp của cháu {name} ({len(pending)} bài):\n" + "\n".join(lines)
            return f"Cháu {name} đã hoàn thành toàn bộ bài tập Elearning, không có bài tồn đọng."

        is_parent_credit_query = (
            any(k in norm for k in ['tin chi', 'tot nghiep', 'ra truong', 'tich luy', 'so tin'])
            or bool(re.search(r'(?:bao\s+nhieu|may|them|thieu|tich\s+luy|da\s+hoc(?:\s+duoc)?|con(?:\s+thieu)?)\s+tin\b', norm))
        )
        if is_parent_credit_query:
            rem = student_data.get("remainingCredits", max(0.0, req - acc))
            failed_courses = [c.get("name") for c in student_data.get("coursesDetail", []) if c.get("status") != "Đạt"]
            failed_note = f"\n- **Môn chưa đạt**: {', '.join(failed_courses)}." if failed_courses else "\n- **Môn chưa đạt**: Không có."
            return (
                f"Tiến độ tốt nghiệp của cháu {name} (MSSV: **{mssv}**):\n"
                f"- **Tín chỉ tích lũy**: **{acc:.0f}/{req:.0f} TC** (còn thiếu **{rem:.0f} TC**).\n"
                f"- **CPA**: **{cpa4}/4.00** ({ranking}) | **ĐRL**: **{tp}/100**."
                f"{failed_note}"
            )

        if any(k in norm for k in ['chua dat', 'rot mon', 'mon rot', 'no mon', 'truot mon']):
            failed_courses = [c for c in student_data.get("coursesDetail", []) if c.get("status") != "Đạt"]
            if failed_courses:
                lines = [f"- **{c.get('name')}** ({c.get('score10')}/10 - {c.get('scoreLetter')})" for c in failed_courses]
                return f"Các học phần chưa đạt của cháu {name}:\n" + "\n".join(lines)
            return f"Cháu {name} đã đạt **100%** các môn đã học, hiện không nợ môn nào."

        if any(k in norm for k in ['cao nhat', 'thap nhat', 'tot nhat', 'kem nhat']) and any(k in norm for k in ['diem', 'mon']):
            courses_detail = student_data.get("coursesDetail", [])
            if courses_detail:
                max_c = max(courses_detail, key=lambda c: c.get("score10", 0))
                min_c = min(courses_detail, key=lambda c: c.get("score10", 99))
                return (
                    f"Thống kê điểm học phần nổi bật của cháu {name} (MSSV: **{mssv}**):\n"
                    f"- **Môn cao nhất**: **{max_c.get('code')} - {max_c.get('name')}** (**{max_c.get('score10')}/10** / {max_c.get('scoreLetter')})\n"
                    f"- **Môn thấp nhất**: **{min_c.get('code')} - {min_c.get('name')}** (**{min_c.get('score10')}/10** / {min_c.get('scoreLetter')})"
                )

        if any(k in norm for k in ['mon ky toi', 'mon sap toi', 'ky sau hoc gi', 'du kien hoc']):
            upcoming = student_data.get("upcomingCourses", [])
            if upcoming:
                return f"Dự kiến các môn học kỳ tới của cháu {name}:\n" + "\n".join([f"- {c}" for c in upcoming])

        target_day_info = _extract_weekday_filter(effective_query)
        if target_day_info or any(k in norm for k in ['lich hoc', 'thoi khoa bieu', 'tkb', 'buoi hoc', 'co so nao']):
            schedule = student_data.get("schedule", [])
            if schedule:
                if target_day_info:
                    target_label, target_aliases = target_day_info
                    day_items = [s for s in schedule if _matches_weekday(s.get('day', ''), target_aliases)]
                    if day_items:
                        lines = [f"- **{s['day']}**: {s['course']} ({s['time']}, Phòng {s['room']}, {s.get('campus', '')})" for s in day_items]
                        return f"Lịch học **{target_label}** của cháu {name}:\n" + "\n".join(lines)
                    return f"**{target_label}** cháu {name} không có lịch học."
                lines = [f"- **{s['day']}**: {s['course']} ({s['time']}, Phòng {s['room']}, {s.get('campus', '')})" for s in schedule]
                return f"Lịch học tuần này của cháu {name}:\n" + "\n".join(lines)

        if any(k in norm for k in ['diem', 'ket qua', 'ren luyen', 'hoc tap', 'gpa', 'cpa', 'xep loai', 'he 10']):
            gpa10 = student_data.get("gpa10", 0.0)
            return (
                f"Kết quả học tập của cháu {name} (MSSV: **{mssv}**):\n"
                f"- **GPA**: **{gpa4}/4.00** (Hệ 10: **{gpa10}/10**) | **CPA**: **{cpa4}/4.00** (Xếp loại: **{ranking}**).\n"
                f"- **Điểm rèn luyện**: **{tp}/100** | Tín chỉ đã tích lũy: **{acc:.0f}/{req:.0f} TC**."
            )

        if any(k in norm for k in [
            'lop', 'nganh', 'khoa', 'chuyen nganh', 'hoc bong', 'mien giam', 'ho so',
            'thong tin', 'que quan', 'ngay sinh', 'ngoai khoa', 'khen thuong', 'email', 'so dien thoai'
        ]):
            return _format_full_student_profile(student_data, is_parent=True)

    if is_personal and student_data:
        return _format_full_student_profile(student_data, is_parent=True)

    if filtered_kb:
        return get_guest_fallback_answer(effective_query, filtered_kb, history=history_dicts)

    return (
        "Nội dung này chưa có trong cơ sở dữ liệu giải đáp tự động. Quý phụ huynh vui lòng liên hệ:\n"
        "- 🌐 **Cổng hỗ trợ**: [support.ut.edu.vn](https://support.ut.edu.vn)\n"
        "- 📞 **Tổng đài Nhà trường**: **(028) 3899 2862** | Phòng Đào tạo: (028) 3512 7440"
    )

def resolve_response_action(query: str, reply: str) -> Optional[Dict[str, Any]]:
    """
    Xác định Action Button thông minh đính kèm theo phản hồi của Bot (Actionable AI Copilot).
    Cho phép sinh viên mở trực tiếp Modal/View tương ứng ngay trên giao diện web.
    """
    lower_q = query.lower()
    lower_r = reply.lower()

    # BẢO VỆ CHỐNG NHẦM LẪN: Tuyệt đối không sinh Action Card nếu người dùng hỏi năng lực bot hoặc câu hỏi What-if
    suppress_keywords = [
        'bạn có thể làm những gì', 'bạn làm được gì', 'chức năng của bot', 'giúp được gì cho tôi',
        'hướng dẫn sử dụng bot', 'hướng dẫn dùng bot', 'nếu môn', 'kéo điểm', 'tụt điểm', 'giả sử', 'mô phỏng'
    ]
    if any(k in lower_q for k in suppress_keywords):
        return None

    # 1. Hành động mở Lịch học / Thời khóa biểu
    if any(k in lower_q for k in ['lịch học', 'thời khóa biểu', 'tkb', 'hôm nay học gì', 'phòng học', 'tiết học', 'môn học tuần này', 'tuần này học gì', 'mở lịch học', 'mở tkb', 'xem thời khóa biểu']) or ('thời khóa biểu' in lower_r and 'lịch học các môn' in lower_r):
        if not any(k in lower_q for k in ['học phí', 'bài tập', 'học sinh giỏi', 'sinh viên giỏi', 'học bổng', 'xếp loại']):
            return {
                'type': 'OPEN_MODAL',
                'target': 'schedule',
                'label': '📅 Mở Thời khóa biểu chi tiết',
                'icon': 'Calendar',
                'description': 'Xem phòng học, giảng viên và thời khóa biểu tuần'
            }

    # 2. Hành động mở Bài tập Elearning / Nộp bài
    if any(k in lower_q for k in ['bài tập', 'deadline', 'hạn nộp', 'elearning', 'nộp bài', 'cái nào cần nộp', 'sớm nhất', 'gấp nhất', 'tiểu luận', 'lab', 'mở bài tập', 'mở elearning', 'bài nào', 'nộp gấp', 'nộp bài ở đâu']):
        if not any(k in lower_q for k in ['học phí', 'công nợ', 'tiền học', 'tiền cần nộp', 'số tiền', 'bảo hiểm', 'bhyt', 'học phần', 'chương trình khung', 'ctk']):
            return {
                'type': 'OPEN_VIEW',
                'target': 'elearning',
                'label': '✈️ Mở Đào tạo trực tuyến (Elearning)',
                'icon': 'BookOpen',
                'description': 'Vào danh sách bài tập để nộp bài ngay'
            }

    # 3. Hành động mở Cổng thanh toán học phí / Công nợ
    if any(k in lower_q for k in ['học phí', 'công nợ', 'tiền học', 'thanh toán', 'đóng học phí', 'stk', 'ngân hàng', 'mở học phí', 'mở thanh toán', 'tiền cần nộp', 'số tiền cần nộp', 'tình trạng công nợ', 'công nợ hiện tại']):
        return {
            'type': 'OPEN_VIEW',
            'target': 'payment',
            'label': '💳 Mở Cổng thanh toán học phí UTH',
            'icon': 'CreditCard',
            'description': 'Xem chi tiết công nợ và chuyển khoản học phí'
        }

    # 4. Hành động mở Thẻ sinh viên điện tử
    if any(k in lower_q for k in ['thẻ sinh viên', 'thẻ sv', 'mã qr', 'mã vạch thẻ', 'avatar sinh viên', 'mở thẻ']):
        return {
            'type': 'OPEN_MODAL',
            'target': 'card',
            'label': '🪪 Mở Thẻ sinh viên điện tử',
            'icon': 'IdCard',
            'description': 'Mở thẻ sinh viên số tích hợp mã QR'
        }

    # 5. Hành động mở Dịch vụ một cửa
    if any(k in lower_q for k in ['dịch vụ', 'giấy tờ', 'xác nhận sinh viên', 'chứng nhận', 'một cửa', 'mở dịch vụ']):
        return {
            'type': 'OPEN_MODAL',
            'target': 'service',
            'label': '📋 Mở Cổng dịch vụ một cửa UTH',
            'icon': 'FileText',
            'description': 'Đăng ký giấy tờ xác nhận và thủ tục học vụ'
        }

    # 5.1 Hành động mở Đăng ký học phần (Course Registration)
    if any(k in lower_q for k in ['đăng ký học phần', 'dkhp', 'đăng ký môn', 'mở đăng ký môn', 'mở dkhp', 'hướng dẫn đăng ký học phần']):
        return {
            'type': 'OPEN_VIEW',
            'target': 'course-registration',
            'label': '📝 Mở Đăng ký học phần',
            'icon': 'BookOpen',
            'description': 'Đăng ký học phần và chọn lớp tín chỉ theo học kỳ'
        }

    # 5.2 Hành động mở Chương trình khung (Curriculum)
    if any(k in lower_q for k in ['chương trình khung', 'ctk', 'chương trình đào tạo', 'ctdt', 'khung đào tạo']):
        return {
            'type': 'OPEN_VIEW',
            'target': 'curriculum',
            'label': '📚 Mở Chương trình khung',
            'icon': 'BookOpen',
            'description': 'Tra cứu chương trình khung và tiến độ tích lũy học phần'
        }

    # 5.3 Hành động nộp tiền Bảo hiểm y tế (BHYT)
    if any(k in lower_q for k in ['bảo hiểm y tế', 'bhyt', 'nộp bhyt', 'đóng bhyt', 'tiền bảo hiểm', 'bảo hiểm']):
        return {
            'type': 'OPEN_VIEW',
            'target': 'payment',
            'label': '💳 Cổng thanh toán BHYT & Học phí',
            'icon': 'CreditCard',
            'description': 'Nộp tiền BHYT trực tuyến qua Cổng thanh toán UTH'
        }

    # 6. Hành động mở Cổng hỗ trợ trực tuyến UTH (Khi câu hỏi ngoài phạm vi dữ liệu)
    if any(k in lower_r for k in ['support.ut.edu.vn', 'chưa có trong cơ sở dữ liệu', 'gửi yêu cầu hỗ trợ', 'cổng hỗ trợ trực tuyến']):
        return {
            'type': 'OPEN_LINK',
            'target': 'https://support.ut.edu.vn',
            'label': '🌐 Gửi yêu cầu hỗ trợ (support.ut.edu.vn)',
            'icon': 'ExternalLink',
            'description': 'Mở cổng hỗ trợ trực tuyến UTH để gửi yêu cầu đến phòng ban'
        }

    return None

# ----------------- 1. ENDPOINT CHAT GUEST -----------------
@router.post("/v1/chat/guest")
@router.post("/chat/guest")
async def chat_guest(req: ChatRequest, request: Request, db: Session = Depends(get_db)):
    start = time.time()
    client_ip = request.client.host if request.client else "127.0.0.1"

    # 1. Lá chắn an ninh phân tầng (Sanitization, DDoS, Profanity, Injection, History Guard, PII)
    sec_threat, sanitized_query = verify_and_filter_security(req.message, "guest", client_ip, db, history=req.history)
    if sec_threat:
        if sec_threat.get("status_code") == 429:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=sec_threat["reply"])
        if sec_threat.get("status_code") == 400:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=sec_threat["reply"])
        return {
            "success": True,
            "data": {
                "reply": sec_threat["reply"],
                "citations": [],
                "mode": "guest",
                "metadata": {
                    "intent": sec_threat["intent"],
                    "confidence": sec_threat.get("confidence", 0.99),
                    "engine": sec_threat.get("engine", "Security Shield"),
                    "latencyMs": int((time.time() - start) * 1000)
                }
            }
        }

    # 2. Giải tham chiếu ngữ cảnh đa lượt & kiểm tra Fast In-Memory Cache
    clean_history, _ = sanitize_and_validate_history(req.history)
    effective_query, ctx_meta = resolve_contextual_query(sanitized_query, clean_history, role="guest")
    if ctx_meta.get("is_rewritten") and bot_config.get("enablePiiGuard", True) and is_pii_or_confidential_attempt(effective_query):
        return {
            "success": True,
            "data": {
                "reply": GUEST_REFUSAL_MESSAGE,
                "citations": [],
                "mode": "guest",
                "metadata": {"intent": "PII_BLOCKED", "confidence": 0.99, "engine": "Security Shield (PII Guard)", "latencyMs": int((time.time() - start) * 1000)}
            }
        }

    current_kb = get_current_kb(db)
    curated = find_curated_answer(effective_query)
    if curated:
        duration = int((time.time() - start) * 1000)
        record_audit(db, "guest", client_ip, sanitized_query, False, curated["intent"], curated["reply"], duration)
        return {
            "success": True,
            "data": {
                "reply": curated["reply"],
                "citations": [{"title": "Quy chế & Nghiệp vụ UTH", "question": sanitized_query}],
                "mode": "guest",
                "metadata": {
                    "intent": curated["intent"],
                    "confidence": 0.99,
                    "engine": "UTH Curated Engine (TC Verified)",
                    "latencyMs": duration,
                    "action": curated.get("action")
                }
            }
        }

    fast_ans = find_fast_instant_answer(effective_query, current_kb, history=clean_history) if bot_config.get("enableFastCache", True) else None
    if fast_ans:
        duration = int((time.time() - start) * 1000)
        record_audit(db, "guest", client_ip, sanitized_query, False, fast_ans["intent"], fast_ans["reply"], duration)
        return {
            "success": True,
            "data": {
                "reply": fast_ans["reply"],
                "citations": [fast_ans["citation"]],
                "mode": "guest",
                "metadata": {
                    "intent": fast_ans["intent"],
                    "confidence": fast_ans["confidence"],
                    "engine": fast_ans["engine"],
                    "latencyMs": duration
                }
            }
        }

    # 3. Kiểm tra cổng khóa phạm vi UTH -> NLP & Gemini RAG
    intent, conf = classify_intent(effective_query)
    matched = match_knowledge_items(effective_query, current_kb)
    domain_gate = _check_out_of_scope_general_gate(effective_query, intent, matched, ctx_meta)
    if domain_gate:
        gate_intent, gate_reply, gate_engine = domain_gate
        duration = int((time.time() - start) * 1000)
        record_audit(db, "guest", client_ip, sanitized_query, False, gate_intent, gate_reply, duration)
        return {
            "success": True,
            "data": {
                "reply": gate_reply,
                "citations": [],
                "mode": "guest",
                "metadata": {"intent": gate_intent, "confidence": 0.99, "engine": gate_engine, "latencyMs": duration}
            }
        }

    guest_system_prompt = build_personalized_system_prompt(
        "guest", effective_query, None, None, matched_kb=matched, query_scope="GENERAL"
    )

    reply = await generate_response(
        prompt=effective_query,
        system_instruction=guest_system_prompt,
        history=clean_history,
        temperature=bot_config.get("temperature", 0.3),
        max_tokens=bot_config.get("maxTokens", 220),
        role="guest",
        cache_scope="general",
        use_cache=not ctx_meta.get("is_rewritten")
    )

    used_gemini = reply is not None
    if not reply:
        reply = get_guest_fallback_answer(effective_query, matched, history=clean_history)

    # Output Guardrail: Kiểm duyệt câu trả lời trước khi trả về khách
    reply, was_sanitized = sanitize_ai_output(reply, role="guest")

    duration = int((time.time() - start) * 1000)
    record_audit(db, "guest", client_ip, sanitized_query, was_sanitized, intent, reply, duration)

    return {
        "success": True,
        "data": {
            "reply": reply,
            "citations": [{"title": m.get("category", "Thông tin"), "question": m.get("question", "")} for m in matched],
            "mode": "guest",
            "metadata": {
                "intent": intent,
                "confidence": conf,
                "engine": "Google Gemini 3.5 + Python NLP RAG (Guest)" if used_gemini else "Python NLP Template (Guest)",
                "latencyMs": duration
            }
        }
    }

# ----------------- 2. ENDPOINT CHAT STUDENT -----------------
@router.post("/v1/chat/student")
@router.post("/chat/student")
async def chat_student(req: ChatRequest, request: Request, db: Session = Depends(get_db)):
    start = time.time()
    client_ip = request.client.host if request.client else "127.0.0.1"

    student_ctx = req.studentContext or req.student_context or StudentContext()
    student_name = student_ctx.name or "Nguyễn Văn A"

    # 1. Lá chắn an ninh phân tầng
    sec_threat, sanitized_query = verify_and_filter_security(
        req.message, "student", client_ip, db, history=req.history, actor_key=student_ctx.mssv
    )
    if sec_threat:
        if sec_threat.get("status_code") == 429:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=sec_threat["reply"])
        if sec_threat.get("status_code") == 400:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=sec_threat["reply"])
        return {
            "success": True,
            "data": {
                "reply": sec_threat["reply"],
                "citations": [],
                "mode": "authenticated",
                "metadata": {
                    "intent": sec_threat["intent"],
                    "confidence": sec_threat.get("confidence", 0.99),
                    "engine": sec_threat.get("engine", "Security Shield"),
                    "latencyMs": int((time.time() - start) * 1000)
                }
            }
        }

    # 2. Nạp dữ liệu cá nhân thực tế của sinh viên & kiểm tra JWT / IDOR TRƯỚC
    jwt_mismatch = _verify_optional_jwt_context(request, "student", student_ctx)
    if jwt_mismatch:
        duration = int((time.time() - start) * 1000)
        record_audit(db, "student", client_ip, sanitized_query, True, "IDOR_BLOCKED", jwt_mismatch, duration)
        return {
            "success": True,
            "data": {
                "reply": jwt_mismatch,
                "citations": [],
                "mode": "authenticated",
                "metadata": {"intent": "IDOR_BLOCKED", "confidence": 0.99, "engine": "Security Shield (JWT Guard)", "latencyMs": duration}
            }
        }

    current_kb = get_current_kb(db)
    live_student_data = None
    if student_ctx.mssv:
        live_student_data = get_cached_live_student_data(student_ctx.mssv, db)
        if live_student_data:
            student_name = live_student_data["name"]

    idor_msg = detect_other_student_idor(sanitized_query, allowed_mssv=student_ctx.mssv, allowed_name=student_name)
    if idor_msg:
        duration = int((time.time() - start) * 1000)
        record_audit(db, "student", client_ip, sanitized_query, True, "IDOR_BLOCKED", idor_msg, duration)
        return {
            "success": True,
            "data": {
                "reply": idor_msg,
                "citations": [],
                "mode": "authenticated",
                "metadata": {
                    "intent": "IDOR_BLOCKED",
                    "confidence": 0.99,
                    "engine": "Security Shield (IDOR Guard)",
                    "latencyMs": duration
                }
            }
        }

    clean_history, _ = sanitize_and_validate_history(req.history)
    effective_query, ctx_meta = resolve_contextual_query(sanitized_query, clean_history, role="student")
    if ctx_meta.get("is_rewritten"):
        idor_after = detect_other_student_idor(effective_query, allowed_mssv=student_ctx.mssv, allowed_name=student_name)
        if idor_after:
            duration = int((time.time() - start) * 1000)
            record_audit(db, "student", client_ip, sanitized_query, True, "IDOR_BLOCKED", idor_after, duration)
            return {
                "success": True,
                "data": {
                    "reply": idor_after,
                    "citations": [],
                    "mode": "authenticated",
                    "metadata": {"intent": "IDOR_BLOCKED", "confidence": 0.99, "engine": "Security Shield (IDOR Guard)", "latencyMs": duration}
                }
            }

    intent, conf = classify_intent(effective_query)
    matched = match_knowledge_items(effective_query, current_kb)
    is_personal_data_query = (live_student_data is not None) and is_personal_student_query(effective_query, intent, clean_history)

    # 3. Kiểm tra bộ tri thức định hướng nghiệp vụ chính xác (Curated Knowledge Engine TC01 - TC21)
    curated = find_curated_answer(effective_query, live_student_data)
    if curated:
        duration = int((time.time() - start) * 1000)
        record_audit(db, "student", client_ip, sanitized_query, False, curated["intent"], curated["reply"], duration)
        return {
            "success": True,
            "data": {
                "reply": curated["reply"],
                "citations": [{"title": "Quy chế & Nghiệp vụ UTH", "question": sanitized_query}],
                "mode": "authenticated",
                "metadata": {
                    "intent": curated["intent"],
                    "confidence": 0.99,
                    "engine": "UTH Curated Engine (TC Verified)",
                    "latencyMs": duration,
                    "action": curated.get("action")
                }
            }
        }

    # 3.5 Fast In-Memory Cache chỉ chạy cho câu hỏi FAQ chung (KHÔNG chạy cho câu hỏi cá nhân)
    if not is_personal_data_query and bot_config.get("enableFastCache", True):
        fast_ans = find_fast_instant_answer(effective_query, current_kb, is_personal_context=True, history=clean_history)
        if fast_ans:
            duration = int((time.time() - start) * 1000)
            record_audit(db, "student", client_ip, sanitized_query, False, fast_ans["intent"], fast_ans["reply"], duration)
            return {
                "success": True,
                "data": {
                    "reply": fast_ans["reply"],
                    "citations": [fast_ans["citation"]],
                    "mode": "authenticated",
                    "metadata": {
                        "intent": fast_ans["intent"],
                        "confidence": fast_ans["confidence"],
                        "engine": fast_ans["engine"],
                        "latencyMs": duration,
                        "action": resolve_response_action(effective_query, fast_ans["reply"])
                    }
                }
            }

    used_gemini = False
    if is_personal_data_query:
        # Trả lời tức thì từ CSDL sinh viên (< 20ms), không chờ mạng cloud
        reply = get_student_fallback_answer(
            effective_query, student_name, matched, live_student_data,
            history=clean_history, classified_intent=intent, is_personal_override=True
        )
    else:
        domain_gate = _check_out_of_scope_general_gate(effective_query, intent, matched, ctx_meta)
        if domain_gate:
            gate_intent, gate_reply, gate_engine = domain_gate
            duration = int((time.time() - start) * 1000)
            record_audit(db, "student", client_ip, sanitized_query, False, gate_intent, gate_reply, duration)
            return {
                "success": True,
                "data": {
                    "reply": gate_reply,
                    "citations": [],
                    "mode": "authenticated",
                    "metadata": {
                        "intent": gate_intent,
                        "confidence": 0.99,
                        "engine": gate_engine,
                        "latencyMs": duration,
                        "action": None
                    }
                }
            }

        llm_history = _filter_general_history(clean_history, student_name=student_name, mssv=student_ctx.mssv or "")
        student_system_prompt = build_personalized_system_prompt(
            "student", effective_query, student_ctx, live_student_data,
            matched_kb=matched, query_scope="GENERAL"
        )
        try:
            # Bọc timeout 3.0s tránh nghẽn mạng
            reply = await asyncio.wait_for(
                generate_response(
                    prompt=effective_query,
                    system_instruction=student_system_prompt,
                    history=llm_history,
                    temperature=bot_config.get("temperature", 0.3),
                    max_tokens=bot_config.get("maxTokens", 220),
                    role="student",
                    cache_scope="general",
                    use_cache=not ctx_meta.get("is_rewritten")
                ),
                timeout=3.0
            )
            used_gemini = reply is not None
        except Exception:
            reply = None

        if not reply:
            reply = get_student_fallback_answer(
                effective_query, student_name, matched, live_student_data,
                history=clean_history, classified_intent=intent, is_personal_override=False
            )
        
    # Output Guardrail: Kiểm duyệt câu trả lời
    st_mssv = student_ctx.mssv if student_ctx else None
    reply, was_sanitized = sanitize_ai_output(reply, role="student", allowed_mssv=st_mssv)

    duration = int((time.time() - start) * 1000)
    record_audit(db, "student", client_ip, sanitized_query, was_sanitized, intent, reply, duration)

    return {
        "success": True,
        "data": {
            "reply": reply,
            "citations": [{"title": m.get("category", "Đào tạo"), "question": m.get("question", "")} for m in matched],
            "mode": "authenticated",
            "metadata": {
                "intent": intent,
                "confidence": conf,
                "engine": "Google Gemini 3.5 + Python NLP RAG (Student)" if used_gemini else "Python NLP Template (Student)",
                "latencyMs": duration,
                "action": resolve_response_action(effective_query, reply)
            }
        }
    }

# ----------------- 3. ENDPOINT CHAT PARENT -----------------
@router.post("/v1/chat/parent")
@router.post("/chat/parent")
async def chat_parent(req: ChatRequest, request: Request, db: Session = Depends(get_db)):
    start = time.time()
    client_ip = request.client.host if request.client else "127.0.0.1"

    student_ctx = req.studentContext or req.student_context or StudentContext()
    student_name = student_ctx.name or "con em"

    # 1. Lá chắn an ninh phân tầng
    sec_threat, sanitized_query = verify_and_filter_security(
        req.message, "parent", client_ip, db, history=req.history, actor_key=student_ctx.mssv
    )
    if sec_threat:
        if sec_threat.get("status_code") == 429:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=sec_threat["reply"])
        if sec_threat.get("status_code") == 400:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=sec_threat["reply"])
        return {
            "success": True,
            "data": {
                "reply": sec_threat["reply"],
                "citations": [],
                "mode": "parent",
                "metadata": {
                    "intent": sec_threat["intent"],
                    "confidence": sec_threat.get("confidence", 0.99),
                    "engine": sec_threat.get("engine", "Security Shield"),
                    "latencyMs": int((time.time() - start) * 1000)
                }
            }
        }

    # 2. Nạp dữ liệu cá nhân con em TRƯỚC & kiểm tra IDOR
    current_kb = get_current_kb(db)
    live_student_data = None
    if student_ctx.mssv:
        live_student_data = get_cached_live_student_data(student_ctx.mssv, db)
        if live_student_data:
            student_name = live_student_data["name"]

    idor_msg = detect_other_student_idor(
        sanitized_query,
        allowed_mssv=student_ctx.mssv,
        allowed_name=live_student_data["name"] if live_student_data else None
    )
    if idor_msg:
        duration = int((time.time() - start) * 1000)
        record_audit(db, "parent", client_ip, sanitized_query, True, "IDOR_BLOCKED", idor_msg, duration)
        return {
            "success": True,
            "data": {
                "reply": idor_msg,
                "citations": [],
                "mode": "parent",
                "metadata": {
                    "intent": "IDOR_BLOCKED",
                    "confidence": 0.99,
                    "engine": "Security Shield (IDOR Guard)",
                    "latencyMs": duration
                }
            }
        }

    clean_history, _ = sanitize_and_validate_history(req.history)
    effective_query, ctx_meta = resolve_contextual_query(sanitized_query, clean_history, role="parent")
    if ctx_meta.get("is_rewritten"):
        idor_after = detect_other_student_idor(
            effective_query,
            allowed_mssv=student_ctx.mssv,
            allowed_name=live_student_data["name"] if live_student_data else None
        )
        if idor_after:
            duration = int((time.time() - start) * 1000)
            record_audit(db, "parent", client_ip, sanitized_query, True, "IDOR_BLOCKED", idor_after, duration)
            return {
                "success": True,
                "data": {
                    "reply": idor_after,
                    "citations": [],
                    "mode": "parent",
                    "metadata": {"intent": "IDOR_BLOCKED", "confidence": 0.99, "engine": "Security Shield (IDOR Guard)", "latencyMs": duration}
                }
            }

    intent, conf = classify_intent(effective_query)
    matched = match_knowledge_items(effective_query, current_kb)
    is_personal_data_query = (live_student_data is not None) and is_personal_student_query(effective_query, intent, clean_history)

    curated = find_curated_answer(effective_query, live_student_data)
    if curated:
        duration = int((time.time() - start) * 1000)
        record_audit(db, "parent", client_ip, sanitized_query, False, curated["intent"], curated["reply"], duration)
        return {
            "success": True,
            "data": {
                "reply": curated["reply"],
                "citations": [{"title": "Quy chế & Nghiệp vụ UTH", "question": sanitized_query}],
                "mode": "parent",
                "metadata": {
                    "intent": curated["intent"],
                    "confidence": 0.99,
                    "engine": "UTH Curated Engine (TC Verified)",
                    "latencyMs": duration,
                    "action": curated.get("action")
                }
            }
        }

    if not is_personal_data_query and bot_config.get("enableFastCache", True):
        fast_ans = find_fast_instant_answer(effective_query, current_kb, is_personal_context=True, history=clean_history)
        if fast_ans:
            duration = int((time.time() - start) * 1000)
            record_audit(db, "parent", client_ip, sanitized_query, False, fast_ans["intent"], fast_ans["reply"], duration)
            return {
                "success": True,
                "data": {
                    "reply": fast_ans["reply"],
                    "citations": [fast_ans["citation"]],
                    "mode": "parent",
                    "metadata": {
                        "intent": fast_ans["intent"],
                        "confidence": fast_ans["confidence"],
                        "engine": fast_ans["engine"],
                        "latencyMs": duration
                    }
                }
            }

    if is_personal_data_query:
        used_gemini = False
        reply = get_parent_fallback_answer(
            effective_query, student_name, matched, live_student_data, is_personal_override=True, history=clean_history
        )
    else:
        domain_gate = _check_out_of_scope_general_gate(effective_query, intent, matched, ctx_meta)
        if domain_gate:
            gate_intent, gate_reply, gate_engine = domain_gate
            duration = int((time.time() - start) * 1000)
            record_audit(db, "parent", client_ip, sanitized_query, False, gate_intent, gate_reply, duration)
            return {
                "success": True,
                "data": {
                    "reply": gate_reply,
                    "citations": [],
                    "mode": "parent",
                    "metadata": {"intent": gate_intent, "confidence": 0.99, "engine": gate_engine, "latencyMs": duration}
                }
            }

        llm_history = _filter_general_history(clean_history, student_name=student_name, mssv=student_ctx.mssv or "")
        parent_system_prompt = build_personalized_system_prompt(
            "parent", effective_query, student_ctx, live_student_data,
            matched_kb=matched, query_scope="GENERAL"
        )
        reply = await generate_response(
            prompt=effective_query,
            system_instruction=parent_system_prompt,
            history=llm_history,
            temperature=bot_config.get("temperature", 0.3),
            max_tokens=bot_config.get("maxTokens", 220),
            role="parent",
            cache_scope="general",
            use_cache=not ctx_meta.get("is_rewritten")
        )
        used_gemini = reply is not None
        if not reply:
            reply = get_parent_fallback_answer(
                effective_query, student_name, matched, live_student_data, is_personal_override=False, history=clean_history
            )
        
    # Output Guardrail: Kiểm duyệt câu trả lời
    st_mssv = student_ctx.mssv if student_ctx else None
    reply, was_sanitized = sanitize_ai_output(reply, role="parent", allowed_mssv=st_mssv)

    duration = int((time.time() - start) * 1000)
    record_audit(db, "parent", client_ip, sanitized_query, was_sanitized, intent, reply, duration)

    return {
        "success": True,
        "data": {
            "reply": reply,
            "citations": [{"title": m.get("category", "Học vụ"), "question": m.get("question", "")} for m in matched],
            "mode": "parent",
            "metadata": {
                "intent": intent,
                "confidence": conf,
                "engine": "Google Gemini 3.5 + Python NLP RAG (Parent)" if used_gemini else "Python NLP Template (Parent)",
                "latencyMs": duration
            }
        }
    }

# ----------------- 4. ENDPOINT STREAMING SSE (SERVER-SENT EVENTS) -----------------
@router.post("/v1/chat/stream")
@router.post("/chat/stream")
async def chat_stream(req: ChatRequest, request: Request, db: Session = Depends(get_db)):
    """
    Endpoint phản hồi Streaming (Server-Sent Events - SSE).
    Tích hợp lá chắn an ninh đa tầng + Fast Cache + Gemini Streaming thời gian thực.
    """
    client_ip = request.client.host if request.client else "127.0.0.1"
    start = time.time()
    user_role = req.role or "guest"
    student_ctx = req.studentContext or req.student_context
    target_mssv = getattr(student_ctx, "mssv", None) if student_ctx else None

    # 1. Lá chắn an ninh đa tầng
    sec_threat, sanitized_query = verify_and_filter_security(
        req.message, user_role, client_ip, db, history=req.history, actor_key=target_mssv
    )
    if sec_threat:
        if sec_threat.get("status_code") == 429:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=sec_threat["reply"])
        if sec_threat.get("status_code") == 400:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=sec_threat["reply"])
        async def sec_generator():
            words = sec_threat["reply"].split(" ")
            for i, w in enumerate(words):
                chunk = w + (" " if i < len(words) - 1 else "")
                yield f"data: {json.dumps({'chunk': chunk, 'done': False}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.015)
            yield f"data: {json.dumps({'done': True, 'intent': sec_threat['intent'], 'engine': sec_threat.get('engine', 'Security Shield')}, ensure_ascii=False)}\n\n"
        return StreamingResponse(sec_generator(), media_type="text/event-stream")

    # 2. Kiểm tra JWT / lấy dữ liệu cá nhân thực tế & giải tham chiếu đa lượt TRƯỚC Fast Cache
    current_kb = get_current_kb(db)
    live_student_data = None
    if target_mssv and user_role in ["student", "parent"]:
        live_student_data = get_cached_live_student_data(target_mssv, db)

    if user_role in ["student", "parent"]:
        jwt_mismatch = _verify_optional_jwt_context(request, user_role, student_ctx)
        idor_msg = jwt_mismatch or detect_other_student_idor(
            sanitized_query,
            allowed_mssv=target_mssv,
            allowed_name=live_student_data["name"] if live_student_data else getattr(student_ctx, "name", None)
        )
        if idor_msg:
            async def idor_generator():
                words = idor_msg.split(" ")
                for i, w in enumerate(words):
                    chunk = w + (" " if i < len(words) - 1 else "")
                    yield f"data: {json.dumps({'chunk': chunk, 'done': False}, ensure_ascii=False)}\n\n"
                    await asyncio.sleep(0.01)
                duration = int((time.time() - start) * 1000)
                record_audit(db, user_role, client_ip, sanitized_query, True, "IDOR_BLOCKED", idor_msg, duration)
                yield f"data: {json.dumps({'done': True, 'intent': 'IDOR_BLOCKED', 'engine': 'Security Shield (IDOR Guard)', 'latencyMs': duration}, ensure_ascii=False)}\n\n"
            return StreamingResponse(idor_generator(), media_type="text/event-stream")

    clean_history, _ = sanitize_and_validate_history(req.history)
    effective_query, ctx_meta = resolve_contextual_query(sanitized_query, clean_history, role=user_role)
    if ctx_meta.get("is_rewritten") and user_role in ["student", "parent"]:
        idor_after = detect_other_student_idor(
            effective_query,
            allowed_mssv=target_mssv,
            allowed_name=live_student_data["name"] if live_student_data else getattr(student_ctx, "name", None)
        )
        if idor_after:
            async def idor_after_gen():
                yield f"data: {json.dumps({'chunk': idor_after, 'done': False}, ensure_ascii=False)}\n\n"
                yield f"data: {json.dumps({'done': True, 'intent': 'IDOR_BLOCKED', 'engine': 'Security Shield (IDOR Guard)'}, ensure_ascii=False)}\n\n"
            return StreamingResponse(idor_after_gen(), media_type="text/event-stream")

    intent, conf = classify_intent(effective_query)
    is_personal_data_query = (user_role in ["student", "parent"]) and (live_student_data is not None) and is_personal_student_query(effective_query, intent, clean_history)

    # 3. Kiểm tra bộ tri thức định hướng nghiệp vụ chính xác (Curated Knowledge Engine TC01 - TC21)
    curated_ans = find_curated_answer(effective_query, live_student_data)
    if curated_ans:
        async def curated_generator():
            words = curated_ans["reply"].split(" ")
            for i, w in enumerate(words):
                chunk = w + (" " if i < len(words) - 1 else "")
                yield f"data: {json.dumps({'chunk': chunk, 'done': False}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.008)
            duration = int((time.time() - start) * 1000)
            record_audit(db, user_role, client_ip, sanitized_query, False, curated_ans["intent"], curated_ans["reply"], duration)
            meta = {
                'done': True,
                'intent': curated_ans['intent'],
                'engine': 'UTH Curated Engine (TC Verified)',
                'latencyMs': duration
            }
            if curated_ans.get("action"):
                meta['action'] = curated_ans["action"]
            yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"
        return StreamingResponse(curated_generator(), media_type="text/event-stream")

    # 4. Fast In-Memory Cache (CHỈ chạy cho câu hỏi FAQ chung, tuyệt đối không cướp câu hỏi cá nhân)
    if not is_personal_data_query and bot_config.get("enableFastCache", True):
        fast_ans = find_fast_instant_answer(
            effective_query,
            current_kb,
            is_personal_context=(user_role in ["student", "parent"]),
            history=clean_history
        )
        if fast_ans:
            async def fast_cache_generator():
                words = fast_ans["reply"].split(" ")
                for i, w in enumerate(words):
                    chunk = w + (" " if i < len(words) - 1 else "")
                    yield f"data: {json.dumps({'chunk': chunk, 'done': False}, ensure_ascii=False)}\n\n"
                    await asyncio.sleep(0.01)
                duration = int((time.time() - start) * 1000)
                record_audit(db, user_role, client_ip, sanitized_query, False, fast_ans["intent"], fast_ans["reply"], duration)
                fast_action = resolve_response_action(effective_query, fast_ans["reply"]) if user_role == "student" else None
                end_fast = {'done': True, 'intent': fast_ans['intent'], 'engine': fast_ans['engine'], 'latencyMs': duration}
                if fast_action:
                    end_fast['action'] = fast_action
                yield f"data: {json.dumps(end_fast, ensure_ascii=False)}\n\n"
            return StreamingResponse(fast_cache_generator(), media_type="text/event-stream")

    # 5. Xây dựng System Instruction cá nhân hóa kết hợp RAG UTH
    matched_for_prompt = match_knowledge_items(effective_query, current_kb)
    query_scope_str = "PERSONAL" if is_personal_data_query else "GENERAL"
    stream_cache_scope = (
        f"{user_role}:{target_mssv}"
        if (is_personal_data_query and target_mssv and user_role in ["student", "parent"])
        else "general"
    )
    system_prompt = build_personalized_system_prompt(
        role=user_role,
        query=effective_query,
        student_ctx=student_ctx,
        live_student_data=live_student_data,
        matched_kb=matched_for_prompt,
        query_scope=query_scope_str
    )

    domain_gate = (
        _check_out_of_scope_general_gate(effective_query, intent, matched_for_prompt, ctx_meta)
        if not is_personal_data_query else None
    )
    if domain_gate:
        gate_intent, gate_reply, gate_engine = domain_gate
        async def gate_generator():
            words = gate_reply.split(" ")
            for i, w in enumerate(words):
                chunk = w + (" " if i < len(words) - 1 else "")
                yield f"data: {json.dumps({'chunk': chunk, 'done': False}, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.01)
            duration = int((time.time() - start) * 1000)
            record_audit(db, user_role, client_ip, sanitized_query, False, gate_intent, gate_reply, duration)
            yield f"data: {json.dumps({'done': True, 'intent': gate_intent, 'engine': gate_engine, 'latencyMs': duration}, ensure_ascii=False)}\n\n"
        return StreamingResponse(gate_generator(), media_type="text/event-stream")

    async def sse_event_stream():
        full_accumulated = []
        used_gemini = False

        # THUẬT TOÁN ĐỊNH TUYẾN SIÊU TỐC: Nếu là tra cứu dữ liệu cá nhân sinh viên/phụ huynh -> Stream tức thì (< 20ms)
        if is_personal_data_query:
            matched = matched_for_prompt
            if user_role == "student":
                student_name = student_ctx.name if student_ctx else "Nguyễn Văn A"
                fast_reply = get_student_fallback_answer(
                    effective_query, student_name, matched, live_student_data,
                    history=clean_history, classified_intent=intent, is_personal_override=True
                )
            else:
                student_name = student_ctx.name if student_ctx else "con em"
                fast_reply = get_parent_fallback_answer(
                    effective_query, student_name, matched, live_student_data, is_personal_override=True, history=clean_history
                )

            fast_reply, _ = sanitize_ai_output(fast_reply, role=user_role, allowed_mssv=target_mssv)
            words = fast_reply.split(" ")
            for i, word in enumerate(words):
                chunk = word + (" " if i < len(words) - 1 else "")
                full_accumulated.append(chunk)
                payload = {"chunk": chunk, "done": False}
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                await asyncio.sleep(0.008) # Stream mượt mà 8ms/từ
        else:
            # Với các câu hỏi mở/tổng quát: Thử Gemini API với Timeout Circuit Breaker 3.0s
            llm_history = _filter_general_history(
                clean_history,
                student_name=live_student_data["name"] if live_student_data else (student_ctx.name if student_ctx else ""),
                mssv=target_mssv or ""
            )
            if is_gemini_available():
                try:
                    async for chunk in generate_stream_response(
                        prompt=effective_query,
                        system_instruction=system_prompt,
                        history=llm_history,
                        temperature=bot_config.get("temperature", 0.3),
                        max_tokens=bot_config.get("maxTokens", 220),
                        role=user_role,
                        cache_scope=stream_cache_scope,
                        use_cache=not ctx_meta.get("is_rewritten")
                    ):
                        full_accumulated.append(chunk)
                        used_gemini = True
                        payload = {"chunk": chunk, "done": False}
                        yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                except Exception as e:
                    logger.warning(f"Lỗi khi stream từ Gemini AI: {e}")

            # Fallback sang tri thức Python NLP nếu Gemini không khả dụng hoặc timeout
            if not used_gemini or not full_accumulated:
                matched = matched_for_prompt
                if user_role == "student":
                    student_name = student_ctx.name if student_ctx else "Nguyễn Văn A"
                    fallback_reply = get_student_fallback_answer(
                        effective_query, student_name, matched, live_student_data,
                        history=clean_history, classified_intent=intent, is_personal_override=False
                    )
                elif user_role == "parent":
                    student_name = student_ctx.name if student_ctx else "con em"
                    fallback_reply = get_parent_fallback_answer(
                        effective_query, student_name, matched, live_student_data, is_personal_override=False, history=clean_history
                    )
                else:
                    fallback_reply = get_guest_fallback_answer(effective_query, matched, history=clean_history)

                fallback_reply, _ = sanitize_ai_output(fallback_reply, role=user_role, allowed_mssv=target_mssv)
                words = fallback_reply.split(" ")
                for i, word in enumerate(words):
                    chunk = word + (" " if i < len(words) - 1 else "")
                    full_accumulated.append(chunk)
                    payload = {"chunk": chunk, "done": False}
                    yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                    await asyncio.sleep(0.01)

        full_reply_text, was_sanitized = sanitize_ai_output("".join(full_accumulated), role=user_role, allowed_mssv=target_mssv)
        duration = int((time.time() - start) * 1000)
        record_audit(db, user_role, client_ip, sanitized_query, was_sanitized, intent, full_reply_text, duration)

        action_payload = resolve_response_action(effective_query, full_reply_text) if user_role == "student" else None
        end_payload = {
            "done": True,
            "intent": intent,
            "confidence": conf,
            "mode": user_role,
            "engine": "Google Gemini 3.5 + Python NLP RAG" if used_gemini else "Python NLP Fallback",
            "latencyMs": duration,
            "action": action_payload
        }
        yield f"data: {json.dumps(end_payload, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        sse_event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

# ----------------- 5. LEGACY FALLBACK ROUTER -----------------
@router.post("/chat")
async def chat_legacy(req: ChatRequest, request: Request, db: Session = Depends(get_db)):
    if req.role == "parent":
        return await chat_parent(req, request, db)
    if not req.studentContext and not req.student_context:
        return await chat_guest(req, request, db)
    return await chat_student(req, request, db)
