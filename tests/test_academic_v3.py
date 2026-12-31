import json
from datetime import date
from pathlib import Path

from backend.app.core.security import sanitize_ai_output
from backend.app.services.academic import recommend, semester, snapshot
from backend.app.services.academic_dialogue import respond

profiles = json.loads(
    Path("backend/data/students_seed.json").read_text(encoding="utf8")
)
from backend.app.services.term_advisor import resolve

from backend.app.services.student_guidance import broken_extract, guidance
from backend.app.services.uth_scope import fold

assert broken_extract("--- [Trang 1/4] ---\nTrang\n-\n1\n/\n4")
assert broken_extract("a\nb\nc\nd\nTiếp theo")
assert not broken_extract("- Thi cử\n- Học tập")
for text in (
    "Em cần xin giấy tạm hoãn NVQS ở đâu?",
    "Tôi muốn lấy các loại giấy tờ mà trường cung cấp thì lấy ở đâu",
    "Nhận bảng điểm có dấu ở cơ sở nào?",
    "Em đã gửi phiếu trên Portal thì nhận bản giấy ở đâu?",
):
    intent, answer, action = guidance(fold(text), [], None)
    assert intent == "DOCUMENT_PICKUP" and action is None
    assert "Phòng Đào tạo tại Cơ sở 1 UTH" in answer and "đăng ký và nhận" in answer
    assert "trực tuyến" not in answer and "Portal" not in answer
assert (
    guidance(
        "nhan o dau", [{"role": "user", "text": "Xin giấy xác nhận sinh viên"}], None
    )[0]
    == "DOCUMENT_PICKUP"
)
assert (
    guidance("xin giay xac nhan sinh vien tren portal o dau", [], None)[2] == "service"
)
assert guidance(fold("Tôi cần làm gì để tăng ĐRL?"), [], profiles[0])[2] is None
assert len(profiles) == 20
for query in ["Điểm kỳ 6", "kì sáu", "điểm kỳ sau", "GPA HK2 2026-2027"]:
    preview = resolve(query, [], profiles[0])[1]
    assert "Microservices" in preview and not any(
        t in preview for t in ("/10", "GPA", "CPA", "đã đạt")
    ), preview
sequence = resolve("Xem các kỳ 3, 4, 5 và 6", [], profiles[0])[1]
assert all(f"Kỳ {n}" in sequence for n in (3, 4, 5, 6))

both = resolve("Kì 1 và kỳ 2 tôi đã học các môn nào?", [], profiles[0])[1]
assert "IT3041" in both and "IT2011" in both
assert "IT3044" in resolve("Môn điều kiện kỳ tới ngành của mình?", [], profiles[0])[1]
assert resolve("Em đang học năm 1, thư viện mở cửa mấy giờ?", [], profiles[0]) is None
assert "9/12" in resolve("Kì 1 tôi đã đạt bao nhiêu tín?", [], profiles[2])[1]
assert "HK2 2025–2026" in resolve("HK2 2025-2026 đã học môn nào?", [], profiles[0])[1]
assert (
    "Chưa có bảng điểm" in resolve("HK2 2030-2031 đã học môn nào?", [], profiles[0])[1]
)
assert "Năm 2 · HK2" in resolve("kì 2 năm hai có môn bắt buộc nào?", [], profiles[0])[1]
assert resolve("kỳ này đã học môn nào?", [], None) is None
for profile in profiles:
    data = snapshot(profile)
    assert len(data["terms"]) == 8
    dec = snapshot(profile, date(2026, 12, 31))
    assert dec["currentPosition"] == 5
    assert [t["phase"] for t in dec["terms"][3:6]] == [
        "Đã qua",
        "Đang học",
        "Chưa học tới",
    ]
    assert snapshot(profile, date(2027, 2, 1))["currentPosition"] == 6
    assert "transcriptName" not in dec["terms"][5]
    rows = [c for term in data["terms"] for c in term["courses"]]
    assert len({c["code"] for c in rows}) == len(rows) == 51
    assert all(c["prerequisites"] in {r["code"] for r in rows} | {""} for c in rows)
    assert (
        sum(c["credits"] for c in rows if not c["electiveGroup"])
        == data["summary"]["totalCompulsoryCredits"]
    )
    assert len({c["electiveGroup"] for c in rows if c["electiveGroup"]}) == 3
    assert sum(t["totalCredits"] for t in data["terms"]) == profile["requiredCredits"]
    assert set(profile["upcomingCourses"]) <= {c["name"] for c in data["offers"]}
    assert len(data["offers"]) >= 3
    assert not recommend(data, limit=0)
    assert not recommend(data, avoid=set(range(2, 8)))
    for group in recommend(data):
        assert len({(x["day"], x["hour"]) for x in group}) == len(group)
        assert (
            sum(x["credits"] for x in group)
            <= profile["requiredCredits"] - profile["accumulatedCredits"]
        )
        for x in group:
            assert not next(c for c in data["offers"] if c["code"] == x["code"])[
                "isPassed"
            ]
    assert data == snapshot(profile)
    for group in recommend(data, limit=12000000, avoid={6}, daytime=True, target=15):
        assert sum(x["credits"] for x in group) * data["price"] <= 12000000
        assert all(x["day"] != 6 and x["hour"] < 17 and x["free"] > 0 for x in group)
assert semester(date(2026, 12, 29))[0] == "HK1 2026–2027"
assert semester(date(2027, 2, 1))[0] == "HK2 2026–2027"
assert sanitize_ai_output("Mật khẩu mặc định: 123456")[1]
print("20 profiles OK")

import asyncio

from fastapi.testclient import TestClient

from backend.app.db.session import is_postgres
from backend.app.main import app
from backend.app.services.academic_dialogue import prefs
from backend.app.services.campus_demo import directory, lookup

assert not is_postgres
assert prefs(["mình có 12 triệu, tránh thứ sáu", "đổi sang thứ tư"])["avoid"] == {4}
assert prefs(["tầm 12tr5"])["limit"] == 12500000
blocked = prefs(["Tránh chiều thứ Ba, mình còn phải làm thêm"])
assert blocked["busy"] == {(3, 13)} and not blocked["periods"] and not blocked["avoid"]
assert not prefs(["Bỏ môn thứ hai"])["avoid"]
assert all(
    (item["day"], item["hour"]) != (3, 13)
    for group in recommend(snapshot(profiles[0]), **blocked)
    for item in group
)
assert len(directory(date.today())["books"]) == 200
assert len(directory(date.today())["jobs"]) == 50
assert len(directory(date.today())["events"]) == 30
for query, part in [
    ("ngay hoi tuyen sinh demo", "15/03"),
    ("loi di cho nguoi di xe lan co so 3", "CS3"),
    ("tuyen xe dua don toi co so 3", "tuyến B"),
    ("rubric mau", "thang 10"),
    ("don cua toi da den buoc nao", "mã tiếp nhận"),
    ("muon sach csdl con o dau", "Cơ sở dữ liệu"),
    ("goi y vi tri thuc tap react", "React"),
    ("lich thi mo phong", "thi bù"),
    ("thu tuc mo phong", "minh chứng"),
    ("hoc bong minh du dieu kien", "rèn luyện"),
    ("su kien nao sap toi", "CLB"),
]:
    profile = dict(profiles[0])
    profile["schedule"] = [
        dict(x, courseCode="DEMO", course="Môn mẫu") for x in profile["schedule"]
    ]
    service = lookup(query, profile, date(2026, 12, 29))
    assert service and part in service, (query, service)
cases = {
    "CURRENT_TERM": [
        "hiện tại tôi đang ở học kỳ nào",
        "đang học kỳ mấy",
        "mình đang ở kỳ nào",
        "học kì hiện tại",
        "HK hiện tại",
        "học kỳ nào rồi",
        "bây giờ là học kỳ mấy",
    ],
    "COURSE_PLAN": [
        "gợi ý cho tôi những môn cần đăng ký cho học kỳ sau",
        "ky sau hoc mon gi",
        "tư vấn đăng ký môn",
        "kỳ tới nên học gì",
        "gợi ý chọn môn",
        "xếp lịch học kỳ tới",
        "kỳ sau đăng ký 15 tín chỉ",
    ],
    "CURRICULUM": [
        "học kì 1 tôi có những môn nào",
        "hk1 có môn gì",
        "học kỳ đầu có môn nào",
        "kỳ 1 có môn nào",
        "HK 1 có học phần nào",
        "ky mot co mon nao",
        "hk2 gồm những môn gì",
        "chương trình khung của tôi có những môn này",
        "cây chương trình đào tạo",
        "ctk",
        "khung đào tạo ngành mình",
        "môn tự chọn",
        "môn bắt buộc",
        "lộ trình học của mình",
    ],
}
for key, questions in cases.items():
    for question in questions:
        reply = asyncio.run(respond(question, [], "student", profiles[0]))
        assert reply and reply[0].intent == key, (question, reply)
from backend.app.db.session import engine
from backend.app.services.academic import activate_catalogue
from backend.app.services.conversation_help import reasoning_task

for q in (
    "luc nang may bay la gi vi sao",
    "sua doan email tieng anh",
    "van don co chuc nang nao",
    "xac suat doi canh cua cao hon khong",
):
    assert reasoning_task(q), q
activate_catalogue(engine)
activate_catalogue(engine)
past = [
    {"role": "user", "text": "Kỳ sau nên đăng ký môn nào"},
    {"role": "model", "text": "Mô phỏng học vụ · UTH Demo"},
]
for msg, parts in [
    (
        "Mình là ai, học ngành gì và kỳ này còn nợ bao nhiêu tiền học phí?",
        ["Công nợ", profiles[0]["major"]],
    ),
    ("Xin mở thêm lớp học phần kỳ tới khi lớp bị đầy?", ["Phòng Đào tạo"]),
    (
        "Xem tiến độ tín chỉ, CPA và danh sách môn dự kiến kỳ tới",
        ["56/145", "CPA", "Microservices"],
    ),
    ("Ngành gì, lớp nào, khóa mấy và cơ sở nào?", ["2023", "CN23CLC01"]),
    ("Lịch đăng ký môn học kỳ tới", ["điều chỉnh"]),
    ("Giá phòng KTX cơ sở 2 và cơ sở 3", ["CS2", "CS3"]),
    ("Tình trạng học phí và các khoản phí khác đã sạch nợ chưa", ["Công nợ", "BHYT"]),
]:
    answer = asyncio.run(respond(msg, past, "student", profiles[0]))
    assert answer and all(x in answer[0].text for x in parts), (msg, answer)
for msg in (
    "Chuẩn đầu ra TOEIC tối thiểu bao nhiêu điểm?",
    "Điện toán đám mây là gì vậy?",
    "Cháu tham gia CLB gì và có thành tích khen thưởng nào?",
):
    assert not asyncio.run(respond(msg, past, "parent", profiles[0])), msg
for msg, expected in [
    (
        "Nếu mình muốn xin giấy xác nhận sinh viên để vay vốn ngân hàng thì vào mục nào làm?",
        "Gửi phiếu yêu cầu",
    ),
    (
        "Mình bị mất thẻ sinh viên thì thủ tục làm lại ở đâu và mất khoảng bao lâu?",
        "1 đến 2 tuần",
    ),
    (
        "Kỳ tới mình có những môn dự kiến nào và cần xem môn tiên quyết ở đâu trên cổng?",
        "Chương trình khung",
    ),
]:
    answer = asyncio.run(respond(msg, past, "student", profiles[0]))
    assert answer and expected in answer[0].text, (msg, answer)
from unittest.mock import patch

from backend.app.services.academic_dialogue import StudyGoal

with patch(
    "backend.app.services.academic_dialogue.interpret",
    return_value=StudyGoal(tool="forecast"),
):
    reply = asyncio.run(
        respond(
            "gợi ý cho tôi những môn cần đăng ký cho học kỳ sau",
            [],
            "student",
            profiles[0],
        )
    )
    assert reply[0].intent == "COURSE_PLAN" and "chỗ" in reply[0].text
reply = asyncio.run(
    respond("chương trình khung của tôi có những môn này", [], "student", profiles[0])
)
assert "HK1" in reply[0].text and "HK8" in reply[0].text
with TestClient(app) as client:
    base = "/api/v1/student/academic"
    assert client.get(base).status_code == 401
    p = profiles[0]
    token = client.post(
        "/api/v1/auth/login", json={"username": p["mssv"], "password": "123456"}
    ).json()["token"]
    auth = {"Authorization": "Bearer " + token}
    data = client.get(base, headers=auth).json()
    assert data["major"] == p["major"]
    real = client.get("/api/v1/student/schedule", headers=auth).json()["data"]
    assert len(real) > 4 and any(x["date"] == "2026-12-31" for x in real)
    history = []
    for i, (msg, expected) in enumerate(
        [
            ("Hiện tại tôi đang học ở kì nào", "kỳ 5"),
            ("Kì 3 có môn gì", "Chưa có bảng điểm"),
            ("Kì 4 thì sao", "IT2011"),
            ("Xem điểm kỳ 5", "9.16/10"),
            ("Cho mình xem điểm kì 6", "Môn dự kiến"),
            ("Tôi cần làm những gì để tăng điểm rèn luyện", "Minh chứng"),
            ("Nội quy trong trường học gồm những nội dung nào", "Thi cử"),
            (
                "Tôi cần xin giấy hoãng nghĩa vụ quân sự làm như thế nào",
                "Phòng Đào tạo",
            ),
            (
                "tôi muốn lấy các loại giấy tờ mà trường cung cấp thì lấy ở đâu",
                "Phòng Đào tạo tại Cơ sở 1 UTH",
            ),
            ("Còn về các loại giấy tờ khác tôi cần lấy ở đâu", "đăng ký và nhận"),
            ("Tôi cần đạt GPA bao nhiêu để được bằng loại giỏi", "3.20 đến dưới 3.60"),
            (
                "Hãy gợi ý cho tôi những môn điều kiện tôi cần học trong kì này",
                "Giáo dục thể chất",
            ),
            ("Kì này tôi đã học các môn nào", "IT3041"),
            ("Tôi đã hoàn thành được bao nhiêu tín trong kì 1 rồi", "13/13"),
            ("Còn kỳ 2?", "HK2 2025–2026"),
            ("Khung học kỳ 1 năm 3 có môn gì?", "Năm 3 · HK1"),
            ("Gợi ý cho tôi những môn cần đăng ký cho học kỳ sau", "Microservices"),
            ("nhưng mình chỉ có 12 triệu và bận thứ 6", "12,000,000"),
            ("bỏ môn thứ hai thì sao", "12,000,000"),
            ("Hiện tại tôi đang ở học kỳ nào", "HK"),
            ("HK1 hiện tại đang học những môn nào và điểm số ra sao", "IT3041"),
            (
                "Kỳ sau 18 tín chỉ CLC cần chuẩn bị khoảng bao nhiêu tiền học phí",
                "20,160,000",
            ),
        ]
    ):
        body = {
            "message": msg,
            "role": "student",
            "studentContext": {"name": p["name"], "mssv": p["mssv"]},
            "history": history,
        }
        if i and i % 3 == 0:
            import time

            time.sleep(2.1)
        res = client.post(
            "/api/v1/chat/" + ("student" if i % 2 == 0 else "stream"),
            json=body,
            headers=auth,
        )
        assert res.status_code == 200, res.status_code
        text = (
            res.json()["data"]["reply"]
            if i % 2 == 0
            else "".join(
                json.loads(line[6:]).get("chunk", "")
                for line in res.text.splitlines()
                if line.startswith("data: ")
            )
        )
        assert expected in text, (msg, text)
        if "kì 6" in msg:
            assert "Microservices" in text and "GPA" not in text and "/10" not in text
        assert "Admin@" not in text
        history.extend([{"role": "user", "text": msg}, {"role": "model", "text": text}])
print(
    "28 intent cases, REST/SSE, expanded timetable, schedule constraints and authorized academic endpoint OK"
)
