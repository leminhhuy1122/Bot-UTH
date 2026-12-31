"""Short, evidence-based answers for single yes/no questions in the portal."""

import re
from datetime import timedelta

from . import dialogue as d
from . import scholarships as grants

POLAR = re.compile(
    r"\b(?:khong|ko|kh|k|hong|khum|chua|duoc k|dc ko|hay khong)(?: vay| nhi| a| ha| ban| em| chau| nhe)*$"
)
SUBJECT = r"(?:(?:hien tai|bay gio|hien gio|hien nay|em|minh|toi|tui|con|chau|nha|bac|anh|chi|bo|co|van|da|bi|dang|duoc|phai|ky nay|ki nay|hoc ky nay|hoc ki nay|nay|tren elearning) ){0,10}"


def eligibility(q, student, owner):
    if re.search(
        r"nganh gi|lop nao|khoa may|va co|va con|hoc bong gi|doanh nghiep|dau vao|tai nang|vuot kho|hoc bong khac|hoc bong ngoai|ky truoc|ki truoc|hk\d|20\d\d|neu |gia su|hoc lai|cong no|hoc phi|hoc cai thien|chi tiet|liet ke|tung muc|bao nhieu suat|hoc bong va",
        q,
    ):
        return None
    if not re.search(
        r"xet|du dieu kien|du tieu chuan|du nguong|du diem|du dat|du de|co the (?:nhan|xin)|co co hoi|xin hoc bong|diem nay|diem nhu vay|diem the nay|gpa nay",
        q,
    ):
        return None
    if not student:
        return "Mình chưa thể kết luận. Bạn đăng nhập để mình kiểm tra GPA, điểm rèn luyện và tín chỉ của kỳ này nhé."
    if re.search(r"\b\d+\b", q):
        return None
    term = grants.current_term(student)
    score = (term or {}).get("gpa4")
    conduct = student.get("trainingPoint")
    courses = (term or {}).get("courses") or []
    target = next(
        (
            level
            for level in grants.LEVELS
            if re.search(r"\b" + grants.fold(level[0]) + r"\b", q)
        ),
        grants.LEVELS[0],
    )
    name, minimum, points, _ = target
    reason = []
    failed = [
        c.get("code") or c.get("name") or "chưa rõ mã"
        for c in courses
        if c.get("scoreLetter") in ("F", "F+") or c.get("status") == "Chưa đạt"
    ]
    if failed:
        reason.append("còn điểm F ở " + ", ".join(failed))
    if score is not None and score < minimum:
        reason.append(
            f"GPA {score:.2f} còn thiếu {minimum - score:.2f} điểm để đạt {minimum:.2f}"
        )
    if conduct is not None and conduct < points:
        reason.append(
            f"điểm rèn luyện {conduct:g}/100 còn thiếu {points - conduct:g} điểm"
        )
    if reason:
        return (
            f"**Chưa đủ điều kiện xét học bổng {name}.** Kỳ này (demo), "
            + " và ".join(reason)
            + "."
        )
    if (
        score is None
        or conduct is None
        or not courses
        or any(not c.get("scoreLetter") or not c.get("credits") for c in courses)
    ):
        return "**Chưa thể kết luận.** Hồ sơ kỳ này chưa đủ điểm và tín chỉ để đối chiếu điều kiện học bổng."
    credits = sum(c["credits"] for c in courses)
    level = next(
        n for n, g, r, _ in reversed(grants.LEVELS) if score >= g and conduct >= r
    )
    if credits < 14:
        return (
            f"**Chưa đủ để xét học bổng.** GPA {score:.2f}/4 và điểm rèn luyện {conduct:g}/100 đều đạt, "
            f"nhưng bảng điểm kỳ này mới ghi nhận **{credits}/14 tín chỉ**, còn thiếu {14 - credits}. (Demo)"
        )
    return (
        f"**Có, {owner} đủ điều kiện sơ bộ để xét học bổng {level}.** GPA {score:.2f}/4, rèn luyện {conduct:g}/100, {credits} tín chỉ và không có môn F. "
        "Kết quả còn tùy số suất của kỳ này. (Demo)"
    )


def answer(query, history, student, role):
    q = grants.fold(query)
    relative = re.fullmatch(
        r"(?:vay |the )?(?:con )?(?:lich hoc|thoi khoa bieu) (hom nay|ngay mai|mai)(?: thi sao)?",
        q,
    )
    if relative:
        q = relative[1] + " co lich hoc khong"
    if (
        history
        and history[-1].get("role") != "user"
        and re.fullmatch(
            r"(?:vay |the )?(?:toi |minh |em |chau )?(?:con thieu gi|thieu may tin chi|can lam gi tiep|can lam gi nua)(?: vay| a)?",
            q,
        )
    ):
        previous = grants.fold(history[-1]["text"])
        if previous.startswith("chua du de xet hoc bong") and student:
            term = grants.current_term(student)
            if term:
                missing = 14 - sum(
                    c.get("credits") or 0 for c in term.get("courses") or []
                )
                if missing > 0:
                    return (
                        "SCHOLARSHIP",
                        f"Còn thiếu **{missing} tín chỉ**. Nếu đã đăng ký đủ 14 tín chỉ, hãy nhờ khoa kiểm tra môn nào chưa cập nhật trên bảng điểm.",
                        None,
                    )
    if len(q) > 200 or not (
        POLAR.search(q) or re.fullmatch(r"mon nao (?:em |toi |minh |chau )?bi rot", q)
    ):
        return None
    owner = "cháu" if role == "parent" else "bạn"
    if "hoc bong" in q or "kkht" in q:
        if re.fullmatch(
            SUBJECT
            + r"(?:nhan (?:duoc )?|duoc nhan )?hoc bong(?: (?:k[iy] nay|gi|nao|roi))?",
            POLAR.sub("", q).strip(),
        ):
            record = grants.records(student)
            if record:
                name, amount, status, _ = record
                if status == grants.CASH:
                    text = f"Có, {owner} đã nhận {grants.money(amount)} từ học bổng {name}. Khoản này được chi riêng, không trừ vào học phí."
                elif status == grants.OFFSET:
                    text = f"Có, {name} trị giá {grants.money(amount)} đã được trừ vào học phí. Không có khoản tiền mặt riêng."
                elif status == grants.WAIT:
                    text = f"Chưa nhận tiền. Học bổng {name} trị giá {grants.money(amount)} đã được duyệt và đang chờ chi."
                elif status == grants.REVIEW:
                    text = f"Chưa có kết quả. Hồ sơ học bổng {name} đang xét, mức đề xuất là {grants.money(amount)}."
                else:
                    text = "Chưa ghi nhận học bổng nào trong kỳ này."
                return "SCHOLARSHIP", text + f" ({grants.CURRENT} · Demo)", None
        text = eligibility(q, student, owner)
        if text:
            return "SCHOLARSHIP", text, None
        return None
    if not student:
        return None
    stem = POLAR.sub("", q).strip()
    stem = re.sub(r"^(?:cho (?:toi|minh|em) hoi |ban oi |vay |the )", "", stem)

    def asks(pattern):
        return re.fullmatch(
            SUBJECT
            + "(?:"
            + pattern
            + r")(?: ky nay| ki nay| nua| roi| nao| gi| tren elearning)*",
            stem,
        )

    if asks(
        r"no (?:tien )?hoc phi|dong het hoc phi|dong du hoc phi|hoan thanh hoc phi|thanh toan het hoc phi|het no hoc phi|hoc phi (?:da )?(?:dong het|dong du|con no|het no)"
    ):
        debt = student.get("debtAmount")
        if debt is None:
            return (
                "TUITION",
                "Chưa rõ số dư. Hồ sơ chưa có thông tin công nợ học phí.",
                "payment",
            )
        asks_debt = not re.search("het|dong du|hoan thanh", stem)
        if debt > 0:
            lead = "Có" if asks_debt else "Chưa"
            text = f"{lead}, {owner} còn nợ **{debt:,.0f} VNĐ** học phí."
        else:
            text = (
                f"Không, {owner} đã đóng đủ học phí. Công nợ hiện là **0 VNĐ**."
                if asks_debt
                else f"Rồi, {owner} đã đóng đủ học phí. Công nợ hiện là **0 VNĐ**."
            )
        return "TUITION", text, "payment"

    if asks(
        r"du (?:so )?(?:tin chi|tin|tc)(?: de)?(?: (?:xet )?tot nghiep| ra truong)?|du dieu kien (?:de )?(?:xet )?(?:tot nghiep|ra truong)|tot nghiep duoc|ra truong duoc"
    ):
        done, total = student.get("accumulatedCredits"), student.get("requiredCredits")
        if done is None or not total:
            return (
                "CREDITS",
                "Chưa đủ dữ liệu để xác định số tín chỉ còn thiếu.",
                "curriculum",
            )
        if done < total:
            text = f"Chưa, {owner} còn thiếu **{total - done:g} tín chỉ** để đủ khối lượng tốt nghiệp. Hiện đã tích lũy {done:g}/{total:g} tín chỉ."
        else:
            text = f"{owner.capitalize()} đã đủ tín chỉ ({done:g}/{total:g}). Cần đối chiếu thêm chuẩn đầu ra và các điều kiện khác trước khi kết luận đủ điều kiện tốt nghiệp."
        return "CREDITS", text, "curriculum"

    if asks(
        r"mon nao (?:em |toi |minh |chau )?bi rot|(?:rot|truot|no|tach) mon(?: nao)?|mon nao (?:bi )?(?:rot|truot|chua dat)|mon (?:bi )?(?:rot|truot|chua dat)|diem f"
    ):
        courses = student.get("coursesDetail") or []
        if re.search(r"k[iy] nay", q):
            courses = (grants.current_term(student) or {}).get("courses") or []
        failed = [
            f"{c['name']} ({c.get('code', '')}, {c.get('score10', '—')}/10)"
            for c in courses
            if c.get("status") == "Chưa đạt" or c.get("scoreLetter") in ("F", "F+")
        ]
        if failed:
            text = f"Có, {student['name']} chưa đạt " + ", ".join(failed) + "."
        elif courses and all(c.get("status") == "Đạt" for c in courses):
            text = f"Không, {owner} đã qua tất cả các môn trong bảng điểm hiện có."
        else:
            text = "Chưa thể kết luận vì bảng điểm chưa đầy đủ."
        return "GRADES", text, "grades"

    if asks(
        r"(?:bai|bai tap)(?: nao)?(?: tren elearning)? (?:chua nop|con no|qua han)|no bai(?: tap)?"
    ):
        items = student.get("assignments")
        if not items or any(
            x.get("status") not in ("pending", "overdue", "submitted", "graded")
            for x in items
        ):
            return None
        now = d.now_vn()
        todo = [
            d._with_deadline(x, now)
            for x in items
            if x["status"] in ("pending", "overdue")
        ]
        late = "qua han" in q
        if late:
            if any(x.get("daysLeft") is None for x in todo):
                return None
            todo = [x for x in todo if x["daysLeft"] < 0]
        kind = "quá hạn chưa nộp" if late else "chưa nộp"
        text = f"Không, mình chưa thấy bài nào {kind} trên Elearning."
        if todo:
            who = "cháu " + student["name"] if role == "parent" else owner
            text = f"Có, {who} còn **{len(todo)} bài {kind}**."
            for index, item in enumerate(
                sorted(todo, key=lambda x: x.get("deadline") or "z")[:3]
            ):
                title = item.get("title") or "Bài tập"
                if index:
                    title = title.split(":")[0]
                deadline = item.get("deadline")
                when = f", hạn {deadline}" if deadline else ""
                text += f"\n- {title} ({item.get('courseCode', '')}){when}."
            if len(todo) > 3:
                text += "\nXem các bài còn lại trên Elearning."
        return "ASSIGNMENTS", text, "elearning"

    if asks(
        r"(?:hom nay|ngay mai|mai) (?:em |minh |toi |chau )?(?:co |phai )?(?:lich hoc|di hoc|hoc|lop)|(?:lich hoc|di hoc|hoc|lop) (?:hom nay|ngay mai|mai)"
    ):
        date = d.now_vn().date() + timedelta(days=int("mai" in q))
        rows = [
            x
            for x in student.get("schedule") or []
            if x.get("date") == date.isoformat()
        ]
        if not rows:
            return (
                "SCHEDULE",
                f"Chưa thấy buổi học nào ghi ngày {date:%d/%m/%Y} ({'hôm nay' if 'mai' not in q else 'ngày mai'}). Hãy kiểm tra lại lịch cập nhật trên cổng nhé.",
                "full-schedule",
            )
        rows.sort(key=lambda x: x["time"])
        return (
            "SCHEDULE",
            f"Có, ngày {date:%d/%m/%Y} ({'hôm nay' if 'mai' not in q else 'ngày mai'}) có {len(rows)} buổi. "
            + " ".join(
                f"{x['course']} lúc {x['time']}, phòng {x['room']}." for x in rows
            ),
            "full-schedule",
        )
    return None
