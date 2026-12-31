"""Short portal guidance for public procedures and authenticated student questions."""

import re
from .uth_scope import fold


def broken_extract(text):
    """Reject damaged PDF text, preserving ordinary lists and readable citations."""
    if not text or "\n" not in text:
        return False
    if re.search(r"---\s*\[Trang\s+\d+/\d+\]\s*---", text, re.I):
        return True
    return bool(re.search(r"(?:^[ \t]*\S[ \t]*\r?\n){4,}", text, re.M))


def guidance(q, history, student):
    last = next((fold(t["text"]) for t in reversed(history) if t["role"] == "user"), "")
    conduct = re.search(r"\b(?:diem ren luyen|drl)\b", q)
    improve = re.search(
        r"\b(?:tang|nang|nang cao|cai thien|cong them|kiem them|cong diem|lam gi|lam nhung gi|hoat dong nao)\b",
        q,
    )
    follow = "ren luyen" in last or "drl" in last.split()
    if (
        conduct
        and improve
        or follow
        and re.fullmatch(
            r"(?:vay |the )?(?:lam sao|lam gi|can lam gi|hoat dong nao).{0,35}(?:tang|diem|cai thien|minh chung)(?: nua| duoc| vay)?",
            q,
        )
    ) and not re.search("quy doi|mien hoc phi|hoc bong|gpa|cpa", q):
        score = (student or {}).get("trainingPoint")
        intro = (
            f"Điểm rèn luyện hiện tại là **{score}/100**. " if score is not None else ""
        )
        if not re.search("chi tiet|day du|liet ke|tung muc|vi du",q):
            return ("CONDUCT",intro+"Mở phiếu rèn luyện và xem mục nào còn thiếu điểm. Chọn hoạt động khoa có ghi nhận, chẳng hạn tình nguyện hoặc hội thảo. **Minh chứng** như ảnh điểm danh, giấy xác nhận cần nộp trước hạn tự đánh giá. Nếu đã tham gia mà chưa được cộng, hãy nhờ cố vấn kiểm tra.",None)
        return (
            "CONDUCT",
            intro
            + (
                "Nên bắt đầu bằng việc xem tiêu chí nào còn thiếu điểm trong phiếu đánh giá kỳ này.\n\n"
                "- **Học tập và nội quy:** đi học đúng giờ, tham gia sinh hoạt lớp và các buổi sinh hoạt bắt buộc.\n"
                "- **Hoạt động:** chọn một hoạt động được khoa hoặc Đoàn–Hội ghi nhận, như tình nguyện, hội thảo hay cuộc thi học thuật. Kiểm tra tiêu chí và cách điểm danh trước khi tham gia.\n"
                "- **Minh chứng:** giữ giấy xác nhận hoặc ảnh điểm danh, nộp trước hạn tự đánh giá. Nếu thiếu điểm, nhờ cố vấn học tập kiểm tra trước khi chốt.\n\n"
                "Mức cộng tùy tiêu chí của từng đợt. Chưa có bảng điểm chi tiết từng mục để tính số điểm được cộng."
            ),
            None,
        )

    if (
        "noi quy" in q
        and re.search(
            r"gom|nhung (?:gi|noi dung|quy dinh)|tom tat|tong quan|can (?:biet|luu y)|^noi quy(?: truong| uth| sinh vien)*$",
            q,
        )
        and not re.search(
            r"ky tuc xa|thu vien|phong thi|phong may|phong lab|phong thi nghiem|phat|xu ly",
            q,
        )
    ):
        return (
            "REGULATIONS",
            (
                "**Nội quy sinh viên** có thể tóm tắt theo 5 nhóm để dễ nhớ.\n\n"
                "- **Học tập:** đúng giờ, tham gia đầy đủ, tuân thủ hướng dẫn của giảng viên.\n"
                "- **Thi cử:** tự làm bài, không thi hộ, chỉ dùng tài liệu được phép.\n"
                "- **Ứng xử:** tôn trọng người khác, không gây mất trật tự hay bạo lực.\n"
                "- **Tác phong:** tuân thủ quy định về trang phục và thẻ sinh viên.\n"
                "- **An toàn:** giữ vệ sinh, bảo quản tài sản, tuân thủ quy định phòng cháy và an toàn thực hành.\n\n"
                "Nếu cần biết mức xử lý một vi phạm cụ thể, hãy đối chiếu quy chế công tác sinh viên hiện hành."
            ),
            None,
        )

    military = re.search(r"\b(?:nghia vu quan su|nvqs|hoang? nghia vu)\b", q)
    previous_paper = re.search(r"giay|nvqs|nghia vu quan su", last)
    other = re.search(
        r"\b(?:giay to khac|loai giay khac|giay to (?:thi |can )?(?:lay|xin|o dau)|xin giay to)\b",
        q,
    )
    follow_paper = previous_paper and re.fullmatch(
        r"(?:con |the |vay )?(?:cac |nhung )?(?:loai )?(?:giay (?:to )?khac|xin o dau|lay o dau|tao don o dau|lam tren portal)(?: thi sao| nhu the nao| duoc khong)?",
        q,
    )
    certificate = re.search(
        "giay xac nhan (?:sinh vien|sv|dang hoc)|bang diem co (?:dau|xac nhan)", q
    )
    # Pickup is an in-person destination. Only show the portal form for a
    # separate request about filing online, never as the pickup location.
    paper = re.search(
        r"\b(?:giay to|loai giay|giay xac nhan|giay gioi thieu|giay chung nhan|"
        r"ban giay|ban cung|ban sao van bang|bang diem (?:giay|ban cung|co dau|co xac nhan)|"
        r"(?:lay|nhan|xin|cap) (?:ban sao )?(?:giay|bang diem))\b",
        q,
    )
    pickup = re.search(
        r"\b(?:lay|nhan o|den dau|o dau|cho nao|phong nao|co so nao|dia chi|"
        r"lien he dau|noi cap|dang k[yi] va nhan|nhan ban giay|nhan ban cung|nhan giay|nhan bang diem)\b",
        q,
    )
    follow_location = previous_paper and re.fullmatch(
        r"(?:(?:con|the|vay|thi|em|minh|toi|den|phai|can|di|dang k[yi]|va|ban giay|ban cung) )*"
        r"(?:lay|nhan|xin|dang k[yi]) (?:o |tai )?(?:dau|phong nao|co so nao)(?: vay| a| nhi)?",
        q,
    )
    if (
        (pickup and (paper or military) or follow_location or other)
        and not re.search(
            r"\b(?:mat khau|bao lau|may ngay|khi nao|may hom|le phi|nhap hoc|bao luu|nop ho so|nop giay|giay to gi|can nhung gi|mat the|cap lai the)\b",
            q,
        )
        and (
            not re.search(
                r"\b(?:portal|tren cong|truc tuyen|online|muc nao|gui phieu)\b", q
            )
            or re.search(r"\b(?:ban cung|ban giay|da (?:gui|nop|dang k[yi]))\b", q)
        )
    ):
        return (
            "DOCUMENT_PICKUP",
            "Bạn đến **Phòng Đào tạo tại Cơ sở 1 UTH** để đăng ký và nhận giấy tờ."
            + (
                " Khi đăng ký, hãy nói rõ cần giấy xác nhận sinh viên để bổ sung hồ sơ tạm hoãn nghĩa vụ quân sự."
                if military
                else ""
            ),
            None,
        )
    how = re.search("xin|lay|o dau|lam sao|thu tuc|tao don|dang ky|cap giay", q)
    if (
        military and how or other or follow_paper or certificate and how
    ) and not re.search(
        "mat khau|cap lai the|bao lau|may ngay|le phi|hoc ky doanh nghiep|hkdn|thuc tap|nhap hoc|bao luu|du dieu kien|duoc hoan khong",
        q,
    ):
        purpose = (
            "Để làm hồ sơ tạm hoãn nghĩa vụ quân sự, hãy xin **giấy xác nhận đang là sinh viên**. Giấy này xác nhận việc học, chưa phải quyết định tạm hoãn."
            if military
            else "Có thể xin giấy xác nhận sinh viên, bảng điểm có xác nhận hoặc hỏi về giấy tờ khác theo hai cách."
        )
        return (
            "SERVICE",
            purpose
            + (
                "\n\n- **Trực tiếp:** đến Phòng Đào tạo tại Cơ sở 1 UTH để đăng ký và nhận giấy tờ.\n"
                "- **Online:** đăng nhập Portal sinh viên → **Hỗ trợ trực tuyến**. Ghi tên giấy, mục đích sử dụng"
                + (" (bổ sung hồ sơ tạm hoãn nghĩa vụ quân sự)" if military else "")
                + ", chọn **Gửi phiếu yêu cầu** và lưu mã tiếp nhận để theo dõi."
            ),
            "service",
        )

    target = re.search(r"\b(xuat sac|gioi|kha|trung binh)\b", q)
    if (
        target
        and re.search(
            r"bang (?:loai |hang )?(?:gioi|kha|xuat sac|trung binh)|tot nghiep (?:loai |hang )?",
            q,
        )
        and not re.search(
            "hoc bong|bao nhieu tin|neu |ky toi|ky sau|con thieu|hoc cai thien", q
        )
    ):
        ranks = {
            "gioi": ("Giỏi", "3.20", "3.60"),
            "kha": ("Khá", "2.50", "3.20"),
            "trung binh": ("Trung bình", "2.00", "2.50"),
            "xuat sac": ("Xuất sắc", "3.60", None),
        }
        name, low, high = ranks[target[1]]
        top = f"dưới {high}" if high else "4.00"
        text = f"Để xét bằng loại **{name}**, điểm trung bình tích lũy toàn khóa (CPA hệ 4) cần từ **{low} đến {top}**. GPA một học kỳ chỉ phản ánh kết quả của kỳ đó."
        cpa = (student or {}).get("cpa4")
        if cpa is not None:
            within = float(cpa) >= float(low) and (not high or float(cpa) < float(high))
            text += f"\n\nCPA hiện tại là **{float(cpa):.2f}/4.00**" + (
                f", nằm trong khoảng {name}." if within else "."
            )
        return (
            "GPA",
            text
            + " Hạng bằng chính thức còn phụ thuộc điều kiện xét tốt nghiệp và quy định hạ bậc áp dụng cho khóa học.",
            "grades",
        )
    return None
