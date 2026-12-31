"""Resolve transcript terms separately from the eight positions of the demo curriculum."""

import re

from . import academic
from .uth_scope import fold


def normal(text):
    q = re.sub(r"\bki\b", "ky", fold(text))
    return re.sub(
        r"\b(?:hoc ky|ky|hk) *(mot|hai|[1-8])\b",
        lambda m: "hk" + {"mot": "1", "hai": "2"}.get(m[1], m[1]),
        q,
    )


def frame(term, major, q, index):
    rows = term["courses"]
    if "bat buoc" in q and "tu chon" not in q:
        rows = [c for c in rows if not c["electiveGroup"]]
    if "tu chon" in q and "bat buoc" not in q:
        rows = [c for c in rows if c["electiveGroup"]]
    lines = [f"**{major} · {term['name']}** · tổng kỳ {term['totalCredits']} TC"]
    for c in rows:
        label = "tự chọn " + c["electiveGroup"] if c["electiveGroup"] else "bắt buộc"
        pre = index.get(c["prerequisites"])
        if pre:
            label += f" · cần đạt {pre['name']} ({pre['code']})"
        lines.append(f"- {c['name']} ({c['code']}, {c['credits']} TC) · {label}")
    if not rows:
        lines.append("Không có môn thuộc nhóm này trong kỳ.")
    if any(c["electiveGroup"] for c in rows):
        lines.append("Mỗi nhóm tự chọn chỉ cần chọn 1 môn.")
    if term["conditions"]:
        lines.append(
            "Điều kiện riêng, ngoài tổng TC: " + ", ".join(term["conditions"]) + "."
        )
    return "\n".join(lines)


def advise(data, index, q, number, current, courses):
    upcoming = (
        bool(re.search("ky sau|ky toi|ky tiep|sap toi", q))
        or number == data["upcoming"][2:3]
    )
    label = data["upcoming"] if upcoming else current
    lines = [f"**{label} · {data['major']}** (mô phỏng)"]
    if "dieu kien" in q:
        lines.append(
            "Kiểm tra trước các học phần điều kiện riêng như Giáo dục thể chất và Giáo dục quốc phòng và an ninh. Chưa có kết quả đối soát để kết luận còn thiếu môn nào."
        )
    if not upcoming:
        recent = [index[c["code"]] for c in courses if c["code"] in index]
        if recent:
            lines.append("Theo bảng điểm kỳ này:")
            for c in recent:
                unlocked = [
                    x["name"] for x in data["offers"] if x["prerequisites"] == c["code"]
                ]
                info = " · tiên quyết cho " + ", ".join(unlocked) if unlocked else ""
                lines.append(f"- {c['name']} · {c['status'].lower()}{info}")
            if "bat buoc" in q and "dieu kien" not in q:
                lines.append("Các môn trên thuộc nhóm bắt buộc trong khung mô phỏng.")
                return "\n".join(lines)
        missing = [c for c in recent if not c["isPassed"]]
        if missing:
            lines.append(
                "Ưu tiên kiểm tra lịch học lại: "
                + ", ".join(c["name"] for c in missing)
                + "."
            )
        lines.append(
            f"Để chuẩn bị cho {data['upcoming']}, đối chiếu các lớp dự kiến sau:"
        )
    for c in data["offers"]:
        if not upcoming and not c["prerequisites"] and "chuyen nganh" not in q:
            continue
        if c["type"] == "improve" or c["isPassed"]:
            continue
        pre = index.get(c["prerequisites"])
        reason = "chưa ghi nhận tiên quyết"
        if pre:
            reason = f"cần {pre['name']} ({pre['code']}) · {pre['status'].lower()}"
        if c["blocked"]:
            reason += ", chưa nên đăng ký"
        if c["type"] == "retake":
            reason += ", học lại"
        lines.append(
            f"- {c['name']} ({c['code']}, {c['credits']} TC) · bắt buộc · {reason}"
        )
    lines.append("Đây là gợi ý theo ngành, chưa phải kết quả đăng ký.")
    return "\n".join(lines)


def sequence_query(q, student):
    asks_position = re.search(
        r"\b(?:dang (?:hoc |o |hoc o |hoc den )*|hien tai .{0,26}|bay gio .{0,26})ky (?:thu )?(?:nao|may)\b",
        q,
    )
    next_marks = re.search(r"\b(?:ky (?:toi|sau)|hk[12] 20\d\d)\b", q) and re.search(
        r"\b(?:diem|gpa|cpa|ket qua hoc tap)\b", q
    )
    if "khung" in q and not asks_position:
        return None
    # "kỳ 3, 4, 5 và 6" and "từ kỳ 3 đến kỳ 6" are program positions.
    positions = []
    for group in re.finditer(r"\bhk([1-8])\b((?: (?:va |den )?(?:hk)?[1-8]\b)*)", q):
        start = int(group[1])
        positions.append(start)
        for join, value in re.findall(r" (va |den )?(?:hk)?([1-8])\b", group[2]):
            end = int(value)
            if join == "den " and end > start:
                positions.extend(range(start + 1, end))
            positions.append(end)
            start = end
    positions = list(dict.fromkeys(positions))
    if not asks_position and not positions and not next_marks:
        return None
    if re.search(
        r"hoc phi|hoc bong|lich thi|lich hoc|bai tap|hoc lai|trung lich|dang ky|tien quyet|bao nhieu ky|may ky|tinh thu|gia su|neu |trung binh can",
        q,
    ):
        return None
    if (
        not asks_position
        and not next_marks
        and (
            re.search(r"nam (?:thu )?(?:nhat|mot|hai|ba|tu|[1-4])\b", q)
            or max(positions) <= 2
            and "thu tu" not in q
        )
    ):
        return None
    data = academic.snapshot(student)
    if not data:
        return None
    active = data["currentPosition"]
    if next_marks and not asks_position:
        if not active or active >= 8 or "hè" in data["upcoming"]:
            return None
        if positions and normal(data["upcoming"])[:8] not in q:
            return None
        positions = [active + 1]
    if asks_position:
        if not active:
            return (
                "CURRENT_TERM",
                f"Hiện là **{data['current']}**. Chưa đủ dữ liệu để xác định kỳ thứ mấy trong khung.",
                "curriculum",
            )
        positions = [active]
    lines = []
    shown = False
    for pos in positions:
        t = data["terms"][pos - 1]
        phase = t.get("phase", "Theo khung")
        title = f"**Kỳ {pos} · Năm {(pos + 1) // 2} · HK{1 + (pos - 1) % 2}**"
        if asks_position:
            title = f"Hiện đang học **{data['current']}**, tương ứng **kỳ {pos}** trong khung mô phỏng ngành {data['major']}."
        else:
            title += " · " + phase
        record = next(
            (
                r
                for r in student.get("semestersGrades", [])
                if r.get("name") == t.get("transcriptName")
            ),
            None,
        )
        if record and phase in ("Đang học", "Đã qua"):
            shown = True
            if not asks_position:
                title += f"\n{record['name']}"
            title += f"\nĐã đạt **{record['passedCredits']}/{record['registeredCredits']} tín chỉ**."
            if record.get("gpa4") is not None:
                title += f" GPA kỳ này **{record['gpa4']}/4**."
            rows = []
            for c in record["courses"]:
                mark = (
                    f"{c['score10']}/10"
                    if c.get("score10") is not None
                    else "Chưa có điểm"
                )
                rows.append(f"- {c['name']} ({c['code']}) · {mark}")
        else:
            title += (
                "\nMôn dự kiến theo khung mô phỏng:"
                if phase == "Chưa học tới"
                else "\nChưa có bảng điểm chi tiết. Môn theo khung mô phỏng:"
            )
            rows = [
                f"- {c['name']} ({c['code']})"
                + (f" (tự chọn {c['electiveGroup']})" if c["electiveGroup"] else "")
                for c in t["courses"]
            ]
            rows.extend(f"- {name} (điều kiện)" for name in t["conditions"])
        lines.append("\n".join([title, *rows]))
    return (
        "CURRENT_TERM" if asks_position else "GRADES" if shown else "CURRICULUM",
        "\n\n".join(lines),
        "grades" if shown else "curriculum",
    )


def resolve(query, history, student):
    if not student:
        return None
    q = normal(
        re.sub(
            r"\b(kỳ|kì|ky|ki)\s+(?:thứ|thu)\s+([1-8])\b", r"ky \2", query, flags=re.I
        )
    )
    q = re.sub(
        r"\bky (ba|bon|tu|nam|sau)\b",
        lambda m: (
            "hk" + {"ba": "3", "bon": "4", "tu": "4", "nam": "5", "sau": "6"}[m[1]]
            if m[1] != "sau" or "sáu" in query.lower()
            else m[0]
        ),
        q,
    )
    sequence = sequence_query(q, student)
    if sequence:
        return sequence
    prev = next(
        (normal(t["text"]) for t in reversed(history) if t["role"] == "user"), ""
    )
    if re.fullmatch(
        r"(?:the |con |vay )?(?:hk[12]|ky truoc|ky nay|ky sau)(?: thi sao| nua| sao)?",
        q,
    ):
        prior_year = re.search(r"nam (?:thu )?(?:nhat|hai|ba|tu|[1-4])\b", prev)
        if "khung" in prev or prior_year:
            q += " khung " + (prior_year[0] if prior_year else "")
        elif re.search(
            "da hoc|hoan thanh|tich luy|mon nao|may tin|bao nhieu tin", prev
        ):
            q += " da hoc mon nao"
    n = re.search(r"\bhk([1-8])\b", q)
    number = n[1] if n else ""
    year = re.search(r"\bnam (?:thu )?(nhat|mot|hai|ba|tu|[1-4])\b", q)
    period = re.search(
        r"\b(?:ky nay|ky hien tai|ky truoc|ky vua roi|ky sau|ky toi|hk[1-8])\b", q
    )
    if re.search(
        "du kien|vao muc|tren cong|bam o dau|hoc phi|hoc bong|lich thi|lich hoc|bai tap|dang ky toi da|neu |diem cao|diem thap|gpa|cpa|bao nhieu ky|may ky|tien hoc|hoc lai|trung lich|mo chuong trinh",
        q,
    ):
        return None
    by_frame = bool(
        (number or year)
        and (
            "khung" in q
            or (year or number in ("3", "4", "5", "6", "7", "8"))
            and re.search(r"\b(?:mon|hoc phan|chuong trinh)\b", q)
        )
    )
    advice = re.search(
        r"\b(?:mon|hoc phan)(?: hoc)? (?:dieu kien|bat buoc|chuyen nganh|tu chon)\b", q
    )
    actual = (
        period
        and not re.search(
            "ky toi|ky sau|dang ky|ra truong|tot nghiep|con thieu|toi da bao nhieu|toi thieu|can hoc|nen hoc",
            q,
        )
        and re.search(
            r"da hoc|dang hoc|bao nhieu tin|may tin|hoc (?:cac |nhung )?mon (?:gi|nao)|hoan thanh|tich luy|duoc (?:may|bao nhieu) tin|da dat",
            q,
        )
    )
    if not (by_frame or actual or advice):
        return None
    data = academic.snapshot(student)
    if not data:
        return None
    index = {c["code"]: c for t in data["terms"] for c in t["courses"]}
    if by_frame:
        y = (
            int({"nhat": 1, "mot": 1, "hai": 2, "ba": 3, "tu": 4}.get(year[1], year[1]))
            if year
            else 1
        )
        positions = (
            [2 * y - 1, 2 * y]
            if not number or "hk1" in q and "hk2" in q
            else [int(number) + (2 * y - 2 if number in ("1", "2") else 0)]
        )
        return (
            "CURRICULUM",
            "Khung mô phỏng\n\n"
            + "\n\n".join(
                frame(data["terms"][i - 1], data["major"], q, index) for i in positions
            ),
            "curriculum",
        )
    if advice and not actual:
        if "tu chon" in q and not period:
            return None
        if "tu chon" in q:
            lines = [
                "Chưa có xác nhận lớp tự chọn mở trong kỳ này. Trong khung mô phỏng, mỗi nhóm dưới đây chỉ chọn 1 môn:"
            ]
            for t in data["terms"]:
                options = [c for c in t["courses"] if c["electiveGroup"]]
                if options and (not number or f"HK{number} " in t["name"]):
                    lines.append(
                        f"- {t['name']} · {options[0]['electiveGroup']}: "
                        + " hoặc ".join(c["name"] for c in options)
                    )
            if len(lines) == 1:
                lines = ["Chưa thấy nhóm tự chọn ở học kỳ này trong khung mô phỏng."]
            return "CURRICULUM", "\n".join(lines), "curriculum"
        current_courses = next(
            (
                t["courses"]
                for t in student.get("semestersGrades", [])
                if normal(t["name"]).replace("nam hoc ", "") == normal(data["current"])
            ),
            [],
        )
        return (
            "CURRICULUM",
            advise(data, index, q, number, data["current"], current_courses),
            "curriculum",
        )
    records = {}
    for term in student.get("semestersGrades", []):
        match = re.search(r"hk(\d).*?(20\d\d) (20\d\d)", normal(term["name"]))
        if match:
            records[f"HK{match[1]} {match[2]}–{match[3]}"] = term
    if "hk1" in q and "hk2" in q:
        requested = re.findall(r"20\d\d 20\d\d", q)
        parts = []
        for i in (1, 2):
            year_text = requested[min(i - 1, len(requested) - 1)] if requested else ""
            result = resolve(f"HK{i} {year_text} đã học môn nào", [], student)
            parts.append(result[1])
        return "GRADES", "\n\n".join(parts), "grades"
    label = data["current"]
    dates = re.search(r"\b(20\d\d)(?: (20\d\d))?", q)
    if number:
        prefix = "HK" + number
        if dates:
            label = f"{prefix} {dates[1]}–{dates[2] or int(dates[1]) + 1}"
        elif not label.startswith(prefix) and "nam nay" not in q:
            label = next((k for k in records if k.startswith(prefix)), prefix)
        elif "nam nay" in q:
            label = prefix + " " + data["current"].split(" ", 1)[1]
    elif re.search("ky truoc|ky vua roi", q):
        label = next((k for k in records if k != label), "kỳ trước")
    elif re.search("ky sau|ky toi", q):
        label = data["upcoming"]
    if (
        label == data["upcoming"]
        and data["currentPosition"]
        and data["currentPosition"] < 8
        and "hè" not in label
    ):
        return sequence_query(f"hk{data['currentPosition'] + 1}", student)
    if label not in records or academic.term_number(label) > academic.term_number(
        data["current"]
    ):
        return (
            "GRADES",
            f"Chưa có bảng điểm {label} để xác nhận môn đã học và tín chỉ đã đạt.",
            "grades",
        )
    term = records[label]
    courses = term["courses"]
    lines = [
        f"**{label}** · Đã đạt **{term['passedCredits']}/{term['registeredCredits']} tín chỉ** trong kỳ, gồm {len(courses)} môn đã đăng ký."
    ]
    if re.search("bao nhieu tin|may tin", q) and "mon" not in q:
        return "GRADES", lines[0], "grades"
    if "dang hoc" in q:
        lines.append(f"Các môn {student['name']} đang học theo hồ sơ:")
    for c in courses:
        row = index.get(c["code"])
        kind = (
            "tự chọn"
            if row and row["electiveGroup"]
            else "bắt buộc"
            if row
            else "chưa rõ nhóm"
        )
        lines.append(
            f"- {c['name']} ({c['code']}) · {c['credits']} TC · {c['scoreLetter']} · {kind}"
        )
    return "GRADES", "\n".join(lines), "grades"
