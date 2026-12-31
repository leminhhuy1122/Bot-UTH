"""Resolve high-confidence portal requests before the probabilistic classifier."""

import re
from datetime import date

from . import dialogue as d
from .academic import CLC_RATE, STANDARD_RATE, snapshot
from .academic_dialogue import _forecast
from .curated_knowledge import campus_answer
from .uth_scope import fold
from .week_plan import LABEL, weekdays


def _schedule(q, student):
    summary = (
        "gan nhat" in q and "co so" in q and re.search("thu may|thu nao|nhung ngay", q)
    )
    failed = re.search(r"(?:mon|hoc phan).{0,20}(?:rot|truot|diem f|chua dat)", q)
    days = weekdays(q)
    if not ("gan nhat" in q or failed and re.search("thoi khoa bieu|lich hoc", q)):
        return
    if not (
        failed
        or summary
        or days
        and re.search("mon gi|mon nao|ai day|phong nao|lich hoc|thoi khoa bieu", q)
    ):
        return
    rows = student.get("schedule") or []
    if failed:
        codes = {
            c["code"]
            for c in student.get("coursesDetail", [])
            if c.get("scoreLetter") == "F" or c.get("status") == "Chưa đạt"
        }
        rows = [r for r in rows if r.get("courseCode") in codes]
    if days:
        rows = [r for r in rows if r.get("day") in days]
    dated = []
    for r in rows:
        try:
            dated.append((date.fromisoformat(r["date"]), r))
        except (KeyError, TypeError, ValueError):
            continue
    if not dated:
        return d.Answer("SCHEDULE", "Chưa thấy buổi học phù hợp trong lịch hiện có.")
    today = d.now_vn().date()
    nearest = min((day for day, _ in dated), key=lambda day: abs((day - today).days))
    week = [(day, r) for day, r in dated if nearest.isocalendar()[:2] == day.isocalendar()[:2]]
    campus_note = ""
    if re.search(r"mon cua bai (?:tap )?(?:han (?:nop )?som nhat|chua nop do)", q):
        pending = [a for a in student.get("assignments", [])
                   if a.get("status") in ("pending", "overdue") and d._deadline(a)]
        if pending:
            first = min(d._deadline(a) for a in pending)
            codes = {a["courseCode"] for a in pending if a.get("courseCode") and d._deadline(a) == first}
            if "ca tuan" in q and "co so" in q:
                campus_note = "\nCả tuần học tại " + ", ".join(dict.fromkeys(r["campus"] for _, r in week)) + "."
            week = [(day, r) for day, r in week if r.get("courseCode") in codes]
            if not week:
                return d.Answer("SCHEDULE", "Chưa thấy môn có bài hạn sớm nhất trong lịch tuần gần nhất." + campus_note)
    lines = [
        f"{LABEL.get(r['day'], r['day'])} {day:%d/%m/%Y} · {r['course']} ({r.get('courseCode', '')}) · {r['time']} · {r['room']} · {r['campus']} · {r['lecturer']}"
        for day, r in sorted(week, key=lambda pair: pair[0])
    ]
    return d.Answer(
        "SCHEDULE", "Theo tuần gần nhất có dữ liệu phù hợp:\n" + "\n".join(lines) + campus_note
    )


def _public_policy(q, kb):
    """Select an exact public document for an administrative procedure."""
    if re.search("toeic|ielts|toefl|tieng anh", q) and "xet mien" in q and "hoc phi" not in q:
        marker = "chung chi toeic"
    elif (
        "nhap hoc" in q
        and re.search("trung tuyen|thu tuc|quy trinh|tan sinh vien", q)
        and "nhap hoc lai" not in q
    ):
        marker = "quy trinh nhap hoc chinh thuc"
    elif "phuc khao" in q and re.search("thu tuc|lam sao|quy trinh|xin|o dau|cach", q):
        marker = "don xin phuc khao"
    elif (
        re.search("toeic|ielts", q)
        and "chuan dau ra" in q
        and re.search("ho so|nop .*o dau|nop o dau|nop tai dau|nop .*phong nao", q)
        and "hoc phi" not in q
    ):
        marker = "chung chi toeic"
    else:
        return
    for item in kb:
        text = item.get("answer") or ""
        if marker in fold(text):
            if marker == "chung chi toeic" and re.search(
                "tot nghiep|ra truong|chuan dau ra", q
            ):
                text = (
                    "Đây là mức xét miễn chung. Cần đối chiếu chuẩn tốt nghiệp riêng của ngành và khóa.\n"
                    + text
                )
            return d.Answer(
                "POLICY",
                "Theo tài liệu trên cổng UTH Demo:\n" + text
                + ("\nThông báo tuyển sinh chính thức: https://tuyensinh.ut.edu.vn" if "nhap hoc" in q and "tuyen sinh" in q else "")
                + ("\nNếu kết quả sau phúc khảo vẫn là F, cần học lại môn bắt buộc. Với môn tự chọn, hãy kiểm tra phương án thay thế trong khung." if "phuc khao" in q and "hoc lai" in q else ""),
                (item["question"],),
            )


def _degree_progress(q, student, role):
    credit = r"(?:tin chi|tc|tin)\b"
    graduation = re.search(r"\b(?:tot nghiep|ra truong)\b", q)
    if (
        re.search("hoc lai|cai thien", q)
        and re.search(r"\b" + credit, q)
        and re.search(
            r"(?:hai|2) lan|tinh doi|cong doi|tinh them|cong them|tinh trung", q
        )
    ):
        return d.Answer(
            "CREDITS",
            ("Điểm D, D+ hoặc C có thể đăng ký cải thiện nếu quy chế khóa cho phép. " if "cai thien" in q else "")
            + "Không cộng tín chỉ hai lần. Trong chương trình demo, học cải thiện một môn đã đạt "
            "có thể thay đổi CPA nhưng không tăng số tín chỉ tích lũy. Môn chưa đạt chỉ được tính khi học lại và đạt.",
        )
    if (
        graduation
        and not re.search("neu .*them|gia su|moi (?:hoc )?ky", q)
        and re.search(
            r"(?:cu |chi can |da )?du (?:\d+ )?(?:tin|tc)\b|dieu kien (?:de |xet )?(?:tot nghiep|ra truong)",
            q,
        )
        and not re.search(
            "bao nhieu|may ky|dang ky|hoc phi|hoc bong|tieng anh|khi nao|ngoai ngu|mon du kien|tien quyet|chuong trinh khung|thu tuc",
            q,
        )
    ):
        text = "Đủ tín chỉ chưa tự động đủ điều kiện tốt nghiệp. Cần đối chiếu các học phần bắt buộc, nhóm tự chọn, CPA và chuẩn đầu ra theo ngành, khóa."
        if (
            student
            and student.get("requiredCredits")
            and student.get("accumulatedCredits") is not None
        ):
            acc, total = student["accumulatedCredits"], student["requiredCredits"]
            text += f" Hồ sơ hiện ghi nhận **{acc:g}/{total:g} tín chỉ**."
            if total > acc:
                text += f" Còn thiếu **{total - acc:g} tín chỉ**."
        return d.Answer("GRADUATION", text)
    if (
        not student
        or not student.get("requiredCredits")
        or student.get("accumulatedCredits") is None
    ):
        return
    acc, total = student["accumulatedCredits"], student["requiredCredits"]
    if (
        re.search("phan tram", q)
        and not re.search(r"\d+ *(?:tin|tc)", q)
        and re.search("tich luy|tien do|hoan thanh", q)
        and re.search("tin chi|chuong trinh|khoa hoc", q)
        and not re.search("hoc phi|hoc bong|diem|cpa", q)
    ):
        return d.Answer(
            "CREDITS",
            f"Tiến độ theo tín chỉ là **{100 * acc / total:.1f}%** ({acc:g}/{total:g} tín chỉ), còn thiếu **{max(0, total - acc):g} tín chỉ**.",
        )
    extra = re.search(
        r"\b(?:qua|dat|hoc|tich luy|dau) (?:duoc |them |tron )*(\d{1,2}) *" + credit, q
    )
    if (
        extra
        and re.search("neu|gia su|them", q)
        and re.search(
            "con thieu|con (?:lai )?(?:bao nhieu|may)|du (?:de |tin)|tich luy duoc bao nhieu|phan tram",
            q,
        )
        and not re.search(
            "moi ky|moi hoc ky|hoc lai|cai thien|hoc phi|cpa|gpa|may ky|bao nhieu ky", q
        )
    ):
        n = int(extra[1])
        gap = total - acc - n
        percent = f" ({(acc + n) * 100 / total:.1f}%)" if "phan tram" in q else ""
        result = (
            f"còn thiếu **{gap:g} tín chỉ**"
            if gap > 0
            else "đủ về số tín chỉ, vẫn cần đối chiếu các điều kiện tốt nghiệp khác"
        )
        return d.Answer(
            "CREDITS",
            f"Nếu đạt thêm {n} tín chỉ mới được tính vào chương trình, tổng sẽ là **{acc + n:g}/{total:g} tín chỉ**{percent}, {result}.",
        )


def _combined_requests(q, student, role, kb):
    parent = role == "parent"
    if "phi khac" in q and "hoc phi" in q and re.search("da dong.{0,35}hoc phi|hoc phi.{0,15}da dong bao nhieu", q) and "bao nhieu" in q and student.get("paidAmount") is not None and student.get("debtAmount") is not None:
        return d.Answer("TUITION", f"Học phí đã đóng: {student['paidAmount']:,.0f} VNĐ. Công nợ: {student['debtAmount']:,.0f} VNĐ.\n" + d._other_fees(student, parent).text)
    if "rot mon" in q and "tich luy" in q and "tot nghiep" in q and "hk1" in q:
        term = next((t for t in student.get("semestersGrades", []) if "ky 1" in fold(t["name"])), None)
        data = snapshot(student)
        if term and data and term.get("courses"):
            failed = [x["code"] for x in term["courses"] if x.get("scoreLetter") == "F"]
            earned, total = data["accumulated"], data["summary"]["totalRequiredCredits"]
            return d.Answer("CREDITS", f"Đã tích lũy {earned:g}/{total:g} TC, còn thiếu {max(0,total-earned):g} tín chỉ. "
                            + term["name"] + ": " + ("Môn điểm F: " + ", ".join(failed) if failed else "chưa ghi nhận môn rớt")
                            + ". Cần đối chiếu thêm chuẩn đầu ra và các học phần bắt buộc khi xét tốt nghiệp.")
    if "xet tot nghiep" in q and re.search("toeic|ielts", q) and "dang ky" in q:
        policy = _public_policy("xet mien tieng anh", kb)
        if policy:
            return d.Answer("POLICY", "Sinh viên mở Dịch vụ sinh viên → Đăng ký xét tốt nghiệp. Hội đồng xét hằng tháng theo tài liệu demo. Mốc xét miễn ngoại ngữ cần đối chiếu thêm với chuẩn tốt nghiệp của từng ngành và khóa.\n" + policy.text, policy.sources)
    if "tich luy" in q and "tin chi" in q and "chuan dau ra" in q and re.search("ielts|toeic", q):
        policy = _public_policy("xet mien tieng anh", kb)
        data = snapshot(student)
        if policy and data:
            total, earned = data["summary"]["totalRequiredCredits"], data["accumulated"]
            return d.Answer("CREDITS", f"Đã tích lũy {earned:g}/{total:g} TC, còn thiếu {max(0,total-earned):g} TC. Mức xét miễn cần đối chiếu với chuẩn tốt nghiệp của ngành.\n" + policy.text, policy.sources)
    if "bai tap" in q and "chua nop" in q and re.search("han (?:nop )?som nhat|lich hoc.*gan nhat|tuan gan nhat.*lich hoc", q):
        pending = sorted(
            (a for a in student.get("assignments", []) if a.get("status") in ("pending", "overdue")),
            key=lambda a: d._deadline(a) or '9999',
        )
        parts = [f"Có {len(pending)} bài chưa nộp trên Elearning."]
        if pending:
            parts.append("Các bài theo hạn nộp, từ sớm nhất:")
            parts.extend(f"- {a['title']} ({a.get('courseCode')}) · {d._deadline(a)}" for a in pending)
        if "lich hoc" in q:
            timetable = _schedule("gan nhat co so thu may", student)
            if timetable:
                parts.append(timetable.text)
        return d.Answer("ASSIGNMENTS", "\n".join(parts))
    if "tien quyet" in q and "chuong trinh khung" in q and re.search("bam|vao dau|mo ", q):
        from .academic_dialogue import frame_text
        data = snapshot(student)
        if data and any(fold(c["name"]) in q for t in data["terms"] for c in t["courses"]):
            return d.Answer("CURRICULUM", frame_text(data, q, []) + "\nMở Dịch vụ sinh viên → Chương trình khung để xem điều kiện từng môn.")
    if "phi khac" in q and "hoc phi" in q and "gpa" in q and "cpa" in q:
        return d.Answer("TUITION", f"Công nợ học phí: {student['debtAmount']:,.0f} VNĐ. GPA kỳ này {student['gpa4']}/4, CPA tích lũy {student['cpa4']}/4.\n" + d._other_fees(student, parent).text)
    return None


def resolve(query, history, role, student, kb):
    q = fold(d.active_request(query).replace("%", " phần trăm "))
    from .academic_followups import resolve_academic

    if role == "parent" and "cong phu huynh" in q and "bang diem" in q and "hoc phi" in q and re.search("bam|chon|muc nao", q):
        return d.Answer("NAVIGATION", "Trên **Cổng phụ huynh**, chọn **Tra cứu kết quả học tập → Bảng Điểm Chi Tiết** rồi chọn học kỳ. Xem học phí tại **Học Phí & Hướng Dẫn Thanh Toán**." + ("\nSố điện thoại Phòng Công tác Sinh viên là (028) 3512 0783." if re.search("ctsv|cong tac sinh vien",q) and re.search("sdt|dien thoai|so may",q) else ""))
    if "tuyen sinh" in q and "co so chinh" in q and re.search("website|trang web|dia chi", q):
        return d.Answer("CONTACT", "Cổng tuyển sinh UTH: https://tuyensinh.ut.edu.vn. Cơ sở chính tại số 2 Võ Oanh, Bình Thạnh, TP.HCM.")
    if student:
        combined = _combined_requests(q, student, role, kb)
        if combined:
            return combined
    if "phuc khao" in q and "cai thien" in q:
        procedure = _public_policy("thu tuc phuc khao", kb)
        if procedure:
            return d.Answer("POLICY", procedure.text + "\nĐiểm C có thể được xét học cải thiện theo quy chế khóa. Chưa có căn cứ xác nhận điểm B+ cũng được cải thiện. Môn đã đạt không cộng tín chỉ lần hai.", procedure.sources)
    if "nhap hoc" in q and "hoc bong" in q:
        from .curated_knowledge import find_curated_answer
        entry = _public_policy(q, kb)
        awards = find_curated_answer("chính sách học bổng đầu vào")
        if entry and awards and awards.get("tc_id") == "TC18":
            return d.Answer("POLICY", awards["reply"] + "\n" + entry.text, entry.sources)
    decision = resolve_academic(query, q, history, role, student, kb)
    if decision:
        return decision
    if re.search(r"rut (?:bot |huy )?(?:hoc phan|mon hoc|mon da dang ky)", q):
        for item in kb:
            if "rut hoc phan da dang ky" in fold(item.get("question") or ""):
                return d.Answer("REGISTRATION", item["answer"], (item["question"],))
    if "hoc moi" in q and "toi da" in q and re.search(r"diem f|rot mon|hoc lai", q):
        return d.Answer(
            "REGISTRATION",
            "Theo cổng demo, học mới tối đa **24 tín chỉ/học kỳ**. Giới hạn cá nhân có thể thấp hơn theo tình trạng học vụ. Môn bắt buộc điểm F phải học lại và đạt. Với môn tự chọn, kiểm tra lựa chọn thay thế trong cùng nhóm để đủ tín chỉ.",
        )
    if (
        student
        and re.search("tot nghiep|ra truong", q)
        and "hoc phi" in q
        and re.search("ngoai ngu|chuan dau ra|tieng anh", q)
        and re.search("no hoc phi|con no|cong no", q)
    ):
        debt = student.get("debtAmount")
        balance = (
            "Mình chưa có số liệu công nợ."
            if debt is None
            else f"Công nợ học phí hiện tại: **{debt:,.0f} VNĐ**."
        )
        return d.Answer(
            "GRADUATION",
            balance
            + " Ngoài tín chỉ, cần kiểm tra các môn bắt buộc, CPA, chuẩn đầu ra ngoại ngữ theo ngành và khóa, và hoàn tất nghĩa vụ tài chính. Hãy đối chiếu với Phòng Đào tạo và bộ phận học phí trước đợt xét. Chỉ từ công nợ hiện tại chưa thể kết luận kết quả xét tốt nghiệp.",
        )
    progress = _degree_progress(q, student, role)
    if progress:
        return progress
    if (
        student
        and "thieu" in q
        and "tich luy" in q
        and re.search("diem f|mon rot|cpa|khoa may|mon du kien", q)
        and student.get("requiredCredits")
        and student.get("accumulatedCredits") is not None
        and not re.search("hoc phi|hoc bong|ren luyen|moi ky|may ky|nam may", q)
    ):
        acc, total = student["accumulatedCredits"], student["requiredCredits"]
        parts = [
            f"Đã tích lũy **{acc:g}/{total:g} tín chỉ**, còn thiếu **{max(0, total - acc):g} tín chỉ**."
        ]
        if "khoa may" in q and student.get("cohort"):
            parts.insert(0, f"Khóa {student['cohort']}.")
        if "cpa" in q and student.get("cpa4") is not None:
            parts.append(f"CPA hiện tại **{student['cpa4']:.2f}/4.00**.")
        if re.search("diem f|mon rot", q):
            failed = [
                c["name"]
                for c in student.get("coursesDetail", [])
                if c.get("scoreLetter") == "F"
            ]
            parts.append(
                "Môn điểm F: " + ", ".join(failed) + "."
                if failed
                else "Chưa thấy môn điểm F trong bảng điểm hiện có."
            )
        if "mon du kien" in q:
            parts.append(_forecast(snapshot(student)))
        return d.Answer("CREDITS", " ".join(parts))
    # A degree-wide credit target takes precedence over a previous term plan.
    if (
        (
            re.search(r"\b(?:ra truong|tot nghiep)\b", q)
            or re.fullmatch(
                r"(?:(?:vay|the|minh|toi|em|chau|con toi|thi) )*"
                r"con (?:thieu |phai hoc |can hoc )?(?:bao nhieu|may) (?:tin(?: chi)?|tc)"
                r"(?: nua)?(?: vay| a| nhi| nhe| ban| em)*",
                q,
            )
        )
        and re.search(
            r"\b(?:bao nhieu|may|tong so|con thieu|can du|can them) (?:tin(?: chi)?|tc)\b"
            r"|\b(?:tin chi|tc) (?:la |can )?bao nhieu\b",
            q,
        )
        and not re.search(
            r"\b(?:moi (?:hoc )?ky|ky sau|ky toi|hoc phi|hoc bong|cpa|gpa|goi y|thuc tap|khoa luan|do an"
            r"|quy doi|tieng anh|(?:bao nhieu|may) (?:hoc )?ky|dang ky xet|hoc ky doanh nghiep)\b",
            q,
        )
    ):
        if not student:
            return d.Answer(
                "CREDITS",
                "Số tín chỉ tốt nghiệp tùy ngành và khóa học. Bạn đăng nhập để mình đối chiếu số đã tích lũy và số còn thiếu theo chương trình của bạn nhé.",
            )
        acc = student.get("accumulatedCredits")
        total = student.get("requiredCredits")
        if acc is None or not total:
            return d.Answer(
                "CREDITS",
                "Mình chưa đủ dữ liệu tín chỉ của chương trình để tính phần còn thiếu.",
            )
        subject = "Cháu" if role == "parent" else "Bạn"
        owner = student.get("name") or subject
        gap = total - acc
        progress = (
            f"cần tích lũy thêm **{gap:g} tín chỉ**"
            if gap > 0
            else "đã đủ số tín chỉ yêu cầu"
        )
        return d.Answer(
            "CREDITS",
            f"{subject} {progress}. Hiện {owner} đã tích lũy **{acc:g}/{total:g} tín chỉ** theo chương trình khung. "
            "Khi xét tốt nghiệp, trường còn kiểm tra các học phần bắt buộc và chuẩn đầu ra.",
        )
    # A short follow-up about the receiving office needs only the address.
    if (
        re.search(r"nop|gui", q)
        and re.search(r"phong nao|o dau|tai dau|dia chi", q)
        and not re.search(r"diem|dieu kien|xet mien|chuan dau ra|bao nhieu|con han|hieu luc|bao lau|ho so gom|thu tuc|hoc phi|tin hoc|mos|quoc phong|het han", q)
        and (re.search(r"ielts|toeic|toefl", q) or (
            re.search(r"chung chi|^nop (?:o dau|tai dau|phong nao)", q)
            and any(re.search(r"ielts|toeic|toefl|chung chi ngoai ngu|mien tieng anh", fold(t["text"])) for t in history[-2:])
        ))
    ):
        for item in kb:
            text = item.get("answer") or ""
            if "IEC" in text and "Địa điểm tiếp nhận:" in text:
                office = text.split("Địa điểm tiếp nhận:", 1)[1].strip().splitlines()[0]
                return d.Answer("POLICY", "Nộp chứng chỉ tại " + office, (item["question"],))
    if "chung chi" in q and re.search("hieu luc|con han", q) and re.search("tieng anh|ielts|toeic|toefl", q) and not re.search("toi thieu|bao nhieu diem", q):
        for item in kb:
            text = item.get("answer") or ""
            if "IEC" in text and "Yêu cầu chứng chỉ:" in text:
                return d.Answer("POLICY", text.split("Yêu cầu chứng chỉ:", 1)[1].strip(), (item["question"],))
    policy = _public_policy(q, kb)
    if policy:
        return policy
    if (
        re.search("mon the chat|giao duc the chat|the chat nao", q)
        and re.search("mon nao|mon gi|boi|vovinam|nhung mon", q)
        and not re.search("gpa|hoc phi|mien ", q)
        and ("dang ky" not in q or re.search(r"dang ky (?:nhung |cac )?mon (?:giao duc )?the chat nao", q))
    ):
        from .curated_knowledge import find_curated_answer

        info = find_curated_answer("các môn giáo dục thể chất")
        if info and info.get("tc_id") == "TC14":
            lead = ""
            if "bat buoc" in q:
                lead = "Danh sách môn thể chất không cho biết môn nào bắt buộc với từng khóa. Cần đối chiếu chương trình khung đúng ngành và khóa.\n"
            return d.Answer("CURRICULUM", lead + info["reply"])
    if (
        "hoc phi" in q
        and "tin chi" in q
        and "dai tra" in q
        and re.search("chat luong cao|clc", q)
        and "tieng anh" in q
        and not re.search("mien|giam|hoc bong", q)
    ):
        from .curated_knowledge import find_curated_answer

        info = find_curated_answer("mức học phí trường UTH")
        if info:
            return d.Answer(
                "TUITION",
                "Theo đơn giá tham khảo của bản demo:\n"
                + info["reply"].split("2. **")[0].strip(),
            )

    prev = next((fold(t["text"]) for t in reversed(history) if t["role"] == "user"), "")
    last = next(
        (fold(t["text"]) for t in reversed(history) if t["role"] == "model"), ""
    )
    if re.fullmatch(
        r"(?:ok |da )?cam on .{0,40}(?:luc nao|khi nao|lan sau|hom khac).{0,35}(?:hoi tiep|hoi sau|nho tiep|hoi lai)",
        q,
    ):
        return d.Answer("GREETING", "Rất vui được hỗ trợ, hẹn gặp lại nhé!")
    if re.fullmatch(
        r"(?:ok |da |vang )?(?:em |bac |minh )?cam on(?: (?:anh|chi|chau|ban|bot|em|da|giai dap|bac|minh|hieu|roi|nha|nhe|a|nhieu|lam|tu van|ho tro))*",
        q,
    ):
        return d.Answer(
            "GREETING",
            "Cháu rất vui được hỗ trợ gia đình ạ!"
            if role == "parent"
            else "Không có gì, khi cần cứ hỏi mình nhé!",
        )
    if (
        re.search(r"phuc khao", q)
        and re.search("thu tuc|lam sao|quy trinh|xin|o dau|cach", q)
        and not re.search("le phi|mat bao|bao nhieu ngay", q)
    ):
        return d.Answer(
            "SERVICE",
            "Để đề nghị phúc khảo, bạn kiểm tra thông báo của đợt thi và hỏi **Phòng Đào tạo** về hạn nhận đơn, lệ phí và nơi nộp. Chuẩn bị mã sinh viên, mã học phần, lớp thi và điểm cần xem lại. Bạn có thể gửi yêu cầu hướng dẫn tại https://support.ut.edu.vn và lưu mã tiếp nhận. Mình chưa có hạn nộp cụ thể của đợt thi này.",
        )
    if (
        "qua han" in q
        and re.search("lien he|hoi ai|bao ai", q)
        and re.search(
            "elearning|nop bai|bai tap|bai (?:bi )?qua han|bai nao.*nop", q + " " + prev
        )
        and "hoc phi" not in q
    ):
        return d.Answer(
            "ASSIGNMENTS",
            "Hãy liên hệ **giảng viên phụ trách học phần** trước để hỏi có được nộp muộn hay mở lại bài trên Elearning không. Gửi kèm tên bài, mã lớp và ảnh lỗi nếu có. Nếu gặp lỗi kỹ thuật, gửi phiếu tại https://support.ut.edu.vn.",
        )
    if (
        role == "parent"
        and re.search("xem|tra cuu|mo", q)
        and "bang diem" in q
        and re.search("cong phu huynh|bam|vao dau|huong dan", q)
    ):
        text = "Trên **Cổng phụ huynh**, chọn **Tra cứu kết quả học tập → Bảng Điểm Chi Tiết**, sau đó chọn học kỳ của cháu."
        if "hoc phi" in q:
            text += "\nĐể kiểm tra học phí, chọn **Học Phí & Hướng Dẫn Thanh Toán**."
        if re.search("cong tac sinh vien|ctsv", q) and re.search(
            "so may|dien thoai|goi", q
        ):
            from .agent_v2 import portal_questions

            info = portal_questions("lien he phong ctsv", role, student, [])
            if info:
                text += "\n" + info.text
        return d.Answer("NAVIGATION", text)
    if (
        re.search("ho tro (?:truc tuyen|online)|gui (?:phieu|yeu cau) ho tro", q)
        and re.search("trang nao|link|dia chi|duong dan|web|o dau", q)
        and not re.search("phong|ctsv|dien thoai|giay|don ", q)
    ):
        return d.Answer(
            "SERVICE",
            "Vào **Hỗ trợ trực tuyến** tại https://support.ut.edu.vn, chọn loại yêu cầu, điền nội dung rồi gửi phiếu và lưu mã tiếp nhận.",
        )
    if re.search(
        r"(?:may|bao nhieu) co so|co so (?:thu )?(?:nhat|hai|ba)\b", q
    ) and not re.search(
        r"chau|dang hoc|nganh|hoc o|hoc tai|hoc co so|hoc phi|lich|ky tuc|thu vien|xe buyt",
        q,
    ):
        address = campus_answer(
            re.sub(
                r"co so (?:thu )?(nhat|hai|ba)\b",
                lambda m: "co so " + {"nhat": "1", "hai": "2", "ba": "3"}[m[1]],
                q,
            )
        )
        if address:
            return d.Answer("CAMPUS", address)
    if not re.search(
        r"\b(?:mien|giam|hoc bong|no hoc phi|tieng anh|cao hoc|y khoa|duoc hoc|bac si)\b",
        q,
    ):
        # Carry a credit quantity only between consecutive tuition quotations.
        recent = [fold(t["text"]) for t in history[-4:] if t["role"] == "user"]
        count = re.search(r"\b(\d{1,2}) *(?:tin chi|tc)\b", q)
        correction = re.split(
            r"\b(?:a nham|sua lai|doi lai|rut xuong|giam xuong|tang len|thay bang|chot lai)\b",
            q,
        )[-1]
        if correction != q:
            count = re.search(r"\b(\d{1,2}) *(?:tin chi|tc)\b", correction) or count
        prior_count = re.search(r"\b(\d{1,2}) *(?:tin chi|tc)\b", prev)
        scope = " ".join(recent + [q])
        if (
            "chenh" in q
            and "dai tra" in scope
            and re.search("clc|chat luong cao", scope)
            and (count or prior_count)
        ):
            n = int((count or prior_count)[1])
            intro = ""
            if re.search("khung|chuong trinh", q) and "bao nhieu tin" in q:
                intro = "Tài liệu chung trên cổng nêu khoảng 120 tín chỉ cho khung chuẩn. Tổng thực tế phụ thuộc ngành và khóa, một số hồ sơ demo yêu cầu 145 hoặc 150 tín chỉ. "
            return d.Answer(
                "TUITION",
                intro
                + f"Theo đơn giá demo, {n} TC hệ đại trà là {n * STANDARD_RATE:,} đ, hệ chất lượng cao là {n * CLC_RATE:,} đ. Chênh lệch **{n * (CLC_RATE - STANDARD_RATE):,} đ**, chưa tính phí khác.",
            )
        if count and re.search("chon he|he nao", q) and "trieu" in q:
            n = int(count[1])
            return d.Answer(
                "TUITION",
                f"Nếu ưu tiên tiết kiệm, hãy cân nhắc hệ đại trà. Theo đơn giá demo, {n} TC hệ đại trà khoảng {n * STANDARD_RATE:,} đ, hệ chất lượng cao khoảng {n * CLC_RATE:,} đ, chưa kể phí khác.",
            )
        if (
            count
            and int(count[1]) > 1
            and re.search("hoc phi|du tru|tien|tinh lai|doi sang he", q)
            and re.search("dai tra|chat luong cao|clc", q)
            and not re.search(
                r"\b(?:goi y|chon mon|hoan toan|thieu|du khong|so sanh|ngan sach|toi da|duoc phep|bao nhieu ky|co du|bao nhieu mon|hoc lai)\b",
                q,
            )
            and (
                re.search("tien|bao nhieu|du tru|tinh lai|doi sang he", q)
                or "hoc phi" in prev
            )
            and bool("dai tra" in q) != bool(re.search("chat luong cao|clc", q))
        ):
            rate = STANDARD_RATE if "dai tra" in q else CLC_RATE
            n = int(count[1])
            text = f"Dự trù theo đơn giá demo: {n} TC × {rate:,} đ = **{n * rate:,} đ**, chưa gồm phí khác."
            if student and "mon du kien" in q:
                text += "\n" + _forecast(snapshot(student))
            if re.search("chuong trinh khung|tien quyet", q) and not re.search(
                r"khong (?:hoi|can|xem).{0,15}tien quyet", q
            ):
                text += "\nMở **Dịch vụ sinh viên → Chương trình khung** rồi chọn học kỳ để xem môn tiên quyết."
            return d.Answer("TUITION", text)
    if role == "guest" and not re.search(
        r"\b(?:mien|giam|hoc bong|no hoc phi|tieng anh|cao hoc|y khoa|duoc hoc|bac si)\b",
        q,
    ):
        if (
            "tin chi" in q
            and "dai tra" in q
            and not re.search("clc|chat luong cao|hoan toan|dang ky|toi da", q)
            and re.search("hoc phi|bao nhieu tien|don gia", q)
        ):
            return d.Answer(
                "TUITION",
                "Đơn giá hệ đại trà trên cổng demo là **515.000 VNĐ/tín chỉ**. Hệ chất lượng cao là **1.120.000 VNĐ/tín chỉ**.",
            )
        if "dai tra" in prev and re.fullmatch(
            r"(?:con )?(?:he )?(?:clc|chat luong cao)(?: thi sao)?(?: a)?", q
        ):
            return d.Answer(
                "TUITION",
                "Hệ chất lượng cao là **1.120.000 VNĐ/tín chỉ**, cao hơn hệ đại trà **605.000 VNĐ/tín chỉ** theo đơn giá demo.",
            )
    if student:
        if (
            "hoc he" in q
            and re.search("he gi|he nao|dai tra|chat luong cao", q)
            and not re.search("hoc phi|tin chi|tuyen sinh|nen chon|nganh|diem|lop", q)
        ):
            return d._reason_about_records(query, q, student, history, role == "parent")
        if (
            re.search("con thieu|con phai|con may|can tich luy them", q)
            and "tin chi" in q
            and not re.search(
                r"\d+ *(?:tin chi|tc)|gpa|cpa|hoc phi|ky nua|nam may|khoa may|goi y|du kien|bao nhieu mon|bao nhieu ky|hoc bong|diem ren luyen",
                q,
            )
        ):
            acc, total = (
                student.get("accumulatedCredits"),
                student.get("requiredCredits"),
            )
            if acc is not None and total:
                return d.Answer(
                    "CREDITS",
                    f"{'Cháu ' if role == 'parent' else ''}{student['name']} đã tích lũy **{acc:g}/{total:g} tín chỉ**, còn thiếu **{max(0, total - acc):g} tín chỉ** theo chương trình khung.",
                )
        if re.search(
            "vua (?:ke|noi|liet ke)|may mon (?:do|tren)|trong so do", q
        ) and re.search("(cao|thap) (?:diem )?nhat", q):
            # History selects only course identifiers, never grades or ownership.
            codes = set(last.split())
            courses = [
                c
                for c in student.get("coursesDetail", [])
                if fold(c["code"]) in codes and c.get("score10") is not None
            ]
            if courses:
                best = (max if "cao" in q else min)(c["score10"] for c in courses)
                return d.Answer(
                    "GRADES",
                    "Trong các môn vừa nêu, "
                    + ", ".join(
                        f"{c['name']} ({c['code']})"
                        for c in courses
                        if c["score10"] == best
                    )
                    + f" có điểm {'cao' if 'cao' in q else 'thấp'} nhất, **{best:g}/10**.",
                )
        return _schedule(q, student)
