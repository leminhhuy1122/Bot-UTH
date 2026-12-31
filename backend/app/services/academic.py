"""Versioned demo catalogue. Student facts always come from the authenticated profile."""

import json
import re
import unicodedata
from datetime import date, timedelta
from functools import lru_cache
from itertools import product
from pathlib import Path

VERSION = "uth-v3.2"
COMMON = """Triết học Mác - Lênin|Giải tích 1|Tin học đại cương|Tiếng Anh 1|Pháp luật đại cương|Kỹ năng học đại học
Kinh tế chính trị|Đại số tuyến tính|Tiếng Anh 2|Vật lý đại cương|Kỹ năng giao tiếp|Xác suất thống kê
Chủ nghĩa xã hội khoa học|Tư tưởng Hồ Chí Minh|Tiếng Anh 3|Phương pháp nghiên cứu khoa học|Quản trị dự án|Khởi nghiệp
Lịch sử Đảng|Đạo đức nghề nghiệp|An toàn lao động|Phân tích dữ liệu|Kỹ năng thuyết trình|Phát triển bền vững""".replace(
    "\n", "|"
).split("|")
TRACKS = [
    "Nhập môn lập trình|Cấu trúc dữ liệu và giải thuật|Cơ sở dữ liệu|Hệ điều hành|Mạng máy tính|Kiến trúc máy tính|Bảo mật ứng dụng|Lập trình hướng đối tượng|Kiểm thử phần mềm|Thiết kế hệ thống",
    "Nhập môn lập trình|Đặc tả phần mềm|Kiểm thử tự động|Quản lý cấu hình|Kiến trúc phần mềm|DevOps|Thiết kế giao diện|Phân tích yêu cầu|Lập trình di động|Bảo đảm chất lượng",
    "Quản trị tồn kho|Vận tải quốc tế|Khai báo hải quan|Quản trị kho|Chuỗi cung ứng|Giao nhận hàng hóa|Mua hàng|Bảo hiểm vận tải|Thương mại quốc tế|Điều độ vận tải",
    "Marketing vận tải|Quản trị nhân lực|Tài chính doanh nghiệp|Quản trị dịch vụ",
    "Động cơ đốt trong|Chẩn đoán ô tô|Ô tô điện|Khung gầm",
    "Điều khiển tự động|Lập trình PLC|Robot công nghiệp|Đo lường",
    "Điều động tàu|Khí tượng hàng hải|Địa văn hàng hải|An toàn hàng hải",
    "Sức bền vật liệu|Thiết kế cầu|Thiết kế đường|Địa kỹ thuật",
    "Xếp dỡ hàng hóa|Quản lý bến bãi|Quy hoạch cảng|Khai thác container",
    "An ninh mạng|Lập trình an toàn|Điều tra số|Quản trị rủi ro",
    "Kinh tế cảng|Thuê tàu|Nghiệp vụ ngoại thương|Kinh tế vận tải biển",
    "Cảm biến|Điều khiển robot|Chi tiết máy|Cơ học kỹ thuật",
    "Vận tải đường bộ|Vận tải đường sắt|Vận tải biển|Tổ chức vận tải liên hợp",
    "Học máy|Khai phá dữ liệu|Thị giác máy tính|Xử lý ngôn ngữ tự nhiên",
    "Thiết kế tàu|Thủy động lực học|Kết cấu thân tàu|Công nghệ đóng tàu",
    "Thủy lực|Thi công công trình cảng|Đê chắn sóng|Kết cấu bến",
    "Kinh doanh số|Marketing số|Thanh toán điện tử|Giao hàng chặng cuối",
    "Mạch điện|Xử lý tín hiệu số|Truyền thông số|Anten",
    "Dự toán xây dựng|Quản lý hợp đồng|Kinh tế công trình|Đấu thầu",
    "Xử lý nước thải|Môi trường đô thị|Kiểm soát khí thải|Quan trắc môi trường",
]
SPECIALTIES = [
    "Hệ thống phân tán|Kỹ thuật phần mềm|Lập trình mạng|Kho dữ liệu|Thiết kế API|Quản trị Linux|Đồ họa máy tính|Điện toán biên|Truy xuất thông tin|Phát triển trò chơi|Hệ thống nhúng|Dữ liệu lớn",
    "Mẫu thiết kế|Kỹ thuật yêu cầu|Quản trị mã nguồn|Tích hợp hệ thống|Đo lường phần mềm|Kiểm thử hiệu năng|Thiết kế API|Phát triển đa nền tảng|Bảo trì phần mềm|Quản trị Agile|Trải nghiệm người dùng|Phần mềm nhúng",
    "Dự báo nhu cầu|Quản trị nhà cung cấp|Logistics ngược|Kho lạnh|Hệ thống WMS|Thiết kế mạng lưới kho|Tối ưu tuyến giao hàng|Chứng từ xuất nhập khẩu|Logistics xanh|Quản trị đơn hàng|Phân phối bán lẻ|Quản lý đội xe",
    "Quản lý đội xe|Định giá cước|Kinh tế vận tải|Tổ chức tuyến xe|Quản lý bến xe|Quản trị hành khách|Phân tích thị trường vận tải|Vận tải đô thị|Kế toán vận tải|Chăm sóc khách hàng|Kinh doanh vé điện tử|Quản trị rủi ro vận tải",
    "Điện ô tô|Hộp số tự động|Động lực học xe|Hệ thống phanh ABS|Điều khiển động cơ|Thiết kế thân vỏ|Kiểm định xe|Bảo dưỡng ô tô|Quản lý xưởng|Hệ thống lái|Điều hòa ô tô|Mạng CAN",
    "Điện tử công suất|Điều khiển số|Truyền động điện|Mạng công nghiệp|Điều khiển quá trình|Thiết kế SCADA|Thủy khí tự động|Thị giác robot|Biến tần|Vi điều khiển|Điều khiển tối ưu|Nhà máy số",
    "Dẫn tàu|Luật tránh va|Ổn định tàu|Thông tin vô tuyến biển|Trực ca boong|La bàn con quay|Xếp hàng trên tàu|Tìm kiếm cứu nạn|Lập tuyến hành trình|Hoa tiêu hàng hải|Tiếng Anh buồng lái|Quản lý thuyền viên",
    "Trắc địa|Bê tông cốt thép|Nền móng cầu|Thiết kế nút giao|Kết cấu thép|Thi công mặt đường|Cầu dây văng|Kiểm định cầu|Đường cao tốc|Thoát nước đường|Bảo trì đường bộ|Mô hình BIM cầu",
    "Điều độ cầu bến|Thiết bị nâng|Khai thác cảng cạn|An toàn bến cảng|Điều hành cổng cảng|Vận hành bãi lạnh|Năng suất cảng|Cảng xanh|Chứng từ cảng|Quản lý luồng tàu|Bảo trì thiết bị cảng|Dịch vụ đại lý tàu",
    "Quản trị định danh|Bảo mật hệ điều hành|An toàn cơ sở dữ liệu|Giám sát an ninh|Bảo vệ dữ liệu|Kiểm toán hệ thống|An toàn ứng dụng web|Quản lý sự cố|Bảo mật di động|Chính sách an toàn thông tin|An toàn IoT|Kiến trúc mạng an toàn",
    "Thị trường cước biển|Tài chính tàu biển|Bảo hiểm hàng hải|Kinh tế đội tàu|Đại lý hàng hải|Giao dịch quốc tế|Quản trị tuyến tàu|Kinh tế biển xanh|Quản lý chi phí tàu|Thanh toán quốc tế|Phân tích đầu tư tàu|Dịch vụ môi giới tàu",
    "Nguyên lý máy|Dung sai lắp ghép|Truyền động servo|Khí nén|Vi xử lý|Thiết kế cơ khí|Công nghệ chế tạo|Thực hành robot|Đo lường cơ khí|Bảo trì máy|Điều khiển chuyển động|Sản xuất linh hoạt",
    "Vận tải hàng không|Vận tải thủy nội địa|Điều phối container|Ga liên vận|Đại lý giao nhận|Chứng từ liên vận|Vận tải xuyên biên giới|Kho ngoại quan|Hành lang vận tải|Định giá liên vận|Bảo hiểm hàng hóa|Quản lý trung chuyển",
    "Đại số cho AI|Thống kê ứng dụng|Học sâu|Trực quan hóa dữ liệu|Hệ gợi ý|Xử lý tiếng nói|Phân tích chuỗi thời gian|Kỹ thuật dữ liệu|Triển khai mô hình|Tối ưu số|Học tăng cường|Đạo đức AI",
    "Lý thuyết tàu|Vẽ tuyến hình|Sức cản tàu|Chân vịt tàu thủy|Máy tàu|Công nghệ hàn tàu|Ổn định tàu|Vật liệu đóng tàu|Đăng kiểm tàu|Bố trí chung tàu|Tàu cao tốc|Thiết kế tàu xanh",
    "Thủy văn|Cơ học đất|Động lực sóng|Công trình ven bờ|Nạo vét luồng|Đập tràn|Xói lở bờ|Mô hình thủy lực|Địa kỹ thuật biển|Công trình chỉnh trị sông|Thiết kế kè|Quản lý lưu vực",
    "Quản lý gian hàng|Phân tích hành vi mua|Vận hành sàn số|Quản trị đơn hàng|Bán hàng đa kênh|Kho thông minh|Thiết kế website bán lẻ|Quảng cáo trực tuyến|Quản lý đổi trả|Chăm sóc khách hàng số|Dự báo đơn hàng|Luật thương mại điện tử",
    "Điện tử tương tự|Vi ba|Kỹ thuật số|Ghép kênh|Thông tin di động|Mạng cảm biến|Lý thuyết truyền tin|Thiết kế mạch in|Đo kiểm vô tuyến|Thông tin vệ tinh|Định vị vệ tinh|Mạng 5G",
    "Bóc tách khối lượng|Định mức xây dựng|Kế toán xây lắp|Tài chính dự án|Quản trị tiến độ|Phân tích đầu tư|Kiểm soát chi phí|Quản lý vật tư|Thanh quyết toán|Giám sát thi công|Rủi ro dự án|BIM chi phí",
    "Hóa môi trường|Vi sinh môi trường|Cấp nước đô thị|Chất thải rắn|Đánh giá tác động môi trường|Ô nhiễm tiếng ồn|Thoát nước đô thị|Kiểm kê phát thải|Giao thông xanh|Phục hồi đất|Xử lý khí thải|Quản lý chất lượng nước",
]
EXTRA = [
    "Cơ sở ngành",
    "Mô hình hóa",
    "Công nghệ số",
    "Thực hành chuyên ngành",
    "Phân tích rủi ro",
    "Tiếng Anh chuyên ngành",
    "Tối ưu hóa",
    "Quản lý chất lượng",
    "Đồ án cơ sở",
    "Đồ án chuyên ngành",
    "Nghiên cứu ứng dụng",
    "Thực tập doanh nghiệp",
    "Chuyên đề tốt nghiệp",
    "Đồ án tốt nghiệp",
    "Dự án liên ngành",
    "Đổi mới sáng tạo",
    "Thực hành nâng cao",
    "Kỹ năng nghề nghiệp",
    "Hệ thống thông tin",
    "Thực tế doanh nghiệp",
]


def clean(s):
    plain = unicodedata.normalize("NFD", str(s).lower().replace("đ", "d"))
    return " ".join(re.sub("[^a-z0-9]+", "", w) for w in plain.split())


def semester(day):
    year = day.year - int(day.month < 9)
    ix = 1 if day.month in (9, 10, 11, 12, 1) else 2 if day.month < 6 else 3

    def label(i, y):
        return f"{'HK hè' if i == 3 else 'HK' + str(i)} {y}–{y + 1}"

    return label(ix, year), label(ix % 3 + 1, year + int(ix == 3))


def calendar(year):
    result = []
    for y in range(year - 1, year + 2):
        for start, end in [
            (date(y, 9, 1), date(y + 1, 1, 31)),
            (date(y + 1, 2, 1), date(y + 1, 5, 31)),
            (date(y + 1, 6, 1), date(y + 1, 8, 31)),
        ]:
            result.append(
                {
                    "term": semester(start)[0],
                    "start": str(start),
                    "end": str(end),
                    "registration": str(start - timedelta(days=35)),
                    "adjustment": str(start + timedelta(days=5)),
                    "exams": str(end - timedelta(days=12)),
                    "holiday": str(start + timedelta(days=14)),
                }
            )
    return result


@lru_cache(maxsize=1)
def seed_catalogue():
    students = json.loads(
        (Path(__file__).parents[2] / "data/students_seed.json").read_text(
            encoding="utf8"
        )
    )
    result = {}
    for i, p in enumerate(students):
        track = TRACKS[i].split("|")
        result[p["major"]] = {
            "index": i,
            "topics": track
            + SPECIALTIES[i].split("|")
            + [t + " – " + p["major"] for t in EXTRA],
        }
    return result


STANDARD_RATE = 515000
CLC_RATE = 1120000


def term_number(label):
    """Chronological index of a regular semester, with summer after HK2."""
    match = re.search(r"(?:hk|hoc ky)\s*(1|2|he)\D*(20\d\d)", clean(label))
    if not match:
        return None
    return 2 * int(match[2]) + {"1": 0, "2": 1, "he": 1.5}[match[1]]


def annotate_terms(terms, transcripts, current):
    # Match the demo frame to recorded courses, not elapsed years since admission.
    slots = {c["code"]: t["semesterNumber"] for t in terms for c in t["courses"]}
    now = term_number(current)
    anchors = []
    for record in transcripts:
        stamp = term_number(record["name"])
        positions = {slots[c["code"]] for c in record["courses"] if c["code"] in slots}
        if len(positions) != 1 or stamp is None or stamp % 1:
            continue
        position = positions.pop()
        anchors.append((stamp, position))
        terms[position - 1]["transcriptName"] = record["name"]
    if not anchors:
        return None
    stamp, position = max(anchors)
    active = position + now - stamp
    for term in terms:
        n = term["semesterNumber"]
        term["phase"] = (
            "Đang học" if n == active else "Đã qua" if n < active else "Chưa học tới"
        )
    return active if active in range(1, len(terms) + 1) else None


def snapshot(s, day=None, catalog=None):
    from backend.app.services.dialogue import now_vn

    day = day or now_vn().date()
    major = s.get("major", "")
    spec = (catalog or catalogue()).get(major)
    if not spec:
        return None
    current, upcoming = semester(day)
    year = day.year - int(day.month < 9)
    dates = calendar(year)
    window = next(t for t in dates if t["term"] == upcoming)
    idx = spec["index"]
    price = (
        CLC_RATE
        if "chat luong cao" in clean(s.get("trainingType", ""))
        else STANDARD_RATE
    )
    total = int(s.get("requiredCredits") or 145)
    records = {}
    transcripts = [
        t
        for t in s.get("semestersGrades") or []
        if (stamp := term_number(t.get("name", ""))) is not None
        and stamp <= term_number(current)
    ]
    for term in reversed(transcripts):
        for c in term.get("courses", []):
            if c.get("code") and c.get("name"):
                records[c["code"]] = c
    grades = list(records.values())
    known = {clean(c["name"]) for c in grades}
    aliases = {
        "lap trinh huong doi tuong java": "lap trinh huong doi tuong",
        "cau truc du lieu giai thuat": "cau truc du lieu va giai thuat",
        "mang may tinh an toan bao mat": "mang may tinh",
    }
    for key, value in aliases.items():
        if any(" ".join(k.split()) == key for k in known):
            known.add(value)

    def unique(names):
        for n in names:
            if n and clean(n) not in known:
                known.add(clean(n))
                yield n

    future = list(unique(s.get("upcomingCourses") or []))
    topics = list(unique(spec["topics"]))
    generic = list(unique(COMMON))
    # Never infer historical grades from aggregate credits.
    if len(grades) > 20 or len(future) > 10 or total < 100 or total > 200:
        return None
    names = generic[:18] + topics[:6] + grades + future + topics[6:] + generic[18:]
    names = names[:48]
    if len(names) < 48:
        return None
    rows = []
    for j, item in enumerate(names):
        c = item if isinstance(item, dict) else {}
        name = c.get("name") or item
        code = c.get("code") or (
            f"GD{COMMON.index(name) + 1:03}"
            if name in COMMON
            else f"V{idx + 1:02}{j + 1:03}"
        )
        passed = bool(c and c.get("scoreLetter") != "F" and c.get("score4", 0) > 0)
        rows.append(
            {
                "code": code,
                "name": name,
                "credits": int(c.get("credits") or 3),
                "isPassed": passed,
                "prerequisites": "",
                "electiveGroup": "",
                "groupRequiredCredits": None,
                "term": j // 6 + 1,
                "status": ("Đã đạt" if passed else "Chưa đạt")
                if c
                else "Chưa đối soát",
                "previousGrade": c.get("scoreLetter"),
                "planned": name in future,
            }
        )
    # Keep both transcript blocks and the projected courses in separate terms.
    if len(grades) == 8 and len(future) <= 4:
        for n, slots in enumerate(
            (
                (18, 23, 24, 25, 26, 27),
                (19, 20, 28, 29, 30, 31),
                (21, 22, 32, 33, 34, 35),
            ),
            4,
        ):
            for slot in slots:
                rows[slot]["term"] = n
    diff = total - sum(c["credits"] for c in rows)
    adjustable = [
        c
        for c in reversed(rows)
        if not c["previousGrade"] and not c["planned"] and c["term"] > 1
    ]
    if abs(diff) > len(adjustable):
        return None
    for c in adjustable[: abs(diff)]:
        c["credits"] += 1 if diff > 0 else -1
    # Two alternative courses count only once.
    elective = rows[-1]
    elective.update(electiveGroup="TC01", groupRequiredCredits=elective["credits"])
    rows.append(dict(elective, code=f"V{idx + 1:02}049", name="Seminar – " + major))
    # Alternatives share a credit quota. Keep the original demo course IDs stable.
    for number, slot in enumerate((23, 41), 2):
        base = rows[slot]
        base.update(
            electiveGroup=f"TC{number:02}", groupRequiredCredits=base["credits"]
        )
        rows.append(
            dict(
                base,
                code=f"V{idx + 1:02}{48 + number:03}",
                name="Thực hành " + base["name"],
            )
        )
    elective_total = sum(rows[i]["credits"] for i in (23, 41, 47))
    for i, source in (
        (8, 3),
        (14, 8),
        (19, 18),
        (20, 18),
        (21, 18),
        (22, 20),
        (38, 19),
        (39, 20),
        (40, 21),
        (42, 38),
        (43, 39),
        (44, 40),
    ):
        if not rows[i]["previousGrade"]:
            rows[i]["prerequisites"] = rows[source]["code"]
    conditions = {
        1: ["Giáo dục thể chất 1"],
        2: ["Giáo dục thể chất 2", "Giáo dục quốc phòng và an ninh"],
        3: ["Giáo dục thể chất 3"],
    }
    terms = []
    for n in range(1, 9):
        group = [c for c in rows if c["term"] == n]
        terms.append(
            {
                "semesterNumber": n,
                "name": f"Năm {(n + 1) // 2} · HK{1 + (n - 1) % 2} (kỳ {n} trong khung)",
                "totalCredits": sum(c["credits"] for c in group[:6]),
                "courses": group,
                "conditions": conditions.get(n, []),
            }
        )
    candidates = [c for c in rows if c["status"] == "Chưa đạt"] + [
        c for c in rows if c["planned"]
    ]
    candidates += [
        c
        for c in rows[24:]
        if not c["planned"] and not c["previousGrade"] and not c["electiveGroup"]
    ][: max(2, 6 - len(candidates))]
    passed = [c["code"] for c in rows if c["isPassed"]]
    campus = next(
        (x["campus"] for x in s.get("schedule", []) if x.get("campus")),
        "Cơ sở mô phỏng",
    )
    offers = []
    improve = [
        c for c in rows if c["isPassed"] and c["previousGrade"] not in ("A", "A+")
    ][:2]
    for k, c in enumerate(candidates + improve):
        pre = (
            (passed[0] if passed else "")
            if k == 1
            else candidates[0]["code"]
            if k == len(candidates) - 1
            else ""
        )
        if c["planned"] and k == 2 and len(passed) > 4:
            pre = passed[-1]
        c["prerequisites"] = pre
        classes = []
        for option in range(3):
            weekday = 2 + (k + option) % 6
            hour = (7, 13, 18)[option]
            number = idx * 10 + k
            slot = f"{hour:02}:30 - {hour + 3:02}:00"
            section = f"{c['code']}.{idx + 1:02}{option + 1}"
            free = 0 if k == 2 and option == 0 else 2 + (number + option) % 22
            info = {
                "dayOfWeek": "Thứ " + str(weekday),
                "period": ("Sáng", "Chiều", "Tối")[option],
                "time": slot,
                "room": f"M{number + 1:03}",
                "campus": campus,
                "lecturer": f"Giảng viên mô phỏng {number + 1:03}",
                "dateRange": f"{window['start']} – {window['exams']}",
            }
            classes.append(
                {
                    "id": section,
                    "courseCode": c["code"],
                    "classCode": section,
                    "className": c["name"],
                    "registeredCount": 40 - free,
                    "maxCount": 40,
                    "free": free,
                    "day": weekday,
                    "hour": hour,
                    "schedules": [info],
                }
            )
        blocked = bool(pre and pre not in passed)
        offers.append(
            dict(
                c,
                id=c["code"],
                isRequired=True,
                type="improve"
                if c["isPassed"]
                else "retake"
                if c["previousGrade"]
                else "new",
                classes=classes,
                blocked=blocked,
            )
        )
    return {
        "version": VERSION,
        "major": major,
        "cohort": s.get("cohort"),
        "current": current,
        "upcoming": upcoming,
        "dates": dates,
        "window": window,
        "price": price,
        "currentPosition": annotate_terms(terms, transcripts, current),
        "terms": terms,
        "offers": offers,
        "summary": {
            "totalRequiredCredits": total,
            "totalCompulsoryCredits": total - elective_total,
            "totalElectiveCredits": elective_total,
        },
        "reconciled": sum(c["credits"] for c in rows if c["isPassed"]),
        "accumulated": int(s.get("accumulatedCredits") or 0),
    }


def recommend(
    data,
    limit=None,
    avoid=(),
    daytime=False,
    target=15,
    exclude=(),
    periods=(),
    busy=(),
    priority="",
):
    """Exact bounded search over eligible sections. Within a slot classes overlap."""
    choices = []
    for c in data["offers"]:
        if c["blocked"] or c["type"] == "improve" or c["code"] in exclude:
            continue
        valid = [
            {
                "code": c["code"],
                "name": c["name"],
                "credits": c["credits"],
                "day": x["day"],
                "hour": x["hour"],
                "section": x["id"],
                "free": x["free"],
                "info": x["schedules"][0],
                "retake": c["type"] == "retake",
                "planned": c["planned"],
            }
            for x in c["classes"]
            if x["free"]
            and x["day"] not in avoid
            and x["hour"] not in periods
            and (x["day"], x["hour"]) not in busy
            and (not daytime or x["hour"] < 17)
        ]
        if valid:
            choices.append(valid + [None])
    best = {}
    for combo in product(*choices[:7]):
        group = [x for x in combo if x]
        tc = sum(x["credits"] for x in group)
        if (
            not tc
            or tc
            > min(
                18,
                target,
                max(0, data["summary"]["totalRequiredCredits"] - data["accumulated"]),
            )
            or (limit is not None and tc * data["price"] > limit)
        ):
            continue
        if len({(x["day"], x["hour"]) for x in group}) != len(group):
            continue
        rank = (
            -sum(x["retake"] for x in group),
            -int(any(x["code"] == priority for x in group)),
            -tc,
            -sum(x["planned"] for x in group),
            sum(x["hour"] for x in group),
            len({x["day"] for x in group}),
        )
        key = tuple(x["code"] for x in group)
        if key not in best or rank < best[key][0]:
            best[key] = (rank, group)
    return [v[1] for v in sorted(best.values(), key=lambda x: x[0])[:2]]


_active = None


def catalogue():
    return _active or seed_catalogue()


def activate_catalogue(engine):
    """Immutable, additive releases. No writes to existing school or user tables."""
    import hashlib

    from sqlalchemy import JSON, Column, MetaData, String, Table, select

    global _active
    docs = seed_catalogue()
    signature = hashlib.sha256(json.dumps(docs, sort_keys=True).encode()).hexdigest()[
        :16
    ]
    releases = Table(
        "uth_demo_academic_versions",
        MetaData(),
        Column("version", String(64), primary_key=True),
        Column("programs", JSON, nullable=False),
    )
    key = VERSION + "-" + signature
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            # Serialize first startup across concurrent application workers.
            from sqlalchemy import text

            conn.execute(text("SELECT pg_advisory_xact_lock(84200301)"))
        releases.create(conn, checkfirst=True)
        lookup = select(releases.c.programs).where(releases.c.version == key)
        saved = conn.execute(lookup).scalar()
        if saved is None:
            conn.execute(releases.insert().values(version=key, programs=docs))
            saved = conn.execute(lookup).scalar_one()
        if saved != docs:
            raise ValueError("Invalid academic demo release")
    _active = saved
