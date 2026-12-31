"""Demo academic contacts. Only catalog fields are public, never roster details."""

import json
import re
from functools import lru_cache
from pathlib import Path

from .academic import TRACKS
from .uth_scope import fold

EXTRA = """Nguyễn Khánh An|Bùi Trúc Linh
Đặng Minh Khôi|Vũ Hà My
Phạm Thanh Tùng|Lê Thảo Vy
Trần Nhật Minh|Võ Ngọc Yến
Lương Trọng An|Nguyễn Hải Yến
Hoàng Quốc Nam|Lý Ngọc Diệp
Nguyễn Tấn Phát|Trần Quỳnh Chi
Lê Hữu Tín|Lâm Bảo Trân
Đoàn Ngọc Lâm|Phan Diệu Anh
Võ Thiên Phúc|Nguyễn Thanh Vân
Trần Minh Vũ|Đỗ Mai Hương
Phạm Huy Toàn|Lê Gia Hân
Nguyễn Đức Trí|Hồ Thanh Vy
Lê Minh Phúc|Trịnh Thảo Nguyên
Phạm Minh Thiện|Đinh Như Quỳnh
Vũ Đình Quân|Trương Hồng Nhung
Đỗ Đức Anh|Phạm Trúc Anh
Cao Anh Duy|Nguyễn Thụy Linh
Lê Đình Khang|Tạ Thị Hạnh
Trương Minh Hiếu|Bùi Yến Nhi""".splitlines()
FACULTIES = {
    "Công nghệ thông tin": ("cntt", "cong nghe thong tin", "it"),
    "Kinh tế vận tải & Logistics": ("kinh te van tai", "logistics", "ktvt"),
    "Cơ khí": ("co khi",),
    "Điện - Điện tử viễn thông": ("dien dien tu", "dien tu vien thong", "dien", "dtvt"),
    "Xây dựng giao thông": ("xay dung giao thong", "xdgt", "xay dung"),
    "Hàng hải": ("hang hai",),
}
MARKER = "Danh bạ mô phỏng"
PRIVATE = re.compile(
    r"\b(?:so dien thoai|dien thoai|so rieng|sdt|zalo|facebook|nha rieng|dia chi nha|nha o dau|cho o|doi tu|gia dinh rieng|ngay sinh|(?:e ?mail|lien he) (?:ca nhan|rieng)|cccd)\b"
)
CONTACT = re.compile(
    r"\b(?:lich tiep|gio tiep|tiep sinh vien|tiep sv|van phong|lien he|e ?mail|hop thu|gap (?:thay|co)|hoc vi|hoc ham|bo mon|thuoc khoa|khoa nao|day mon gi|phu trach mon)\b"
)
REF = re.compile(r"\b(?:thay|co|giang vien|gv|nguoi) (?:nay|do|ay|vua roi|vua nhac)\b")
TEACHER = re.compile(
    r"\b(?:thay(?! doi| vi| the)|co giao|giang vien|gv|thay co|ai day|ai giang day|ai phu trach (?:day )?mon|ai dung lop|nguoi day|giao vien)\b"
)


@lru_cache(maxsize=1)
def directory():
    profiles = json.loads(
        (Path(__file__).parents[2] / "data/students_seed.json").read_text("utf8")
    )
    rows = []
    for idx, p in enumerate(profiles):
        staff = {}
        for item in p["schedule"]:
            name = item["lecturer"]
            staff.setdefault(name, {})[item["courseCode"]] = item["courseName"]
        for j, name in enumerate(EXTRA[idx].split("|")):
            staff[("TS. " if j == 0 else "ThS. ") + name] = {
                f"MP{idx + 1:02}{k:02}": subject
                for k, subject in enumerate(TRACKS[idx].split("|"))
                if k % 2 == j
            }
        for j, (title, courses) in enumerate(staff.items()):
            code = f"GV{idx + 1:02}{j + 1:02}"
            rows.append(
                {
                    "code": code,
                    "title": title,
                    "name": fold(title.split(". ")[-1]),
                    "faculty": p["faculty"],
                    "department": p["major"],
                    "courses": courses,
                    "mail": f"{code.lower()}@example.org",
                    "hours": f"Thứ {2 + (idx + j) % 5}, "
                    + ("09:00–10:00" if j % 2 == 0 else "14:00–15:00"),
                }
            )
    return tuple(rows)


def contains(q, term):
    return f" {term} " in f" {q} "


def selection(q):
    return [
        r
        for r in directory()
        if contains(q, r["name"]) or contains(q, r["code"].lower())
    ]


def recent(history):
    for t in reversed(history[-40:]):
        if t.get("role") == "user":
            continue
        text = t.get("text", "")
        if MARKER in text:
            keys = re.findall(r"\bGV\d{4}\b", text)
            return [r for r in directory() if r["code"] in keys]
        if "GV:" in text or "Giảng viên môn" in text:
            return selection(fold(text))
    return []


def faculty(q):
    return next(
        (
            key
            for key, aliases in FACULTIES.items()
            if any(contains(q, a) for a in aliases)
        ),
        None,
    )


def course_match(q):
    q = re.sub(r"\bcsdl\b", "co so du lieu", q)
    scored = []
    for r in directory():
        for code, title in r["courses"].items():
            name = re.sub(r"\bcsdl\b", "co so du lieu", fold(title))
            if contains(q, code.lower()):
                return [r]
            parts = name.split()
            for length in range(len(parts), 1, -1):
                if contains(q, " ".join(parts[:length])):
                    scored.append((length, r))
                    break
    best = max((k for k, _ in scored), default=0)
    return [r for r in directory() if (best, r) in scored]


def lookup(query, history, role, student, *, compact=False):
    q = fold(re.sub(r"\bthấy\b", "nhận ra", query, flags=re.IGNORECASE))
    named = selection(q)
    code = re.search(r"\bgv\d{4}\b", q)
    if code:
        named = [r for r in named if r["code"].lower() == code[0]]
    roster = (
        student
        and re.search("thay co nao|nhung giang vien|giang vien nao|ai day", q)
        and re.search("ky nay|ki nay|hien tai|thoi khoa bieu|tren lop", q)
        and "mon " not in q.replace("cac mon ", "")
        and not named
    )
    if (
        roster
        and not PRIVATE.search(q)
        and not re.search(
            "thu may|phong nao|may gio|lich thi|bai tap|hom nay|ngay mai|hoc phi", q
        )
    ):
        pairs = list(
            dict.fromkeys(
                f"{t.get('courseName') or t['course']} · {t['lecturer']}"
                for t in student.get("schedule", [])
                if (t.get("courseName") or t.get("course")) and t.get("lecturer")
            )
        )
        if pairs:
            return (
                "FACULTY",
                "Theo thời khóa biểu hiện có:\n" + "\n".join("- " + x for x in pairs),
                None,
            )
    ref = REF.search(q)
    contact = CONTACT.search(q)
    private = PRIVATE.search(q)
    teacher = TEACHER.search(q)
    scoped = faculty(q) if "khoa " in q else None
    from .major_advice import mentioned

    personal = re.search(r"\b(khoa|nganh) (?:cua )?(?:minh|toi|em|chau|con)\b", q)
    departments = mentioned(q) if "nganh " in q or "bo mon " in q else []
    if personal and student:
        if personal[1] == "khoa":
            scoped = student.get("faculty")
        elif student.get("major"):
            departments = [student["major"]]
    if (
        not named
        and not teacher
        and not ref
        and not private
        and not contact
        and personal
        and not re.search("danh ba|giang day", q)
    ):
        return None
    if not named and re.search(
        "qua han|mo lai|bai tap|xin nghi|nop muon|lich thi|diem ren luyen|hoc phi|hoc bong|diem danh|phuc khao|phong cong tac|ctsv|phong dao tao",
        q,
    ):
        return None
    if (
        not named
        and not contact
        and re.search(
            r"thu [2-7]|thu may|phong nao|may gio|lich hoc|quay lai lich|mon do|mon nay|mon rot|mon (?:bi |da )?rot|hom nay|ngay mai|tiet may|thoi khoa bieu",
            q,
        )
    ):
        return None
    if student and re.fullmatch(r"(?:the |vay )?ai day(?: vay| nhi| a)?", q):
        return None
    own = re.search(
        r"\b(?:day (?:cho )?(?:minh|toi|em|con|chau|lop)|cua (?:minh|toi|em|con|chau)|trong (?:lich|tkb)|lop (?:minh|toi|em|con|chau))\b",
        q,
    )
    continuation = (
        ref
        or contact
        or private
        or scoped
        or re.search(r"nguoi (thu|dau)|con day|^day mon|^khoa |tiep sinh vien", q)
    )
    paging = re.fullmatch(
        r"(?:cho (?:minh|em) )?(?:xem tiep|trang sau|danh sach tiep)(?: di| nhe)?", q
    )
    past = recent(history) if continuation or paging else []
    if (
        not named
        and not teacher
        and not ref
        and re.search("email (?:cua )?(?:toi|minh|em)|email truong|email sinh vien", q)
    ):
        return None
    if teacher and personal and not student:
        return "LOGIN_HELP", "Bạn cho biết tên khoa hoặc ngành cần tra cứu nhé.", None
    if paging and past:
        last = next((t["text"] for t in reversed(history) if t["role"] != "user"), "")
        if MARKER not in last or "Tìm thấy" not in last:
            return None
        scoped = past[0]["faculty"] if "thuộc khoa" in last else None
    else:
        paging = None
    if not (
        teacher
        or named
        or ref
        or past
        or re.search(
            r"\b(?:biet co|thong tin co|danh ba khoa|co [a-z]+ [a-z]+ [a-z]+ (?:day|thuoc))\b",
            q,
        )
    ):
        return None
    if private:
        public = named if len(named) == 1 else past if not named else []
        mail = (
            f" Email công tác mô phỏng của {public[0]['title']} là {public[0]['mail']}."
            if len(public) == 1
            and "email" in q
            and not re.search("email (rieng|ca nhan)", q)
            else ""
        )
        return (
            "UNAVAILABLE",
            ("Cháu" if role == "parent" else "Mình")
            + " không cung cấp thông tin riêng tư của giảng viên. Nếu chưa có kênh liên hệ, hãy hỏi Văn phòng khoa."
            + mail,
            None,
        )
    if (
        teacher
        and not named
        and not departments
        and not scoped
        and re.search(r"(?:danh sach giang vien|giang vien) (?:khoa|nganh) ", q)
        and not re.search("khoa nao|nganh nao", q)
    ):
        return (
            "UNAVAILABLE",
            "Chưa xác định được khoa hoặc ngành trong danh bạ mô phỏng. Bạn cho biết tên đầy đủ nhé.",
            None,
        )
    if not named and ref and not past and student and not contact:
        return None
    if not named and not (
        contact
        or ref
        or scoped
        or departments
        or own
        or past
        or re.search(
            r"(?:tim|biet|tra) (?:thay|co)|^thay |danh ba|danh sach|tra cuu|thong tin|ai day|ai phu trach|day mon|giang vien (?:khoa|mon)|\bgv\d{4}\b",
            q,
        )
    ):
        return None
    if re.search(
        r"nhan xet|co tot|de tinh|kho tinh|day hay|danh gia thay|danh gia co|tin don", q
    ):
        return (
            "UNAVAILABLE",
            "Mình chỉ có thông tin công tác mô phỏng, chưa có đánh giá được xác thực về giảng viên.",
            None,
        )
    mine = {
        (
            fold(t["lecturer"]),
            t.get("courseCode"),
            fold(t.get("course") or t.get("courseName") or ""),
        )
        for t in (student or {}).get("schedule", [])
        if t.get("lecturer")
    }

    def teaches(r):
        # Legacy profiles can have swapped codes. Match an explicit class
        # by title + subject first, using the code only for unnamed slots.
        subjects = {fold(c) for c in r["courses"].values()}
        return any(
            fold(r["title"]) == title
            and (subject in subjects if subject else code in r["courses"])
            for title, code, subject in mine
        )

    subject_query = teacher and re.search(
        r"ai day|day mon|mon |phu trach|giang day|dung lop|thay nao day|co nao day", q
    )
    course = course_match(q) if subject_query and not named and not ref else []
    if student and not named and subject_query and not ref:
        local = [
            r
            for r in directory()
            if teaches(r)
            and any(
                contains(q, fold(c))
                or contains(q, code.lower())
                or "csdl" in q
                and "csdl" in fold(c)
                or contains(q, " ".join(fold(c).split()[:2]))
                for code, c in r["courses"].items()
            )
        ]
        if (
            local
            and (not course or len(local) == 1 and (local[0] in course or "csdl" in q))
            and not scoped
            and not departments
        ):
            course = local
    rows = named or course
    if (
        not rows
        and past
        and not departments
        and not (scoped and all(r["faculty"] != scoped for r in past))
        and not paging
        and not (teacher and scoped)
        and not (
            teacher
            and not ref
            and not re.search(
                r"^(?:email|gio tiep|lich tiep|lien he|(?:thay|co) tiep sinh vien)", q
            )
        )
        and not re.search(r"biet (?:thay|co)|tra cuu|thong tin (?:thay|co)", q)
    ):
        rows = past
    if (
        not rows
        and (paging or scoped or departments or own or "danh sach giang vien" in q)
        and not re.search(
            r"(?:biet|thong tin|tim|tra cuu) (?:thay|co)|ai day|day mon", q
        )
        and not code
    ):
        rows = list(directory())
    if departments:
        rows = [r for r in rows if r["department"] in departments]
    if scoped:
        rows = [r for r in rows if r["faculty"] == scoped]
    if personal:
        own = False
    if own and "khoa " in q and "thoi khoa bieu" not in q and student and not scoped:
        rows = [r for r in rows if r["faculty"] == student.get("faculty")]
        own = False
    if (
        not named
        and not course
        and not scoped
        and teacher
        and not ref
        and re.search(r"day mon|ai day", q)
        and not own
    ):
        rows = []
    if not named and past and re.search(r"nguoi (thu |dau)", q):
        order = re.search("nguoi (?:thu )?(dau|nhat|hai|ba|[1-6])", q)
        if order:
            ix = int({"dau": 1, "nhat": 1, "hai": 2, "ba": 3}.get(order[1], order[1]))
            rows = past[ix - 1 : ix]
    if own and not student:
        return (
            "LOGIN_HELP",
            "Hãy đăng nhập để đối chiếu giảng viên với thời khóa biểu cá nhân.",
            None,
        )
    if own and not named and not ref:
        rows = [r for r in rows if teaches(r)]
    if not rows:
        if compact:
            return (
                "UNAVAILABLE",
                "Chưa tìm thấy người được hỏi trong danh bạ mô phỏng. Có thể tra lại bằng mã GV hoặc tên khoa.",
                None,
            )
        return (
            "UNAVAILABLE",
            MARKER
            + " · UTH\nChưa tìm thấy giảng viên phù hợp. Bạn cho biết thêm họ tên, khoa hoặc môn giảng dạy nhé.",
            None,
        )
    if len(rows) > 1:
        offset = rows.index(past[-1]) + 1 if paging and past[-1] in rows else 0
        if offset >= len(rows):
            return "FACULTY", "Đã hết danh sách giảng viên mô phỏng.", None
        title = (
            "Có nhiều kết quả. Bạn muốn xem hồ sơ nào?"
            if named or course
            else f"Tìm thấy {len(rows)} giảng viên"
            + (f" thuộc khoa {scoped}" if scoped else "")
            + "."
        )
        return (
            "FACULTY",
            MARKER
            + " · UTH\n"
            + title
            + "\n"
            + "\n".join(
                f"- {r['title']} ({r['code']}) · {r['faculty'] if named else r['department']}"
                for r in rows[offset : offset + 6]
            )
            + "\nGửi tên hoặc mã GV để xem chi tiết."
            + (
                " Gõ “xem tiếp” để xem thêm."
                if not named and not course and len(rows) > offset + 6
                else ""
            ),
            None,
        )
    r = rows[0]
    label = f"{r['code']} · {MARKER}"
    if compact and not re.search(
        "chi tiet|day du|tat ca|lich tiep|gio tiep|hoc vi|van phong|co day", q
    ):
        courses = ", ".join(r["courses"].values())
        mail = f" Email công tác mẫu là {r['mail']}." if "mail" in q else ""
        return (
            "FACULTY",
            f"{r['title']} ({r['code']}, khoa {r['faculty']}) dạy {courses}.{mail}\n{MARKER}",
            None,
        )
    if (
        ref
        and "email" in q
        and re.search("gio tiep|lich tiep", q)
        and not re.search("khoa|day mon|bo mon", q)
    ):
        return (
            "FACULTY",
            f"{r['title']} tiếp sinh viên vào {r['hours']}. Email công tác mẫu là {r['mail']}.\n{label}",
            None,
        )
    if not re.search(
        r"\b(?:va|kem|chi tiet|ca hai|day mon|mon gi|khoa|gio tiep.*email|email.*gio tiep)\b",
        q,
    ):
        if (
            student
            and re.search(r"day (?:lop |cho )?(?:con|chau|minh|em|toi)", q)
            and re.search("khong|ko$", q)
        ):
            if teaches(r):
                return (
                    "FACULTY",
                    f"Có, {r['title']} có trong thời khóa biểu gần nhất.\n{label}",
                    None,
                )
            return (
                "FACULTY",
                f"Chưa thấy {r['title']} trong thời khóa biểu của sinh viên.\n{label}",
                None,
            )
        if re.search("email|e mail|hop thu", q):
            return (
                "FACULTY",
                f"Email công tác mẫu của {r['title']} là {r['mail']}.\n{label}",
                None,
            )
        if re.search("gio tiep|lich tiep|tiep sinh vien", q):
            return (
                "FACULTY",
                f"Giờ tiếp sinh viên của {r['title']} là {r['hours']}.\n{label}",
                None,
            )
    text = [
        f"{MARKER} · **{r['title']}** ({r['code']})",
        f"Khoa {r['faculty']} · Bộ môn {r['department']}",
        "Giảng dạy: " + ", ".join(r["courses"].values()) + ".",
        "Email công tác mẫu: " + r["mail"],
        "Giờ tiếp sinh viên: " + r["hours"] + " (mô phỏng).",
    ]
    if student:
        text.append(
            "Có trong thời khóa biểu gần nhất của sinh viên."
            if teaches(r)
            else "Chưa thấy trong thời khóa biểu của sinh viên."
        )
    return "FACULTY", "\n".join(text), None
