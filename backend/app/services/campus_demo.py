"""Synthetic campus services, never an official university bulletin."""

import re
from datetime import date, timedelta
from functools import lru_cache

from .academic import calendar, catalogue, clean, semester


def next_weekday(today, n):
    return today + timedelta(days=(n - today.weekday()) % 7)


def timetable(items):
    """Preserve original records. Expand only the known demo week within its teaching term."""
    items = items or []
    if not items or not all(
        "2026-10-19" <= x.get("date", "") <= "2026-10-25" for x in items
    ):
        return items
    out = []
    for week in range(-6, 13):
        for row in items:
            day = date.fromisoformat(row["date"]) + timedelta(weeks=week)
            if day in (date(2027, 1, 1), date(2026, 9, 15)):
                continue
            if not week:
                out.append(row)
            else:
                out.append(
                    dict(
                        row,
                        id=f"{row.get('id', 'ev')}-{week}",
                        date=day.isoformat(),
                        dayNumber=day.day,
                        simulated=True,
                    )
                )
    return out


@lru_cache(maxsize=4)
def resources(week):
    monday = date.fromisoformat(week)
    topics = [t for spec in catalogue().values() for t in spec["topics"][:4]]
    books = [
        {
            "title": f"{('Giáo trình', 'Bài tập', 'Thực hành')[i // 80]} {topics[i % 80]}",
            "campus": 1 + i % 3,
            "free": i % 5,
            "shelf": f"K{i // 10 + 1}-{i % 10 + 1}",
        }
        for i in range(200)
    ]
    clubs = [
        "Lập trình",
        "Robotics",
        "Tiếng Anh",
        "Logistics",
        "Tình nguyện",
        "Bóng đá",
        "Cầu lông",
        "Âm nhạc",
        "Khởi nghiệp",
        "AI",
        "Môi trường",
        "Truyền thông",
        "Sách",
        "Kỹ năng",
        "Nhiếp ảnh",
    ]
    events = [
        {
            "club": clubs[i % 15],
            "day": str(monday + timedelta(days=5 + i % 2 + 7 * (i // 6))),
            "hour": 8 + (i % 6) * 2,
            "points": 5 + i % 3 * 5,
            "campus": 1 + i % 3,
        }
        for i in range(30)
    ]
    jobs = [
        {
            "company": f"Doanh nghiệp mô phỏng DN{i % 25 + 1:02}",
            "title": topics[i % len(topics)]
            if i >= 3
            else [
                "Web · React và Python",
                "Kiểm thử · Playwright",
                "Vận hành kho · Excel",
            ][i],
            "deadline": str(monday + timedelta(days=14 + i % 20)),
            "cpa": 2.0 + i % 4 * 0.25,
        }
        for i in range(50)
    ]
    grants = [
        {
            "name": f"Quỹ khuyến học MH-{i + 1:02}",
            "cpa": round(2.5 + i * 0.15, 2),
            "conduct": 65 + 3 * i,
            "amount": 1000000 + 250000 * i,
            "deadline": str(monday + timedelta(days=i + 8)),
        }
        for i in range(10)
    ]
    dorm = [
        {
            "campus": i + 1,
            "beds": n,
            "free": (i + n) % 5,
            "rent": 3600000 // n + 50000 * i,
        }
        for i in range(3)
        for n in (4, 6, 8)
    ]
    forms = [
        "Xác nhận sinh viên",
        "Gia hạn học phí",
        "Bảo lưu",
        "Phúc khảo",
        "Chuyển ngành",
        "Cấp lại thẻ",
        "Miễn học",
        "Học lại",
        "Đổi lớp",
        "Mượn phòng",
        "Cấp bảng điểm",
        "Thực tập",
        "Xét tốt nghiệp",
        "Xin nghỉ học",
        "Xác nhận vay vốn",
        "Thôi học",
        "Học vượt",
        "Hỗ trợ khó khăn",
        "Học bổng",
        "Ký túc xá",
        "Công nhận tín chỉ",
        "Chuyển cơ sở",
        "Bổ sung chứng chỉ",
        "Đổi thông tin",
        "Đăng ký thi bù",
        "Mượn thiết bị",
        "Học song ngành",
        "Miễn giảm học phí",
        "Đổi lịch thi",
        "Cấp email",
    ]
    procedures = [
        {
            "name": name,
            "days": 2 + i % 5,
            "office": "Bàn hỗ trợ " + str(i % 3 + 1),
            "documents": "đơn và minh chứng liên quan",
        }
        for i, name in enumerate(forms)
    ]
    return {
        "books": books,
        "events": events,
        "clubs": clubs,
        "jobs": jobs,
        "grants": grants,
        "dorm": dorm,
        "procedures": procedures,
    }


def directory(day):
    return resources(str(day - timedelta(days=day.weekday())))


def exams(student, day):
    term = semester(day)[0]
    window = next(
        x for x in calendar(day.year - int(day.month < 9)) if x["term"] == term
    )
    dates = [
        d
        for d in student.get("schedule", [])
        if window["start"] <= d.get("date", "") <= window["end"]
    ]
    courses = {x["courseCode"]: x for x in dates}
    return [
        {
            "code": code,
            "name": x.get("course") or x.get("courseName"),
            "room": x["room"],
            "day": str(date.fromisoformat(window["exams"]) + timedelta(days=i)),
            "time": "08:00–09:30",
            "makeup": str(date.fromisoformat(window["exams"]) + timedelta(days=i + 6)),
            "lecturer": x["lecturer"],
            "sessions": sum(
                y["courseCode"] == code and y["date"] <= str(day) for y in dates
            ),
        }
        for i, (code, x) in enumerate(courses.items())
    ]


def lookup(q, s, day):
    data = directory(day)

    def has(pattern):
        return re.search(pattern, q)

    def rank(x):
        words = set(clean(x).split())
        return -len(set(q.split()) & words)

    def take(rows, fmt):
        return (
            "\n".join("- " + fmt(x) for x in rows[:4])
            if rows
            else "Chưa có kết quả phù hợp với điều kiện này."
        )

    campus = int(m[1]) if (m := has(r"(?:co so |cs ?)([123])")) else 1
    if (
        has("thu vien|muon sach|dau sach")
        and has("sach nao|con sach|con cuon|muon sach|sach ve|giao trinh|con o dau")
        and not has("phat|thu tuc|quy dinh|tre han")
    ):
        q = q.replace("csdl", "co so du lieu").replace("ctdl", "cau truc du lieu")
        subject = re.search(r"(?:con sach|co sach|muon sach) (?:ve )?(.+?) (?:khong|ko|k)$",q)
        if subject and not has("va |hoac |bao lau|gia |may cuon|co so |cs ?[123]"):
            wanted=subject[1]
            known=[b for b in data["books"] if " "+wanted+" " in " "+clean(b["title"])+" "]
            available=[b for b in known if b["free"]]
            if available:
                return "Có. " + take(available,lambda b: f"{b['title']} · CS{b['campus']}, kệ {b['shelf']} · còn {b['free']} cuốn").lstrip("- ")+"\\nThư viện mô phỏng · mượn tối đa 14 ngày, 3 cuốn/lượt."
            if known:
                return "Hiện các bản trong thư viện mô phỏng đều đã được mượn."
            return "Mình chưa tìm thấy tựa sách này trong thư viện mô phỏng. Bạn cho biết tên sách hoặc tác giả nhé."
        books = sorted(data["books"], key=lambda b: rank(b["title"]))
        if has("con sach|con cuon|con o dau"):
            books = [b for b in books if b["free"]]
        if has("co so [123]|cs ?[123]"):
            books = [b for b in books if b["campus"] == campus]
        matches = [b for b in books if rank(b["title"]) < 0]
        if matches:
            books = matches
        return "Tra cứu thư viện · mượn tối đa 14 ngày, 3 cuốn/lượt.\n" + take(
            books,
            lambda x: (
                f"{x['title']} · CS{x['campus']} kệ {x['shelf']} · còn {x['free']} cuốn"
            ),
        )
    if has("ngay hoi tuyen sinh|to hop xet tuyen|to hop tuyen sinh") and has(
        "mo phong|demo|vi du"
    ):
        year = day.year + int(day.month > 8)
        return f"Ngày hội minh họa 15/03/{year} tại CS1, gian tư vấn ngành mở 08:00–11:00. Ví dụ tổ hợp nhóm kỹ thuật A00, A01. Đây là dữ liệu luyện tập, cần tra đề án tuyển sinh đúng năm trước khi chọn nguyện vọng."
    if has("tiep can|xe lan|khuyet tat") and has("loi di|co so|di chuyen|thang may"):
        return f"Trong sơ đồ demo CS{campus}, lối tiếp cận ở sảnh chính, có thang máy cạnh bàn trực. Hãy xác nhận lối vào với bảo vệ cơ sở trước khi đi."
    if (
        has("tuyen xe|xe dua don|xe lien co so")
        and has("mo phong|demo|tuyen nao|toi co so|den co so")
        and not has("xe buyt")
    ):
        return "Xe liên cơ sở mẫu vào ngày học từ thứ Hai đến thứ Sáu. Tuyến A từ CS1 đến CS2, tuyến B từ CS1 đến CS3. Cả hai xuất phát 07:00 và 16:00. Chưa có xác nhận vận hành thực tế."
    if has("rubric|tieu chi cham") and has("mau|tham khao|mo phong"):
        return "Rubric báo cáo tham khảo theo thang 10 gồm 4 điểm nội dung, 3 điểm minh chứng, 2 điểm phân tích và 1 điểm trình bày. Xem yêu cầu của giảng viên trong từng bài trên Elearning để biết tiêu chí chính thức."
    if has("tinh trang don|don cua minh|don cua toi|tien do xu ly don") and has(
        "den dau|buoc nao|duyet chua|tra cuu|kiem tra"
    ):
        return "Chưa có trạng thái xử lý hồ sơ cá nhân trong dữ liệu mẫu. Hãy mở Hỗ trợ trực tuyến → lịch sử yêu cầu và đối chiếu mã tiếp nhận. Việc có mã chưa đồng nghĩa đơn đã được duyệt."
    if has("phong tu hoc|phong hoc nhom|phong trong|phong nao trong"):
        return f"CS{campus} có phòng TH{campus}01 (6 chỗ, 08:00–11:00) và TH{campus}02 (10 chỗ, 14:00–16:00) theo mẫu thứ Hai đến thứ Sáu. Cần xác nhận ngày cụ thể với thư viện trước khi tới. Chưa đặt phòng."
    if (
        has("ky tuc xa|ktx")
        and has("phong|gia|cho trong|thang|co so|gui xe")
        and not has("phai khong|dung khong|quy dinh")
    ):
        sites = {int(i) for i in re.findall(r"(?:co so |cs ?)([123])", q)} or {1, 2, 3}
        options = [x for x in data["dorm"] if x["campus"] in sites]
        beds=re.search(r"\b(\d+) nguoi",q)
        if len(sites)==1 and beds and re.search(r"con (?:phong|cho)|co (?:phong|cho)",q) and not has(r"\b(?:va|hay|hoac|so sanh|may phong)\b"):
            room=next((x for x in options if x["beds"]==int(beds[1])),None)
            if not room:
                return f"Chưa có thông tin phòng {beds[1]} người tại CS{campus} trong dữ liệu mô phỏng."
            lead=f"Còn **{room['free']} chỗ**" if room["free"] else "Hiện đã hết chỗ"
            return f"{lead} ở phòng {room['beds']} người tại CS{campus}. Giá {room['rent']:,} đ/người/tháng, chưa gồm điện nước. (KTX mô phỏng · {day})"
        lines = [
            f"Ký túc xá mô phỏng ngày {day} · giá đ/người/tháng, chưa gồm điện nước."
        ]
        for i in sorted(sites):
            lines.append(
                f"CS{i} · "
                + " · ".join(
                    f"{x['beds']} người {x['rent']:,} đ (còn {x['free']} chỗ)"
                    for x in options
                    if x["campus"] == i
                )
            )
        if "gui xe" in q:
            lines.append(
                "Chưa có xác nhận về gửi xe qua đêm. Bạn hỏi ban quản lý ký túc xá trước khi mang xe tới nhé."
            )
        return "\n".join(lines)
    if (
        not has("ngoai khoa|khen thuong|thanh tich|dang tham gia|da tham gia")
        and has("su kien|tinh nguyen|hoat dong|cau lac bo|clb")
        and has(
            "tham gia|cuoi tuan|thang nay|sap toi|su kien nao|kiem diem|co nhung clb"
        )
    ):
        wanted = int(m[1]) if (m := has(r"(\d+) diem")) else 0

        def fits(x):
            if x["day"] < str(day) or x["points"] < wanted:
                return False
            if "cuoi tuan nay" in q and x["day"] > str(next_weekday(day, 6)):
                return False
            if "thang nay" in q and x["day"][:7] != str(day)[:7]:
                return False
            for row in (s or {}).get("schedule", []):
                if row["date"] != x["day"]:
                    continue
                ts = re.findall(r"(\d+):(\d+)", row["time"])
                if (
                    len(ts) == 2
                    and int(ts[0][0]) < x["hour"] + 2
                    and int(ts[1][0]) * 60 + int(ts[1][1]) > x["hour"] * 60
                ):
                    return False
            return True

        return (
            "Hoạt động sắp tới · mỗi buổi 2 giờ, điểm dự kiến sau xác nhận.\n"
            + take(
                [x for x in data["events"] if fits(x)],
                lambda x: (
                    f"CLB {x['club']} · {x['day']} {x['hour']}h · CS{x['campus']} · {x['points']} điểm"
                ),
            )
        )
    if (
        has("thuc tap|viec lam|tuyen dung")
        and has("cong ty|vi tri|nen thuc tap|doanh nghiep nao|tim |goi y|react|python")
        and not has("giay gioi thieu|thu tuc")
    ):
        jobs = sorted(
            [x for x in data["jobs"] if not s or (s.get("cpa4") or 0) >= x["cpa"]],
            key=lambda x: rank(x["title"]),
        )
        return (
            "Vị trí tham khảo theo từ khóa và ngưỡng CPA. Chuẩn bị CV và dự án minh họa.\n"
            + take(
                jobs,
                lambda x: (
                    f"{x['title']} · {x['company']} · CPA ≥ {x['cpa']} · hạn {x['deadline']}"
                ),
            )
        )
    if (
        has("hoc bong")
        and has(
            "minh du dieu kien|co the xin|goi y|co the nop|phu hop voi|du tieu chuan xin"
        )
        and s
    ):
        grants = [
            x
            for x in data["grants"]
            if x["cpa"] <= (s.get("cpa4") or 0)
            and x["conduct"] <= (s.get("trainingPoint") or 0)
        ]
        return "Đủ ngưỡng sơ bộ, chưa phải kết quả xét duyệt.\n" + take(
            grants[::-1],
            lambda x: (
                f"{x['name']} · CPA ≥ {x['cpa']} · rèn luyện ≥ {x['conduct']} · {x['amount']:,} đ · hạn {x['deadline']}"
            ),
        )
    if has("quy trinh mau|thu tuc mo phong|cac loai don|danh sach thu tuc"):
        return (
            "Hỗ trợ trực tuyến → chọn loại đơn → đính kèm minh chứng → lưu mã yêu cầu.\n"
            + take(
                sorted(data["procedures"], key=lambda x: rank(x["name"])),
                lambda x: (
                    f"{x['name']} · {x['office']} · {x['days']} ngày · {x['documents']}"
                ),
            )
        )
    if has("can tin|bai giu xe|xe dua don|tram y te|muon thiet bi") and has(
        "gio mo cua|may gio|lich chay|muon may|gio hoat dong"
    ):
        return f"CS{campus} · lịch mẫu ngày học. Căn tin 06:30–18:00, bãi xe 06:00–21:00, trạm y tế 08:00–16:00, quầy mượn thiết bị thư viện 08:00–17:00. Xe liên cơ sở dự kiến 07:00 và 16:00. Xác nhận với cơ sở trước khi đi."
    if s and has(
        "lich thi mo phong|thi bu ngay|thi cuoi ky ngay|lich thi (?:du kien|hoc ky nay)|lich thi ky nay|lich thi tuan toi|tuan toi thi|diem danh mo phong|co van truc|lich tu van|huong dan do an"
    ):
        items = sorted(exams(s, day), key=lambda x: rank(x["name"]))
        if has("co van|tu van|do an"):
            return "Giờ tư vấn mẫu tại phòng học, cần xác nhận trước.\n" + take(
                items,
                lambda x: f"{x['lecturer']} · {x['name']} · thứ Tư 14h · {x['room']}",
            )
        if "diem danh" in q:
            return take(
                items,
                lambda x: (
                    f"{x['name']} · {x['sessions']} buổi theo lịch, chưa có biên bản xác nhận vắng mặt"
                ),
            )
        if "tuan toi" in q:
            monday = day + timedelta(days=7 - day.weekday())
            items = [
                x
                for x in items
                if str(monday) <= x["day"] < str(monday + timedelta(days=7))
            ]
        return "Lịch thi dự kiến, chưa có xác nhận dự thi bù.\n" + take(
            items,
            lambda x: (
                f"{x['name']} · {x['day']} {x['time']} · {x['room']} · thi bù {x['makeup']}"
            ),
        )
    if (
        has("so sanh|khac nhau")
        and has("nganh")
        and has("cntt|cong nghe thong tin|logistics|ky thuat phan mem")
    ):
        programs = [
            (name, spec)
            for name, spec in catalogue().items()
            if clean(name) in q
            or ("cntt" in q and name == "Công nghệ thông tin")
            or ("logistics" in q and name.startswith("Logistics"))
        ]
        if len(programs) >= 2:
            return take(
                programs, lambda x: x[0] + " · " + ", ".join(x[1]["topics"][:3])
            )
    return None
