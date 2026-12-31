"""Simulated awards for allowlisted demo accounts only. Never mutate the fee ledger."""

import json
import re
from functools import lru_cache
from pathlib import Path

from .uth_scope import fold

CURRENT = "HK1 2026–2027"
PREVIOUS = "HK2 2025–2026"
CASH = "đã chi trả"
WAIT = "đã duyệt, chờ chi"
REVIEW = "đang xét"
OFFSET = "đã trừ vào học phí"

# class, current award, face value, status, previous cash grant
# Fee waivers already in the portal come from the account, never copied here.
DEMO = {
    "CN23CLC01": ("Đồng hành sinh viên CNTT", 1_500_000, CASH, 1_000_000),
    "SE23CLC01": (None, 0, None, 1_000_000),
    "LG22A": ("Tiếp sức đến trường", 2_000_000, REVIEW, 0),
    "QT22CLC": ("Sáng kiến vận tải", 2_500_000, WAIT, 1_500_000),
    "OT21B": ("Thực hành kỹ thuật Ô tô", 1_200_000, CASH, 0),
    "TD21A": ("Robotics và tự động hóa", 3_000_000, WAIT, 1_000_000),
    "HH23A": ("Tài năng Hàng hải", 2_000_000, CASH, 1_500_000),
    "CD20CLC": (None, 0, None, 1_000_000),
    "CB23A": (None, 0, None, 1_500_000),
    "AT22A": ("Vượt khó", 1_000_000, REVIEW, 0),
    "KT21CLC": (None, 0, None, 2_000_000),
    "CĐT23A": (None, 0, None, 0),
    "VT22B": ("Vận tải xanh", 2_500_000, CASH, 1_000_000),
    "DS23CLC": (None, 0, None, 1_500_000),
    "TT21A": ("Thiết kế tàu thủy", 2_000_000, WAIT, 0),
    "CT20A": (None, 0, None, 0),
    "TM23CLC": (None, 0, None, 2_000_000),
    "VT22A": ("Kết nối số", 1_500_000, CASH, 0),
    "KX23B": ("Dự toán công trình", 2_000_000, CASH, 1_000_000),
    "MT22A": ("Môi trường xanh", 1_000_000, REVIEW, 0),
}


@lru_cache(maxsize=1)
def demo_accounts():
    path = Path(__file__).parents[2] / "data/students_seed.json"
    return {p["mssv"]: p["classId"] for p in json.loads(path.read_text("utf8"))}


def records(student):
    if not student:
        return None
    key = demo_accounts().get(student.get("mssv"))
    if key not in DEMO or key != student.get("classId"):
        return None
    name, amount, status, prior = DEMO[key]
    note = student.get("scholarshipNote") or ""
    discount = student.get("discountAmount") or 0
    if note:
        if not discount or "học bổng" not in note.lower():
            return None
        name = re.sub(r"\s*\([\d., ]+đ\)$", "", note)
        amount, status = discount, OFFSET
    return name, amount, status, prior


def money(amount):
    return f"**{amount:,.0f} VNĐ**"


def statement(student, q=""):
    record = records(student)
    if record is None:
        return None
    name, amount, status, prior = record
    term = re.search(r"\b(?:hk|k[iy]) *(\d)\b(?: (?:nam hoc )?(20\d\d))?", q)
    if term and term.groups() not in {
        ("1", "2026"),
        ("1", None),
        ("2", "2025"),
        ("2", "2026"),
        ("2", None),
    }:
        return "Học bổng mô phỏng · Chưa có dữ liệu cho học kỳ này."
    if (term and term[1] == "2" and term[2] != "2025") or re.search(
        r"(?:ky|ki|hk) (?:sau|toi)|2027 2028", q
    ):
        return "Học bổng mô phỏng · Chưa có kết quả cho kỳ tới. Không tự động chuyển mức kỳ này sang kỳ sau."
    both = re.search(
        r"lich su|hai (?:ki|ky)|2 (?:ki|ky)|so sanh|ca (?:ki|ky) nay va", q
    )
    previous = (term and term[1] == "2") or re.search(
        r"(?:ki|ky|hk) (?:truoc|vua roi)|2025 2026", q
    )
    lines = ["**Học bổng mô phỏng · UTH Demo**"]
    if both or not previous:
        if not status:
            lines.append(f"{CURRENT} · Chưa ghi nhận học bổng.")
        elif status == REVIEW:
            lines.append(
                f"{CURRENT} · {name} đang xét. Mức đề xuất {money(amount)}, chưa có quyết định cấp và chưa nhận tiền."
            )
        elif status == WAIT:
            lines.append(
                f"{CURRENT} · {name} được duyệt {money(amount)}, đang chờ chi. Chưa có xác nhận chuyển tiền."
            )
        elif status == OFFSET:
            lines.append(
                f"{CURRENT} · {name} trị giá {money(amount)}, đã trừ vào học phí. Không cộng thêm tiền mặt."
            )
        else:
            lines.append(
                f"{CURRENT} · Đã nhận {money(amount)} từ học bổng {name}. Khoản này được chi riêng, không trừ vào học phí."
            )
    if previous or both:
        lines.append(
            f"{PREVIOUS} · "
            + (
                f"Đã nhận {money(prior)} từ quỹ Đồng hành sinh viên."
                if prior
                else "Chưa ghi nhận học bổng."
            )
        )
    if both:
        lines.append(
            "Tổng đã nhận bằng tiền trong hai kỳ: "
            + money(prior + (amount if status == CASH else 0))
            + "."
        )
    if re.search("ngay nao|bao gio|khi nao|may ngay|tai khoan|lich chi", q):
        lines.append("Chưa có thông tin về ngày chuyển tiền hoặc tài khoản ngân hàng.")
    return "\n".join(lines)


ENTERPRISE = (
    "**Học bổng Tài năng doanh nghiệp · UTH Demo 2026**\n"
    "Mức mô phỏng **15.000.000–20.000.000 VNĐ/suất** (45 suất). "
    "Dành cho sinh viên năm 2–4, CPA từ 3,00/4 và điểm rèn luyện từ 80. "
    "Mốc nộp hồ sơ mô phỏng là 17:00 ngày 08/12/2026. Đây là mức của chương trình, chưa xác nhận cá nhân được nhận."
)

# Illustrative allocations per main term, separate from the sponsor's annual call.
LEVELS = (
    ("Khá", 2.8, 70, 1_000_000),
    ("Giỏi", 3.2, 80, 1_500_000),
    ("Xuất sắc", 3.6, 90, 2_000_000),
)
QUOTAS = {PREVIOUS: (55, 30, 15), CURRENT: (60, 40, 20)}
GENERAL = (
    "**Một số mức học bổng mô phỏng · UTH Demo**\n"
    "Khuyến khích học tập (KKHT) theo từng học kỳ:\n"
    + "\n".join(
        f"- {name}: {value:,} VNĐ/suất.".replace(",", ".")
        for name, _, _, value in LEVELS
    )
    + "\nTài năng doanh nghiệp: 15.000.000–20.000.000 VNĐ/suất theo đợt riêng.\n"
    "Đây là mức minh họa, không phải kết quả cá nhân."
)
COUNT = re.compile(
    r"\b(?:(?:may|bao nhieu|so) (?:suat|xuat)|chi tieu|so luong (?:suat|xuat)|(?:suat|xuat) (?:moi|mot|1) k[iy])\b"
)
CRITERIA = re.compile(
    r"dieu kien|can lam gi|lam (?:gi|sao|the nao) de|tieu chi|tieu chuan|can dat|can bao nhieu|can cai thien|con thieu gi|can phan dau|gpa (?:bao nhieu|toi thieu)"
)
RESULT = re.compile(
    r"\b(?:nhan duoc|duoc nhan|da nhan|co duoc|co nhan|da duoc|co hoc bong|trung hoc bong|duoc hoc bong|ket qua hoc bong|hoc bong cua (?:toi|minh|em|chau|con))\b"
)


def quota(q):
    title = "**Học bổng KKHT mô phỏng · UTH Demo**\n"
    if re.search(
        r"k[iy] (?:sau|toi)|hk ?2 2026|k[iy] 2 2026|con (?:may|bao nhieu) (?:suat|xuat)",
        q,
    ):
        return title + "Chưa có dữ liệu về số suất còn trống hoặc chỉ tiêu kỳ tới."
    term = PREVIOUS if re.search(r"k[iy] truoc|2025 2026", q) else CURRENT
    slots = QUOTAS[term]
    details = ", ".join(f"{n} suất {level[0]}" for n, level in zip(slots, LEVELS))
    return (
        title
        + f"{term} có **{sum(slots)} suất** khuyến khích học tập, gồm {details}.\n"
        "Chỉ tiêu thay đổi theo kỳ. Chưa có tổng chính thức cho toàn trường. 45 suất doanh nghiệp thuộc đợt riêng."
    )


def current_term(student):
    return next(
        (
            t
            for t in student.get("semestersGrades") or []
            if re.search(
                r"\b(?:hk|hoc k[iy]) *1 (?:nam hoc )?2026", fold(t.get("name", ""))
            )
        ),
        None,
    )


def guidance(student):
    lines = [
        "**Học bổng KKHT mô phỏng · UTH Demo**",
        "1. Đăng ký ít nhất 14 tín chỉ trong kỳ xét, không có môn điểm F.",
        "2. Đặt mục tiêu GPA học kỳ và điểm rèn luyện theo mức muốn xét:",
    ]
    lines.extend(
        f"- {level}: GPA từ {gpa:.2f}/4, rèn luyện từ {score}/100."
        for level, gpa, score, _ in LEVELS
    )
    if student:
        term = current_term(student)
        conduct = student.get("trainingPoint")
        if term and term.get("gpa4") is not None and conduct is not None:
            gpa = term["gpa4"]
            lines.append(f"**{CURRENT}** · GPA {gpa:.2f}/4, rèn luyện {conduct:g}/100.")
            if gpa < LEVELS[0][1]:
                lines.append(
                    f"- Cần nâng GPA thêm ít nhất {LEVELS[0][1] - gpa:.2f} điểm để đạt ngưỡng Khá."
                )
            if conduct < LEVELS[0][2]:
                lines.append(
                    f"- Cần thêm {LEVELS[0][2] - conduct:g} điểm rèn luyện. Kiểm tra minh chứng hoạt động đã nộp."
                )
            courses = term.get("courses") or []
            failed = [c.get("code", "") for c in courses if c.get("scoreLetter") == "F"]
            if failed:
                lines.append(
                    "- Có điểm F ở "
                    + ", ".join(failed)
                    + ". Chưa đạt điều kiện kỳ này. Hãy lên lịch học lại với cố vấn."
                )
            credits = sum(c.get("credits") or 0 for c in courses)
            if credits < 14:
                lines.append(
                    f"- Bảng điểm hiện có {credits:g} tín chỉ. Hãy xác nhận số tín chỉ đăng ký được tính xét với khoa."
                )
    lines.append(
        "3. Kiểm tra thông báo của khoa, đối chiếu bảng điểm và bổ sung minh chứng đúng hạn. Đủ ngưỡng chưa đảm bảo nhận học bổng vì số suất có hạn."
    )
    return "\n".join(lines)


def followup(q, history):
    if (
        not history
        or history[-1].get("role") == "user"
        or not (
            "học bổng" in history[-1]["text"].lower()
            and history[-1]["text"].endswith(f"({CURRENT} · Demo)")
        )
        and not fold(history[-1]["text"]).startswith(
            (
                "chua du de xet hoc bong",
                "chua du dieu kien xet hoc bong",
                "co ban du dieu kien so bo de xet hoc bong",
                "co chau du dieu kien so bo de xet hoc bong",
                "hoc bong mo phong",
                "hoc bong kkht mo phong",
                "hoc bong tai nang doanh nghiep",
                "mot so muc hoc bong mo phong",
            )
        )
    ):
        return False
    if COUNT.search(q) or CRITERIA.search(q) or "thieu may tin chi" in q:
        return True
    if re.search(
        r"lich hoc|dang ky|mon hoc|hoc phan|diem|tot nghiep|hoc lai|tin chi|cong no|lich thi|hoc k[iy] doanh nghiep|giang vien|tuyen sinh|dong hoc phi",
        q,
    ):
        return False
    if re.search(r"^(?:bao gio|khi nao|ngay nao) ", q) and not re.search(
        "nhan|chuyen|chi|phat|co tien", q
    ):
        return False
    return bool(
        re.fullmatch(
            r"(?:(?:the |vay |con |thi |cho hoi ){0,3})(?:(?:hoc )?k[iy] (?:truoc|sau|toi|nay|vua roi)|ca hai ky|ca 2 ky|da (?:nhan|chuyen|chi)|bao gio|khi nao|bao nhieu tien|ngay nao|suat (?:nay|do)|khoan (?:nay|do)|tien mat|co tru vao hoc phi|tong (?:ca )?(?:hai|2) ky|em thi sao|minh thi sao|cua (?:em|minh|chau|toi)).{0,55}",
            q,
        )
    )


def answer(q, history, student):
    follow = followup(q, history)
    if "hoc bong" not in q and "kkht" not in q and not follow:
        return None
    if re.search(
        "cong no|no hoc phi|phi khac|da dong|lich hoc|mien giam|mien .*hoc phi|ielts|toeic|tich luy|sao kim|hoc lai|lop |nganh gi|quy che|tot nghiep|ra truong|viec lam|tuyen sinh",
        q,
    ):
        return None
    enterprise = re.search(
        r"(?:hoc bong|suat|xuat) (?:tai nang )?(?:doanh nghiep|dn)\b", q
    )
    last_enterprise = bool(
        history
        and fold(history[-1]["text"]).startswith("hoc bong tai nang doanh nghiep")
    )
    if enterprise or (
        follow
        and last_enterprise
        and "hoc bong" not in q
        and (CRITERIA.search(q) or re.search(r"suat (?:nay|do)|xuat (?:nay|do)", q))
    ):
        return ENTERPRISE
    if re.search(r"san hoc bong|keo cpa|duoc cong|hoc cai thien|chinh sach", q):
        return None
    questions = []
    if COUNT.search(q) or (
        follow
        and "chi tieu" in fold(history[-1]["text"])
        and re.fullmatch(
            r"(?:con )?(?:hoc )?k[iy] (?:nay|truoc|sau|toi)(?: thi sao)?", q
        )
    ):
        questions.append(quota(q))
    if CRITERIA.search(q):
        questions.append(
            guidance(
                student
                if re.search(r"\b(?:toi|em|minh|con|chau|hien tai|ho so)\b", q)
                else None
            )
        )
    if re.search(
        r"hoc bong (?:cua )?(?:nha )?truong|hoc bong (?:cua )?uth|muc hoc bong (?:chung|cua truong)|truong (?:co|cap|cho)",
        q,
    ) and (not questions or re.search("bao nhieu tien|gia tri|muc tien", q)):
        questions.append(GENERAL)
    if questions:
        if RESULT.search(q) and re.search(
            r"\b(?:va|voi|ngoai ra|tien the|con truong)\b", q
        ):
            personal = statement(student, q) if student else None
            if personal:
                questions.insert(0, personal)
        return "\n\n".join(questions)
    if re.search("gpa|cpa|ren luyen|diem ", q):
        return None
    if re.search(
        r"dieu kien|chinh sach|cach (?:xin|xet)|ho so can|dang ky|thu tuc|lam (?:gi|sao)|san hoc bong|nop ho so|dau vao",
        q,
    ):
        return None
    if re.search(
        r"cac loai|nhung loai|co nhung|moi suat|muc hoc bong|hoc bong (?:loai|khuyen khich)|truong (?:co|cap)",
        q,
    ) and not re.search(r"cua (?:minh|em|toi|chau|con)|da nhan", q):
        return GENERAL
    if not student:
        if re.search(r"cua (?:minh|toi|chau|em|con)|da nhan|toi co|minh co", q):
            return "Hãy đăng nhập cổng sinh viên hoặc phụ huynh để xem học bổng cá nhân. Mức công bố của chương trình chưa xác nhận số tiền đã nhận."
        return (
            GENERAL
            + "\nĐể xem số tiền cá nhân đã nhận, hãy đăng nhập đúng tài khoản sinh viên hoặc phụ huynh."
        )
    if not (
        follow
        or RESULT.search(q)
        or re.search(
            r"bao nhieu|may trieu|duoc hoc bong|duoc nhan|da nhan|cua (?:minh|toi|em|con|chau)|nhan chua|co hoc bong|hoc bong (?:hk|hoc k[iy]|k[iy]|hien)|lich su|chuyen tien|ngay nao|bao gio|khi nao",
            q,
        )
    ):
        return None
    text = statement(student, q)
    if (
        text
        and re.search("hoc bong duoc nhan|hoc bong hien nay", q)
        and history
        and "hoc bong tai nang doanh nghiep" in fold(history[-1]["text"])
    ):
        text += "\nNếu đang hỏi về chương trình Tài năng doanh nghiệp, mức công bố mô phỏng là 15–20 triệu VNĐ/suất."
    return text
