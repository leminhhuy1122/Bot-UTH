"""Academic follow-ups. Use previous turns only for topic, never for profile data."""

import re

from . import dialogue as d
from .uth_scope import fold
from .curated_knowledge import campus_answer


def _document(kb, marker, intro=""):
    for item in kb:
        text = item.get("answer") or ""
        if marker in fold(text):
            return d.Answer("POLICY", intro + text, (item["question"],))


def _term_grades(q, student):
    if not re.search("bang diem|diem (?:tung|cac) mon|tong ket (?:cao|thap) nhat", q):
        return
    term = re.search(r"\b(?:hk|hoc ky) *([123])\b", q)
    if not term and "ky nay" not in q:
        return
    if not re.search("gpa|cpa|tong ket (?:cao|thap) nhat", q) or re.search(
        "hoc bong|hoc phi|tinh thu|phuc khao|neu ", q
    ):
        return
    year = re.search(r"\b20\d\d\b", q)
    record = next(
        (
            t
            for t in student.get("semestersGrades") or []
            if (not term or "ky " + term[1] in fold(t["name"]))
            and (not year or year[0] in t["name"])
        ),
        None,
    )
    if not record:
        return d.Answer("GRADES", "Chưa có bảng điểm cho học kỳ đó.")
    rows = record["courses"]
    lines = [record["name"]]
    if not re.search("tong ket (?:cao|thap) nhat", q) or "tung mon" in q:
        lines.extend(
            f"- {c['code']} · {c['name']}: {c.get('score10', '—')}/10 ({c.get('scoreLetter', '—')})"
            for c in rows
        )
    numeric = [c for c in rows if isinstance(c.get("score10"), (int, float))]
    for key, label, fn in (
        ("cao nhat", "Cao nhất", max),
        ("thap nhat", "Thấp nhất", min),
    ):
        if key in q and numeric:
            value = fn(c["score10"] for c in numeric)
            lines.append(
                label
                + ": "
                + ", ".join(
                    f"{c['name']} ({c['code']})"
                    for c in numeric
                    if c["score10"] == value
                )
                + f" · {value:g}/10."
            )
    if "rot" in q or "diem f" in q:
        failed = [c["code"] for c in rows if c.get("scoreLetter") == "F"]
        lines.append("Môn điểm F: " + (", ".join(failed) or "không ghi nhận") + ".")
    if "gpa" in q:
        gpa = record.get("gpa4")
        if gpa is None and record == student["semestersGrades"][0]:
            gpa = student.get("gpa4")
        lines.append(
            f"GPA kỳ: {gpa:.2f}/4." if gpa is not None else "Chưa có GPA kỳ này."
        )
    if "cpa" in q and student.get("cpa4") is not None:
        lines.append(f"CPA tích lũy: {student['cpa4']:.2f}/4.")
    if "ren luyen" in q and student.get("trainingPoint") is not None:
        lines.append(f"Điểm rèn luyện: {student['trainingPoint']}/100.")
    if "xuat sac" in q and "cach" in q and student.get("cpa4") is not None:
        gap = max(0, 3.6 - student["cpa4"])
        lines.append(f"Khoảng cách tới mốc CPA 3.60: {gap:.2f} điểm.")
    return d.Answer("GRADES", "\n".join(lines))


def resolve_academic(query, q, history, role, student, kb):
    prev = next((fold(x["text"]) for x in reversed(history) if x["role"] == "user"), "")
    if (
        re.match(r"^(?:ok |da )?cam on", q)
        and re.search("de minh|chuc|de em", q)
        and not re.search(r"\b(?:hoi|bao nhieu|giup|o dau|nhung|the nao)\b", q)
    ):
        return d.Answer(
            "GREETING",
            "Cháu cảm ơn ạ. Chúc gia đình một ngày tốt lành!"
            if role == "parent"
            else "Không có gì. Chúc bạn chuẩn bị thuận lợi nhé!",
        )
    if re.search("canh bao|canh cao", q) and re.search(
        "phuc hoi|khac phuc|lo trinh|tranh.*thoi hoc|nen dang ky", q
    ):
        return _document(
            kb,
            "lo trinh phuc hoi",
            "Một điểm F riêng lẻ chưa đủ để kết luận có cảnh báo học vụ.\n",
        )
    if "phuc khao" in q and re.search("dam bao|chac chan|giam diem|tang .*giam", q):
        return d.Answer(
            "POLICY",
            "Không có cơ sở để đảm bảo điểm chỉ tăng. Hội đồng chấm lại độc lập và công bố kết quả chính thức. Hãy đối chiếu quy định của đợt thi trước khi nộp đơn phúc khảo.",
        )
    if (
        "phuc khao" in q
        or (
            "phuc khao" in prev
            and re.search("don do|sau khi co diem|tu khi co diem", q)
        )
    ) and re.search("thoi han|han nop|bao lau|may ngay|bao nhieu ngay", q):
        return d.Answer(
            "POLICY",
            "Hạn phúc khảo theo thông báo từng đợt của Phòng Đào tạo sau khi công bố điểm. Mình chưa có số ngày cụ thể cho đợt này. Hãy xem ngày đóng nhận đơn trong thông báo thi của học phần.",
        )
    if re.search(
        "nhap hoc lai|quay (?:tro )?lai hoc|di hoc lai|tro lai hoc", q
    ) and re.search("bao luu|nghi hoc tam thoi|tam nghi", q + " " + prev):
        return _document(kb, "don xin nhap hoc lai")
    if re.search(r"rut (?:bot )?(?:\d+ |mot )?(?:mon|hoc phan)", q) and not re.search(
        "rut xuong|rut ngan", q
    ):
        intro = "Không thể khẳng định được hoàn 100% học phí. " if "hoan" in q else ""
        withdrawal = _document(kb, "duoc phep rut hoc phan", intro)
        if withdrawal and re.search("mo (?:them )?lop", q):
            withdrawal = d.Answer("REGISTRATION", withdrawal.text + "\n\nNếu lớp đầy, tải mẫu xin mở thêm lớp học phần tại daotao.ut.edu.vn, ghi mã học phần và danh sách sinh viên có nhu cầu rồi nộp Phòng Đào tạo. Chờ xác nhận trước khi đăng ký.", withdrawal.sources)
        if withdrawal and "phuc khao" in q:
            review = _document(kb, "don xin phuc khao")
            if review:
                return d.Answer("REGISTRATION", withdrawal.text + "\n\n" + review.text, withdrawal.sources + review.sources)
        return withdrawal
    if (
        "giay xac nhan sinh vien" in q
        and "bang diem" in q
        and re.search("gui yeu cau|muc nao|tren cong", q)
    ):
        return d.Answer(
            "SERVICE",
            "Mở **Hỗ trợ trực tuyến** trên Cổng sinh viên. Ghi rõ cần bảng điểm tích lũy có xác nhận hay giấy xác nhận sinh viên, mục đích sử dụng và số bản. Chọn **Gửi phiếu yêu cầu** và lưu mã tiếp nhận để theo dõi.",
        )
    if (
        "hoc ky doanh nghiep" in q
        and re.search("tttn|thuc tap tot nghiep", q)
        and re.search("khac|phan biet|bao lau", q)
    ):
        return _document(
            kb, "3 mo hinh trai nghiem", "Theo cổng demo, HKDN có 12 tín chỉ.\n"
        )
    if "ctsv" in q and "co so" in q and "dia chi" in q:
        from .agent_v2 import portal_questions

        office = portal_questions("lien he phong ctsv", role, student, [])
        if office:
            return d.Answer(
                "CONTACT", campus_answer("dia chi cac co so") + "\n" + office.text
            )
    if "xep loai" in q and "gioi" in q and "kha" in q and "xuat sac" in q:
        return _document(kb, "khung xep loai chuan")
    if "cai thien" in q and re.search(
        "phan biet|khac nhau|tang tong|tang .*tin chi", q
    ):
        return d.Answer(
            "REGISTRATION",
            "Học lại môn điểm F nhằm đạt môn chưa qua. Khi đạt, điểm mới thay điểm F khi tính CPA theo quy tắc demo và tín chỉ được tính lần đầu. Học cải thiện áp dụng cho môn đã đạt, chẳng hạn điểm D, D+ hoặc C nếu quy chế khóa cho phép. Điểm mới có thể thay đổi CPA nhưng không cộng tín chỉ lần thứ hai. Kiểm tra điều kiện đăng ký cải thiện của khóa trước khi đăng ký.",
        )
    if (
        "hoc lai" in q
        and "cpa" in q
        and "tin chi" in q
        and re.search("mon f|diem f", q)
    ):
        text = "Khi học lại và đạt, điểm mới thay điểm F để tính CPA theo quy tắc demo. Tín chỉ môn chưa đạt được tính một lần khi qua môn."
        if student:
            failed = [
                c
                for c in student.get("coursesDetail") or []
                if c.get("scoreLetter") == "F"
            ]
            if len(failed) == 1:
                text += f" {failed[0]['name']} ({failed[0]['code']}) sẽ cộng thêm {failed[0]['credits']} tín chỉ nếu đạt."
        return d.Answer("REGISTRATION", text)
    if not student:
        return
    grades = _term_grades(q, student)
    if grades:
        return grades
    if "hoc bong" in q and "phi khac" in q and "hoc phi" in q:
        return d.Answer(
            "SCHOLARSHIP",
            d._scholarship(student).text
            + f"\nCông nợ học phí: {student['debtAmount']:,.0f} VNĐ.\n"
            + d._other_fees(student, role == "parent").text,
        )
    if "bai tap" in q and "chua nop" in q and "bao luu" in q:
        policy = _document(kb, "duoc phep nghi hoc tam thoi")
        tasks = d.coursework("bai tap chua nop", "", "", student, role == "parent")
        if tasks and policy:
            return d.Answer(
                "ASSIGNMENTS", tasks.text + "\n\n" + policy.text, policy.sources
            )
    if (
        "qua han" in q
        and re.search("dien thoai rieng|sdt rieng", q)
        and re.search("giang vien|thay|co ", q)
    ):
        return d.Answer(
            "UNAVAILABLE",
            "Hãy nhờ sinh viên liên hệ giảng viên qua Elearning để xin mở lại bài hoặc xin nộp muộn, kèm mã lớp và lý do. Mình không cung cấp số điện thoại riêng của giảng viên. Gia đình có thể liên hệ Văn phòng khoa.",
        )
