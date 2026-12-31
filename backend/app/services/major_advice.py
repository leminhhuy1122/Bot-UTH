"""Separate the student's authenticated program from a temporary advising topic."""

import re

from .academic import seed_catalogue
from .uth_scope import fold

ALIASES = (
    "cntt",
    "ktpm",
    "logistics",
    "quan tri kinh doanh van tai",
    "o to",
    "tu dong hoa",
    "hang hai",
    "cau duong",
    "cang bien",
    "attt",
    "kinh te van tai bien",
    "co dien tu",
    "van tai da phuong thuc",
    "khoa hoc du lieu",
    "tau thuy",
    "cong trinh thuy",
    "thuong mai dien tu",
    "dien tu vien thong",
    "kinh te xay dung",
    "moi truong",
)
PRACTICE = (
    "phát triển web, quản trị cơ sở dữ liệu hoặc vận hành hệ thống",
    "lập trình ứng dụng, kiểm thử phần mềm hoặc triển khai CI/CD",
    "điều phối giao nhận, vận hành kho hoặc theo dõi đơn hàng",
    "phân tích chi phí vận tải và lập phương án khai thác tuyến",
    "chẩn đoán và bảo dưỡng xe tại xưởng dưới sự hướng dẫn của kỹ thuật viên",
    "lập trình PLC và giám sát dây chuyền tự động",
    "tìm hiểu quy trình khai thác tàu và quản lý an toàn hàng hải",
    "đọc bản vẽ, theo dõi thi công cầu đường",
    "điều phối bãi container, theo dõi xếp dỡ",
    "giám sát an toàn thông tin và quản lý quyền truy cập",
    "phân tích giá cước và chứng từ vận tải biển",
    "tích hợp cảm biến, thử nghiệm thiết bị cơ điện tử",
    "phối hợp vận tải đường bộ, đường thủy và đường sắt",
    "làm sạch dữ liệu, xây dựng báo cáo và đánh giá mô hình",
    "đọc bản vẽ kết cấu và theo dõi quy trình đóng tàu",
    "khảo sát và hỗ trợ thiết kế công trình ven bờ",
    "quản lý gian hàng số, xử lý đơn hàng và hoàn trả",
    "đo kiểm tín hiệu và hỗ trợ vận hành mạng viễn thông",
    "bóc tách khối lượng và lập dự toán công trình",
    "quan trắc môi trường và phân tích chất lượng nước",
)
TOPIC = re.compile(r"\b(?:hoc k[iy] (?:tai )?(?:doanh nghiep|dn)|hkdn|hk dn)\b")


def mentioned(q):
    found = []
    for name, info in seed_catalogue().items():
        for alias in (fold(name), ALIASES[info["index"]]):
            match = re.search(r"\b" + re.escape(alias) + r"\b", q)
            if match:
                found.append((match.start(), len(alias), name))
    end = -1
    result = []
    for start, length, name in sorted(found, key=lambda x: (x[0], -x[1])):
        if start >= end and name not in result:
            result.append(name)
            end = start + length
    return result


def context(q, student, history):
    profile = (student or {}).get("major")
    if profile not in seed_catalogue():
        profile = None
    topic = mentioned(q)
    own = re.search(
        r"\b(?:nganh (?:cua )?(?:minh|em|toi|chau|con)|quay lai nganh cu)\b", q
    )
    if own and not topic:
        topic = [profile] if profile else []
    if (
        not topic
        and not own
        and re.search(
            r"nganh (?:do|nay|kia)|ben do|vay thi|huong nao|vi tri nao|can chuan bi|cong viec nao",
            q,
        )
    ):
        for t in reversed(history[-12:]):
            if t["role"] == "user":
                last = fold(t["text"])
                topic = mentioned(last)
                if not topic and re.search(
                    r"nganh (?:cua )?(?:minh|em|toi|chau|con)", last
                ):
                    topic = [profile] if profile else []
                    break
                if topic:
                    break
    return {"profile_major": profile, "asked_majors": topic[:3]}


def advise(q, history, student, *, compact=False):
    ctx = context(q, student, history)
    profile = ctx["profile_major"]
    targets = ctx["asked_majors"]
    if (
        targets
        and (not profile or targets != [profile])
        and re.search(
            r"chuong trinh khung|mon (?:chuyen nganh|hoc|nao|gi|nganh)|goi y mon", q
        )
        and not re.search(
            "giang vien|ai day|diem|hoc phi|hoc bong|lich hoc|tien quyet|tin chi|hoc lai",
            q,
        )
    ):
        lines = ["**Môn tham khảo theo ngành · UTH Demo**"]
        if profile:
            lines.append(
                f"Hồ sơ hiện tại thuộc ngành **{profile}**. Gợi ý dưới đây chưa xác nhận quyền đăng ký học chéo ngành."
            )
        for name in targets:
            lines.append(
                f"- **{name}** · "
                + ", ".join(seed_catalogue()[name]["topics"][:5])
                + "."
            )
        return "CURRICULUM", "\n\n".join(lines), None
    previous = [fold(t["text"]) for t in history[-10:] if t["role"] == "user"]
    # Only continue an internship discussion while it is the active topic.
    prior = any(TOPIC.search(x) for x in previous) and any(
        TOPIC.search(fold(t["text"])) for t in history[-2:] if t["role"] != "user"
    )
    direct = TOPIC.search(q)
    follow = re.search(
        r"^(?:the |vay |con |neu |doi sang |quay lai |ben )|nganh (?:do|nay)|lam (?:gi|o dau)|vi tri nao|can chuan bi",
        q,
    )
    if not direct and not (
        prior
        and (follow or mentioned(q))
        and not re.search(
            "khoa |danh ba|tim thay|tim co|lien he|giang day|day mon|ai day|email", q
        )
        and not re.search(
            r"nganh (?:cua )?(?:minh|em|toi) la gi|mon hoc|mon nao|mon gi|nganh nao", q
        )
        and (mentioned(q) or re.search("nganh |thuc tap|vi tri|cong viec|chuan bi", q))
    ):
        return None
    if re.search(
        "hoc bong|hoc phi|tin chi con thieu|cong no|qua han|giay|nop don|dang ky|rut hoc|the chat|gdtc|bao luu|diem |giang vien|thay |lich hoc|so dien thoai|tuyen sinh|bao nhieu mon|chuong trinh khung",
        q,
    ):
        return None
    majors = targets or ([profile] if profile else [])
    if (
        re.search(r"\bnganh (?!minh|toi|em|chau|con|cua|nay|do|kia|hoc|cu|gi|nao)", q)
        and not ctx["asked_majors"]
    ):
        return (
            "UNAVAILABLE",
            "Mình chưa xác định được ngành cần tư vấn. Bạn cho biết tên đầy đủ của ngành nhé.",
            None,
        )
    if (
        compact
        and len(majors) == 1
        and not re.search(
            "chuan bi|tu lien he|so sanh|tot nghiep|thu tuc|dieu kien|chi tiet|dang ky|tu chon",
            q,
        )
    ):
        major = majors[0]
        area = PRACTICE[seed_catalogue()[major]["index"]]
        return (
            "INTERNSHIP",
            f"Trong UTH Demo, HKDN ngành **{major}** kéo dài **3 đến 6 tháng** (12 tín chỉ). Hướng thực tập phù hợp gồm {area}.",
            None,
        )
    if direct and not re.search(
        "so sanh|khac gi|tot nghiep|tttn|gioi thieu|vi tri|cong viec|chuan bi|o dau|lam gi",
        q,
    ):
        if re.search("tu lien he|tu chon|tu tim", q):
            return (
                "INTERNSHIP",
                "Có thể tự tìm doanh nghiệp phù hợp chuyên ngành. Hãy xin khoa duyệt vị trí trước khi nhận việc để được công nhận học kỳ doanh nghiệp (HKDN)."
                + (
                    " Thời lượng mô phỏng là 3 đến 6 tháng, 12 tín chỉ."
                    if re.search("thang|bao lau|tin chi", q)
                    else ""
                ),
                None,
            )
        if (
            re.search(
                "bao lau|may thang|bao nhieu thang|(?:may|bao nhieu) (?:tin chi|tc)", q
            )
            and not targets
        ):
            return (
                "INTERNSHIP",
                "Học kỳ doanh nghiệp (HKDN) thường kéo dài **3 đến 6 tháng**, tương ứng **12 tín chỉ** trong chương trình mô phỏng.",
                None,
            )
    lines = []
    if profile and profile not in majors:
        lines.append(
            f"Hồ sơ đang đăng nhập thuộc ngành **{profile}**. Phần dưới là thông tin tham khảo cho ngành bạn hỏi."
        )
    lines.append(
        "**Học kỳ doanh nghiệp (HKDN)** là giai đoạn học qua công việc tại doanh nghiệp, có người hướng dẫn và đánh giá. Trong dữ liệu demo, HKDN gồm **12 tín chỉ**, thường kéo dài **3 đến 6 tháng**."
    )
    for name in majors:
        lines.append(
            f"- **{name}** · Có thể tìm vị trí thực tập về {PRACTICE[seed_catalogue()[name]['index']]}."
        )
    if re.search("tot nghiep|tttn", q):
        lines.append(
            "Thực tập tốt nghiệp (TTTN) tập trung vào yêu cầu cuối khóa. Cần đối chiếu chương trình của ngành để biết hai học phần có thể thay thế nhau hay không."
        )
    if majors:
        lines.append(
            "Nên chuẩn bị CV và một sản phẩm hoặc báo cáo liên quan. Trước khi nhận việc, hỏi khoa về vị trí được công nhận và yêu cầu báo cáo của khóa mình."
        )
    else:
        lines.append("Bạn học ngành nào để mình gợi ý công việc phù hợp?")
    return "INTERNSHIP", "\n\n".join(lines), None
