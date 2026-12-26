"""Build a study brief from fixed topics and a time budget, never from profile text."""

import re
from dataclasses import dataclass

from backend.app.services.dialogue import norm, social

SUBJECTS = (
    (
        r"\bjava\b|huong doi tuong",
        "Java",
        "phân biệt lớp, đối tượng và kế thừa qua ví dụ đời thường",
    ),
    (
        r"\b(?:csdl|sql|postgresql)\b|co so du lieu",
        "Cơ sở dữ liệu",
        "hiểu quan hệ giữa các bảng qua ví dụ mượn sách",
    ),
    (
        "lap trinh web|react|thiet ke web",
        "Lập trình Web",
        "lần theo một yêu cầu từ giao diện đến máy chủ",
    ),
    ("cau truc du lieu|giai thuat", "Cấu trúc dữ liệu", "so sánh ngăn xếp và hàng đợi"),
    ("mang may tinh", "Mạng máy tính", "mô tả quá trình truy cập trang web"),
    ("tri tue nhan tao", "Trí tuệ nhân tạo", "phân biệt phân loại và hồi quy"),
    ("toan roi rac", "Toán rời rạc", "ôn mệnh đề và bảng chân trị"),
    ("tieng anh", "Tiếng Anh", "luyện từ vựng chủ động theo ngữ cảnh"),
    ("giai tich", "Giải tích", "hiểu ý nghĩa của đạo hàm qua tốc độ thay đổi"),
    ("xac suat", "Xác suất", "phân biệt biến cố độc lập và phụ thuộc"),
)
ADVICE = re.compile(
    r"\b(?:on thi|on tap|nen on|cach on|cach hoc|phuong phap hoc|ke hoach (?:tu )?hoc|"
    r"lich (?:tu hoc|on)|hoc sao cho|hoc the nao cho|hoc hieu qua|on mon|"
    r"mat goc|hoc lai tu dau|nen bat dau tu dau|hoc mai khong|de nho lau|"
    r"giup (?:minh|em|toi|chau) on|phan bo thoi gian|on nhu the nao|on the nao)\b"
)
FOLLOW = re.compile(
    r"^(?:neu |the |vay |con |chi |minh |em |doi |rut gon|ngan gon|cho (?:minh |em |toi )?(?:mot |1 |them )?vi du|lay (?:mot )?vi du|vi du|cu the|giai thich|don gian|de hieu|lam sao|noi |thu cach|co cach|tiep|\d+ (?:phut|gio))"
)
OTHER = re.compile(
    r"\b(?:lich thi|phong thi|ngay thi|lich hoc cua|thi ngay|hoc phi|bao hiem|gpa|cpa|"
    r"diem|tin chi|hoc bong|quy dinh|quy che|dang ky|han nop|chua nop|da nop|"
    r"ai day|phong nao|giang vien|cam thi|qua mon can|lam ho|giai ho|viet code|"
    r"tai khoan|thu vien|bao luu|cong no|hoc phan tien quyet|lich nghi|de thi that)\b"
)
TIME = re.compile(r"\b(\d{1,3}) (phut|gio|tieng)\b")
STYLE = (
    (
        r"vi du|cu the|minh hoa",
        "Dùng một tình huống cụ thể rồi đặt câu hỏi tự kiểm tra.",
    ),
    (r"ngan|rut gon|tom tat", "Tóm tắt trong hai câu dễ nhớ."),
    (
        r"mat goc|don gian|de hieu|tu dau",
        "Giải thích cho người mới, tránh thuật ngữ khó.",
    ),
    (
        r"cach khac|doi cach|khong hieu",
        "Đề xuất cách học khác bằng sơ đồ hoặc so sánh.",
    ),
    (
        r"kiem tra|do minh|tu luyen",
        "Đặt một câu hỏi tự kiểm tra, kèm gợi ý nhỏ mà chưa giải hộ.",
    ),
)
SYSTEM = (
    "Bạn là người hướng dẫn tự học bằng tiếng Việt. Viết lời khuyên thiết thực và tự nhiên cho một buổi ôn. "
    "Dùng một ví dụ đúng chủ đề, một việc có thể làm ngay và một cách tự kiểm tra. "
    "Viết 2 đến 4 câu, tối đa 70 từ. Bắt đầu thẳng bằng việc làm hoặc tình huống. Không mở đầu bằng 'Mình gợi ý', 'Mình sẽ' hoặc lời chào. "
    "Không dùng tiêu đề, không lặp lịch chia phút vì giao diện đã có. "
    "Không đưa ra quy định, điểm, lịch chính thức, thông tin trường, liên kết, mã nguồn hoặc làm bài hộ. "
    "Không suy đoán thông tin cá nhân. Chỉ viết phần gợi ý."
)


@dataclass(frozen=True)
class Brief:
    heading: str
    prompt: str
    fallback: str


def _topic(text):
    return next(
        (
            (title, goal)
            for pattern, title, goal in SUBJECTS
            if re.search(pattern, text)
        ),
        None,
    )


def _continuation(text):
    return FOLLOW.search(text) and (
        TIME.search(text) or _topic(text) or any(re.search(p, text) for p, _ in STYLE)
    )


def study_brief(query, history, role):
    q = norm(query)
    if OTHER.search(q):
        return None
    subject, budget = _topic(q), TIME.search(q)
    direct = ADVICE.search(q)
    if not direct and not _continuation(q):
        return None
    context = False
    for turn in reversed(history[-12:]):
        if turn["role"] != "user":
            continue
        prev = norm(turn["text"])
        if social(prev):
            continue
        if OTHER.search(prev) or not (ADVICE.search(prev) or _continuation(prev)):
            break
        if not subject and "mon " not in q:
            subject = _topic(prev)
        if not budget:
            budget = TIME.search(prev)
        if ADVICE.search(prev):
            context = True
            break
    if not direct and not context:
        return None
    minutes = int(budget[1]) * (1 if budget[2] == "phut" else 60) if budget else None
    if minutes is not None and not 1 <= minutes <= 480:
        return Brief(
            "",
            "",
            "Bạn có thể dành bao nhiêu phút cho một buổi ôn? Mình sẽ chia thành các phần ngắn.",
        )
    title, goal = subject or (
        "",
        "chọn một phần còn yếu, ôn chủ động và tự kiểm tra bằng tài liệu môn học",
    )
    heading = f"**{title}**" if title else ""
    if minutes and (direct or TIME.search(q)):
        first = minutes // 4
        duration = f"**{minutes} phút**"
        heading = f"{heading} · {duration}" if heading else duration
        if minutes >= 12:
            heading += f"\n{first} phút nhớ lại kiến thức, {minutes - 2 * first} phút thực hành và {first} phút tự kiểm tra."
    style = next(
        (msg for pattern, msg in STYLE if re.search(pattern, q)),
        "Đề xuất cách ôn khả thi, ngắn gọn.",
    )
    audience = (
        "Hướng dẫn phụ huynh cùng con tự học."
        if role == "parent"
        else "Xưng mình, gọi bạn."
    )
    brief = f"{audience} {style} Chủ đề: {title or 'tự học'}. Mục tiêu: {goal}."
    if context and not direct:
        brief += " Đây là câu hỏi nối tiếp. Trả lời đúng thay đổi vừa yêu cầu, không kể lại kế hoạch."
        if TIME.search(q):
            brief += " Thu hẹp phạm vi còn một bài tập nhỏ, nêu rõ phần nào có thể để buổi sau. Không nhắc lại định nghĩa."
        elif re.search(r"vi du|cu the|minh hoa", q):
            brief += " Minh họa bằng một tình huống ở thư viện, gắn từng khái niệm với đồ vật hoặc việc làm cụ thể."
        elif re.search(r"cach khac|doi cach", q):
            brief += " Chuyển sang cách học bằng cách tự tìm lỗi hoặc dạy lại cho bạn cùng lớp."
    if minutes:
        brief += f" Quỹ thời gian cho một buổi là {minutes} phút."
    fallback = f"Bạn thử {goal}. Sau đó đóng tài liệu, tự giải thích lại phần vừa học rồi đánh dấu chỗ còn vướng."
    if context and not direct and not TIME.search(q):
        fallback = f"Thử vẽ sơ đồ để {goal}. Mỗi nhánh chỉ ghi một ý, sau đó che một nhánh và tự điền lại."
    return Brief(heading, brief, fallback)


def safe_suggestion(text):
    return bool(
        text
        and len(text) <= 950
        and text.rstrip().endswith((".", "!", "?", "…", "!”", "?”", ".”"))
        and not re.search(
            r"https?://|www\.|@|\]\(|<|>|\d{7,}|\x60{3}|CHUA_DU_DU_LIEU|\b(?:UTH|GPA|CPA|MSSV|tín chỉ|học phí|"
            r"bắt buộc|quy định|phòng thi|lịch thi|đảm bảo|chắc chắn|mật khẩu|đăng nhập)\b|\d+\s*(?:phút|giờ|tiếng)\b",
            text,
            re.I,
        )
    )
