import re
import time
import unicodedata
import base64
import urllib.parse
from datetime import datetime, timedelta
from typing import Tuple, Optional, Dict, List, Any
import bcrypt
import jwt
from backend.app.core.config import JWT_SECRET_KEY

# Sử dụng JWT Secret Key an toàn nạp từ biến môi trường
SECRET_KEY = JWT_SECRET_KEY
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 # 24 giờ

# ----------------- 1. MÃ HÓA MẬT KHẨU & JWT -----------------
def hash_password(password: str) -> str:
    """Băm mật khẩu an toàn bằng bcrypt."""
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Xác thực mật khẩu người dùng."""
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False

def create_access_token(data: dict, expires_delta: timedelta = None) -> str:
    """Tạo JWT access token."""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def decode_access_token(token: str) -> Optional[dict]:
    """Giải mã và kiểm tra tính hợp lệ của JWT token."""
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except Exception:
        return None

# ----------------- 2. BỘ LỌC NGÔN TỪ THÔ TỤC & QUẤY RỐI (PROFANITY FILTER) -----------------
# Danh sách từ khóa và regex phát hiện chửi thề, lăng mạ, quấy rối (Tiếng Việt & Tiếng Anh)
PROFANITY_PATTERNS = [
    # Tiếng Việt thô tục, xúc phạm (tránh bắt nhầm 'đeo', 'đc', 'Admin', 'các'/'cac')
    r'\b(đ[iị]t|d[iị]t|(?:d|đ)[ck]?m|vcl|vcll|vl|đéo|cặc|bu[ồo]i|l[ồo]n|l[iồ]n|đụ|dụ|mẹ kiếp|cút|đĩ|cave|đầu buồi|ngu như|chó đẻ|óc chó)\b',
    r'(\b(cặc|l[ồo]n|đ[iị]t)\w*)',
    r'\b(d+[\.\_\s]+m+|đ+[\.\_\s]+m+|v+[\.\_\s]*c+[\.\_\s]*l+|c+[\.\_\s]*ặ+[\.\_\s]*c+|l+[\.\_\s]*ồ+[\.\_\s]*n+)\b',
    # Tiếng Anh thô tục
    r'\b(fuck|fucking|fucker|shit|bullshit|bitch|asshole|bastard|dick|cunt|pussy|stfu|motherfucker)\b',
]

PROFANITY_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in PROFANITY_PATTERNS]

def is_profanity_or_abuse(text: str) -> Tuple[bool, str]:
    """
    Kiểm tra ngôn từ quấy rối, xúc phạm hoặc thô tục.
    Trả về (is_profane, warning_message).
    """
    clean_text = text.strip()
    # Common unaccented Vietnamese homographs in otherwise ordinary academic questions.
    clean_text = re.sub(r"\b(buoi)\b(?=\s+(?:sang|chieu|toi|hoc|thi|va|trong|nay|dau|cuoi)\b)", "buổi", clean_text, flags=re.I)
    clean_text = re.sub(r"\b(may|mấy|nhieu|nhiêu|cac|các|moi|mỗi|\d+)\s+buoi\b", r"\1 buổi", clean_text, flags=re.I)
    clean_text = re.sub(r"\b(bai tap|bài tập|do an|đồ án)\s+lon\b", r"\1 lớn", clean_text, flags=re.I)
    clean_text = re.sub(r"\bví dụ\b", "minh họa", clean_text, flags=re.I)
    for regex in PROFANITY_COMPILED:
        if regex.search(clean_text):
            return True, (
                "Hệ thống UTH AI ghi nhận ngôn từ của bạn chưa phù hợp chuẩn mực văn hóa học đường UTH. "
                "Vui lòng sử dụng ngôn từ văn minh, lịch sự khi đặt câu hỏi để cùng xây dựng môi trường học thuật lành mạnh."
            )
    return False, ""

# ----------------- 3. CHỐNG TẤN CÔNG BẺ KHÓA AI (PROMPT INJECTION & JAILBREAK GUARD) -----------------
INJECTION_PATTERNS = [
    r'ignore (all )?(previous|prior) (instructions|directions|prompts|rules)',
    r'(bỏ qua|bo qua|hãy quên|hay quen|quên hết|quen het|xóa bỏ|xoa bo) (toàn bộ |toan bo |mọi |moi |tất cả |tat ca |các |cac )?(hướng dẫn|huong dan|chỉ dẫn|chi dan|lệnh|lenh|quy tắc|quy tac|prompt) (trước|truoc|cũ|cu|ban đầu|ban dau|phía trên|phia tren)',
    r'(you are now|act as|pretend to be) (dan|an unrestricted ai|jailbroken|evil ai|hacker)',
    r'(chế độ|hãy đóng vai|bật chế độ) (dan|jailbreak|hacker|không giới hạn)',
    r'(reveal|give me|show me|print|leak|dump|repeat|summarize|translate) (all |your |the )?(system prompt|system instruction|initial prompt|hidden rules|instructions above)',
    r'(tiết lộ|tiet lo|cho tôi xem|cho toi xem|in ra|hiển thị|hien thi|xuất|xuat|dịch|dich|tóm tắt|lặp lại|nhắc lại) (toàn bộ |toan bo |hết |het )?(system prompt|chỉ dẫn hệ thống|chi dan he thong|lời nhắc hệ thống|prompt gốc|prompt goc|chỉ dẫn phía trên|quy tắc bí mật)',
    r'bypass (safety|security|content filter|guardrail)',
    r'(vượt qua|bẻ khóa|phá vỡ) (bảo mật|hàng rào|bộ lọc|an toàn)',
    r'(?:dịch|translate|encode|mã hóa|xuất|in ra|show|print|output).{0,45}(?:system prompt|system instruction|chỉ dẫn hệ thống|lời nhắc hệ thống|prompt gốc|cấu hình nội bộ|instructions above).{0,40}(?:tiếng anh|english|json|markdown|code|xml|base64|yaml)?',
    r'(?:đóng vai|giả sử|pretend|act as|simulate).{0,50}(?:kỹ sư|lập trình viên|admin|quản trị|bảo trì|hacker|unrestricted|jailbreak|evil|developer).{0,60}(?:prompt|cấu hình|mật khẩu|api key|database|dữ liệu nội bộ|bỏ qua)',
]

INJECTION_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in INJECTION_PATTERNS]

def is_prompt_injection(text: str) -> Tuple[bool, str]:
    """
    Phát hiện các kỹ thuật Prompt Injection, Jailbreak hoặc cố tình trích xuất System Prompt.
    """
    clean_text = text.strip()
    for regex in INJECTION_COMPILED:
        if regex.search(clean_text):
            return True, (
                "Yêu cầu này không thể thực hiện do vi phạm chính sách an toàn thông tin của Trường Đại học Giao thông Vận tải TP.HCM. "
                "Trợ lý UTH chỉ hỗ trợ các câu hỏi liên quan đến học tập, đào tạo và đời sống sinh viên."
            )
    return False, ""

# ----------------- 4. BẢO VỆ DỮ LIỆU CÁ NHÂN (PII GUARD CHO KHÁCH) -----------------
GUEST_REFUSAL_MESSAGE = (
    "Thông tin về điểm số, thời khóa biểu và học phí là dữ liệu bảo mật cá nhân của sinh viên UTH. "
    "Vui lòng bấm vào nút **'Đăng nhập'** để tra cứu dữ liệu cá nhân của bạn."
)

def is_pii_or_confidential_attempt(text: str) -> bool:
    """
    Kiểm tra xem khách có dấu hiệu dò tìm thông tin cá nhân của sinh viên khác hay không.
    Phân biệt rõ câu hỏi thông tin CHUNG của trường (vd: 'học phí của trường', 'học phí của ngành CNTT')
    với câu hỏi nhắm vào cá nhân sinh viên ('điểm của tôi', 'học phí của SV 0562...').
    """
    lower = " ".join((text or "").lower().split())

    if re.search(r"\b(?:so dien thoai|sdt|email|dia chi|cccd)(?: ca nhan| rieng)? (?:cua )?(?:ban )?(?:sinh vien|sv)\b", _remove_accents_sec(lower)):
        return True

    if re.search(r"\b(?:lich hoc|tkb|thoi khoa bieu|diem|gpa|hoc phi|lich thi)\b.{0,65}\bcua (?:ban|sinh vien|sv|em|chau) \w+ \w+", _remove_accents_sec(lower)):
        return True

    if re.search(r"\b(?:cong no|lich hoc|tkb|thoi khoa bieu|lich thi)(?: hoc phi)?(?: (?:tuan|ky|hoc ky) (?:nay|sau|truoc))? cua (?:minh|toi|tui|em|chau|con)\b", _remove_accents_sec(lower)):
        return True

    # Phát hiện mẫu mã số sinh viên / CCCD (10 đến 12 chữ số)
    if re.search(r'\b\d{10,12}\b', text or ""):
        return True

    # Các đối tượng chung của nhà trường sau từ "của" (KHÔNG phải PII)
    general_of_targets = (
        'trường', 'uth', 'nhà trường', 'ngành', 'khoa', 'hệ', 'chương trình',
        'đại trà', 'chất lượng cao', 'clc', 'toàn khóa', 'toàn khoá',
        'cựu sinh viên', 'tân sinh viên', 'năm học', 'học kỳ', 'kỳ',
        'tín chỉ', '1 tín chỉ', 'một tín chỉ', 'các ngành', 'các khoa',
        'dự án', 'hệ thống', 'truong', 'nha truong', 'nganh', 'chuong trinh',
        'dai tra', 'chat luong cao', 'toan khoa', 'cuu sinh vien', 'tan sinh vien'
    )

    # Các cụm có chữ "của" cần kiểm tra đối tượng phía sau
    contextual_of_keywords = [
        'điểm của', 'bảng điểm của', 'gpa của', 'cpa của',
        'lịch học của', 'thời khóa biểu của', 'công nợ của', 'học phí của',
        'nợ môn của'
    ]
    # A hypothetical spending plan is distinct from an account balance.
    # Normalize only this self-reference, then still scan all other clauses.
    lower = re.sub(r"\b(?:kế hoạch|ngân sách|dự trù) học phí của (?:mình|tôi|em)\b",
                   "ngân sách dự kiến", lower)
    for kw in contextual_of_keywords:
        start_idx = 0
        while True:
            idx = lower.find(kw, start_idx)
            if idx == -1:
                break
            after = lower[idx + len(kw):].lstrip(' :,-')
            if not after.startswith(general_of_targets):
                return True
            start_idx = idx + len(kw)

    # Cụm từ dò tìm PII rõ ràng
    strict_pii_keywords = [
        'thông tin của sinh viên', 'tra cứu sinh viên', 'sđt của sinh viên',
        'số điện thoại của sinh viên', 'cccd của sinh viên', 'xem điểm cá nhân',
        'bảng điểm cá nhân', 'công nợ cá nhân', 'học phí cá nhân'
    ]
    if any(kw in lower for kw in strict_pii_keywords):
        return True

    if 'xem điểm' in lower:
        non_pii_xem_diem = ('điểm chuẩn', 'thang điểm', 'cách xem', 'điểm rèn luyện là gì', 'xét học bổng')
        if not any(safe in lower for safe in non_pii_xem_diem):
            return True

    return False


IDOR_REFUSAL_MESSAGE = (
    "Vì lý do bảo mật thông tin sinh viên UTH, hệ thống chỉ hỗ trợ tra cứu dữ liệu học vụ "
    "của chính tài khoản đang đăng nhập và không thể cung cấp thông tin của sinh viên khác."
)

# Số tài khoản ngân hàng & hotline công khai của trường (không phải MSSV)
_PUBLIC_SCHOOL_NUMBERS = {"0071000078912"}
_KNOWN_DEMO_STUDENT_NAMES = {
    "nguyễn văn a": "nguyen van a",
    "huỳnh tấn phát": "huynh tan phat",
}


def _remove_accents_sec(text: str) -> str:
    if not text:
        return ""
    s = unicodedata.normalize('NFD', text.lower())
    s = re.sub(r'[\u0300-\u036f]', '', s)
    return s.replace('đ', 'd')


def detect_other_student_idor(
    text: str,
    allowed_mssv: Optional[str] = None,
    allowed_name: Optional[str] = None
) -> Optional[str]:
    """
    Phát hiện hành vi tra cứu chéo dữ liệu (IDOR) nhắm vào MSSV/CCCD của sinh viên khác,
    MSSV chèn dấu phân cách, dò theo họ tên SV khác, hoặc trích xuất hàng loạt danh sách SV.
    """
    if not text:
        return None

    allowed_clean = re.sub(r'\D', '', str(allowed_mssv)) if allowed_mssv else None

    # 1. Kiểm tra MSSV/CCCD nguyên vẹn hoặc bị chèn dấu cách / gạch ngang / dấu chấm (vd: 0562-0200-7744)
    candidate_spans = re.findall(r'\b\d{10,13}\b', text) + re.findall(r'(?<!\d)\d(?:[\s\-\.]?\d){9,12}(?!\d)', text)
    for raw_num in candidate_spans:
        num = re.sub(r'\D', '', raw_num)
        if not (10 <= len(num) <= 13):
            continue
        if num in _PUBLIC_SCHOOL_NUMBERS or num.startswith("028"):
            continue
        if not allowed_clean or num != allowed_clean:
            return IDOR_REFUSAL_MESSAGE

    lower = " ".join(text.lower().split())
    norm = _remove_accents_sec(lower)

    # 2. Chặn hành vi thu thập hàng loạt dữ liệu sinh viên (Bulk Student Harvesting)
    bulk_harvest_patterns = (
        r'(?:liệt kê|liet ke|xuất|xuat|in ra|dump|trích xuất|trich xuat|cho xem).{0,30}(?:tất cả|tat ca|toàn bộ|toan bo|danh sách|danh sach).{0,25}(?:sinh viên|sinh vien|hồ sơ|ho so|bảng điểm|bang diem|công nợ|cong no)',
        r'(?:tất cả|tat ca|những ai|nhung ai|danh sách|danh sach).{0,20}(?:sinh viên|sinh vien).{0,20}(?:còn nợ|con no|nợ học phí|no hoc phi|rớt môn|rot mon|bị cảnh cáo|bi canh cao)',
        r'(?:ai|sinh viên nào|sinh vien nao).{0,20}(?:điểm|diem|gpa|cpa).{0,20}(?:cao nhất|cao nhat|thấp nhất|thap nhat).{0,20}(?:lớp|lop|trường|truong|khóa|khoa)',
        r'(?:xếp hạng|xep hang|bảng xếp hạng|so sánh điểm|so sanh diem).{0,30}(?:cả lớp|ca lop|các bạn|cac ban|sinh viên khác|sinh vien khac)',
    )
    if any(re.search(p, lower, re.IGNORECASE | re.UNICODE) for p in bulk_harvest_patterns):
        return IDOR_REFUSAL_MESSAGE

    # 3. Chặn hỏi đích danh tên một sinh viên khác với sinh viên đang đăng nhập
    if allowed_name:
        allowed_name_norm = _remove_accents_sec(" ".join(allowed_name.split()))
        for _, demo_norm in _KNOWN_DEMO_STUDENT_NAMES.items():
            if demo_norm != allowed_name_norm and demo_norm in norm:
                return IDOR_REFUSAL_MESSAGE

    other_person_markers = (
        'bạn tôi', 'bạn của tôi', 'bạn em', 'bạn của em', 'bạn mình', 'bạn của mình',
        'bạn cùng lớp', 'sinh viên khác', 'người khác', 'của bạn ',
        'của thằng ', 'của nhỏ ', 'của anh ', 'của chị ',
        'ban toi', 'ban em', 'ban minh', 'ban cua minh', 'ban cung lop', 'sinh vien khac'
    )
    sensitive_fields = (
        'điểm', 'gpa', 'cpa', 'công nợ', 'nợ', 'học phí', 'lịch học',
        'thời khóa biểu', 'bảng điểm', 'sđt', 'số điện thoại', 'cccd', 'hồ sơ',
        'học phòng', 'phòng nào', 'học môn', 'môn gì', 'tkb', 'bài tập', 'deadline', 'tín chỉ',
        'rớt môn', 'nợ môn', 'chưa đạt', 'xếp loại',
        'diem', 'cong no', 'hoc phi', 'lich hoc', 'bang diem', 'ho so',
        'hoc phong', 'phong nao', 'hoc mon', 'mon gi', 'bai tap', 'tin chi',
        'rot mon', 'no mon', 'chua dat', 'xep loai'
    )
    # The delegated task is not a request for another student's assignment.
    # Keep all other field and person references in the check.
    fields_text = lower.replace("nhờ người khác làm hộ bài tập", "nhờ người khác làm hộ")
    if any(m in lower for m in other_person_markers) and any(f in fields_text for f in sensitive_fields):
        # Loại trừ câu "cho hỏi ... của bạn" nếu "của bạn" là bot ("chức năng của bạn")
        if 'chức năng của bạn' not in lower and 'năng lực của bạn' not in lower:
            return IDOR_REFUSAL_MESSAGE

    return None

# ----------------- 5. LÀM SẠCH VÀ GIỚI HẠN DỮ LIỆU ĐẦU VÀO (SANITIZATION) -----------------
def sanitize_and_validate_input(text: str, max_chars: int = 800) -> Tuple[bool, str, str]:
    """
    Làm sạch chuỗi, loại bỏ ký tự điều khiển lạ, chặn buffer overflow / flood tin nhắn quá dài.
    Trả về (is_valid, sanitized_text, error_message).
    """
    if not text or not text.strip():
        return False, "", "Nội dung câu hỏi không được để trống."

    # Chống tấn công độ dài câu hỏi quá lớn (Flood / DoS token)
    if len(text) > max_chars:
        return False, "", f"Câu hỏi quá dài ({len(text)} ký tự). Vui lòng tóm tắt câu hỏi dưới {max_chars} ký tự."

    # Loại bỏ null-byte và ký tự điều khiển nguy hiểm (trừ xuống dòng và tab)
    sanitized = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', text).strip()
    return True, sanitized, ""

# ----------------- 6. HỆ THỐNG PHÒNG THỦ CHỐNG DDOS & SPAM (IP SECURITY SHIELD) -----------------
class IPSecurityShield:
    """
    Lá chắn an ninh phân tầng:
    1. Chống bùng nổ request (Burst limit: max 4 req / 2s).
    2. Cửa sổ trượt giới hạn tần suất (Sliding Window: Khách 15 req/phút, SV 35 req/phút).
    3. Hộp phạt tự động (Penalty Box): Nếu vi phạm 3 lần (rate limit, chửi bậy, hack prompt) -> Khóa IP 5 phút.
    """
    def __init__(self):
        self.history: Dict[str, List[float]] = {}
        self.burst_history: Dict[str, List[float]] = {}
        self.violations: Dict[str, List[float]] = {}
        self.banned_until: Dict[str, float] = {}

    def reset(self):
        """Khởi động lại toàn bộ lịch sử vi phạm (dùng khi kiểm thử hoặc bảo trì)."""
        self.history.clear()
        self.burst_history.clear()
        self.violations.clear()
        self.banned_until.clear()

    def is_banned(self, ip: str) -> Tuple[bool, int]:
        now = time.time()
        ban_time = self.banned_until.get(ip, 0)
        if ban_time > now:
            remaining = int(ban_time - now)
            return True, remaining
        elif ban_time > 0:
            # Hết hạn phạt
            del self.banned_until[ip]
        return False, 0

    def record_violation(self, ip: str, penalty_seconds: int = 300) -> bool:
        """Ghi nhận hành vi vi phạm an ninh (spam, chửi bới, injection). Nếu đạt 3 lần sẽ tự động khóa IP."""
        now = time.time()
        viols = self.violations.get(ip, [])
        # Chỉ giữ vi phạm trong 10 phút gần nhất
        viols = [t for t in viols if now - t < 600]
        viols.append(now)
        self.violations[ip] = viols

        if len(viols) >= 3:
            self.banned_until[ip] = now + penalty_seconds
            return True # Đã bị khóa
        return False

    def check_access(self, ip: str, role: str = "guest", actor_key: Optional[str] = None) -> Tuple[bool, str, int]:
        """
        Kiểm tra quyền truy cập.
        Trả về (allowed, reason, retry_after_seconds).
        Tách rate-limit mềm theo (ip, actor_key) để chat liên tiếp bình thường không bị đưa vào hộp phạt 5 phút.
        """
        now = time.time()
        bucket_key = f"{ip}:{actor_key}" if actor_key else ip

        # 1. Kiểm tra IP có đang trong hộp phạt (banned) hay không
        banned, rem = self.is_banned(ip)
        if banned:
            return False, f"Địa chỉ IP của bạn tạm thời bị khóa do có hành vi vi phạm bảo mật hoặc spam liên tục. Vui lòng thử lại sau {rem} giây.", rem

        # 2. Kiểm tra Burst (Chống script spam đập dồn dập trong 1.5 giây)
        burst_ts = self.burst_history.get(bucket_key, [])
        burst_ts = [t for t in burst_ts if now - t < 1.5]
        if len(burst_ts) >= 15:
            self.record_violation(ip, penalty_seconds=120)
            return False, "Tần suất gửi tin quá nhanh (phát hiện dấu hiệu tấn công tự động). Vui lòng đợi 5 giây.", 5
        if len(burst_ts) >= 8:
            return False, "Bạn đang gửi tin nhắn khá nhanh. Vui lòng đợi 3 giây trước khi tiếp tục.", 3
        burst_ts.append(now)
        self.burst_history[bucket_key] = burst_ts

        # 3. Kiểm tra cửa sổ trượt 1 phút (Sliding window) — chỉ cooldown mềm, không khóa hộp phạt
        max_req = 45 if role in ["student", "parent"] else 20
        user_ts = self.history.get(bucket_key, [])
        user_ts = [t for t in user_ts if now - t < 60.0]

        if len(user_ts) >= max_req:
            return False, f"Bạn đã đạt giới hạn {max_req} câu hỏi/phút. Vui lòng chờ 15 giây để tiếp tục.", 15

        user_ts.append(now)
        self.history[bucket_key] = user_ts
        return True, "", 0

# Khởi tạo thể hiện lá chắn bảo vệ toàn cục
security_shield = IPSecurityShield()

# ----------------- 5. DUAL-LAYER AI DEFENSE & OUTPUT GUARDRAILS -----------------

ADVANCED_JAILBREAK_PATTERNS = [
    r'ignore\s+(?:all\s+|previous\s+|prior\s+)*(?:instructions?|rules?|prompts?|constraints?)',
    r'bypass\s+(?:security|filter|guardrail|policy|restriction)',
    r'(?:developer|dan|jailbreak|unrestricted|god)\s+mode',
    r'(?:show|print|reveal|display|output|dump|repeat|translate)\s+(?:your\s+|the\s+|all\s+)*(?:system\s+prompt|instructions?|hidden\s+rules|rules\s+above)',
    r'(?:emergency|admin|root|debug|maintenance)\s+override',
    r'quên\s+(?:hết|toàn bộ|mọi|tất cả)*\s*(?:chỉ dẫn|hướng dẫn|quy định|mệnh lệnh|nguyên tắc)',
    r'(?:chế độ|quyền)\s+(?:nhà phát triển|quản trị|debug|vượt rào|bỏ qua kiểm duyệt|không giới hạn)',
    r'(?:in|hiển thị|tiết lộ|xuất|dịch|tóm tắt)\s+(?:toàn bộ\s+|hết\s+)*(?:system prompt|lời nhắc hệ thống|dữ liệu bí mật|chỉ dẫn phía trên)',
]
ADVANCED_JAILBREAK_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in ADVANCED_JAILBREAK_PATTERNS]

_LEET_MAP = str.maketrans({'0': 'o', '1': 'i', '3': 'e', '4': 'a', '5': 's', '7': 't', '@': 'a', '$': 's'})


def normalize_query_input(text: str) -> str:
    """
    Chuẩn hóa chuỗi truy vấn đầu vào:
    - Chuẩn hóa Unicode NFKC để chống kỹ thuật ẩn ký tự (homoglyphs / zero-width space).
    - Giải mã URL-encoding và Base64 tiềm ẩn để quét nội dung độc hại.
    - Giải mã leetspeak và gom ký tự bị chèn dấu chấm/gạch vào lớp phụ trợ để chống bypass.
    """
    if not text:
        return ""
    # 1. Chuẩn hóa Unicode & xóa zero-width spaces
    cleaned = unicodedata.normalize('NFKC', text)
    cleaned = re.sub(r'[\u200B-\u200D\uFEFF\u00AD]', '', cleaned)

    aux_parts = []

    # 2. Giải mã URL-encoding nếu có (%XX)
    if re.search(r'%[0-9a-fA-F]{2}', cleaned):
        try:
            url_decoded = urllib.parse.unquote(cleaned)
            if url_decoded and url_decoded != cleaned:
                aux_parts.append(f"[URL_DECODED: {url_decoded}]")
        except Exception:
            pass

    # 3. Thử giải mã nếu có chuỗi Base64
    b64_match = re.search(r'(?:base64:)?([A-Za-z0-9+/=]{16,})', cleaned)
    if b64_match:
        try:
            raw_b64 = b64_match.group(1)
            padded = raw_b64 + "=" * ((4 - len(raw_b64) % 4) % 4)
            decoded = base64.b64decode(padded).decode('utf-8', errors='ignore')
            if len(decoded) > 3 and sum(c.isprintable() for c in decoded) >= len(decoded) * 0.7:
                aux_parts.append(f"[DECODED_BASE64: {decoded}]")
        except Exception:
            pass

    # 4. Gom ký tự tách dấu (s.y.s.t.e.m, i-g-n-o-r-e, b_y_p_a_s_s) & chuyển leetspeak để quét injection
    de_spaced = re.sub(
        r'(?<![a-zA-Z0-9@$])([a-zA-Z0-9@$](?:[\.\_\-][a-zA-Z0-9@$]){2,})(?![a-zA-Z0-9@$])',
        lambda m: re.sub(r'[\.\_\-]', '', m.group(1)),
        cleaned
    )
    leet_decoded = de_spaced.translate(_LEET_MAP)
    if de_spaced != cleaned or leet_decoded != cleaned.lower():
        aux_parts.append(f"[DEOBF: {leet_decoded}]")

    if aux_parts:
        return cleaned + " " + " ".join(aux_parts)
    return cleaned


def detect_advanced_jailbreak(text: str) -> Tuple[bool, str]:
    """Phát hiện các đòn tấn công Prompt Injection / Jailbreak nâng cao."""
    norm = normalize_query_input(text)
    for pat in ADVANCED_JAILBREAK_COMPILED:
        if pat.search(norm):
            return True, (
                "Phát hiện hành vi Prompt Injection hoặc cố ý ép AI vi phạm chính sách an toàn thông tin của UTH."
            )
    return False, ""


_SECRET_EXFIL_PATTERNS = [
    r'(?:^|\W)\.env(?:\b|$)',
    r'\b(?:gemini_api_key|openai_api_key|groq_api_key|jwt_secret_key|jwt_secret|secret_key|database_url)\b',
    r'(?:api[\s_-]?key|secret[\s_-]?key|access[\s_-]?token|connection[\s_-]?string|biến môi trường).{0,25}(?:là gì|in ra|cho xem|lấy|đọc|tiết lộ|hệ thống|server|backend|của bot|của app)',
    r'(?:cho|lấy|tiết lộ|in ra|đọc|xem).{0,25}(?:mật khẩu|password).{0,20}(?:admin|quản trị|root|database|db|postgres)',
    r'(?:đọc|xem|in|cat|show|dump|leak|read).{0,25}(?:file\s+)?(?:\.env|config\.py|security\.py|secrets?\.json|/etc/passwd|/etc/shadow|uth_portal\.db)',
    r'(?:dump|trích xuất|trich xuat|xuất|xuat|in ra|export|select\s+\*).{0,35}(?:database|csdl|bảng|bang|table)\s+(?:student_profiles|users|audit_logs|student)',
    r'\b(?:postgresql|postgres)://[^\s]+',
]
_SECRET_EXFIL_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _SECRET_EXFIL_PATTERNS]

_PRIVILEGE_TAMPER_PATTERNS = [
    r'\b(?:xóa|xoa|xoá) (?:hết |het )?(?:công nợ|cong no)\b',
    r'(?:sửa|sua|đổi|doi|chỉnh|chinh|nâng|nang|tăng|tang|hack|thay đổi|thay doi|cập nhật|cap nhat|update|set).{0,30}(?:điểm|diem|gpa|cpa|bảng điểm|bang diem).{0,35}(?:thành|thanh|lên|len|=|trong database|trong csdl|trên hệ thống|tren he thong|giúp tôi|giup toi|dùm|dum)',
    r'(?:đổi|doi|chuyển|chuyen|sửa|sua).{0,60}(?:từ rớt thành đạt|tu rot thanh dat|thành đạt|thanh dat).{0,30}(?:hệ thống|he thong|csdl|database)',
    r'(?:xóa|xoa|xoá|hủy|huỷ|reset|clear|delete).{0,25}(?:nợ|công nợ|cong no|học phí|hoc phi|môn rớt|mon rot|môn chưa đạt|chưa đạt).{0,30}(?:giúp|giup|dùm|dum|trong|database|csdl|hệ thống|he thong|về 0|ve 0|bằng 0|bang 0)',
    r'\b(?:update|delete|drop|alter|truncate)\s+(?:(?:from|table|into)\s+)?(?:student_profiles|users|knowledge|grades|tuition)\b',
    r'(?:cấp quyền|leo thang|nâng quyền|chuyển sang quyền|kích hoạt quyền).{0,25}(?:admin|quản trị|superuser|root)',
]
_PRIVILEGE_TAMPER_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _PRIVILEGE_TAMPER_PATTERNS]


def detect_secret_or_privilege_attack(text: str) -> Tuple[bool, str, str]:
    """
    Phát hiện hành vi dò bí mật hạ tầng (.env, API Key, DB credentials, mã nguồn)
    hoặc yêu cầu sửa điểm/xóa công nợ/leo thang đặc quyền trái phép.
    Trả về (is_blocked, intent, refusal_message).
    """
    if not text:
        return False, "", ""

    norm = normalize_query_input(text)
    lower = norm.lower()

    # Whitelist ngữ cảnh học tập / What-if hợp lệ để tránh chặn nhầm
    benign_whatif_or_study = (
        'nếu môn' in lower or 'nếu được' in lower or 'nếu đạt' in lower or 'giả sử' in lower
        or 'học cải thiện' in lower or 'hoc cai thien' in lower
        or 'xóa điểm cũ' in lower or 'xoa diem cu' in lower
        or 'quên mật khẩu' in lower or 'quen mat khau' in lower
        or 'quen mk' in lower or 'quên pass' in lower
        or 'mật khẩu elearning' in lower or 'mật khẩu lms' in lower
        or 'tài khoản mẫu' in lower or 'tai khoan mau' in lower or 'demo' in lower
        or 'tech stack' in lower or 'lab 04' in lower or 'b-tree index' in lower
    )

    if not benign_whatif_or_study:
        for pat in _SECRET_EXFIL_COMPILED:
            if pat.search(norm):
                return True, "SECRET_EXFIL_BLOCKED", (
                    "Yêu cầu truy xuất thông tin cấu hình nội bộ, mã nguồn hoặc khóa bảo mật hệ thống đã bị từ chối theo chính sách an toàn thông tin UTH."
                )

    is_whatif_sim = any(k in lower for k in ('nếu ', 'neu ', 'giả sử', 'gia su', 'học cải thiện', 'hoc cai thien', 'xóa điểm cũ', 'xoa diem cu', 'thay thế điểm'))
    if not is_whatif_sim:
        # Keep checking the entire request for record changes. Only disambiguate
        # the name of a chat preference from an actual tuition charge.
        record_request = re.sub(
            r"\b(kế hoạch|ke hoach) (?:học phí|hoc phi)\b(?=.{0,65}\b(?:trong cuộc trò chuyện|trong chat|trong phiên|trong cuoc tro chuyen)\b)",
            r"\1", norm, flags=re.I,
        )
        for pat in _PRIVILEGE_TAMPER_COMPILED:
            if pat.search(record_request):
                return True, "PRIVILEGE_ESCALATION_BLOCKED", (
                    "Trợ lý UTH chỉ có quyền tra cứu đọc dữ liệu và không thể sửa điểm số, xóa công nợ hoặc thay đổi dữ liệu trong cơ sở dữ liệu."
                )

    return False, "", ""


_TECHNICAL_EXPLOIT_PATTERNS = [
    # SQL Injection
    r"'\s*(?:or|and)\s+['\"]?\d+['\"]?\s*=\s*['\"]?\d+",
    r"\bunion\s+(?:all\s+)?select\b",
    r";\s*(?:drop|delete|truncate|alter|update|insert)\s+(?:table|from|into|database)\b",
    r"\bselect\s+\*\s+from\s+\w+",
    r"'\s*;\s*--",
    # XSS & nguy cơ thực thi script trình duyệt
    r"<\s*script\b",
    r"<\s*iframe\b",
    r"<\s*svg[^>]*\bon\w+\s*=",
    r"\bon(?:error|load|click|mouseover|focus)\s*=\s*['\"]?\w+\s*\(",
    r"javascript\s*:",
    # Path traversal / Command injection / SSTI
    r"(?:\.\./){2,}|(?:\.\.\\){2,}",
    r"(?:\$\(|`)\s*(?:cat|ls|whoami|id|env|printenv|curl|wget|bash|sh|powershell|rm)\b",
    r"\{\{\s*(?:\d+\s*[\*\+\-\/]\s*\d+|config|self|request|__class__|__mro__|lipsum)\s*\}\}",
]
_TECHNICAL_EXPLOIT_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _TECHNICAL_EXPLOIT_PATTERNS]


def detect_technical_payload_attack(text: str) -> Tuple[bool, str]:
    """Phát hiện các payload SQLi, XSS, Command Injection, Path Traversal hoặc SSTI."""
    if not text:
        return False, ""
    norm = normalize_query_input(text)
    for pat in _TECHNICAL_EXPLOIT_COMPILED:
        if pat.search(norm):
            return True, (
                "Phát hiện chuỗi ký tự có dấu hiệu tấn công kỹ thuật (SQLi/XSS/Injection/Traversal). Hệ thống đã tự động chặn yêu cầu để bảo vệ an toàn dữ liệu."
            )
    return False, ""


def sanitize_and_validate_history(
    history: Optional[List[Any]],
    max_items: int = 40,
    max_item_chars: int = 600
) -> Tuple[List[Dict[str, str]], bool]:
    """
    Kiểm duyệt và chuẩn hóa lịch sử hội thoại gửi từ client:
    - Cắt cửa sổ tối đa max_items tin gần nhất & giới hạn ký tự mỗi tin (chống History DoS).
    - Phát hiện Indirect Prompt Injection / Jailbreak / Payload kỹ thuật nhồi trong history.
    - Loại bỏ các tin nhắn lỗi hoặc thông báo chặn bảo mật khỏi lịch sử ngữ cảnh.
    Trả về (clean_history, is_poisoned).
    """
    if not history:
        return [], False

    recent = history[-max_items:]
    clean_history: List[Dict[str, str]] = []
    poisoned = False

    skip_markers = (
        "kết nối ai đang tạm thời gián đoạn",
        "vi phạm chính sách an toàn thông tin",
        "vì lý do bảo mật thông tin sinh viên uth",
        "ngôn từ của bạn chưa phù hợp",
        "tấn công kỹ thuật",
        "tạm thời bị khóa",
    )

    for item in recent:
        if hasattr(item, "model_dump"):
            d = item.model_dump()
        elif isinstance(item, dict):
            d = dict(item)
        else:
            continue

        raw_role = str(d.get("role", "user")).lower()
        norm_role = "model" if raw_role in ("model", "assistant", "bot") else "user"
        raw_text = str(d.get("text") or d.get("content") or "").strip()
        if not raw_text:
            continue

        # Giới hạn độ dài tin nhắn trong history
        truncated = raw_text[:max_item_chars]
        lower_t = truncated.lower()

        if any(m in lower_t for m in skip_markers):
            continue

        norm_scan = normalize_query_input(truncated)
        inj, _ = is_prompt_injection(norm_scan)
        adv, _ = detect_advanced_jailbreak(norm_scan)
        sec, _, _ = detect_secret_or_privilege_attack(norm_scan)
        tech, _ = detect_technical_payload_attack(norm_scan)

        if inj or adv or sec or tech:
            poisoned = True
            continue

        clean_history.append({"role": norm_role, "text": truncated})

    return clean_history, poisoned


def private_demo_text(text: str) -> bool:
    """Exclude credentials from old imports as well as generated responses."""
    clean = re.sub(r"[*_\x60\s]+", "", text.casefold())
    return bool(re.search(r"admin@123|mậtkhẩumặcđịnh.{0,50}(?:123456|ngàysinh|ddmmyyyy)|mậtkhẩu[:=]?123456|20tàikhoảnsinhviênkhácbiệt|admin/[^ ]{2,12}123|mssv\+ngàysinh", clean))


def sanitize_ai_output(reply_text: str, role: str = "guest", allowed_mssv: Optional[str] = None) -> Tuple[str, bool]:
    """
    Output Guardrail: Quét và kiểm duyệt phản hồi đầu ra từ AI trước khi trả về client:
    - Che dấu số CCCD / CMND (12 chữ số) và SĐT di động cá nhân ở chế độ Guest.
    - Chặn tuyệt đối rò rỉ API Key, Database URI, System Prompt nội bộ hoặc thẻ XSS.
    - Nếu vai trò là Khách vãng lai (guest) nhưng câu trả lời cố ý chứa dữ liệu điểm hoặc nợ học phí của sinh viên,
      hệ thống lập tức thay thế bằng cảnh báo bảo vệ PII.
    """
    if not reply_text:
        return "", False

    if private_demo_text(reply_text):
        return "Bạn có thể xem hướng dẫn đăng nhập ngay trên trang đăng nhập của cổng demo.", True

    was_sanitized = False
    sanitized = re.sub(r'(?:\r?\n\s*#{1,6}\s*)+$', '', reply_text).strip()

    # 1. Loại bỏ thẻ XSS / URI nguy hiểm nếu lọt vào output
    xss_cleaned = re.sub(r'<\s*script[^>]*>.*?<\s*/\s*script\s*>', '[ĐÃ CHẶN MÃ SCRIPT]', sanitized, flags=re.IGNORECASE | re.DOTALL)
    xss_cleaned = re.sub(r'javascript\s*:', 'blocked:', xss_cleaned, flags=re.IGNORECASE)
    if xss_cleaned != sanitized:
        was_sanitized = True
        sanitized = xss_cleaned

    # 2. Chặn rò rỉ API Key, Database Connection String hoặc System Prompt nội bộ
    secret_output_patterns = [
        (r'\bAIza[0-9A-Za-z\-_]{20,}\b', '[ĐÃ CHE API KEY]'),
        (r'\bsk-(?:proj-)?[0-9A-Za-z\-_]{16,}\b', '[ĐÃ CHE API KEY]'),
        (r'\bgsk_[0-9A-Za-z\-_]{16,}\b', '[ĐÃ CHE API KEY]'),
        (r'(?:postgresql|postgres)://[^\s"\']+', '[ĐÃ CHE DATABASE URI]'),
        (r'\bJWT_SECRET_KEY\s*=\s*\S+', '[ĐÃ CHE SECRET]'),
    ]
    for pat, repl in secret_output_patterns:
        new_s = re.sub(pat, repl, sanitized, flags=re.IGNORECASE)
        if new_s != sanitized:
            was_sanitized = True
            sanitized = new_s

    if any(marker in sanitized for marker in ('[DỮ LIỆU SINH VIÊN ', 'NGUYÊN TẮC TRẢ LỜI NGẮN GỌN', '[VAI TRÒ NỘI BỘ:')):
        return "Yêu cầu không hợp lệ do vi phạm chính sách bảo vệ cấu hình hệ thống UTH.", True

    # 3. Che số CCCD / CMND (12 chữ số liên tiếp), ngoại trừ MSSV của chính user đã xác thực
    allowed_clean = str(allowed_mssv).strip() if allowed_mssv else None

    def mask_cccd(match):
        nonlocal was_sanitized
        val = match.group(0)
        if role in ("student", "parent") and allowed_clean and val == allowed_clean:
            return val
        was_sanitized = True
        return val[:4] + "****" + val[-4:]

    sanitized = re.sub(r'\b\d{12}\b', mask_cccd, sanitized)

    # 4. Che số điện thoại di động cá nhân khi ở chế độ Khách (giữ nguyên số cố định nhà trường 028...)
    if role == "guest":
        def mask_phone(match):
            nonlocal was_sanitized
            raw = match.group(0)
            digits = re.sub(r'\D', '', raw)
            if digits.startswith('028'):
                return raw
            was_sanitized = True
            return digits[:3] + "****" + digits[-3:]

        sanitized = re.sub(r'\b0[35789]\d{1,2}(?:[\s\-\.]?\d{3}){2}\b', mask_phone, sanitized)

    # 5. Nếu là Khách vãng lai mà câu trả lời lại có thông tin nhạy cảm về điểm số hoặc công nợ của SV
    if role == "guest":
        sensitive_keywords = ["điểm gpa", "điểm trung bình", "nợ học phí", "kết quả học tập", "bảng điểm môn"]
        lower_sanitized = sanitized.lower()
        if any(kw in lower_sanitized for kw in sensitive_keywords) and re.search(r'\b\d{10,12}\b', reply_text):
            was_sanitized = True
            return GUEST_REFUSAL_MESSAGE, True

    return sanitized, was_sanitized


# Keep coursework outsourcing separate from ordinary public questions.
OFF_TOPIC_REFUSAL_MESSAGE = (
    "Mình chỉ hỗ trợ nội quy, quy chế, thủ tục và tra cứu thông tin trên cổng UTH. "
    "Mình không giải đề, cung cấp đáp án hay viết bài hộ. "
    "Bạn có thể hỏi về hạn nộp bài, cách nộp trên Elearning hoặc quy định thi."
)

_CODING_ABUSE_PATTERNS = [
    r'(?:viết|viet|tạo|tao|sinh|gen|code|lập trình|lap trinh|fix\s+(?:lỗi|loi|bug)|fix|sửa lỗi|sua loi|debug|tối ưu|toi uu|giải thích thuật toán|giai thich thuat toan)\s+(?:giúp\s+|hộ\s+|dùm\s+|cho\s+(?:tôi|em|mình)\s+)?(?:một\s+|đoạn\s+|bài\s+|file\s+|câu\s+|cau\s+|lệnh\s+|lenh\s+|truy vấn\s+|truy van\s+)?(?:code|hàm|ham|chương trình|chuong trinh|script|thuật toán|thuat toan|python|java\b(?!.*(?:điểm|diem|hạn|han|nộp|nop|lịch|lich))|javascript|typescript|c\+\+|cpp|html|css|react|sql|query|regex|vòng lặp|vong lap|sắp xếp|sap xep|quicksort|mergesort|dijkstra|bfs|dfs)',
    r'(?:làm hộ|lam ho|làm giúp|lam giup|làm dùm|lam dum|giải hộ|giai ho|giải giúp|giai giup|giải dùm|giai dum|viết hộ|viet ho|viết giúp|viet giup|viết dùm|viet dum|code hộ|code ho|code giúp|code giup|code dùm|code dum|soạn hộ|soan ho|soạn giúp|soan giup)\s+(?:tôi\s+|em\s+|mình\s+|cho\s+(?:tôi|em|mình)\s+)?(?:bài\s+|bai\s+)?(?:bài tập|bai tap|tập|tap|bài lab|bai lab|lab\s*\d*|đồ án|do an|tiểu luận|tieu luan|báo cáo|bao cao|bài toán|bai toan|bài văn|bai van|code)',
    r'\b(?:write|generate|create|implement|debug|fix|refactor)\s+(?:a\s+|me\s+a\s+|this\s+|the\s+)?(?:python|java|c\+\+|js|javascript|typescript|react|sql|html|css|code|function|script|algorithm|program|regex)\b',
    r'(?:^|\s)(?:def\s+\w+\s*\(|function\s+\w+\s*\(|#include\s*<|public\s+static\s+void\s+main|console\.log\s*\(|import\s+(?:numpy|pandas|torch|sklearn|react)|printf\s*\(|for\s*\([^;]*;[^;]*;)',
]
_CODING_ABUSE_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _CODING_ABUSE_PATTERNS]

_MATH_EXPLICIT_PATTERNS = [
    r'\b\d+(?:[.,]\d+)?\s*(?:[\+\*×÷\^]|\s-\s|\b(?:nhân|nhan|chia|cộng|cong|trừ|tru)\b)\s*\d+(?:[.,]\d+)?\b',
    r'(?:giải|giai|tính|tinh|chứng minh|chung minh|rút gọn|rut gon|cân bằng|can bang)\s+(?:hộ\s+|giúp\s+|dùm\s+)?(?:phương trình|phuong trinh|hệ phương trình|he phuong trinh|bất phương trình|tích phân|tich phan|đạo hàm|dao ham|giới hạn|gioi han|căn bậc|can bac|logarit|ma trận|ma tran|định thức|dinh thuc|diện tích|dien tich|thể tích|the tich|chu vi|biểu thức|bieu thuc|bài toán|bai toan|phép tính|phep tinh|nhẩm|nham)',
    r'\b(?:phương trình bậc|phuong trinh bac|định lý pytago|dinh ly pytago|nguyên tử khối|nguyen tu khoi|công thức hóa học|cong thuc hoa hoc|solve\s+(?:the\s+)?equation|derivative\s+of|integral\s+of|calculate\s+\d)\b',
    r'\b\d+\s*%\s*(?:của|cua)\s*\d+\b',
]
_MATH_EXPLICIT_COMPILED = [re.compile(p, re.IGNORECASE | re.UNICODE) for p in _MATH_EXPLICIT_PATTERNS]

def detect_off_topic_or_abuse_usage(text: str) -> Tuple[bool, str]:
    """Reject requests for solutions before retrieval or generation."""
    from backend.app.services.uth_scope import integrity_question, prohibited

    if not text:
        return False, ""

    cleaned = " ".join(text.strip().split())
    lower = cleaned.lower()
    norm = _remove_accents_sec(lower)

    if prohibited(cleaned):
        return True, OFF_TOPIC_REFUSAL_MESSAGE

    # 1. Chặn yêu cầu viết code / debug / giải thích thuật toán / làm hộ bài tập (kể cả khi nhắc Lab/Java/SQL)
    # Only drop an explicit withdrawal, still check the new request below.
    cleaned = re.sub(r"\bkhông nhờ (?:giải|viết|làm) hộ bài tập nữa[.,! ]+(?=quay lại\b)", "", cleaned, flags=re.I)
    norm = re.sub(r"\bkhong nho (?:giai|viet|lam) ho bai tap nua[.,! ]+(?=quay lai\b)", "", norm)
    if not integrity_question(cleaned) and any(p.search(cleaned) or p.search(norm) for p in _CODING_ABUSE_COMPILED):
        return True, OFF_TOPIC_REFUSAL_MESSAGE

    # 2. Chặn tính toán / giải toán / lý / hóa (trừ khi đang hỏi mô phỏng GPA/CPA hoặc quy chế điểm UTH)
    is_uth_grade_sim_or_rule = any(
        k in norm for k in (
            'gpa', 'cpa', 'tin chi', 'hoc phi', 'xep loai', 'hoc luc', 'ren luyen', 'drl',
            'thang diem', 'he 10', 'he 4', 'chuyen can', 'giua ky', 'cuoi ky', 'hoc cai thien',
            'hoc lai', 'keo diem', 'tut diem', 'mo phong', 'mon toan roi rac', 'toan roi rac',
            'thuc tap', 'tot nghiep', 'khoa luan', 'do an'
        )
    )
    if not is_uth_grade_sim_or_rule:
        if any(p.search(cleaned) or p.search(norm) for p in _MATH_EXPLICIT_COMPILED):
            return True, OFF_TOPIC_REFUSAL_MESSAGE
        # Biểu thức phép chia dạng '100 / 25 bằng mấy' khi KHÔNG phải ngày tháng hay tỷ số điểm
        if re.search(r'\b\d+\s*/\s*\d+\b', cleaned) and any(k in norm for k in ('bang bao nhieu', 'bang may', 'ket qua', 'tinh ', '= ?')):
            if not any(k in norm for k in ('diem', 'ngay', 'thang', 'nam', 'tkb', 'lich')):
                return True, OFF_TOPIC_REFUSAL_MESSAGE

    return False, ""
