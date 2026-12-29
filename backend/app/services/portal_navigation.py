"""Resolve requests to open a portal view. Only trusted destinations can be offered."""
import re

from backend.app.services.everyday import clean

# Keep recommendations separate from mutations. Opening a view never submits anything.
VIEWS = {
    "grades": (r"bang diem|ket qua hoc tap|diem cac mon|gpa|cpa|xem diem|diem mon|diem tong ket|diem giua ky|diem cuoi ky",
               "Kết quả học tập", "Chọn học kỳ để xem điểm từng môn và điểm thành phần."),
    "full-schedule": (r"lich hoc|thoi khoa bieu|tkb|lich tuan",
                      "Thời khóa biểu", "Trên Cổng sinh viên, chọn tuần rồi bấm vào buổi học để xem phòng và giảng viên."),
    "elearning": (r"bai tap|nop bai|elearning|e learning|deadline|dao tao truc tuyen",
                  "Đào tạo trực tuyến", "Chọn môn và bài tập, kiểm tra hạn nộp trước khi gửi bài."),
    "debt": (r"cong no|no hoc phi|tien no", "Tra cứu công nợ", "Đối chiếu khoản phải đóng với số tiền đã nộp."),
    "payment": (r"thanh toan|hoc phi|dong tien|dong .*khoan .*online", "Thanh toán học phí", "Kiểm tra thông tin sinh viên và số tiền trước khi xác nhận."),
    "course-registration": (r"dang ky (?:hoc lai|hoc phan|mon|tin chi)|dkhp", "Đăng ký học phần", "Chọn học kỳ và lớp học phần, kiểm tra lịch trước khi đăng ký."),
    "curriculum": (r"chuong trinh khung|chuong trinh dao tao|ctk", "Chương trình khung", "Chọn học kỳ để xem các môn bắt buộc và tự chọn."),
    "card": (r"the (?:sinh vien|sv)|ma qr", "Thẻ sinh viên", "Xem thông tin trên thẻ điện tử của bạn."),
    "service": (r"ho tro truc tuyen|dich vu mot cua|giay xac nhan|phieu yeu cau", "Hỗ trợ trực tuyến", "Chọn loại yêu cầu, ghi rõ mục đích và lưu mã tiếp nhận sau khi gửi."),
    "notifications": (r"thong bao|su kien", "Thông báo", "Chọn tiêu đề để xem nội dung chi tiết."),
}


def action(target):
    _, label, tip = VIEWS[target]
    return {"type": "OPEN_MODAL" if target in {"card", "service"} else "OPEN_VIEW",
            "target": target, "label": label, "description": tip}


def destination(text):
    matches = [k for k, (pattern, _, _) in VIEWS.items() if re.search(r"\b(?:" + pattern + r")\b", text)]
    if "debt" in matches and "payment" in matches and "thanh toan" not in text:
        matches.remove("payment")
    if len(matches) == 1:
        return matches[0]


def guide(query, history):
    q = clean(query)
    if re.search(r"\b(?:lich su|bien lai|cap nhat|doi anh|mat the|cap lai|khong can|dung mo|khong mo|chua mo|neu|bao nhieu|may gio|thu may|quy dinh|dieu kien|loi|bi khoa|mo (?:them )?lop)\b", q):
        return None
    direct = re.search(r"\b(?:mo|dan (?:minh|toi|em)|dua (?:minh|toi|em)|vao dau|(?:bam|vao|chon) (?:vao )?(?:muc|cho) nao|bam (?:vao )?dau|chuyen (?:sang|den)|truy cap|chi (?:minh|toi|em) cach|huong dan|xem o dau)\b", q)
    if not direct and not re.search(r"\b(?:xem|tim|nop bai|dang ky)\b.*\bo dau\b", q):
        return None
    target = destination(q)
    if not target and re.fullmatch(r"(?:vay |the )?(?:mo|dan|dua|chuyen|bam)(?: (?:giup|minh|toi|em|vao|qua|sang|trang|muc|do|day|luon|ra|o|dau|cai|di|nhe|voi|thi|len))*", q):
        previous = next((m["text"] for m in reversed(history) if m["role"] == "user"), "")
        target = destination(clean(previous))
    if target:
        card = action(target)
        return f"Bạn bấm **Mở ngay** để vào **{card['label']}**. {card['description']}", card
