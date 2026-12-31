"""Shared presentation for chat responses and short, context-bound follow-ups."""

import re

from .uth_scope import fold

STYLE = (
    "Viết như trợ lý học vụ đang trò chuyện. Trả lời điều người dùng muốn biết ngay ở câu đầu. "
    "Nếu là câu hỏi có/không, kết luận theo bằng chứng rồi giải thích ngắn. "
    "Thiếu căn cứ thì nói rõ còn thiếu gì. Với câu nối tiếp chỉ bổ sung ý mới. "
    "Giữ đủ các vế, ngoại lệ, số liệu và các bước được yêu cầu. Không mở bài bằng cách nhắc lại câu hỏi."
)


def present(text, query, role, student=None):
    """Keep facts, source labels, plan markers and navigation separate from tone."""
    if not text:
        return text
    text = text.strip()
    q = fold(query)
    # No changes to citations, examples or structured exports requested verbatim.
    if re.search(r"nguyen van|trich dan|nguyen ban", q):
        return text
    text = re.sub(
        r"^(?:Dưới đây là (?:câu trả lời|thông tin) (?:cho câu hỏi của bạn|bạn yêu cầu)|Để trả lời câu hỏi của bạn|Theo yêu cầu của bạn)[,:.]\s*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"^(?:Chào bạn[!,]\s*)?(?:Cảm ơn bạn đã (?:đặt câu hỏi|quan tâm đến UTH)[.!]\s*)",
        "",
        text,
    )
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(
        r"^Thông tin chính thức trích xuất từ văn bản\s*(?:\*\*)?quy định của(?:\*\*)?:\s*",
        "",
        text,
    )
    text = re.sub(r"(?m)^---\s*\[Trang \d+/\d+\]\s*---\s*", "", text)
    if not re.search(
        r"chi tiet|day du|liet ke|tung buoc|giai thich|phan tich|so sanh|vi du", q
    ):
        # Remove only redundant introductions, never truncate the answer.
        text = re.sub(
            r"^(?:Theo tài liệu trên cổng UTH Demo:|Theo dữ liệu UTH Demo:)\s*",
            "Theo UTH Demo, ",
            text,
        )
        text = re.sub(r"^Theo UTH Demo, (?:▪|•|-) ", "UTH Demo · ", text)
        text = re.sub(
            r"^(?:Nội dung này chưa có trong cơ sở dữ liệu giải đáp tự động\. Quý khách vui lòng liên hệ:)",
            "Mình chưa tìm thấy thông tin này. Bạn có thể hỏi trực tiếp qua các kênh sau.",
            text,
        )
        text = text.replace(" (từ API `/campus/locations`)", "")
        if text.startswith("Theo UTH Demo, **") and text.count("**") > 2:
            text = text.replace("Theo UTH Demo, ", "UTH Demo · ", 1)
    if (
        "danh mục mô phỏng" in text
        and "don gia" in q
        and "dai tra" in q
        and "515" not in text
    ):
        text += "\nHệ đại trà trong bản mô phỏng tính 515,000 đ/tín chỉ."
    if role == "student" and student and student.get("name"):
        name = re.escape(student["name"])
        text = re.sub(
            r"^(?:\*\*)?"
            + name
            + r"(?:\*\*)? (?=học (?:ngành|lớp)|đang học|thuộc |chưa đạt)",
            "Bạn ",
            text,
        )
        text = re.sub(
            r"^(Điểm rèn luyện|GPA|CPA) của " + name + r" là ", r"\1 của bạn là ", text
        )
    if re.search(r"\b(?:du|duoc) (?:khong|ko|k)\b|du dong", q) and re.match(
        r"^Với [\d,.]+ VNĐ, nếu chỉ tính học phí", text
    ):
        if "thiếu" in text:
            text = (
                "Chưa đủ cho tất cả các khoản. " + text
                if "dư" in text or "vừa đủ" in text
                else "Chưa đủ. " + text
            )
        elif "dư" in text or "vừa đủ" in text:
            text = "Đủ. " + text
    return text


def previous(history):
    return next((t["text"] for t in reversed(history) if t["role"] == "user"), "")


def continuation(q, history):
    last = fold(previous(history))
    if (
        "gia han" in last
        and "hoc phi" in last
        and re.fullmatch(
            r"(?:the |vay )?(?:nop|gui) (?:don|o dau|don o dau|don cho ai|don o phong nao|don nay o dau)(?: vay| a)?",
            q,
        )
    ):
        return "extension"
    if (
        re.search(r"(?:phi khac|hoc phi|cong no)", last)
        and re.fullmatch(
            r"(?:(?:the|vay|neu|con|minh|em|toi|co|thi|doi sang|tang len|giam xuong) )*(?:dong het ca phi khac co du khong|(?:tinh|dong|tra) (?:ca |luon )?(?:cac )?phi khac(?: thi sao| co du khong)?|\d+(?: \d+)? (?:trieu|tr)(?: ruoi)?(?: thi sao| co du khong)?)",
            q,
        )
        and not re.search(r"tin chi|\btc\b|ky sau|dang ky", last)
        and ("phi khac" in q or "phi khac" in last)
    ):
        return "budget"
    if re.fullmatch(
        r"(?:con |the )?(?:thu [2-7]|chu nhat)(?: thi sao| nua)?", q
    ) and re.search("co lop|lich hoc|co hoc|co tiet|di hoc", last):
        return "day"
    return ""


def short_policy(q, history, role, student):
    follow = continuation(q, history)
    if role == "parent" and re.fullmatch(
        r"(?:bo|me|bac|co|chu) cam on (?:chau|con|em)(?: nhe| nha| nhieu)*", q
    ):
        return "GREETING", "Dạ, cháu rất vui được giúp gia đình mình ạ!", None
    if role == "parent" and re.fullmatch(
        r"(?:bo |me |bac |anh |chi )?(?:xem|tra cuu) (?:bang diem|diem|hoc phi)(?: cua (?:chau|con))? (?:o dau|cho nao|the nao)",
        q,
    ):
        path = (
            "Học Phí & Hướng Dẫn Thanh Toán"
            if "hoc phi" in q
            else "Tra cứu kết quả học tập → Bảng Điểm Chi Tiết"
        )
        return (
            "NAVIGATION",
            f"Trên **Cổng phụ huynh**, chọn **{path}**, rồi chọn học kỳ cần xem.",
            None,
        )
    if follow == "extension" or re.fullmatch(
        r"(?:em |toi |minh |chau |co |duoc )*(?:xin )?gia han (?:nop |dong )?hoc phi (?:duoc )?(?:khong|ko|k)",
        q,
    ):
        return (
            "TUITION_EXTENSION",
            ("" if follow else "Có thể xin gia hạn. ")
            + "Gửi đơn đến **Phòng Công tác sinh viên** hoặc **Phòng Đào tạo**. Hạn đóng chỉ thay đổi khi đơn được duyệt.",
            "service",
        )
    if student and follow == "budget":
        from .session_v4 import amount

        budget = amount(previous(history))
        if re.search(r"\d", q):
            budget = amount(q)
        fees = student.get("otherFees")
        if (
            budget
            and fees
            and student.get("debtAmount") is not None
            and all(f.get("debtAmount") is not None for f in fees)
        ):
            total = student["debtAmount"] + sum(f["debtAmount"] for f in fees)
            diff = budget - total
            lead = (
                "Vừa đủ."
                if diff == 0
                else (
                    f"Đủ, còn dư **{diff:,.0f} VNĐ**."
                    if diff > 0
                    else f"Chưa đủ, còn thiếu **{-diff:,.0f} VNĐ**."
                )
            )
            return (
                "TUITION",
                f"{lead} Tổng học phí và phí khác còn nợ là {total:,.0f} VNĐ, so với {budget:,.0f} VNĐ đang có.",
                "payment",
            )
    if student and (
        follow == "day"
        or re.fullmatch(
            r"(?:em |toi |minh |chau |con )*co (?:lop|hoc|lich hoc|tiet) (?:thu [2-7]|chu nhat) (?:khong|ko|k)",
            q,
        )
    ):
        from . import dialogue as d
        from .week_plan import LABEL, week_rows, weekdays

        day = next(iter(weekdays(q)))
        rows, note = week_rows(student.get("schedule") or [], d.now_vn().date(), q)
        if rows and not note:
            slots = [x for x in rows if x.get("day") == day]
            if not slots:
                return (
                    "SCHEDULE",
                    f"Không thấy lớp nào vào {LABEL[day]} trong lịch tuần này.",
                    "full-schedule",
                )
            return (
                "SCHEDULE",
                f"Có, {LABEL[day]} tuần này có {len(slots)} buổi.\n"
                + "\n".join(
                    f"- {x['course']} · {x['time']} · {x['room']}" for x in slots
                ),
                "full-schedule",
            )
    score = re.search(r"\btoeic (\d{3})\b", q)
    if (
        score
        and "mien tieng anh" in q
        and "xet tot nghiep" in q
        and "hang thang" in q
        and "het han" not in q
    ):
        lead = "Đủ ngưỡng" if int(score[1]) >= 600 else "Chưa đủ ngưỡng"
        return (
            "POLICY",
            f"{lead} điểm để nộp xét miễn theo UTH Demo (TOEIC từ 600). Chứng chỉ cần còn hiệu lực trong vòng 2 năm. Mang bản chính đến IEC, phòng D104 để đối chiếu.\nTrường xét tốt nghiệp hằng tháng trong lịch mô phỏng.",
            None,
        )
    if not re.search(r"(?:khong|ko| k)(?: vay| a| nhi)?$", q) or re.search(
        r"\b(?:va|hay|kem|dong thoi|nhung|chi tiet|neu|ngoai ra)\b", q
    ):
        return None
    certificate = re.fullmatch(
        r"(?:em |minh |toi |co |bang |chung chi )*(toeic|ielts) (\d+)(?: (\d))? (?:co |thi |duoc |du |xet |diem |de |mien |tieng anh )+(?:khong|ko|k)",
        q,
    )
    if certificate and "mien" in q:
        kind = certificate[1].upper()
        mark = int(certificate[2]) + int(certificate[3] or 0) / 10
        if (kind == "TOEIC" and mark <= 990) or (kind == "IELTS" and mark <= 9):
            threshold = 600 if kind == "TOEIC" else 6
            lead = (
                "Có thể nộp xét miễn"
                if mark >= threshold
                else "Chưa đạt ngưỡng xét miễn"
            )
            return (
                "POLICY",
                f"{lead} theo mức tham khảo UTH Demo ({kind} từ {threshold:g}). Chứng chỉ cần còn hiệu lực. Hãy mang bản chính đến IEC, phòng D104 để đối chiếu.",
                None,
            )
    if "phuc khao" in q and not re.search(
        "tang|giam|phi|le phi|han|het|muon|chac|lan|tu luan|trac nghiem|online|mat|huy",
        q,
    ):
        return (
            "SERVICE",
            "Có thể đề nghị phúc khảo. Hãy kiểm tra hạn nhận đơn của đợt thi và hỏi Phòng Đào tạo về cách nộp, lệ phí và mã học phần cần ghi.",
            "service",
        )
    if (
        "phong thi" in q
        and "dien thoai" in q
        and re.search("dung|su dung", q)
        and not re.search("cam|bi phat|ky luat|mang|tat|khong dung", q)
    ):
        return (
            "POLICY",
            "Không nên dùng điện thoại trong phòng thi. Hãy cất máy theo hướng dẫn của cán bộ coi thi và chỉ sử dụng thiết bị được phép.",
            None,
        )
    if (
        re.search("bai tap|elearning", q)
        and "qua han" in q
        and re.search("nop duoc|co the nop|duoc nop", q)
    ):
        return (
            "ASSIGNMENTS",
            "Còn tùy cài đặt của bài. Nếu Elearning đã khóa nút nộp, hãy gửi tên bài và mã lớp cho giảng viên để xin mở lại.",
            "elearning",
        )
    if (
        re.search("diem f|rot mon", q)
        and "phai hoc lai" in q
        and not re.search("hoc phi|tinh|mien|cpa", q)
    ):
        return (
            "REGISTRATION",
            "Có, nếu đó là môn bắt buộc. Với môn tự chọn bị F, hãy kiểm tra chương trình khung để biết có được chọn môn thay thế không.",
            "curriculum",
        )
    if (
        "bao luu" in q
        and re.search("om dai|benh|suc khoe|dieu tri", q)
        and not re.search("hoc phi|hoc bong|diem|chuyen|bao lau", q)
    ):
        return (
            "REGISTRATION",
            "Có thể xin bảo lưu khi phải điều trị dài ngày. Nộp đơn, bảng điểm và hồ sơ bệnh án cho Phòng Đào tạo. Chỉ nghỉ khi đã được chấp thuận.",
            "service",
        )
    if "quen mat khau" in q and re.search("tu lay lai|tu dat lai|tu khoi phuc", q):
        return (
            "ACCOUNT",
            "Có. Chọn **Quên mật khẩu?** trên trang đăng nhập. Nếu không nhận được hướng dẫn, gửi yêu cầu tại https://support.ut.edu.vn. Đừng gửi mật khẩu hoặc mã xác thực vào chat.",
            None,
        )
    if re.fullmatch(
        r"(?:uth |truong |truong uth )?co (?:dao tao |mo )?nganh .+ (?:khong|ko|k)", q
    ):
        from .major_advice import ALIASES, mentioned, seed_catalogue

        names = mentioned(q)
        if (
            len(names) == 1
            and q.split("nganh ", 1)[1].rsplit(" ", 1)[0]
            in (fold(names[0]), ALIASES[seed_catalogue()[names[0]]["index"]])
            and not re.search(
                "hoc phi|diem|chuan|tuyen|y khoa|duoc|bac si|chuyen|dao tao tu xa", q
            )
        ):
            return (
                "ADMISSIONS",
                f"Có, **{names[0]}** có trong danh mục ngành mô phỏng. Để xem chỉ tiêu từng năm, tra https://tuyensinh.ut.edu.vn.",
                None,
            )
    return None
