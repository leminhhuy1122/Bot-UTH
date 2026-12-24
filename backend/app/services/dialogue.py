"""Decide which facts to read before retrieving a generic FAQ.

Conversation text may identify a topic or an item, never authorize access, supply
a grade, or mark work complete. Every private value comes from the current profile.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from backend.app.services.curated_knowledge import campus_answer, find_curated_answer
from backend.app.services.nlp_engine import normalize_student_slang, remove_accents

from backend.app.services.week_plan import (
    DAY,
    DAYS,
    LABEL,
    weekdays,
    week_rows,
    weekly_answer,
)

VIETNAM = timezone(timedelta(hours=7))
CREDITS = r"\b(?:tin chi|(?:nhieu|may|nhieu nua|\d+) tin\b|du tin\b|so tin|tin con thieu|tin nua|tin roi)"
WORK = r"\b(?:bai tap|bai do an|bai nao|bai chua|bai can|bai da|nop bai|deadline|lab|lam bai|bai gi)\b"
TIMETABLE = r"\b(?:lich hoc|thoi khoa bieu|hoc phong|phong nao|tiet nao|hoc o dau|hoc thu|thu [2-7]|t[2-7]|hoc mon|ai day)\b"
MONEY = (
    r"\b(?:hoc phi|tien hoc|cong no|thieu (?:truong )?(?:bao )?nhieu tien|dong tre)\b"
)


def norm(text):
    text = re.sub(r"[^\w\s]", " ", remove_accents(text.lower()))
    return normalize_student_slang(text)


@dataclass(frozen=True)
class Answer:
    intent: str
    text: str
    sources: tuple[str, ...] = ()


def social(q):
    if re.fullmatch(
        r"(?:xin )?chao(?: ad| ban| bot)? (?:em|minh|toi) (?:dang (?:hoc )?lop 12 )?muon tim hieu (?:ve )?(?:truong )?uth(?: a)?",
        q,
    ):
        return Answer(
            "GREETING",
            "Chào bạn! Bạn muốn tìm hiểu ngành học, cách xét tuyển sinh hay chi phí học ở UTH trước?",
        )
    if ("giup ich" in q or "nha truong" in q) and re.fullmatch(
        r"(?:(?:ok|u|da|vang) )?cam on (?:nha truong|ban|bot)? *(?:nhieu |nha |nhe |a )*(?:giup ich lam|nhieu|nhe|nha|a)",
        q,
    ):
        return Answer("GREETING", "Không có gì ạ. Rất vui vì giúp được bạn!")
    if re.fullmatch(
        r"(?:xin )?chao(?: ban| bot| ad)? (?:minh|em|toi) (?:can|muon) hoi (?:may |mot so )?thong tin hoc tap(?: ky nay)?(?: a)?",
        q,
    ):
        return Answer(
            "GREETING",
            "Chào bạn! Bạn muốn xem lịch học, điểm, bài tập hay tiến độ tích lũy tín chỉ kỳ này?",
        )
    if re.fullmatch(
        r"(?:xin |da |vang )?cam on (?:nha truong|ban|bot|em|ad|thay co)(?: da)? (?:ho tro|tu van|giai dap)(?: cho)?(?: gia dinh|phu huynh|minh|em|toi)?(?: nhieu)?(?: nhe| nha| a)?",
        q,
    ):
        return Answer(
            "GREETING", "Không có gì ạ. Khi cần thêm thông tin, anh chị cứ hỏi nhé."
        )
    if re.fullmatch(
        r"(?:xin chao|chao|hello|hi)(?: ban| bot| ad| uth)?(?: a| nhe)?", q
    ):
        return Answer(
            "GREETING", "Chào bạn! Mình là UTH Assistant. Bạn muốn hỏi gì về trường?"
        )
    if re.search(
        r"\b(ho tro|giup|lam|tu van) (?:duoc )?(?:nhung )?gi\b", q
    ) and re.search(r"\b(bot|ban|tro ly)\b", q):
        return Answer(
            "GREETING",
            "Mình là UTH Assistant. Mình có thể giúp bạn tìm hiểu tuyển sinh, học phí, quy chế và các cơ sở UTH. Khi đăng nhập, bạn còn tra được điểm, lịch học và bài tập của mình.",
        )
    if re.fullmatch(
        r"(?:(?:ok|oke|cam on|thank you|thanks|thank|thank you so much|da|vang|chao|xin chao|nhe|nha|ban|ad|bot|rat|nhieu|a|minh|roi|hieu|duoc|da ro|lam|nhiu|em|tui|toi|qua|nha bot) *)+",
        q,
    ) and re.search(r"cam on|thank", q):
        return Answer("GREETING", "Không có gì nha!")
    if re.fullmatch(
        r"(?:ok|oke|da hieu|hieu roi|da ro|minh hieu roi)(?: roi| nhe| nha| a)?", q
    ):
        return Answer("GREETING", "Ừ, mình ở đây khi bạn cần nhé.")
    if re.search(
        r"\b(tam biet|hen gap lai|mai .*hoi tiep|bye(?: bye| bot| ban)?)\b", q
    ):
        return Answer("GREETING", "Hẹn gặp lại bạn nhé!")
    if re.fullmatch(r"(?:bot|ad|ban|tro ly|uth) oi|alo(?: bot)?", q):
        return Answer("GREETING", "Mình đây, bạn cần mình giúp gì?")
    if re.search(r"(ke|viet|lam) .*chuyen cuoi", q):
        return Answer(
            "OFF_TOPIC_BLOCKED",
            "Mình chỉ hỗ trợ thông tin và học vụ UTH. Bạn có thể hỏi mình về trường, lịch học hoặc học phí nhé.",
        )
    return None


def now_vn():
    return datetime.now(VIETNAM)


def _with_deadline(item, now):
    # Recalculate on every request, including when the profile came from cache.
    if item["status"] not in ("pending", "overdue"):
        return item
    raw = str(item.get("deadline") or "")
    try:
        due = datetime.fromisoformat(raw)
        if len(raw) == 10:
            due = due.replace(hour=23, minute=59, second=59)
        due = due.astimezone(VIETNAM) if due.tzinfo else due.replace(tzinfo=VIETNAM)
    except ValueError:
        return dict(item, daysLeft=None, deadline="")
    elapsed = due < now or item["status"] == "overdue"
    days = (due.date() - now.date()).days
    return dict(
        item,
        deadline=due.strftime("%Y-%m-%d %H:%M"),
        daysLeft=min(-1, days) if elapsed else days,
    )


def _deadline(item):
    return str(item.get("deadline") or "").replace("T", " ")[:16]


def _days(item):
    try:
        return int(item.get("daysLeft"))
    except (ValueError, TypeError):
        return None


def coursework(q, previous, last_reply, student, parent):
    if re.search(
        r"\b(nop o dau|bam (?:vao )?dau|cach nop|nop bai o dau|lam sao (?:de )?nop|nop (?:bai )?(?:tap )?nhu the nao)\b",
        q,
    ):
        return Answer(
            "ASSIGNMENTS",
            "Mở **Elearning**, chọn môn rồi chọn bài cần nộp. Bạn cũng có thể bấm biểu tượng máy bay nếu có nhắc hạn. Kiểm tra trạng thái sau khi bấm **Nộp bài** nhé.",
        )
    if re.search(
        r"(?:van|con) (?:hien|bao|ghi)|(?:vua|da) nop .*chua (?:thay|cap nhat)", q
    ):
        return Answer(
            "ASSIGNMENTS",
            "Bạn mở lại bài trên Elearning, kiểm tra thời gian nộp và tệp đính kèm. Nếu vẫn hiện chưa nộp, hãy lưu ảnh xác nhận và báo giảng viên trước hạn.",
        )
    if re.search(r"\b(?:nop (?:bai )?(?:muon|tre)|tre deadline)\b", q):
        return Answer(
            "ASSIGNMENTS",
            "Mỗi bài có thể có quy định nộp muộn riêng. Bạn xem mục nộp bài trên Elearning, nếu đã khóa thì liên hệ giảng viên kèm bài làm và thời điểm gặp sự cố nhé.",
        )
    items = student.get("assignments")
    if not isinstance(items, list) or any(
        not isinstance(a.get("title"), str)
        or not a["title"].strip()
        or a.get("status") not in ("pending", "submitted", "graded", "overdue")
        for a in items
    ):
        advice = (
            "Anh chị nhờ cháu kiểm tra trực tiếp trên Elearning nhé."
            if parent
            else "Bạn kiểm tra trực tiếp trên Elearning nhé."
        )
        return Answer(
            "ASSIGNMENTS", "Mình chưa tải được đầy đủ trạng thái bài tập. " + advice
        )
    if not items:
        return Answer(
            "ASSIGNMENTS",
            "Hiện Elearning không có bài tập nào trong danh sách của cháu."
            if parent
            else "Hiện Elearning không có bài tập nào trong danh sách của bạn.",
        )
    owner = ("Cháu " if parent else "") + student["name"]
    now = now_vn()
    items = [_with_deadline(a, now) for a in items]
    # Select the referenced task before filtering its status. A submitted lab may
    # still be mentioned in the same question as pending work.
    lab = re.search(r"\blab\s*0*(\d{1,5})\b", q)
    code = re.search(r"\b[a-z]{2,5}\d{3,}\b", q)
    if lab:
        tag = rf"\blab\s*0*{lab[1]}\b"
        specific = [a for a in items if re.search(tag, norm(a.get("title") or ""))]
    elif code:
        specific = [a for a in items if norm(a.get("courseCode") or "") == code[0]]
    else:
        specific = [
            a
            for a in items
            if any(
                len(label.split()) >= 2
                and label
                not in {
                    "bai tap",
                    "bai tap lon",
                    "bai nhom",
                    "thuc hanh",
                    "bai tap nhom",
                }
                and f" {label} " in f" {q} "
                for label in (
                    norm((a.get("title") or "").split(":")[0]),
                    norm((a.get("courseName") or "").split("&")[0]),
                )
            )
        ]
    named_course = re.search(
        r"\bmon (?!nao\b|gi\b|do\b|co\b|hoc nao\b|can\b|sap\b|gan\b|chua\b|da\b)", q
    )
    if named_course and not (lab or code or specific):
        specific = _match_subject(q, items, "courseName", "courseCode")
    if (lab or code or named_course) and not specific:
        return Answer(
            "ASSIGNMENTS",
            "Mình chưa tìm thấy bài này trên Elearning. Bạn kiểm tra lại tên bài hoặc mã môn nhé.",
        )
    if specific:
        items = specific
        if len(items) == 1 and items[0]["status"] in ("submitted", "graded"):
            item = items[0]
            when = (
                f" lúc **{item['submissionDate']}**"
                if item.get("submissionDate")
                else ""
            )
            score = (
                f"Điểm **{item['score']}/10**."
                if item.get("score") is not None
                else "Bài đang chờ chấm."
            )
            due = (
                f" Hạn nộp **{_deadline(item)}**."
                if "han" in q and _deadline(item)
                else ""
            )
            subject = f" môn **{item['courseName']}**" if item.get("courseName") else ""
            return Answer(
                "ASSIGNMENTS",
                f"Elearning đã ghi nhận **{item.get('title')}**{subject}{when}. {score}{due}",
            )
    pending = sorted(
        [a for a in items if a["status"] in ("pending", "overdue")],
        key=lambda a: (_days(a) if _days(a) is not None else 99999, _deadline(a)),
    )

    # Resolve references against actual assignment titles, in the order we just displayed.
    if re.search(r"\b(cai|bai|mon) (?:sau|dau|thu hai|thu 2|dau tien)\b", q):
        ordered = sorted(
            [a for a in items if a.get("title") and norm(a["title"]) in last_reply],
            key=lambda a: last_reply.index(norm(a["title"])),
        )
        index = 1 if re.search(r"\b(sau|thu hai|thu 2)\b", q) else 0
        if len(ordered) <= index:
            return Answer(
                "CLARIFY",
                "Bạn nói tới bài nào trên Elearning? Cho mình tên bài hoặc môn nhé.",
            )
        a = ordered[index]
        return Answer(
            "ASSIGNMENTS",
            f"**{a['title']}** có hạn nộp **{_deadline(a) or 'chưa được công bố'}**.",
        )

    status = re.search(
        r"(nop chua|nop roi|vua nop|kiem tra lai|da nop chua|nop xong|nop thanh cong)",
        q,
    )
    if status and not re.search(r"bai (?:tap )?nao .*nop roi", q):
        refs = q + " " + previous
        if "kiem tra lai" in q or "vua nop" in q or "nop roi" in q:
            refs += " " + last_reply
        matches = [a for a in items if a.get("title") and norm(a["title"]) in refs]
        if not matches and len(items) == 1:
            matches = items
        if len(matches) != 1:
            return Answer(
                "CLARIFY",
                "Bạn muốn mình kiểm tra bài nào? Cho mình tên bài trên Elearning nhé.",
            )
        a = matches[0]
        if a["status"] in ("submitted", "graded"):
            when = f" lúc **{a['submissionDate']}**" if a.get("submissionDate") else ""
            return Answer(
                "ASSIGNMENTS", f"Elearning đã ghi nhận bạn nộp **{a['title']}**{when}."
            )
        return Answer(
            "ASSIGNMENTS",
            f"**{a['title']}** vẫn hiển thị chưa nộp trên Elearning. Bạn kiểm tra lại biên nhận nếu vừa nộp nhé.",
        )

    if re.search(r"\b(da nop|cho cham|da cham|diem bai|cham diem|ket qua bai)\b", q):
        submitted = [a for a in items if a["status"] in ("submitted", "graded")]
        if "cho cham" in q:
            submitted = [a for a in submitted if a["status"] == "submitted"]
        elif "da cham" in q:
            submitted = [a for a in submitted if a["status"] == "graded"]
        if not submitted:
            return Answer(
                "ASSIGNMENTS", "Mình chưa thấy bài đã nộp phù hợp trên Elearning."
            )
        # Only match distinctive terms, never question words such as 'mấy' in 'mấy điểm'.
        words = set(re.findall(r"\b\w{4,}\b", q)) - {
            "nhung",
            "duoc",
            "diem",
            "cham",
            "elearning",
            "nhieu",
            "dang",
            "chau",
            "minh",
            "trong",
            "tinh",
            "tren",
            "thanh",
            "chua",
            "khong",
        }
        selected = [
            a
            for a in submitted
            if words.intersection(
                norm(
                    " ".join(
                        a.get(k) or "" for k in ("courseCode", "courseName", "title")
                    )
                ).split()
            )
        ]
        submitted = selected or submitted
        if re.search(r"bao nhieu bai|may bai|dem ", q):
            return Answer("ASSIGNMENTS", f"Có **{len(submitted)} bài** đã nộp phù hợp.")
        rows = []
        for a in submitted:
            result = (
                f"Điểm **{a['score']}/10**"
                if a.get("score") is not None
                else "Đang chờ chấm"
            )
            feedback = f" — {a['feedback']}" if a.get("feedback") else ""
            rows.append(
                f"- **{a.get('courseName')}** ({a.get('courseCode')}): {a.get('title')} — {result}{feedback}"
            )
        return Answer(
            "ASSIGNMENTS", f"Bài tập {owner} đã nộp trên Elearning:\n" + "\n".join(rows)
        )

    if "qua han" in q:
        overdue = [a for a in pending if (_days(a) or 0) < 0]
        if overdue:
            return Answer(
                "ASSIGNMENTS",
                "Bài đã quá hạn trên Elearning:\n"
                + "\n".join(f"- {a.get('title')} ({_deadline(a)})" for a in overdue),
            )
        if any(_days(a) is None for a in pending):
            return Answer(
                "ASSIGNMENTS",
                "Có bài chưa rõ hạn, mình chưa thể kiểm tra hết các bài quá hạn.",
            )
        return Answer("ASSIGNMENTS", "Mình chưa thấy bài nào quá hạn mà chưa nộp.")
    window = re.search(r"(\d+) ngay (?:toi|nua|sap toi)", q)
    if window or "hom nay" in q or "ngay mai" in q:
        low = 1 if "ngay mai" in q else 0
        high = int(window[1]) if window else low
        span = (
            f"trong {high} ngày tới" if window else ("ngày mai" if low else "hôm nay")
        )
        if any(_days(a) is None for a in pending):
            return Answer(
                "ASSIGNMENTS",
                "Có bài chưa rõ hạn nộp nên mình chưa thể lọc chính xác. Bạn kiểm tra lại trên Elearning nhé.",
            )
        pending = [a for a in pending if low <= _days(a) <= high]
        if not pending:
            return Answer(
                "ASSIGNMENTS", f"Không có bài tập nào đang chờ nộp đến hạn {span}."
            )
    if re.search(r"\b(dem|may bai|bao nhieu bai|so luong bai)\b", q):
        return Answer("ASSIGNMENTS", f"Còn **{len(pending)} bài** chưa nộp.")
    urgent = re.search(
        r"(lam .*truoc|nop .*truoc|lam truoc|nop truoc|gap nhat|som nhat|gan nhat|uu tien|can lam|han nop|han cuoi|sap het han)",
        q,
    )
    if not pending:
        return Answer("ASSIGNMENTS", "Elearning hiện không có bài nào đang chờ nộp.")
    if any(_days(a) is None or not _deadline(a) for a in pending):
        return Answer(
            "ASSIGNMENTS",
            "Có bài chưa rõ hạn nên mình chưa thể xác định chính xác thứ tự. Bạn kiểm tra Elearning nhé.",
        )
    if any(_days(a) < 0 for a in pending):
        late = [a for a in pending if _days(a) < 0]
        upcoming = [a for a in pending if _days(a) >= 0]
        message = (
            f"{owner} có bài chưa nộp đã quá hạn. Bạn kiểm tra với giảng viên xem còn được nộp không nhé. "
            + " ".join(f"{a.get('title')} ({_deadline(a)})." for a in late)
        )
        if upcoming:
            message += f" Bài sắp đến hạn nhất là {upcoming[0].get('title')} ({_deadline(upcoming[0])})."
        return Answer("ASSIGNMENTS", message)
    if specific and len(pending) == 1 and re.search("han|ngay may|khi nao", q):
        item = pending[0]
        days = _days(item)
        remaining = "hôm nay" if days == 0 else f"còn {days} ngày"
        return Answer(
            "ASSIGNMENTS",
            f"{owner} cần nộp **{item['title']}** trước **{_deadline(item)}** ({remaining}).",
        )
    if "ten mon" in q and urgent:
        return Answer(
            "ASSIGNMENTS", str(pending[0].get("courseName") or "Chưa có tên môn.")
        )

    def describe(a):
        days = _days(a)
        remaining = "hôm nay" if days == 0 else f"còn {days} ngày"
        return f"**{a.get('title')}** ({a.get('courseName')}), hạn **{_deadline(a)}** ({remaining})"

    if not urgent:
        return Answer(
            "ASSIGNMENTS",
            f"{owner} còn **{len(pending)} bài** chưa nộp trên Elearning:\n"
            + "\n".join("- " + describe(a) for a in pending),
        )
    lead = (
        "Nếu thời gian có hạn, hãy làm trước"
        if "ranh" in q
        else f"Bài cần ưu tiên của {owner} là"
    )
    reply = f"{lead} {describe(pending[0])} vì đây là hạn gần nhất."
    if len(pending) > 1 and not re.search("chi noi|ngan gon", q):
        reply += f" Kế tiếp là {describe(pending[1])}."
    return Answer("ASSIGNMENTS", reply)


def _session(item):
    """Use the period on the timetable first. The demo evening slot begins at 17:45."""
    period = re.search(r"\d+", str(item.get("period") or ""))
    if period:
        first = int(period[0])
        return "sang" if first <= 6 else ("chieu" if first <= 10 else "toi")
    clock = re.match(r"(\d{1,2}):(\d{2})", item.get("time") or "")
    if clock:
        minutes = int(clock[1]) * 60 + int(clock[2])
        return "sang" if minutes < 720 else ("chieu" if minutes < 1065 else "toi")
    return None


def timetable(q, previous, last_reply, student, parent, *, followup=""):
    schedule = student.get("schedule") or []
    note = ""
    if schedule and not re.search(r"hom nay|ngay mai|^mai ", q):
        schedule, note = week_rows(schedule, now_vn().date(), q)
        if not schedule:
            return Answer("SCHEDULE", note)
    answer = _timetable(q, previous, schedule, student, parent, followup)
    if note and answer.intent == "SCHEDULE":
        return Answer(
            "SCHEDULE", note + answer.text.replace("**tuần này**", "**trong lịch này**")
        )
    return answer


def _timetable(q, previous, schedule, student, parent, followup):
    if re.search(r"(xem|tim|mo) .*lich hoc .*o dau|cach xem lich", q):
        return Answer(
            "SCHEDULE",
            "Bạn vào **Cổng sinh viên → Thời khóa biểu** để xem lịch theo ngày. Mình cũng có thể tra giúp nếu bạn cho biết thứ hoặc tên môn.",
        )
    if not schedule:
        return Answer(
            "SCHEDULE",
            "Mình chưa thấy lịch học trong hồ sơ. Bạn xem lại học kỳ trên cổng sinh viên nhé.",
        )
    if "hom nay" in q or "ngay mai" in q or q.startswith("mai "):
        day = now_vn().date() + timedelta(days=int("hom nay" not in q))
        if any(x.get("date") for x in schedule):
            schedule = [x for x in schedule if x.get("date") == day.isoformat()]
            if not schedule:
                return Answer(
                    "SCHEDULE",
                    f"Mình chưa thấy lịch ghi ngày {day:%d/%m/%Y}. Bạn kiểm tra tuần đang chọn trên thời khóa biểu nhé.",
                )
        else:
            return Answer(
                "SCHEDULE",
                "Lịch hiện có chỉ ghi thứ, chưa có ngày cụ thể nên mình chưa thể xác nhận buổi học đó.",
            )
    by_room = re.search(r"\bphong (?:lab )?[a-z]+\d* \d+\b", q)
    if by_room:
        schedule = [
            x
            for x in schedule
            if x.get("room")
            and re.sub(r"^lab ", "", norm(x["room"]))
            == re.sub(r"^phong (?:lab )?", "", by_room[0])
        ]
        if not schedule:
            return Answer(
                "SCHEDULE",
                "Mình chưa thấy buổi học nào ở phòng đó trong thời khóa biểu.",
            )
    days = weekdays(q)
    if (
        not days
        and not re.search(r"hom nao|ngay nao|thu may|ca tuan|tuan nay", q)
        and re.search(r"(gio|phong|giang vien|ai day|thay nao|co nao)", q)
    ):
        days = weekdays(previous)
    owner = ("Cháu " if parent else "") + student["name"]
    day_labels = " và ".join(label for day, label in LABEL.items() if day in days)
    if days:
        schedule = [x for x in schedule if x["day"].upper() in days]
        if not schedule:
            return Answer(
                "SCHEDULE",
                f"**{day_labels}** {owner} không có lịch học trong thời khóa biểu này.",
            )
    requested = set(re.findall(r"\b(?:buoi|ca) (sang|chieu|toi)\b", q))
    if len(requested) == 1:
        session = next(iter(requested))
        session_label = {"sang": "sáng", "chieu": "chiều", "toi": "tối"}[session]
        if any(_session(x) is None for x in schedule):
            return Answer(
                "SCHEDULE",
                "Có tiết chưa ghi giờ, mình chưa thể lọc chính xác theo buổi.",
            )
        schedule = [x for x in schedule if _session(x) == session]
        if not schedule:
            return Answer(
                "SCHEDULE",
                f"Mình không thấy lịch học buổi {session_label} trong khoảng bạn hỏi.",
            )
    # Match complete subject phrases, never select by generic words like 'học' or 'phòng'.
    matches = [x for x in schedule if x.get("course") and norm(x["course"]) in q]
    named_subject = re.search(r"\bmon (?!gi\b|nao\b|do\b|nay\b|hoc nao\b|hoc gi\b)", q)
    if not matches and named_subject:
        matches = _match_subject(q, schedule, "course", "courseCode")
        if not matches:
            return Answer(
                "SCHEDULE",
                "Mình chưa thấy môn này trong lịch học đang có. Bạn kiểm tra lại mã lớp học phần hoặc tuần học nhé.",
            )
    if (
        not matches
        and not re.search(DAY, q)
        and re.search("phong|may gio|ai day|bat dau|giang vien", q)
    ):
        matches = [
            x for x in schedule if x.get("course") and norm(x["course"]) in previous
        ]
    if matches:
        schedule = matches
    if len(schedule) == 1 and followup:
        item = schedule[0]
        day = re.sub(r"^T(\d)$", r"Thứ \1", item["day"])
        if re.fullmatch(r"(?:hoc |o |hoc o )?phong nao(?: ay| vay| nhi| a)*", followup):
            return Answer(
                "SCHEDULE",
                f"{day}, {owner} học ở phòng **{item.get('room') or 'chưa cập nhật'}**.",
            )
        if re.fullmatch(
            r"(?:mon do )?(?:ai day|giang vien la ai)(?: ay| vay| nhi| a)*", followup
        ):
            teacher = item.get("lecturer")
            if not teacher:
                return Answer("SCHEDULE", "Buổi này chưa có tên giảng viên trên lịch.")
            return Answer(
                "SCHEDULE",
                f"**{teacher}** dạy lớp của {owner} vào {day}, phòng {item.get('room') or 'chưa cập nhật'}.",
            )
        if re.fullmatch(r"(?:hoc o |o )?co so (?:may|nao)(?: vay| nhi| a)?", followup):
            return Answer(
                "SCHEDULE",
                f"{day} học ở **{item['campus']}**, phòng **{item['room']}**.",
            )
        if re.fullmatch(
            r"(?:bao gio |may gio )?(?:ket thuc|tan hoc|bat dau)(?: luc nao| luc may gio| may gio)?(?: vay| nhi| a)?",
            followup,
        ):
            times = re.split(r"\s*[-–]\s*", item.get("time") or "")
            if len(times) == 2 and all(times):
                when = (
                    f"bắt đầu lúc **{times[0]}**"
                    if "bat dau" in followup
                    else f"kết thúc lúc **{times[1]}**"
                )
                return Answer("SCHEDULE", f"Buổi học {day} {when}.")
    if (
        len(schedule) == 1
        and not days
        and not by_room
        and not re.search(
            "thu may|hom nao|ngay nao|tan hoc|ket thuc|va phong|ai day.*phong|phong.*ai day|giang vien|la ai|co so nao",
            q,
        )
        and re.search("phong|may gio|bat dau|ai day", q)
    ):
        x = schedule[0]
        if "phong" in q:
            return Answer("SCHEDULE", f"**{x['course']}** học ở phòng **{x['room']}**.")
        if "ai day" in q:
            return Answer(
                "SCHEDULE",
                f"Giảng viên môn **{x['course']}** là {x['lecturer'] or 'chưa xác định'}.",
            )
        return Answer(
            "SCHEDULE",
            f"**{x['course']}** bắt đầu lúc **{x['time'].split('-')[0].strip()}**.",
        )
    if (
        len(schedule) > 1
        and not days
        and re.search(r"^(?:hoc )?(?:phong nao|may gio|ai day)", q)
    ):
        return Answer(
            "CLARIFY", "Bạn muốn xem môn nào? Mình thấy nhiều buổi trong lịch."
        )
    week_label = (
        "tuần sau"
        if re.search("tuan sau|tuan toi", q)
        else ("tuần trước" if "tuan truoc" in q else "tuần này")
    )
    label = day_labels or week_label
    lines = [
        f"- **{x['day']}**: {x['course']} — {x['time']} | Phòng **{x['room']}** ({x.get('campus') or 'chưa rõ cơ sở'}) | GV: {x.get('lecturer') or 'chưa rõ'}"
        for x in schedule
    ]
    for d, day_label in LABEL.items():
        if d in days and not any(x["day"] == d for x in schedule):
            lines.append(f"- {day_label} không có lịch học.")
    detail = ""
    if requested:
        sessions = [_session(x) for x in schedule]
        if None not in sessions:
            detail = f", {sessions.count('sang')} buổi sáng, {sessions.count('chieu')} buổi chiều, {sessions.count('toi')} buổi tối"
    return Answer(
        "SCHEDULE",
        f"Lịch học **{label}** của {owner} ({len(schedule)} buổi{detail}):\n"
        + "\n".join(lines),
    )


def _match_subject(q, courses, name_key, code_key):
    by_code = [c for c in courses if c.get(code_key) and norm(c[code_key]) in q.split()]
    ranked = []
    if not by_code:
        if re.search(r"\b[a-z]{2,5}\d{3,}\b", q):
            return []
        from difflib import SequenceMatcher

        tokens = q.split()
        for course in courses:
            name = norm(course.get(name_key) or "").split()
            match = SequenceMatcher(
                None, name, tokens, autojunk=False
            ).find_longest_match()
            phrase = " ".join(name[match.a : match.a + match.size])
            if phrase in {
                "dai cuong",
                "co ban",
                "ky thuat",
                "nang cao",
                "cong trinh",
                "lap trinh",
                "he thong",
                "quan tri",
                "chuyen nganh",
            }:
                continue
            if match.size >= 2 or (
                match.size == 1
                and len(phrase) >= 4
                and phrase
                not in {
                    "diem",
                    "cong",
                    "tinh",
                    "trinh",
                    "thuc",
                    "phan",
                    "thong",
                    "phap",
                    "luat",
                    "tieng",
                    "khoa",
                    "huong",
                    "thanh",
                    "chuyen",
                    "nganh",
                    "trung",
                }
            ):
                ranked.append((match.size, course))
        best = max((size for size, _ in ranked), default=0)
        selected = [c for size, c in ranked if size == best]
    else:
        selected = by_code
    return selected


def _course_grades(q, student, parent):
    """Match identifiers or consecutive words in the course name, never isolated generic tokens."""
    if re.search(
        r"\b(lich thi|phong thi|ngay thi|gio thi|thi (?:luc nao|ngay nao|o dau))\b", q
    ) and re.search(r"\b(mon|toi|minh|em|chau|con|cuoi ky|giua ky)\b", q):
        return Answer(
            "EXAM",
            "Mình chưa có dữ liệu lịch thi và phòng thi của môn này. Bạn kiểm tra thông báo thi của lớp học phần hoặc hỏi Phòng Đào tạo nhé.",
        )
    if not re.search(r"\b(diem|chuyen can)\b", q) or re.search(
        r"\b(neu|gia su|cai thien|hoc lai|rot|chua dat|hoc bong|quy dinh|diem chuan|cao nhat|thap nhat|tong ket hoc ky|bai tap|nop|diem ren luyen|gpa|cpa|tot nghiep|thang diem|tinh diem|bao nhieu mon|may mon|mon nao|cac mon|nhung mon|dang hoc|tung mon|diem trung binh)\b",
        q,
    ):
        return None
    courses = student.get("coursesDetail") or []
    if not re.search(r"\b(mon|[a-z]{2,5}\d{3,})\b", q):
        return None
    selected = _match_subject(q, courses, "name", "code")
    if not selected:
        return Answer(
            "GPA",
            "Mình chưa tìm thấy môn này trong bảng điểm hiện có. Bạn gửi mã học phần để mình tra lại nhé.",
        )
    if len(selected) > 1 and not all(norm(c["code"]) in q.split() for c in selected):
        return Answer(
            "CLARIFY",
            "Bạn hỏi môn nào trong các môn này? "
            + ", ".join(f"{c['name']} ({c['code']})" for c in selected),
        )
    owner = ("cháu " if parent else "") + student["name"]
    aspects = [
        ("giua ky", "midterm", "giữa kỳ"),
        ("cuoi ky", "finalExam", "cuối kỳ"),
        ("chuyen can", "attendance", "chuyên cần"),
        ("tong ket", "score10", "tổng kết"),
    ]
    fields = [(attr, label) for key, attr, label in aspects if key in q] or [
        ("score10", "tổng kết")
    ]
    lines = []
    for c in selected:
        values = []
        for field, label in fields:
            letter = (
                f" ({c['scoreLetter']})"
                if field == "score10" and c.get("scoreLetter")
                else ""
            )
            value = (
                f"**{c[field]}/10**{letter}"
                if c.get(field) is not None
                else "chưa có điểm"
            )
            values.append(f"{label} {value}")
        lines.append(
            f"Điểm môn **{c['name']}** ({c['code']}) của {owner}"
            + (" gồm " if len(values) > 1 else " · ")
            + ", ".join(values)
            + "."
        )
    return Answer("GPA", "\n".join(lines))


def study(q, previous, student, parent):
    if re.search(r"du tin.*(?:xong|tot nghiep)|chi can.*tin chi.*tot nghiep", q):
        return Answer(
            "GRADUATION",
            "Đủ tín chỉ mới là một điều kiện. Bạn còn cần kiểm tra các học phần bắt buộc, điểm tích lũy và chuẩn đầu ra áp dụng cho khóa của mình trên chương trình đào tạo.",
        )
    if re.search(r"(?:nang|keo|cai thien).*cpa|du lieu gi.*tinh", q) and "mon" not in q:
        return Answer(
            "GPA",
            "Để ước tính CPA, mình cần số tín chỉ đã tính vào CPA, CPA hiện tại, số tín và điểm dự kiến của từng môn. Nếu học cải thiện, bạn cho mình biết cả điểm cũ và cách trường tính điểm học lại nhé.",
        )
    if re.search(r"(?:gpa.*cpa|cpa.*gpa).*(phan biet|khac|la gi)|phan biet.*gpa", q):
        return Answer(
            "GPA",
            "Trên cổng này, **GPA** là điểm trung bình một học kỳ, còn **CPA** là điểm trung bình tích lũy từ đầu khóa. Nếu bạn muốn xem tiến độ cả chương trình thì xem CPA nhé.",
        )
    if not student:
        return None
    name = ("Cháu " if parent else "") + student["name"]
    if (
        re.search(r"\bno mon\b", q)
        and re.search(r"\b(?:chau|con|em|minh|toi)\b", q)
        and not re.search(
            r"\b(?:neu|gia su|quy dinh|dieu kien|hoc lai|hoc bong|tot nghiep)\b", q
        )
    ):
        return _failed_courses(student)
    if re.search(CREDITS, q) or (
        re.search(CREDITS, previous)
        and re.search(r"con bao nhieu|tong phai hoc|tong.*bao nhieu|them \d+", q)
    ):
        if re.search(
            r"tien|hoc phi|gia |dang ky|toi da (?:bao|may|duoc)|toi thieu|vuot|hoc bong|moi tin|mot tin|1 tin chi|quy che|dieu kien|truong hop|tin hoc|thang diem|trung binh",
            q,
        ):
            return None
        acc, total = student.get("accumulatedCredits"), student.get("requiredCredits")
        if acc is None or not total:
            return Answer(
                "CREDITS",
                "Mình chưa đủ dữ liệu tín chỉ của chương trình để tính phần còn thiếu.",
            )
        remaining = max(0, total - acc)
        extra = re.search(r"(?:qua|dat|them|tich luy|hoc) (?:them )?(\d+) tin", q)
        if extra and re.search(r"\b(neu|gia su|them)\b", q):
            k = int(extra[1])
            return Answer(
                "CREDITS",
                f"Nếu cả {k} tín chỉ mới được tính vào chương trình, bạn sẽ còn thiếu **{max(0, remaining - k):g} tín chỉ** (hiện còn {remaining:g}).",
            )
        if (
            "ngan gon" in q
            or "chi can so" in q
            or (re.search(CREDITS, previous) and q.startswith("con bao nhieu"))
        ):
            return Answer("CREDITS", f"Còn thiếu **{remaining:g} tín chỉ**.")
        if "tong" in q and "phai hoc" in q:
            return Answer(
                "CREDITS", f"Toàn chương trình của bạn yêu cầu **{total:g} tín chỉ**."
            )
        unit = "TC" if parent else "tín chỉ"
        return Answer(
            "CREDITS",
            f"**{name}** đã tích lũy **{acc:g}/{total:g} tín chỉ**, còn thiếu **{remaining:g} {unit}**.",
        )
    if (
        re.search("tu luc nhap hoc|tu dau khoa|tich luy", q)
        and (
            re.search("gpa|cpa|diem trung binh", q)
            or (
                re.search("gpa|cpa|diem trung binh", previous)
                and not re.search(WORK + "|" + MONEY + "|" + TIMETABLE, q)
            )
        )
        and not re.search(
            "la gi|quy che|cong thuc|cach tinh|hoc bong|neu |gia su|cai thien|nang len|he 10|thang 10",
            q,
        )
    ):
        return Answer(
            "GPA",
            f"Tính từ đầu khóa, CPA tích lũy của {name} là **{student['cpa4']}/4.00**.",
        )
    if "de hieu" in q and re.search("diem|cpa|gpa", previous):
        return Answer(
            "GPA",
            f"Tính chung các học kỳ từ khi nhập học, điểm trung bình là **{student['cpa4']} trên 4**. Điểm của một học kỳ riêng có thể khác mức này.",
        )
    if re.search(r"\b(gpa|cpa|diem trung binh|diem ren luyen|diem tich luy)\b", q):
        if re.search(
            r"neu |gia su|mon |cai thien|nang len|keo len|thang 10|he 10|xep loai|hoc bong|quy dinh|dieu kien|cach tinh|cong thuc|dat loai|bao nhieu thi|canh bao|la gi|bao nhieu de|hoc lai|rot|tot nghiep|cua truong|quy che|he so|quy doi",
            q,
        ):
            return None
        if not re.search(
            r"\b(minh|toi|em|tui|chau|con|tao|hien tai|ky nay|ky gan nhat|cho xem)\b", q
        ):
            return None
        metrics = []
        if "gpa" in q or "diem trung binh" in q:
            metrics.append(("GPA học kỳ", f"{student['gpa4']}/4.00"))
        if (
            "cpa" in q
            or "diem tich luy" in q
            or ("diem trung binh" in q and "ky nay" not in q)
            or "gpa cua toi" in q
        ):
            metrics.append(("CPA tích lũy", f"{student['cpa4']}/4.00"))
        if "ren luyen" in q:
            metrics.append(("Điểm rèn luyện", f"{student['trainingPoint']}/100"))
        if metrics:
            if any(value.startswith("None/") for _, value in metrics):
                return Answer(
                    "GPA",
                    "Mình chưa thấy đầy đủ các điểm bạn hỏi trong hồ sơ hiện tại.",
                )
            label, value = metrics[0]
            owner = "cháu " + student["name"] if parent else name
            reply = f"{label} của {owner} là **{value}**."
            if len(metrics) > 1:
                reply += " " + " ".join(
                    f"{label} là **{value}**." for label, value in metrics[1:]
                )
            return Answer("GPA", reply)
    if re.search(r"\b(minh|tui|em|toi|chau|con|nganh do)\b", q) and not re.search(
        r"thoi khoa bieu|dau khoa|lich hoc|lop hoc phan|dang ky|chuyen nganh|ngoai khoa|clb|thanh tich|mo lop|van phong|giay|hoc bong|tuyen sinh|lop hoc phan|thong tin ca nhan|chung chi|khoa hoc|dieu kien|thanh tich",
        q,
    ):
        fields = []
        if re.search(r"\blop\b", q):
            fields.append("lớp **" + student["classId"] + "**")
        if re.search(r"\bnganh\b", q) and "nganh do" not in q:
            fields.append("ngành **" + student["major"] + "**")
        if re.search(r"\bkhoa\b", q) and not re.search(
            r"khoa tuyen|khoa nhap hoc|khoa tot nghiep", q
        ):
            fields.append("khoa **" + student["faculty"] + "**")
        if fields:
            return Answer("IDENTITY", f"{name} học " + ", ".join(fields) + ".")
    return None


COURSE_CHANGE = r"^(?:(?:the|vay|a) )?(?:con|nham(?: y (?:minh|em|toi) la)?|y (?:minh|em|toi) la) mon "
GRADE_PART = r"\b(?:giua ky|cuoi ky|chuyen can|tong ket)\b"
SCHEDULE_DETAIL = r"\b(?:ai day|giang vien|phong nao|may gio|bat dau|ket thuc|tan hoc|co so (?:may|nao))\b"
BACK = r"\b(?:quay lai|tro lai|luc nay|hoi nay|ban nay)\b"


def _grade_words(q):
    q = re.sub(r"\bgk\b", "giua ky", q)
    return re.sub(r"\bck\b", "cuoi ky", q)


def _resume(q, history, student, parent):
    """Follow an explicit topic across interruptions, a short fragment only within its topic.

    Only user turns supply selectors. Look up grades and timetable again in the
    authenticated profile, even when a previous reply already included a value.
    """
    if re.search(
        WORK
        + "|"
        + MONEY
        + r"|\b(?:lich thi|phong thi|thi lai|gpa|cpa|neu|gia su|thu vien|hoc bong|diem ren luyen|thi khi nao|quy dinh)\b",
        q,
    ):
        return None
    words = _grade_words(q)
    resume = re.search(BACK, q)
    change_course = re.match(COURSE_CHANGE, q)
    detail = re.search(SCHEDULE_DETAIL, q)
    grade = re.search(GRADE_PART, words) or re.search(r"diem.*mon (?:do|nay|ay)", q)
    if not (grade or detail or change_course or resume):
        return None
    if (
        re.search(r"hom nao|ngay nao|thu may|ca tuan", q)
        or re.search(DAY, q)
        or (
            re.search(
                r"\b(?:[a-z]{2,5}\d{3,}|mon (?!do\b|nay\b|ay\b|luc nay\b|hoi nay\b))", q
            )
            and not change_course
        )
    ):
        return None

    aspect = ""
    for turn in reversed(history):
        if turn["role"] != "user":
            continue
        prev = _grade_words(norm(turn["text"]))
        if (grade and "diem" in prev or detail and "lich" in prev) and re.search(
            BACK, prev
        ):
            resume = True
        if social(prev):
            continue
        if (
            re.search(
                WORK
                + "|"
                + MONEY
                + r"|\b(?:gpa|cpa|diem ren luyen|thu vien|hoc bong|lich thi)\b",
                prev,
            )
            and "phong lab" not in prev
        ):
            if resume:
                continue
            break
        if re.search(DAY, prev) or re.search(r"lich hoc|thoi khoa bieu|hoc mon", prev):
            if detail:
                return timetable(prev + " " + q, "", "", student, parent, followup=q)
            if grade and not resume and re.search(r"\bmon (?:do|nay|ay)\b", q):
                days = {DAYS.get(d, d) for d in re.findall(DAY, prev)}
                classes = student.get("schedule") or []
                if days:
                    classes = [
                        x for x in classes if x.get("day") in {"T" + d for d in days}
                    ]
                elif "mon " in prev:
                    classes = _match_subject(prev, classes, "course", "courseCode")
                else:
                    classes = []
                names = {x["course"] for x in classes if x.get("course")}
                if len(names) == 1:
                    return _course_grades(
                        "diem mon " + norm(names.pop()) + " " + words, student, parent
                    )
            if not resume:
                break
            continue
        if re.search(SCHEDULE_DETAIL, prev):
            if detail or resume:
                continue
            break
        if (
            re.search(r"\bdiem\b", prev)
            or re.search(GRADE_PART, prev)
            or re.match(COURSE_CHANGE, prev)
        ):
            if detail and resume:
                continue
            if not aspect:
                aspect = " ".join(re.findall(GRADE_PART, prev))
            if change_course:
                if re.search(GRADE_PART, words):
                    aspect = ""
                return _course_grades(f"diem {aspect} {words}", student, parent)
            if not grade:
                break
            if re.search(
                r"\b(?:mon (?!do\b|nay\b|ay\b|luc nay\b|hoi nay\b)|[a-z]{2,5}\d{3,}\b)",
                prev,
            ):
                # Keep only the old subject, never inherit a second grade column.
                return _course_grades(
                    "diem mon " + words + " " + re.sub(GRADE_PART, "", prev),
                    student,
                    parent,
                )
            continue
        if not resume:
            break
    if grade and (
        resume
        or re.fullmatch(
            r"(?:(?:the|con|vay|diem|mon do|mon nay|giua ky|cuoi ky|chuyen can|tong ket|thi sao|duoc may|bao nhieu|a|nhi) *)+",
            words,
        )
    ):
        return Answer(
            "CLARIFY", "Bạn muốn xem điểm môn nào? Cho mình tên hoặc mã học phần nhé."
        )
    return None


def _context(q, history):
    """Resolve short corrections without bringing back a topic after a subject change."""
    recent = [norm(t["text"]) for t in reversed(history) if t["role"] == "user"]
    previous = recent[0] if recent else ""
    if not recent:
        return previous
    look_for_day = re.search(r"ai day|giang vien|phong nao|may gio|bat dau", q)
    look_for_total = re.search(r"tong phai hoc|con bao nhieu|tong.*bao nhieu", q)
    if not (look_for_day or look_for_total):
        return previous
    for turn in recent[:4]:
        if look_for_day and re.search(DAY, turn):
            return turn
        if look_for_total and re.search(CREDITS, turn):
            return turn
        if re.search(WORK + "|" + MONEY + r"|thu vien|hoc bong|gpa|cpa", turn):
            break
    return previous


def _scholarship(student):
    note = student.get("scholarshipNote")
    discount = student.get("discountAmount")
    if not note and not discount:
        return Answer(
            "SCHOLARSHIP", "Hồ sơ hiện chưa ghi nhận học bổng hoặc miễn giảm học phí."
        )
    parts = [str(note)] if note else []
    if discount:
        parts.append(f"Miễn giảm học phí **{discount:,.0f} VNĐ**")
    if student.get("paidAmount") is not None:
        parts.append(f"Đã đóng **{student['paidAmount']:,.0f} VNĐ**")
    return Answer("SCHOLARSHIP", ". ".join(parts) + ".")


def _other_fees(student):
    fees = student.get("otherFees") or []
    if not fees:
        return Answer(
            "TUITION", "Mình chưa có dữ liệu các khoản học phí khác của kỳ này."
        )
    paid = sum(f.get("status") == "Đã nộp" for f in fees)
    lines = [f"Học phí khác của {student['name']} đã nộp **{paid}/{len(fees)} khoản**."]
    if paid < len(fees):
        lines.append(f"Còn **{len(fees) - paid}/{len(fees)} khoản** chưa nộp.")
    for item in fees:
        lines.append(
            f"- {item.get('code', '')} · {item.get('name', '')} — {item.get('status') or 'chưa rõ trạng thái'}"
        )
    return Answer("TUITION", "\n".join(lines))


def _deferred_facts(q, student):
    """Identify requests the profile and public FAQ cannot establish."""
    monthly = re.search(r"\b(?:the|ve)(?: gui xe| giu xe| xe)? thang\b", q)
    plate = re.search(r"\bbien so\b", q)
    if (monthly and re.search(r"\b(gui xe|giu xe|bai xe|xe may|o to)\b", q)) or plate:
        details = []
        if monthly:
            details.append(
                "Mình chưa có thông tin đăng ký vé gửi xe tháng. Bạn hỏi nhân viên tại bãi xe về thủ tục nhé."
            )
        if plate:
            details.append(
                "Cổng hiện chưa cung cấp dữ liệu biển số xe cá nhân cho trợ lý."
            )
        return Answer("PARKING", "\n".join(details))
    if re.search(r"\b(so dien thoai|sdt|email|lien lac)\b", q) and re.search(
        r"\b(thay|co giao|giang vien)\b", q
    ):
        return Answer(
            "UNAVAILABLE",
            "Mình chưa có thông tin liên hệ cá nhân của giảng viên. Bạn có thể gửi tin qua lớp học phần trên Elearning.",
        )
    if re.search(r"wi ?fi", q) and re.search("mat khau|password", q):
        return Answer(
            "UNAVAILABLE",
            "Mình chưa có thông tin mật khẩu WiFi của phòng này. Bạn xem hướng dẫn tại phòng hoặc liên hệ bộ phận hỗ trợ mạng nhé.",
        )
    if (
        student
        and re.search(r"ky tuc xa|\bktx\b", q)
        and "phong" in q
        and re.search(r"\b(toi|minh|chau|cua em)\b", q)
    ):
        return Answer(
            "UNAVAILABLE",
            "Hồ sơ hiện chưa có số phòng ký túc xá. Bạn kiểm tra xác nhận đăng ký nội trú nhé.",
        )
    if "hoc bong" in q and re.search(
        "giai ngan|phat tien|chuyen tien|chuyen khoan|vao tai khoan|bao gio.*nhan|khi nao.*nhan",
        q,
    ):
        return Answer(
            "SCHOLARSHIP",
            "Mình chưa có lịch giải ngân học bổng của kỳ này. Bạn kiểm tra thông báo học bổng hoặc hỏi Phòng Công tác sinh viên nhé.",
        )
    return None


def _failed_courses(student):
    courses = student.get("coursesDetail") or []
    failed = [
        c["name"]
        for c in courses
        if c.get("status") == "Chưa đạt" or c.get("scoreLetter") == "F"
    ]
    message = "Mình chưa đủ dữ liệu để kiểm tra nợ môn."
    if courses and all(c.get("status") == "Đạt" for c in courses):
        message = "Theo bảng điểm hiện tại, không có nợ môn nào."
    if failed:
        message = f"Các môn {student['name']} chưa đạt gồm " + ", ".join(failed) + "."
    return Answer("GRADES", message)


def _multiple(q, previous, last_reply, student, parent):
    """Combine independent read-only facts. Leave multi-part policy questions to the KB."""
    if not re.search(r"\b(?:va|voi|kem|lan)\b", q):
        return None
    if "co so" in q and "thu vien" in q and re.search("mo cua|dong cua", q):
        pieces = re.split(r"\bva\b", q)
        if len(pieces) == 2:
            place = next(
                (campus_answer(part) for part in pieces if "co so" in part), None
            )
            library = next(
                (find_curated_answer(part) for part in pieces if "thu vien" in part),
                None,
            )
            if place and library:
                return Answer("CAMPUS", place + "\n\n" + library["reply"])
    if not student:
        return None
    if re.search(
        r"\b(?:quy che|quy dinh|truong|dieu kien|chinh sach|don gia|cai thien|thu tuc|dang ky|he 10|gia su|neu)\b",
        q,
    ):
        return None
    parts = re.split(
        r"\b(?:va|kem|lan|voi ca|voi(?= (?:tin chi|diem|gpa|cpa|hoc phi|cong no|tien hoc|bai tap|lich hoc|hoc bong)))\b",
        q,
    )
    if len(parts) < 2 or len(parts) > 3:
        return None
    answers = []
    for part in parts:
        part = part.strip()
        if re.search(r"\b(no mon|rot mon|mon chua dat)\b", part):
            answers.append(_failed_courses(student))
        elif "hoc bong" in part or "mien giam" in part:
            answers.append(_scholarship(student))
        elif re.search(r"\b(hoc may buoi|lich hoc|thoi khoa bieu)\b", part):
            answers.append(timetable(part, previous, last_reply, student, parent))
        elif "phi khac" in part and "cong no" in q:
            answers.append(_other_fees(student))
        elif re.search(MONEY, part):
            answers.append(
                Answer(
                    "TUITION",
                    f"Công nợ học phí của {student['name']}: **{student['debtAmount']:,.0f} VNĐ**.",
                )
            )
        elif re.search(WORK + r"|\bdo an\b", part):
            item = coursework(part, previous, last_reply, student, parent)
            if not item:
                return None
            answers.append(item)
        elif re.search(
            r"\b(lop|khoa|nganh|cpa|gpa|diem ren luyen|tin|diem trung binh)\b", part
        ):
            fact = study(part + " cua minh", previous, student, parent)
            if not fact:
                return None
            answers.append(fact)
        else:
            return None
    if len({x.intent for x in answers}) < 2 and not (
        "phi khac" in q and "cong no" in q
    ):
        return None
    main = next(
        (x.intent for x in answers if x.intent == "ASSIGNMENTS"), answers[0].intent
    )
    return Answer(main, "\n".join("- " + x.text for x in answers))


def _percent(n, total):
    return f"{100 * n / total:.2f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _absence(q, history, kb):
    """Compare a hypothetical ratio with each applicable source, never infer eligibility."""
    if not re.search(r"\b(?:vang|nghi)\b", q) or "tiet" not in q:
        return None

    def amounts(text):
        return re.search(
            r"\b(?:vang|nghi)(?: hoc)? (\d{1,4})(?: tiet)?(?: tren| trong)?(?: tong)?(?: so)? (\d{1,4}) tiet\b",
            text,
        )

    extra = re.search(r"(?:vang|nghi)(?: hoc)? them (\d{1,4}) tiet", q)
    pair = amounts(q)
    delta = 0
    if extra:
        delta = int(extra[1])
        for t in reversed(history):
            if t["role"] != "user":
                continue
            text = norm(t["text"])
            pair = amounts(text)
            if pair:
                break
            more = re.search(r"(?:vang|nghi)(?: hoc)? them (\d{1,4}) tiet", text)
            if not more:
                break
            delta += int(more[1])
    if not pair:
        if re.search(r"(?:vang|nghi)(?: hoc)?(?: them)? \d+ tiet", q):
            return Answer(
                "CLARIFY",
                "Môn này có tổng cộng bao nhiêu tiết và bạn vắng bao nhiêu tiết? Mình cần cả hai số để tính tỷ lệ.",
            )
        return None
    absent, total = int(pair[1]) + delta, int(pair[2])
    if not 0 <= absent <= total or not total:
        return Answer(
            "CLARIFY",
            "Bạn kiểm tra lại giúp mình tổng số tiết và số tiết vắng nhé. Tổng phải lớn hơn 0 và số tiết vắng không thể vượt tổng.",
        )
    lines = [
        f"Với số bạn đưa, vắng **{absent}/{total} tiết** là **{_percent(absent, total)}**, tương đương có mặt **{_percent(total - absent, total)}**."
    ]
    sources = []
    for item in kb:
        evidence = (item.get("answer") or "").lower().replace("*", "")
        if "thi" not in evidence or "tiết" not in evidence:
            continue
        maximum = re.search(
            r"(?:nghỉ học|vắng) (?:quá|trên) (\d{1,3})\s*% (?:tổng )?số tiết", evidence
        )
        minimum = re.search(
            r"(?:tham gia|có mặt) tối thiểu (\d{1,3})\s*% (?:tổng )?số tiết", evidence
        )
        if maximum and "cấm" in evidence:
            k = int(maximum[1])
            status = "đã vượt" if absent * 100 > total * k else "chưa vượt"
            lines.append(f"- Bạn {status} ngưỡng vắng {k}% trong mục cấm thi.")
        elif minimum and "dự thi" in evidence:
            k = int(minimum[1])
            status = "đạt" if (total - absent) * 100 >= total * k else "chưa đạt"
            lines.append(
                f"- Bạn {status} mức tham dự tối thiểu {k}% trong mục điều kiện dự thi."
            )
        else:
            continue
        sources.append(item["question"])
    if not sources:
        lines.append("Mình chưa có quy định phù hợp để đối chiếu tỷ lệ này.")
    else:
        lines.append(
            "Bạn kiểm tra đề cương môn và xác nhận với giảng viên trước khi quyết định nghỉ thêm nhé. Chỉ dựa vào tỷ lệ này thì chưa thể kết luận bạn có được thi hay không."
        )
    return Answer("ATTENDANCE", "\n".join(lines), tuple(sources))


def _credit_plan(q, previous, student, kb):
    """Separate a hypothetical pace from the permitted registration load."""
    if not re.search(r"\btin\b", q) or re.search(
        r"tien|hoc phi|don gia|tin hoc|hoc bong|chung chi", q
    ):
        return None
    load = re.search(r"\b(\d{1,3}) tin\b", q)
    terms = re.search(r"\b(?:trong|con|sau) (\d{1,2}) (?:hoc )?ky\b", q)
    each = re.search(r"\b(?:moi|mot|tung) (?:hoc )?ky\b", q)
    if each and (
        terms
        or (
            load
            and re.search(
                r"may ky|bao gio du|bao nhieu ky|moi du|du tin|tot nghiep|con may hoc ky",
                q + " " + previous,
            )
        )
    ):
        if not student:
            return Answer(
                "PII_BLOCKED",
                "Bạn đăng nhập để mình tính theo số tín chỉ đã tích lũy nhé.",
            )
        acc, goal = student.get("accumulatedCredits"), student.get("requiredCredits")
        if acc is None or not goal:
            return Answer(
                "CREDITS",
                "Mình cần tổng tín chỉ của chương trình và số tín chỉ đã tích lũy để tính.",
            )
        remaining = max(0, goal - acc)
        if not remaining:
            return Answer(
                "CREDITS",
                "Bạn đã đủ số tín chỉ yêu cầu. Hãy kiểm tra thêm các môn bắt buộc và chuẩn đầu ra.",
            )
        if not float(remaining).is_integer():
            return Answer(
                "CREDITS",
                f"Bạn còn thiếu {remaining:g} tín chỉ. Mình cần danh sách môn và số tín chỉ từng môn để chia theo kỳ.",
            )
        remaining = int(remaining)
        if terms and int(terms[1]) > 0:
            n = int(terms[1])
            low, extra = divmod(remaining, n)
            average = f"{remaining / n:.2f}".rstrip("0").rstrip(".").replace(".", ",")
            split = (
                f"{extra} kỳ {low + 1} tín và {n - extra} kỳ {low} tín"
                if extra
                else f"mỗi kỳ {low} tín"
            )
            plan = f"Để tích lũy {remaining} tín trong {n} kỳ, trung bình cần **{average} tín/kỳ**. Có thể chia thành {split}."
        elif load and int(load[1]) > 0:
            n = int(load[1])
            count = (remaining + n - 1) // n
            plan = f"Bạn còn thiếu **{remaining} tín chỉ**. Nếu mỗi kỳ qua {n} tín, bạn cần **{count} kỳ**. Kỳ cuối còn {remaining - (count - 1) * n} tín."
        else:
            return Answer(
                "CLARIFY",
                "Bạn muốn tính theo bao nhiêu kỳ hoặc bao nhiêu tín mỗi kỳ? Số này cần lớn hơn 0.",
            )
        return Answer(
            "CREDITS",
            plan
            + " Đây là ước tính theo số tín. Bạn còn cần kiểm tra môn tiên quyết, lịch mở lớp và hạn mức từng kỳ.",
        )
    if not load or not re.search(
        r"dang ky|hoc ky he|ky he|ky phu|ky chinh|gioi han", q
    ):
        return None
    summer = re.search(r"\b(?:ky he|ky phu)\b", q)
    value = int(load[1])
    if not value:
        return None
    # Parse only explicit limits in the applicable row of the supplied document.
    limits = set()
    sources = []
    for doc in kb:
        if "tin chi" not in norm(doc.get("question") or ""):
            continue
        for line in (doc.get("answer") or "").splitlines():
            text = line.lower().replace("*", "")
            if summer:
                applies = "học kỳ hè" in text or "học kỳ phụ" in text
            else:
                if "học lực" not in text or "gpa" not in text:
                    continue
                gpa = (student or {}).get("gpa4")
                bound = re.search(r"gpa\s*(≥|>=|<)\s*(\d+(?:[.,]\d+)?)", text)
                if gpa is None or not bound:
                    continue
                applies = (gpa < float(bound[2].replace(",", "."))) == (bound[1] == "<")
            limit = re.search(
                r"tối đa (?:không quá )?(\d+)(?: đến (\d+))? tín chỉ", text
            )
            if applies and limit:
                limits.add((int(limit[1]), int(limit[2] or limit[1])))
                sources.append(doc["question"])
    if len(limits) != 1:
        return Answer(
            "REGISTRATION",
            "Mình chưa xác định được hạn mức áp dụng. Bạn kiểm tra thông báo đăng ký của kỳ và chương trình đang học nhé.",
            tuple(sources),
        )
    low, high = limits.pop()
    term = "học kỳ hè" if summer else "học kỳ chính theo mức GPA hiện có"
    ceiling = str(high) if low == high else f"{low}–{high}"
    verdict = (
        f"**vượt {'ít nhất ' if low != high else ''}{value - high} tín chỉ**"
        if value > high
        else (
            "chưa vượt mức trần này"
            if value <= low
            else "cần kiểm tra giới hạn cụ thể của chương trình"
        )
    )
    return Answer(
        "REGISTRATION",
        f"Đăng ký {value} tín chỉ {verdict}. Tài liệu ghi mức tối đa cho {term} là **{ceiling} tín chỉ**.",
        tuple(sources),
    )


def _focused_facts(q, student, kb, parent):
    """Resolve a specific request before a broad match on 'lớp', 'ngành' or 'điểm'."""
    if "hop phu huynh" in q:
        return Answer(
            "UNAVAILABLE",
            "Mình chưa có lịch họp phụ huynh của kỳ này. Anh chị xem thông báo của khoa hoặc hỏi cố vấn học tập của cháu nhé.",
        )
    if (
        student
        and re.search(r"diem danh|vang mat|nghi hoc", q)
        and re.search(r"buoi nao|vang may|tren lop|vang bao nhieu|da nghi", q)
        and "thi" not in q
    ):
        return Answer(
            "ATTENDANCE",
            "Mình chưa có dữ liệu điểm danh từng buổi. Thời khóa biểu chỉ cho biết lịch lớp, chưa xác nhận được việc có mặt.",
        )
    if "chuyen lop hoc phan" in q or "doi lop hoc phan" in q:
        return Answer(
            "REGISTRATION",
            "Mình chưa thấy hướng dẫn xác nhận có thể chuyển lớp học phần trực tuyến. Bạn hỏi Phòng Đào tạo về lớp muốn chuyển và thời hạn điều chỉnh trước khi hủy lớp hiện tại nhé.",
        )
    if (
        student
        and re.search(r"\b(?:chau|con|minh|em|toi) (?:dang )?hoc (?:o |tai )?co so", q)
        and not re.search(DAY, q)
        and not re.search(r"phong|tuan nay|mon ", q)
    ):
        locations = list(
            dict.fromkeys(
                r["campus"] for r in student.get("schedule") or [] if r.get("campus")
            )
        )
        if locations:
            who = "cháu" if parent else "bạn"
            return Answer(
                "SCHEDULE",
                f"Theo thời khóa biểu, {who} học tại " + " và ".join(locations) + ".",
            )
    if (
        student
        and re.search(r"mon (?:bi )?(?:rot|chua dat|no)", q)
        and re.search("diem thanh phan|giua ky|cuoi ky|chuyen can|diem tung phan", q)
    ):
        failed = [
            c
            for c in student.get("coursesDetail") or []
            if c.get("scoreLetter") == "F" or c.get("status") == "Chưa đạt"
        ]
        if not failed:
            return _failed_courses(student)
        if len(failed) > 1:
            return Answer(
                "CLARIFY",
                "Bạn muốn xem điểm môn nào? " + ", ".join(c["name"] for c in failed),
            )
        parts = (
            "chuyen can giua ky cuoi ky tong ket"
            if "thanh phan" in q or "tung phan" in q
            else " ".join(re.findall(GRADE_PART, q))
        )
        return _course_grades(
            f"diem mon {norm(failed[0]['code'])} {parts}", student, parent
        )
    if (
        re.search(r"\b(?:diem f|mon f|rot mon)\b", q)
        and "hoc lai" in q
        and not re.search(r"hoc phi|bao nhieu tien|cai thien", q)
    ):
        for doc in kb:
            for line in doc.get("answer", "").splitlines():
                if (
                    "Học lại" in line
                    and "điểm" in line
                    and "F" in line
                    and "CPA" in line
                ):
                    return Answer("REGISTRATION", line.strip("- "), (doc["question"],))
    if (
        "cpa" in q
        and "xuat sac" in q
        and re.search(r"can|quy dinh|may cham|bao nhieu", q)
    ):
        for doc in kb:
            found = re.search(
                r"Từ (\d\.\d+) đến (\d\.\d+): Xếp loại Xuất sắc", doc.get("answer", "")
            )
            if found:
                return Answer(
                    "GPA",
                    f"Xếp loại học lực Xuất sắc cần CPA từ **{found[1]} đến {found[2]}** theo thang 4. Nếu xét danh hiệu sinh viên Xuất sắc trong kỳ, trường còn xét điểm rèn luyện từ 90/100 và không có môn điểm F.",
                    (doc["question"],),
                )
    if (
        "diem chuan" in q
        and ("to hop" in q or re.search(r"\b20\d\d\b", q))
        and re.search(r"cntt|cong nghe thong tin", q)
    ):
        year = re.search(r"\b20\d\d\b", q)
        when = f" năm {year[0]}" if year else ""
        return Answer(
            "ADMISSION",
            f"Mình chưa có bảng điểm chuẩn ngành Công nghệ thông tin{when} theo từng tổ hợp. Bạn kiểm tra thông báo theo đúng phương thức xét tuyển tại [cổng tuyển sinh UTH](https://tuyensinh.ut.edu.vn).",
        )
    if (
        "logistics" in q
        and re.search(r"\bcntt\b|cong nghe thong tin", q)
        and re.search(r"co nganh|dao tao|co ca", q)
    ):
        for doc in kb:
            if "chuyên ngành đào tạo" in doc["question"] and all(
                k in doc["answer"] for k in ("Công nghệ thông tin", "Logistics")
            ):
                return Answer(
                    "ADMISSION",
                    "Có cả hai. UTH có **Công nghệ thông tin** và **Logistics và Quản lý chuỗi cung ứng**. Bạn muốn so sánh nội dung học hay hướng nghề nghiệp?",
                    (doc["question"],),
                )
    if (
        "xe may" in q
        and re.search("gui|giu|bai xe", q)
        and re.search("tien|gia|phi|luot", q)
        and "thang" not in q
    ):
        for doc in kb:
            for line in doc.get("answer", "").splitlines():
                if "Xe máy ban ngày" in line and "qua đêm" in line:
                    return Answer(
                        "PARKING",
                        "Xe máy ban ngày "
                        + line.split("Xe máy ban ngày", 1)[1]
                        .strip()
                        .replace("; ", ". "),
                        (doc["question"],),
                    )
    if re.search(r"ky tuc xa|\bktx\b", q) and re.search(
        r"gia|bao nhieu tien|tien phong|chi phi", q
    ):
        for doc in kb:
            if "KTX Cơ sở 2 & Cơ sở 3" in doc.get("answer", ""):
                return Answer(
                    "DORM",
                    "Có ký túc xá tại **Cơ sở 2 và Cơ sở 3**. Mình chưa có bảng giá phòng theo tháng hiện hành. Bạn kiểm tra thông báo của ban quản lý ký túc xá theo loại phòng nhé.",
                    (doc["question"],),
                )
    return None


def _calendar_query(text):
    # Preserve time separators and distinguish "tới" (until) from "tối" (PM).
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", r"\1 giờ \2", text.lower())
    text = re.sub(r"\b\d+:\d+\b", "gio khong hop le", text)
    text = re.sub(
        r"(?<!giờ )(?<!gio )\b(\d{1,2})\s*[-–]\s*(?=\d{1,2}\s*(?:giờ|gio|h))",
        r"\1 giờ đến ",
        text,
    )
    text = re.sub(r"(?<=\d)\s*[-–]\s*(?=\d)", " đến ", text)
    text = re.sub(r"\b(?:tới|toi)\s+(?=\d)", "đến ", text)
    text = re.sub(r"\btôi\b", "mình", text)
    q = norm(text)
    q = re.sub(r"\btu (\d{1,2}) den (\d{1,2})\b", r"tu \1 gio den \2", q)
    if len(re.findall(DAY, q)) > 1:
        q = re.sub(r"\b(?:chu )?khong phai (?:la )?" + DAY, "", q).strip()
    return q


def decide(query, history, role, student, kb):
    q = norm(query)
    if len(re.findall(DAY, q)) > 1:
        q = re.sub(r"\b(?:chu )?khong phai (?:la )?" + DAY, "", q).strip()
    previous = _context(q, history)
    last_reply = next(
        (norm(t["text"]) for t in reversed(history) if t["role"] == "model"), ""
    )
    if student and re.search(r"\b(cai|bai) (?:sau|dau|thu hai|thu 2)\b", q):
        titles = [
            norm(a["title"])
            for a in student.get("assignments") or []
            if isinstance(a.get("title"), str) and a["title"]
        ]
        for turn in reversed(history[-6:]):
            msg = norm(turn["text"])
            if turn["role"] == "model" and sum(t in msg for t in titles) >= 2:
                last_reply = msg
                break
            if turn["role"] == "user" and re.search(
                MONEY + r"|lich hoc|gpa|cpa|hoc bong|tuyen sinh", msg
            ):
                break
    parent = role == "parent"
    greeting = social(q)
    if greeting:
        if parent and greeting.intent == "GREETING" and re.search(r"cam on|thank", q):
            return Answer(
                "GREETING",
                "Không có gì ạ. Khi cần xem thêm thông tin của cháu, anh chị cứ hỏi nhé.",
            )
        return greeting
    fact = _focused_facts(q, student, kb, parent)
    if fact:
        return fact
    plan_query = q
    if re.fullmatch(
        r"(?:con |the |vay )?(?:neu )?(?:chi |la )?\d{1,3}(?: tin(?: chi)?)?(?: thi sao| thoi)?",
        q,
    ) or re.search(r"\b(?:du|xong) trong \d+ (?:hoc )?ky\b", q):
        for turn in reversed(history):
            if turn["role"] != "user":
                continue
            topic = norm(turn["text"])
            if re.search(r"\b(?:moi (?:hoc )?ky|tin chi)\b", topic):
                if "trong" in q:
                    plan_query += " moi ky can bao nhieu tin"
                else:
                    plan_query = (
                        "moi ky " + re.search(r"\d+", q)[0] + " tin thi bao gio du"
                    )
                break
            if not re.fullmatch(
                r"(?:the |vay )?(?:neu )?(?:chi )?\d+(?: thi sao)?", topic
            ):
                break
    plan = _credit_plan(plan_query, previous, student, kb)
    if plan:
        return plan
    absence = _absence(q, history, kb)
    if absence:
        return absence
    unavailable = _deferred_facts(q, student)
    if unavailable:
        return unavailable
    if re.search(r"\b(?:mat|hong|lam lai|cap lai) the\b", q) and not re.search(
        r"\b(?:the (?:sinh vien|thu vien|gui xe|giu xe|xe|doc|bao hiem|ngan hang|khong gian|ra vao)|bhyt|atm|the tu)\b",
        q,
    ):
        return Answer(
            "CLARIFY",
            "Bạn muốn làm lại thẻ sinh viên, thẻ thư viện hay loại thẻ nào khác?",
        )
    if "quen mat khau" in q:
        return Answer(
            "ACCOUNT",
            "Bạn chọn **Quên mật khẩu?** trên trang đăng nhập để xem hướng dẫn. Nếu vẫn chưa vào được, hãy liên hệ Ban Quản trị mạng hoặc Văn phòng Đào tạo. Đừng gửi mật khẩu hay mã xác thực vào chat nhé.",
        )
    if (
        "giay xac nhan sinh vien" in q
        or "giay xac nhan sinh vien" in previous
        and len(q.split()) <= 10
    ) and re.search(
        r"bao lau|may (?:hom|ngay)|bao nhieu ngay|khi nao|thoi gian xu ly|luc nao", q
    ):
        for source in kb:
            title = source.get("question", "")
            if "thoi gian xu ly giay xac nhan sinh vien" in norm(title):
                return Answer("SERVICE", source["answer"].strip(), (title,))
        return Answer(
            "SERVICE",
            "Mình chưa thấy thời gian xử lý trong tài liệu. Bạn kiểm tra ngày hẹn trên phiếu yêu cầu nhé.",
        )
    if "giay xac nhan sinh vien" in q:
        return Answer(
            "SERVICE",
            "Bạn mở **Hỗ trợ trực tuyến**, nhập yêu cầu cấp giấy xác nhận sinh viên và mục đích sử dụng, rồi chọn **Gửi phiếu yêu cầu**. Nhớ lưu mã tiếp nhận để tra cứu nhé.",
        )
    if "chua dang nhap" in q and re.search(TIMETABLE, q):
        return Answer(
            "PII_BLOCKED",
            "Bạn cần **Đăng nhập** cổng sinh viên để mình tra thời khóa biểu cá nhân.",
        )
    if re.search("quan 12|thu duc|binh thanh", q) and "co so" in previous:
        address = campus_answer("co so o dau " + q)
        if address:
            return Answer("CAMPUS", address)
    if not previous and re.search(
        r"\b(cai do|cai nay|mon do|bai do(?! an\b)|y do|nhu vay|viec do)\b", q
    ):
        return Answer(
            "CLARIFY", "Bạn đang nói tới môn học, bài tập hay thông báo nào vậy?"
        )
    if "han" in q:
        matching = [item for item in kb if norm(item["question"]) == q]
        dates = {
            date
            for item in matching
            for date in re.findall(r"\b\d{1,2}/\d{1,2}(?:/\d{4})?\b", item["answer"])
        }
        if len(matching) > 1 and len(dates) > 1:
            refs = ", ".join(
                f"{item['id']} ({item['answer'][:110]})" for item in matching[:3]
            )
            return Answer(
                "CONFLICT",
                f"Mình thấy các nguồn ghi hạn khác nhau: {refs}. Mình chưa xác nhận được văn bản nào thay thế văn bản nào nên chưa thể chốt hạn.",
            )
    if (
        re.search(r"han (?:nop|cuoi|chot)", q)
        and not re.search(WORK + "|" + MONEY, q + " " + previous)
        and not re.search(
            "do an|elearning|dang ky|tuyen sinh|ho so|hoc bong|don|bao hiem|hoc phan|tien|le phi|ky thi",
            q,
        )
    ):
        return Answer("CLARIFY", "Bạn hỏi hạn nộp bài tập hay hạn đóng học phí?")
    if re.search(r"chuyen khoan|so tai khoan|\bstk\b", q):
        if re.search("bao lau|cap nhat|doi soat|chua thay", q):
            return Answer(
                "TUITION",
                "Mình chưa có mốc đối soát chắc chắn cho giao dịch này. Bạn giữ biên lai, kiểm tra lịch sử thanh toán trên cổng và liên hệ Phòng Kế hoạch Tài vụ nếu công nợ chưa cập nhật. Đừng chuyển lại khi chưa xác minh nhé.",
            )
        if re.search(
            "vao dau|tai khoan|ngan hang|cu phap|\\bstk\\b", q
        ) and not re.search(r"don gia|muc hoc phi|bao nhieu tien|ca .*va", q):
            guide = find_curated_answer(
                "số tài khoản ngân hàng chuyển khoản học phí trường UTH"
            )
            if guide:
                return Answer(
                    "TUITION",
                    guide["reply"]
                    + "\nBạn đối chiếu thông báo của kỳ hiện tại trên cổng trước khi chuyển tiền nhé.",
                )
    if re.search(
        r"(moi|mot|1) tin (chi )?.*(thu|tien|bao nhieu)|thu bao nhieu.*tin chi", q
    ) and not re.search(r"clc|thac si|tien si|tieng anh|lien thong", q):
        guide = find_curated_answer("Mức học phí của trường UTH là bao nhiêu?")
        if guide:
            return Answer("TUITION", guide["reply"])
    if role == "guest" and re.search(
        r"lich hoc ca nhan|lich hoc cua (?:toi|minh|em)|xem diem ky", q
    ):
        return Answer(
            "PII_BLOCKED",
            "Bạn cần **Đăng nhập** cổng sinh viên để mình tra cứu thông tin cá nhân được bảo mật nhé.",
        )
    if role != "guest" and not student:
        return Answer(
            "UNAVAILABLE", "Mình chưa tải được hồ sơ. Bạn thử đăng nhập lại nhé."
        )
    if (
        student
        and re.search(r"\b(minh|em|toi|chau|con)\b", q)
        and not re.search("dieu kien|chinh sach|quy dinh|thu tuc|cach tinh", q)
    ):
        if (
            re.search("phi khac|bao hiem y te|bhyt|bhtn", q)
            and re.search(r"\b(dong|nop|thieu|no|xem|du chua)\b", q)
            and not re.search("tong hoc phi|cong no|hoc phi va|hoc phi ky", q)
        ):
            return _other_fees(student)
        if re.search(r"\b(hoc bong|mien giam)\b", q) and not re.search(
            "tong|gpa|cpa|diem|dieu kien|xet|hoc luc|phai|can |bao nhieu tin|hoc lai", q
        ):
            return _scholarship(student)
    if re.search(r"\b(?:lich hoc|thoi khoa bieu)\b", q) and re.search(
        r"\b(?:cach xem|cach mo|xem .* (?:o dau|the nao)|vao dau|tim o dau|muc nao|bam dau)\b",
        q,
    ):
        return Answer(
            "SCHEDULE",
            "Bạn vào **Cổng sinh viên → Thời khóa biểu**. Mỗi buổi học đều ghi giờ, phòng và giảng viên.",
        )
    if student and "lich thi" in q and re.search(r"\b(?:lich hoc|thoi khoa bieu)\b", q):
        classes = timetable(
            q.replace("lich thi", ""), previous, last_reply, student, parent
        )
        return Answer(
            "SCHEDULE",
            classes.text
            + "\nMình chưa có dữ liệu lịch thi. Bạn kiểm tra thêm thông báo thi trên cổng sinh viên nhé.",
        )
    weekly = weekly_answer(
        _calendar_query(query),
        previous,
        student,
        parent,
        now_vn().date(),
        _session,
        recent=(
            _calendar_query(t["text"])
            for t in reversed(history[-12:])
            if t["role"] == "user"
        ),
    )
    if weekly:
        return Answer("SCHEDULE" if student else "PII_BLOCKED", weekly)
    if student and (
        re.search(r"\bphong (?:lab )?[a-z]+\d* \d+\b", q)
        or (re.search(DAY, q) and "co so" in q and "hoc" in q)
    ):
        return timetable(q, previous, last_reply, student, parent)
    resumed = _resume(q, history, student, parent) if student else None
    if resumed:
        return resumed
    grade_query = _grade_words(q)
    if (
        re.search(r"^(?:the |vay )?con mon ", q)
        and "diem" in previous
        and not re.search(r"lich|phong|hoc thu|giang vien|bai tap", q)
    ):
        aspect = next(
            (k for k in ("giua ky", "cuoi ky", "chuyen can") if k in previous), ""
        )
        grade_query = "diem " + aspect + " " + q
    if "mon do" in q and "mon" in previous and re.search("diem|chuyen can", q):
        grade_query = q + " " + previous
    grade = _course_grades(grade_query, student, parent) if student else None
    if grade:
        return grade
    combined = _multiple(q, previous, last_reply, student, parent)
    if combined:
        return combined
    academic = (
        None
        if re.search(WORK, q) and "mon" in q
        else study(q, previous, student, parent)
    )
    if academic:
        return academic
    if not student:
        return None

    work_topic = bool(
        re.search(WORK, q)
        or re.search(r"\b(?:khong|chua|vua|da) nop\b", q)
        and "bai" in q
    )
    follow_work = bool(
        not (
            re.search(DAY, q) and not re.search(r"\b(?:bai|cai|mon) thu (?:hai|2)\b", q)
        )
        and (
            re.search(WORK, previous + " " + last_reply)
            or "elearning" in last_reply
            or any(
                norm(a["title"]) in last_reply
                for a in (student.get("assignments") or [])
                if isinstance(a.get("title"), str) and a["title"]
            )
        )
        and re.search(
            r"\b(cai sau|cai dau|thu hai|thu 2|han nop|han cuoi|bam dau|nop o dau|kiem tra lai|vua nop|nop roi|lam truoc|lam bai nao|cai nao)\b",
            q,
        )
    )
    asks_fees = bool(re.search(MONEY, q))
    if (work_topic or follow_work) and not re.search(
        r"lam ho|lam giup|giai bai|elearning la gi|hoc phi.*han nop hoc phi|nop hoc phi.*tre",
        q,
    ):
        if "han nop" in previous and re.search(
            r"^(?:minh |em |toi )?(?:hoi )?bai tap(?: a| nha)?$", q
        ):
            q += " han nop"
        answer = coursework(q, previous, last_reply, student, parent)
        if answer and asks_fees and re.search(r"\bno\b", q):
            return Answer(
                "ASSIGNMENTS",
                f"Công nợ học phí hiện tại: **{student['debtAmount']:,.0f} VNĐ**. "
                + answer.text,
            )
        if answer:
            return answer
    if asks_fees or ("cua rieng minh" in q and re.search(MONEY, previous)):
        balance = f"Công nợ học phí của {student['name']} hiện là **{student['debtAmount']:,.0f} VNĐ**."
        if (
            re.search(
                r"\b(con no|no bao nhieu|con thieu|dong du (?:hoc phi )?chua)\b", q
            )
            and re.search(r"\b(minh|toi|em|tui|chau|con)\b", q)
            and not re.search(
                r"\b(mien giam|hoc bong|tong|khoan|dong tre|gia han|da dong|han dong|thi|khac|quy dinh|neu|qua han|bi gi|truong hop|hau qua|xu ly)\b",
                q,
            )
        ):
            if student["debtAmount"] == 0:
                return Answer(
                    "TUITION",
                    f"{'Cháu ' if parent else ''}{student['name']} không còn nợ học phí kỳ này (**0 VNĐ**).",
                )
            return Answer("TUITION", balance)
        if "khoan khac" in q:
            return Answer(
                "TUITION",
                "Số dư học phí bằng 0 chỉ xác nhận phần học phí. Các khoản khác được theo dõi riêng, bạn xem mục **Học phí khác** để kiểm tra từng khoản nhé.",
            )
        if re.search("dong tre|xin gia han", q) and re.search("thieu|con no", q):
            return Answer(
                "TUITION",
                balance
                + " Mình chưa thể xác nhận bạn được gia hạn. Bạn kiểm tra thông báo kỳ này hoặc hỏi Phòng Kế hoạch Tài vụ trước ngày đến hạn nhé.",
            )
        if re.search("thieu truong|con tien hoc|cua rieng minh|thieu nhieu tien", q):
            return Answer("TUITION", balance)
    prior_schedule = bool(re.search(TIMETABLE, previous) or "lich hoc" in last_reply)
    if prior_schedule and re.fullmatch(
        r"(?:(?:the|con|vay) )*" + DAY + r"(?: thi sao| a| nhi)?", q
    ):
        return timetable(q, "", "", student, parent)
    day_refs = re.findall(DAY, q)
    if re.search(
        r"thu vien|lich thi|tuyen sinh|buoi thi|quy che|dieu kien|lop hoc phan|phong dao tao|phong cong tac|van phong|kham suc khoe|so dien thoai|phong ban",
        q,
    ):
        return None
    asks_session = re.search(r"\b(?:buoi|ca) (?:sang|chieu|toi)\b", q) and (
        prior_schedule
        or re.search(
            r"tuan nay|lich hoc|buoi hoc|hoc (?:vao )?buoi|chau hoc|em hoc|minh hoc", q
        )
    )
    if (
        asks_session
        or re.search(
            r"\b(lich hoc mon|mon .+ (?:vao |hoc )?thu may|mon .+ ai day|thoi khoa bieu.*thu |hoc phong|tiet nao|lich hoc.*o dau|lich hoc.*may buoi|hoc may buoi|may buoi hoc|mai co tiet|phong nao|may gio bat dau)\b",
            q,
        )
        or (
            prior_schedule
            and re.search(r"nham|may gio|phong nao|giang vien|ai day|bat dau", q)
        )
        or (
            day_refs
            and (
                len(day_refs) > 1
                or "nham" in q
                or "hoc o dau" in q
                or "thoi khoa bieu" in q
            )
        )
    ):
        return timetable(q, previous, last_reply, student, parent)
    return None
