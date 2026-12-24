"""Read-only timetable calculations for spoken Vietnamese questions."""

import re
from datetime import date, timedelta

DAY = r"\b(?:thu\s*|t)([2-7]|hai|ba|tu|nam|sau|bay)\b"
DAYS = {"hai": "2", "ba": "3", "tu": "4", "nam": "5", "sau": "6", "bay": "7"}
LABEL = {**{f"T{i}": f"Thứ {i}" for i in range(2, 8)}, "CN": "Chủ nhật"}
FREE = r"\b(?:ranh|trong lich|khong (?:phai |co )?(?:di )?hoc|duoc nghi|nghi hoc|ngay nao (?:trong(?! tuan)|nghi)|khong co (?:tiet|lop|lich)|trong buoi)\b"
SCHOOL = r"\b(?:lich hoc|thoi khoa bieu|hoc gi|hoc mon|mon hoc|mon gi|mon nao|hoc nhung|hoc may|co hoc|di hoc|den truong|len truong|len lop|co tiet|co lop|buoi hoc|tiet hoc)\b"
WEEK = r"\b(?:tuan (?:nay|ni|toi|sau|truoc)|ca tuan|trong tuan|tuan hien tai)\b"
OTHER = r"\b(?:lich thi|ky thi|thi giua|thi cuoi|dang ky|hoc phi|hoc bong|cong no|bai tap|deadline|tin chi|hoc phan|quy che|quy dinh|thu vien|bao hiem|gpa|cpa|diem|hoc lai|chuong trinh|tot nghiep|chuyen can|hoc ky|ky sau|xin nghi|phep|nghi le|nghi tet|buoc thoi hoc|cam thi|vang mat)\b"
CLOCK = (
    r"\b([01]?\d|2[0-3])\s*(?:gio|h)(?:\s*([0-5]\d))?\b(?: (sang|chieu|toi|trua)\b)?"
)


def _days(q):
    found = {"T" + DAYS.get(d, d) for d in re.findall(DAY, q)}
    if re.search(r"\b(?:chu nhat|cn)\b", q):
        found.add("CN")
    if "cuoi tuan" in q:
        found.update(("T7", "CN"))
    return found


def _bounds(item):
    times = re.fullmatch(
        r"\s*(\d{1,2}):([0-5]\d)\s*[-–]\s*(\d{1,2}):([0-5]\d)\s*",
        item.get("time") or "",
    )
    if not times:
        return None
    h, m, h2, m2 = map(int, times.groups())
    start, end = h * 60 + m, h2 * 60 + m2
    return (start, end) if start < end <= 1440 else None


def _monday(day):
    return day - timedelta(days=day.weekday())


def week_rows(rows, today, q):
    target = _monday(today)
    relative = re.search(r"\btuan (sau|toi|truoc)\b", q)
    if relative:
        target += timedelta(days=-7 if relative[1] == "truoc" else 7)
    weeks = {}
    for row in rows:
        try:
            day = date.fromisoformat(row.get("date") or "")
        except (ValueError, TypeError):
            continue
        weeks.setdefault(_monday(day), []).append(row)
    if target in weeks:
        return weeks[target], ""
    if relative or len(weeks) > 1:
        return [], f"Mình chưa có lịch tuần bắt đầu ngày {target:%d/%m/%Y}."
    if weeks:
        week = next(iter(weeks))
        return (
            weeks[week],
            f"Mình chưa có lịch tuần này. Lịch gần nhất trên cổng là **{week:%d/%m} – {week + timedelta(days=6):%d/%m/%Y}**.\n",
        )
    return rows, "Lịch trên cổng chỉ ghi thứ, chưa ghi ngày cụ thể.\n"


def weekly_answer(q, previous, student, parent, today, session):
    """Resolve the operation first, then scope rows by date, weekday and time."""
    if re.search(OTHER, q) or re.search(
        r"huong dan|cach xem|xem .* o dau|hoc o dau|truong quy|chung cua truong|hom nay|ngay mai|^mai |nghi bao nhieu",
        q,
    ):
        return None
    days = _days(q)
    school = re.search(SCHOOL, q)
    weekly = re.search(WEEK, q)
    prior = re.search(SCHOOL + "|" + WEEK + "|" + FREE, previous) and not re.search(
        OTHER, previous
    )
    follow = (prior or re.search(CLOCK, previous)) and re.search(
        r"^(?:the |vay |con |buoi |sang |chieu |toi )", q
    )
    slot = re.search(r"\b(?:buoi|ca) (sang|chieu|toi)\b", q)
    if not slot:
        slot = re.search(r"\b(sang|chieu|toi) (?=(?:thu |t[2-7]|chu nhat|cn\b))", q)
    free = re.search(FREE, q) or (
        slot and follow and not days and not school and re.search(FREE, previous)
    )
    extreme = re.search(r"\b(som|muon|tre|dai|lau) nhat\b", q)
    duration = re.search(
        r"\b(?:tong cong|tong thoi gian|cong lai|bao lau|bao nhieu (?:tieng|gio)|may tieng)\b",
        q,
    )
    clocks = re.findall(CLOCK, q)
    # A Vietnamese "6 giờ tối" denotes 18:00. Do not infer PM from "tôi" (I).
    # The caller keeps the original accent distinction in timed questions.
    conflict = clocks and (
        re.search(r"trung|vuong|di lam|ban|ranh|co hoc|co tiet|co lop", q)
        or (follow and re.search(CLOCK, previous))
    )
    if conflict and not days and follow:
        days = _days(previous)
    overview = (
        weekly and (school or re.search(r"\b(?:hoc|mon|tiet|lop|lich)\b", q))
    ) or re.search(
        r"\b(?:minh|em|toi|tui|chau|con) (?:co |phai )?hoc (?:nhung |cac )?(?:gi|mon (?:hoc )?(?:gi|nao))\b",
        q,
    )
    attendance = days and re.search(
        r"\b(?:len truong|len lop|di hoc|vao lop|den truong|co phai hoc|co tiet|co lop)\b",
        q,
    )
    if not (
        attendance
        or slot
        and days
        and re.search(r"\b(?:co hoc|hoc khong|hoc gi|hoc mon)\b", q)
        or free
        and (weekly or prior or school or days or "ngay nao" in q)
        or conflict
        and (days or weekly or prior)
        or (extreme or duration)
        and (weekly or school or prior or "hoc" in q.split())
        or overview
        and not (
            days
            or slot
            or re.search(
                r"phong|giang vien|ai day|co so|may buoi|gio nao|may gio|mon (?!hoc\b|gi\b|nao\b|vay\b|khong\b)\w+",
                q,
            )
        )
    ):
        return None
    if not student:
        return "Bạn đăng nhập cổng sinh viên để mình đối chiếu với thời khóa biểu của bạn nhé."
    if not student.get("schedule"):
        return (
            "Mình chưa thấy thời khóa biểu trong hồ sơ nên chưa thể xác nhận lịch học."
        )
    rows, note = week_rows(student["schedule"], today, q)
    if not rows:
        return note
    if any(r.get("day") not in LABEL for r in rows):
        return "Lịch có buổi chưa xác định thứ nên mình chưa thể tổng hợp chính xác."
    rows = sorted(
        rows, key=lambda r: (list(LABEL).index(r["day"]), _bounds(r) or (0, 0))
    )
    subset = [r for r in rows if not days or r["day"] in days]
    if slot and not conflict:
        if any(not session(r) for r in subset):
            return note + "Có buổi chưa ghi giờ nên mình chưa thể tách lịch theo buổi."
        subset = [r for r in subset if session(r) == slot[1]]
    if conflict:
        if len(days) != 1:
            return "Bạn muốn đối chiếu giờ đó với lịch học thứ mấy?"
        day = LABEL[next(iter(days))]
        values = []
        for h, m, part in clocks:
            hour = int(h)
            if part in ("chieu", "toi", "trua") and 0 < hour < 12:
                hour += 12
            values.append(hour * 60 + int(m or 0))
        start, end = values[0], values[-1] if len(values) > 1 else values[0] + 1
        if end <= start or len(values) > 2:
            return "Bạn cho mình giờ bắt đầu và kết thúc trong cùng một ngày nhé."
        if any(not _bounds(r) for r in subset):
            return note + "Mình chưa đủ giờ bắt đầu và kết thúc để kiểm tra trùng lịch."
        overlap = [r for r in subset if _bounds(r)[0] < end and start < _bounds(r)[1]]
        if overlap:
            return (
                note
                + f"Có trùng lịch {day}. "
                + " ".join(f"**{r['course']}** học từ {r['time']}." for r in overlap)
            )
        answer = f"Mốc giờ bạn hỏi **không trùng** lịch học {day}."
        if subset:
            answer += " Lịch hôm đó: " + ", ".join(r["time"] for r in subset) + "."
        return note + answer
    if free:
        busy = {r["day"] for r in subset}
        empty = [
            label
            for d, label in LABEL.items()
            if (not days or d in days) and d not in busy
        ]
        period = (
            {"sang": "buổi sáng", "chieu": "buổi chiều", "toi": "buổi tối"}[slot[1]]
            if slot
            else "cả ngày"
        )
        if empty:
            reply = (
                f"Theo thời khóa biểu, {', '.join(empty)} không có lớp **{period}**."
            )
            if days and subset:
                reply += (
                    " Các buổi còn lại: "
                    + ", ".join(f"{LABEL[r['day']]} ({r['time']})" for r in subset)
                    + "."
                )
            return note + reply
        return (
            note
            + "Các ngày bạn hỏi đều có lớp trong khung này. "
            + ", ".join(f"{LABEL[r['day']]} ({r['time']})" for r in subset)
            + "."
        )
    if not subset:
        labels = " và ".join(v for k, v in LABEL.items() if k in days)
        part = (
            {"sang": "buổi sáng", "chieu": "buổi chiều", "toi": "buổi tối"}[slot[1]]
            if slot
            else ""
        )
        return (
            note
            + (labels or "Khoảng bạn hỏi")
            + " không có lịch học "
            + (part + "." if part else "trên cổng.")
        )
    if duration or extreme:
        if any(not _bounds(r) for r in subset):
            return note + "Có buổi chưa ghi đủ giờ, nên mình chưa thể tính chính xác."

        def length(r):
            a, b = _bounds(r)
            return b - a

        if extreme:
            finish = re.search(r"tan|xong|ket thuc|ve", q)
            key = (
                length
                if extreme[1] in ("dai", "lau")
                else lambda r: _bounds(r)[int(bool(finish))]
            )
            target = (min if extreme[1] == "som" else max)(map(key, subset))
            subset = [r for r in subset if key(r) == target]
        else:
            minutes = sum(map(length, subset))
            hours, rest = divmod(minutes, 60)
            total = (f"{hours} giờ " if hours else "") + (
                f"{rest} phút" if rest else ""
            )
            return (
                note
                + f"Cộng thời lượng {len(subset)} buổi theo giờ trên lịch được **{total.strip()}**."
            )
    count = len({r.get("courseCode") or r["course"] for r in subset})
    who = "cháu" if parent else "bạn"
    week_label = (
        "Theo lịch này"
        if note
        else (
            "Tuần sau"
            if re.search("tuan sau|tuan toi", q)
            else ("Tuần trước" if "tuan truoc" in q else "Tuần này")
        )
    )
    intro = (
        ""
        if extreme
        else f"{week_label}, {who} có **{count} môn** trong **{len(subset)} buổi**.\n"
    )
    show_rooms = bool(attendance or extreme or re.search(r"lich hoc|thoi khoa bieu", q))
    return (
        note
        + intro
        + "\n".join(
            f"- **{LABEL[r['day']]}** · {r['time']} · {r['course']}"
            + (f" · {r['room']}" if show_rooms and r.get("room") else "")
            for r in subset
        )
    )
