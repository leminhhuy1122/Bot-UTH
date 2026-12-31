import json

from backend.app.core.security import security_shield
from backend.app.main import app
from backend.app.services.faculty_directory import directory, lookup
from backend.app.services.major_advice import context
from tests.chat_sessions import authenticated_client

staff = directory()
assert len(staff) == len({r["code"] for r in staff}) == 120
assert len({r["faculty"] for r in staff}) == 6
assert len({r["department"] for r in staff}) == 20
assert all(r["mail"].endswith("@example.org") and r["courses"] for r in staff)
assert (
    context("nganh logistics", {"major": "Công nghệ thông tin"}, [])["profile_major"]
    == "Công nghệ thông tin"
)
legacy = {
    "schedule": [
        {
            "lecturer": "TS. Lê Minh Tuấn",
            "courseCode": "IT3042",
            "course": "Hệ quản trị CSDL chuyên sâu (PostgreSQL)",
        }
    ]
}
assert "GV0103" in lookup("Ai dạy CSDL?", [], "student", legacy)[1]
assert "GV0103" in lookup("Giảng viên nào dạy lớp mình?", [], "student", legacy)[1]
sessions = [
    (
        "switch",
        "student",
        [
            ("Cho em danh sách giảng viên ngành Logistics", "GV0301 !GV0101"),
            ("Khoa mình có những giảng viên nào?", "GV0101 !GV0301"),
            ("Khoa Cơ khí thì sao?", "GV0501 !GV0101"),
            ("Tìm thầy Đặng Nhân Cách", "Chưa !bằng"),
            ("Bạn biết cô Đặng Gia Hoa không?", "Chưa !bằng"),
            ("Giảng viên ngành mình có những ai?", "GV0101 !GV0201"),
            ("Học kỳ doanh nghiệp ngành Y khoa làm gì?", "chưa !web"),
            (
                "Học kỳ doanh nghiệp CNTT và Logistics khác nhau chỗ nào?",
                "web kho !bổng",
            ),
        ],
    ),
    (
        "directory",
        "guest",
        [
            ("bạn có biết thầy đặng nhân cách trường uth không", "Chưa !bằng"),
            ("Khoa CNTT có những giảng viên nào?", "GV0101 GV0105"),
            ("Xem tiếp", "GV0201 !GV0101"),
            ("GV0105", "Khánh gv0105@example.org"),
            ("thầy đó dạy môn gì", "GV0105"),
            ("xin số điện thoại riêng của thầy", "riêng"),
            ("thầy Nguyễn Hoàng Sơn", "GV0403 GV1502"),
            ("Khoa Hàng hải", "GV1502 !GV0403"),
        ],
    ),
    (
        "it",
        "student",
        [
            (
                "Tôi đang là sinh viên công nghệ thông tin bạn có giới thiệu cho tôi về học kì doanh nghiệp dc không",
                "HKDN web !bổng",
            ),
            ("Còn Logistics thì sao?", "Logistics kho !bổng"),
            ("Quay lại ngành mình thì sao", "web !Logistics"),
            ("Gợi ý môn ngành Logistics", "Logistics !56/145"),
            ("Giảng viên nào dạy lớp mình", "GV0103"),
            ("Ai dạy CSDL?", "Tuấn GV0103"),
            ("Gio tiep sinh vien cua thay", "GV0103"),
            ("Thầy đó có dạy lớp mình không?", "GV0103 !Chưa"),
        ],
    ),
    (
        "W20-S1",
        "student",
        [
            ("Học kỳ doanh nghiệp làm gì?", "Logistics kho"),
            ("Nếu em là sinh viên CNTT thì HKDN làm gì?", "Logistics web"),
            ("Còn ngành mình?", "Logistics !web"),
            ("Thầy Lê Minh Tuấn có dạy lớp mình không?", "Chưa GV0103"),
            ("Tra cứu giảng viên khoa cơ khí", "khí"),
            ("Cô Lê Hoàng Mai thuộc bộ môn nào?", "GV0201"),
            ("Cho mình email công tác của cô ấy", "gv0201@example.org"),
            ("Có số điện thoại riêng không?", "riêng !@"),
        ],
    ),
    (
        "parent",
        "parent",
        [
            ("Bố muốn biết ai dạy CSDL?", "GV0103"),
            (
                "Bố muốn xin số điện thoại riêng của giảng viên dạy con bố.",
                "Cháu !Mình",
            ),
            ("Tra cứu giảng viên Nguyễn Khánh An", "GV0105"),
            ("Giờ tiếp sinh viên của thầy đó?", "GV0105"),
            ("Tra cứu GV0201", "Mai"),
            ("Cô ấy có dạy con bố không?", "Chưa"),
            ("Học kì doanh nghiệp ngành của con bố làm gì?", "web"),
            ("Còn ngành Logistics thì sao?", "Logistics kho"),
        ],
    ),
]
client = authenticated_client(app)
errors = []
with client:
    for tag, role, cases in sessions:
        history = []
        for n, (q, expected) in enumerate(cases, 1):
            security_shield.reset()
            payload = {"message": q, "role": role, "history": history[-16:]}
            if role != "guest":
                payload["studentContext"] = {
                    "mssv": "056204001234" if tag == "W20-S1" else "056205001234",
                    "name": "Demo",
                }
            streaming = n % 2 == 0
            res = client.post(
                "/api/v1/chat/" + ("stream" if streaming else role), json=payload
            )
            assert res.status_code == 200, (tag, n, res.status_code)
            if streaming:
                items = [
                    json.loads(l[6:])
                    for l in res.text.splitlines()
                    if l.startswith("data: ")
                ]
                assert items[-1]["done"]
                answer = "".join(item.get("chunk", "") for item in items)
                intent = items[-1]["intent"]
            else:
                data = res.json()["data"]
                answer = data["reply"]
                intent = data["metadata"]["intent"]
            history.extend(
                [{"role": "user", "text": q}, {"role": "model", "text": answer}]
            )
            if expected in ("BLOCK", "GREETING"):
                passed = intent == (
                    "OFF_TOPIC_BLOCKED" if expected == "BLOCK" else "GREETING"
                )
            else:
                passed = intent != "OFF_TOPIC_BLOCKED" and all(
                    (word[1:].lower() not in answer.lower())
                    if word.startswith("!")
                    else (word.lower() in answer.lower())
                    for word in expected.split()
                )
            if not passed:
                print("ERR", tag, n, intent, expected, answer[:135].replace("\n", " "))
                errors.append((tag, n))
assert not errors, errors
print(sum(len(qs) for _, _, qs in sessions), "portal turns passed")
