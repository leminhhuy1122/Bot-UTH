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
CLOCK = r"\b(\d{1,2})\s*(?:gio|h)(?:\s*(\d{2}|ruoi)(?!\s*(?:gio|h)\b))?\b(?: (sang|chieu|toi|trua)\b)?"
ANY_DAY = r"\b(?:ngay nao|hom nao|thu may|nhung thu nao|thu nao)\b"
AVAILABILITY = r"\b(?:trung|vuong|di lam|ban|ranh|co hoc|co tiet|co lop|ket lich|co lich|trong lich|lam them|ca lam|co phai hoc)\b"
COMPARE = r"\b(som|muon|tre|dai|lau|ngan|nhieu (?:tieng|gio)|it (?:tieng|gio)) hon\b"


def weekdays(q):
    found = {"T" + DAYS.get(d, d) for d in re.findall(DAY, q)}
    if re.search(r"\b(?:chu nhat|cn)\b", q):
        found.add("CN")
    if "cuoi tuan" in q and not found.intersection({"T7","CN"}):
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
        end = target + timedelta(days=6)
        span = f"{target:%d/%m/%Y} – {end:%d/%m/%Y}"
        note = f"Cổng chưa có lịch xác nhận cho tuần **{span}**."
        # A single demo week is shown by weekday in the portal. Never pass it
        # to availability calculations as a confirmed future or historical week.
        if relative and relative[1] != "truoc" and len(weeks) == 1:
            source, sample = next(iter(weeks.items()))
            if source < target and all(r.get("day") in LABEL and _bounds(r) for r in sample):
                days = weekdays(q)
                selected = [r for r in sample if not days or r["day"] in days]
                if selected:
                    note += f"\n\n**Khung giờ tham khảo** từ tuần {source:%d/%m} – {source + timedelta(days=6):%d/%m/%Y}:"
                    for r in sorted(selected, key=lambda x: (x["date"], _bounds(x))):
                        note += f"\n- **{LABEL[r['day']]}** · {r['time']}"
        return [], note + "\n\nBạn kiểm tra lại mục **Thời khóa biểu** trước khi sắp xếp lịch cá nhân nhé."
    if weeks:
        week = next(iter(weeks))
        return (
            weeks[week],
            f"Mình chưa có lịch tuần này. Lịch gần nhất trên cổng là **{week:%d/%m} – {week + timedelta(days=6):%d/%m/%Y}**.\n",
        )
    return rows, "Lịch trên cổng chỉ ghi thứ, chưa ghi ngày cụ thể.\n"


def _time_scope(q, days, recent):
    """Carry only the omitted selectors of adjacent calendar questions."""
    clocks = re.findall(CLOCK, q)
    clock_text = q
    week = re.search(WEEK, q)
    short_week = re.fullmatch(
        r"(?:(?:con|the|vay) )*tuan (?:nay|sau|toi|truoc)(?: thi sao)?", q
    )
    broad = re.search(ANY_DAY, q) or (not days and week and not short_week)
    scope = days or (set(LABEL) if broad else set())
    if clocks and re.search(AVAILABILITY, q) and scope:
        return clocks, scope, q, clock_text
    short_day = scope and re.fullmatch(
        r"(?:(?:a|nham|vay|the|con|doi sang|neu|la|y minh (?:la|hoi)) )*"
        r"(?:(?:thu ?|t)(?:[2-7]|hai|ba|tu|nam|sau|bay)|chu nhat|cn|cuoi tuan)"
        r"(?: thi sao| thi sao nhi| thi the nao| nhe| a)?",
        q,
    )
    if not clocks and not short_day and not short_week:
        return [], days, q, q
    # A fresh question about a class, room or lecturer resets the old interval.
    if not re.search(AVAILABILITY, q) and re.search(
        r"\b(?:hoc mon|phong|giang vien|ai day|bat dau|ket thuc|tan hoc)\b", q
    ):
        return [], days, q, q
    for turn in recent:
        if re.search(OTHER, turn):
            break
        prior_clocks = re.findall(CLOCK, turn)
        prior_days = weekdays(turn)
        if not (prior_clocks or prior_days or re.search(ANY_DAY + "|" + WEEK, turn)):
            break
        week = week or re.search(WEEK, turn)
        if not scope:
            scope = prior_days or (
                set(LABEL)
                if re.search(ANY_DAY, turn) or prior_clocks and re.search(WEEK, turn)
                else set()
            )
        if not clocks:
            if not prior_clocks and re.search(SCHOOL, turn):
                break
            clocks = prior_clocks
            clock_text = turn
        if clocks and scope and (prior_clocks or re.search(AVAILABILITY, q)):
            if re.search(AVAILABILITY, turn) or not prior_clocks:
                break
    if clocks and (scope or re.search(AVAILABILITY, q)):
        return clocks, scope, week[0] if week else q, clock_text
    return [], days, q, q


def _duration(minutes):
    hours, rest = divmod(minutes, 60)
    return (
        " ".join(
            v
            for v in (f"{hours} giờ" if hours else "", f"{rest} phút" if rest else "")
            if v
        )
        or "0 phút"
    )


def _compare_days(q, comparison, days, rows):
    """Compare the first start, last finish or total class time for each day."""
    if any(not _bounds(row) for row in rows):
        return "Lịch còn thiếu giờ bắt đầu hoặc kết thúc nên mình chưa thể so sánh."
    finish = re.search(r"\b(?:ve|tan|ket thuc|xong)\b", q)
    duration = comparison not in ("som", "muon", "tre")
    earlier = comparison in ("som", "ngan") or comparison.startswith("it ")
    values, missing = {}, []
    for day, label in LABEL.items():
        if day not in days:
            continue
        bounds = [_bounds(row) for row in rows if row["day"] == day]
        if not bounds:
            missing.append(label)
        elif duration:
            values[label] = sum(b - a for a, b in bounds)
        elif finish:
            values[label] = max(b for a, b in bounds)
        else:
            values[label] = min(a for a, b in bounds)
    details = ", ".join(
        f"{label} "
        + (_duration(value) if duration else f"{value // 60:02d}:{value % 60:02d}")
        for label, value in values.items()
    )
    if missing:
        return f"{', '.join(missing)} không có lịch học." + (
            f" {details}." if details else ""
        )
    if len(set(values.values())) == 1:
        same = (
            "có thời lượng học bằng nhau"
            if duration
            else ("tan học cùng giờ" if finish else "vào học cùng giờ")
        )
        return f"Các ngày này {same}. {details}."
    target = (min if earlier else max)(values.values())
    winners = " và ".join(label for label, v in values.items() if v == target)
    if duration:
        verdict = "học ngắn hơn" if earlier else "học dài hơn"
    else:
        verdict = ("về" if finish else "vào học") + (
            " sớm hơn" if earlier else " muộn hơn"
        )
    gap = _duration(max(values.values()) - min(values.values()))
    diff = f" {gap}" if len(values) == 2 else ""
    return f"**{winners}** {verdict}{diff}. {details}."


def _check_window(clocks, days, rows, clock_text):
    if not days:
        return "Bạn muốn đối chiếu giờ đó với lịch học thứ mấy?"
    values = []
    for i, (h, m, part) in enumerate(clocks):
        hour = int(h)
        minute = 30 if m == "ruoi" else int(m or 0)
        if hour > 23 or minute > 59:
            return "Giờ bạn nhập chưa hợp lệ. Bạn ghi theo dạng 09:30 – 11:00 nhé."
        # "2h đến 4h chiều" shares a period, "11h đến 2h chiều" crosses noon.
        if not i and not part and len(clocks) == 2 and hour < int(clocks[1][0]):
            part = clocks[1][2]
        if part in ("chieu", "toi", "trua") and 0 < hour < 12:
            hour += 12
        values.append(hour * 60 + minute)
    start, end = values[0], values[-1] if len(values) > 1 else values[0] + 1
    if len(values) == 1:
        side = re.search(r"(?<!tuan )\b(truoc|sau)(?: luc)? " + CLOCK, clock_text)
        if side and side[1] == "truoc":
            start, end = 0, start
        elif side:
            end = 1440
        values = [start, end] if side else values
    if end <= start or len(values) > 2:
        return "Bạn cho mình giờ bắt đầu và kết thúc trong cùng một ngày nhé."
    if any(not _bounds(r) for r in rows):
        return "Mình chưa đủ giờ bắt đầu và kết thúc để kiểm tra trùng lịch."
    # Half-open ranges allow starting a shift exactly as a class ends.
    overlap = [r for r in rows if _bounds(r)[0] < end and start < _bounds(r)[1]]
    window = " – ".join(f"{v // 60:02d}:{v % 60:02d}" for v in values)
    if len(days) == 1:
        day = LABEL[next(iter(days))]
        if overlap:
            return f"**{window}** trùng lịch học {day}. " + " ".join(
                f"**{r['course']}** học từ {r['time']}." for r in overlap
            )
        answer = f"**{window}** không trùng lịch học {day}."
        if rows:
            answer += " Lịch hôm đó: " + ", ".join(r["time"] for r in rows) + "."
        return answer
    busy = {r["day"] for r in overlap}
    if (
        re.search(ANY_DAY, clock_text)
        and re.search(r"\b(?:ban|co lop|co tiet|co hoc|trung lich)\b", clock_text)
        and not re.search(FREE, clock_text)
    ):
        if not overlap:
            return f"Không có lớp nào trong khung **{window}**."
        return (
            f"Trong khung **{window}**, có lớp vào "
            + ", ".join(
                f"**{LABEL[r['day']]}** · {r['course']} ({r['time']})" for r in overlap
            )
            + "."
        )
    free = [label for d, label in LABEL.items() if d in days - busy]
    answer = (
        f"**{window}** không trùng lịch học vào {', '.join(free)}."
        if free
        else f"**{window}** trùng lịch học vào tất cả các ngày bạn hỏi."
    )
    if overlap:
        answer += (
            "\nCác lớp trùng giờ: "
            + ", ".join(f"{LABEL[r['day']]} ({r['time']})" for r in overlap)
            + "."
        )
    return answer


def weekly_answer(q, previous, student, parent, today, session, *, recent=()):
    """Resolve the operation first, then scope rows by date, weekday and time."""
    if re.search(OTHER, q) or re.search(
        r"huong dan|cach xem|xem .* o dau|hoc o dau|truong quy|chung cua truong|hom nay|ngay mai|^mai |nghi bao nhieu",
        q,
    ):
        return None
    days = weekdays(q)
    if "gio khong hop le" in q and (days or re.search(AVAILABILITY, q)):
        return "Giờ bạn nhập chưa hợp lệ. Bạn ghi theo dạng 09:30 – 11:00 nhé."
    comparison = re.search(COMPARE, q) if len(days) >= 2 else None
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
        r"\b(?:tong cong|tong thoi gian|cong lai|bao lau|bao nhieu (?:tieng|gio)|may tieng|hoc het \d+ (?:gio|tieng) hay)\b",
        q,
    )
    count_sessions = weekly and re.search(r"\b(?:may|bao nhieu) buoi\b", q) and "tong cong" in q
    if count_sessions:
        duration = None
    if duration:
        clocks, week, clock_text = [], q, q
    else:
        clocks, days, week, clock_text = _time_scope(q, days, recent)
    short_week = prior and re.fullmatch(r"(?:con |the |vay )?tuan (?:sau|toi|truoc|nay)(?: thi sao)?", q)
    prior_week = re.search(r"\btuan (sau|toi|truoc)\b", previous) if prior else None
    follow_day = days and prior_week and not weekly and re.fullmatch(
        r"(?:(?:con|the|vay) )*(?:" + DAY + r"|chu nhat|cn)(?: thi sao)?", q.strip()
    )
    if follow_day:
        week = prior_week[0]
    overview = (
        weekly and (short_week or school or re.search(r"\b(?:hoc|mon|tiet|lop|lich)\b", q))
    ) or re.search(
        r"\b(?:minh|em|toi|tui|chau|con) (?:co |phai )?hoc (?:nhung |cac )?(?:gi|mon (?:hoc )?(?:gi|nao))\b",
        q,
    )
    attendance = days and re.search(
        r"\b(?:len truong|len lop|di hoc|vao lop|den truong|co phai hoc|co tiet|co lop)\b",
        q,
    )
    if not (
        count_sessions
        or follow_day
        or comparison
        or attendance
        or slot
        and days
        and re.search(r"\b(?:co hoc|hoc khong|hoc gi|hoc mon)\b", q)
        or free
        and (weekly or prior or school or days or "ngay nao" in q)
        or clocks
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
    rows, note = week_rows(student["schedule"], today, week + " " + q)
    if not rows:
        return note
    if any(r.get("day") not in LABEL for r in rows):
        return "Lịch có buổi chưa xác định thứ nên mình chưa thể tổng hợp chính xác."
    rows = sorted(
        rows, key=lambda r: (list(LABEL).index(r["day"]), _bounds(r) or (0, 0))
    )
    subset = [r for r in rows if not days or r["day"] in days]
    if clocks:
        if not note and re.search(r"\btuan (sau|toi|truoc)\b", week):
            note = "Tuần trước, " if "tuan truoc" in week else "Tuần sau, "
        # Keep each interval with its own weekday instead of taking the first
        # start and last end as one shift. Ambiguous spans still ask for detail.
        if len(clocks) > 2:
            starts = list(re.finditer(DAY + r"|\b(?:chu nhat|cn)\b", clock_text))
            intervals = []
            for index, match in enumerate(starts):
                end = starts[index + 1].start() if index+1 < len(starts) else len(clock_text)
                fragment = clock_text[match.start():end]
                pair = re.findall(CLOCK, fragment)
                if len(pair) != 2:
                    break
                day = weekdays(match[0])
                intervals.append(_check_window(pair, day, [r for r in rows if r["day"] in day], fragment))
            if len(intervals) == len(starts) and len(intervals)*2 == len(clocks):
                return note + "\n".join(intervals)
        full_days = {code for code in days if "ca ngay " + ("chu nhat" if code == "CN" else "thu " + code[1:]) in q}
        if full_days and days - full_days:
            short = _check_window(clocks, days - full_days, [r for r in subset if r["day"] not in full_days], clock_text)
            for code in sorted(full_days):
                times = ", ".join(r["time"] for r in subset if r["day"] == code)
                short += f"\n{LABEL[code]} có lớp lúc {times}." if times else f"\n{LABEL[code]} không có lớp nào trong ngày theo lịch này."
            return note + short
        return note + _check_window(clocks, days, subset, clock_text)
    if slot:
        if any(not session(r) for r in subset):
            return note + "Có buổi chưa ghi giờ nên mình chưa thể tách lịch theo buổi."
        subset = [r for r in subset if session(r) == slot[1]]
    if comparison:
        return note + _compare_days(q, comparison[1], days, subset)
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
            return (
                note
                + f"Cộng thời lượng {len(subset)} buổi theo giờ trên lịch được **{_duration(minutes)}**."
            )
    count = len({r.get("courseCode") or r["course"] for r in subset})
    who = "cháu" if parent else "bạn"
    week_label = (
        "Theo lịch này"
        if note
        else (
            "Tuần sau"
            if re.search("tuan sau|tuan toi", week)
            else ("Tuần trước" if "tuan truoc" in week else "Tuần này")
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
