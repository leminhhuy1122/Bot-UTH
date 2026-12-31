import json
from pathlib import Path

from backend.app.core.security import security_shield
from backend.app.main import app
from backend.app.services.scholarships import DEMO, records, statement
from tests.chat_sessions import authenticated_client

profiles = json.loads(Path("backend/data/students_seed.json").read_text("utf8"))
assert len(DEMO) == 20 and set(DEMO) == {p["classId"] for p in profiles}
assert records(dict(profiles[0], mssv="other")) is None
assert records(dict(profiles[0], classId="other")) is None
assert "chưa" in statement(profiles[11]).lower()
sessions = [
    (
        "11",
        "student",
        [
            ("Tôi có nhận được học bổng không?", "Chưa !1,500,000"),
            ("Học bổng của trường là bao nhiêu?", "1.500.000 2.000.000 !đã"),
            ("Tôi cần làm gì để đạt được điều kiện xét học bổng?", "14 2.18 0.62 rèn"),
            ("Có mấy xuất học bổng cho 1 kì?", "120 !1,500,000"),
            ("Kỳ trước có bao nhiêu suất?", "100 !120"),
            ("Còn kỳ này thì sao?", "120 !100"),
            ("Kỳ sau có bao nhiêu suất?", "Chưa !120"),
            ("Còn tôi có nhận được học bổng không?", "Chưa !120"),
        ],
    ),
    (
        "0",
        "student",
        [
            (
                "Tôi đang là sinh viên công nghệ thông tin bạn có giới thiệu cho tôi về học kì doanh nghiệp dc không",
                "HKDN web !bổng",
            ),
            (
                "Cho tôi hỏi học bổng được nhận hiện nay là bao nhiêu tiền",
                "1,500,000 riêng !15.000.000",
            ),
            ("Còn kỳ trước thì sao?", "1,000,000 HK2"),
            ("Tổng cả hai kỳ bao nhiêu tiền?", "2,500,000"),
            (
                "Học bổng doanh nghiệp được bao nhiêu?",
                "15.000.000 20.000.000 !1,500,000",
            ),
            (
                "Cho tôi hỏi học bổng được nhận hiện nay là bao nhiêu tiền",
                "1,500,000 15–20",
            ),
            ("Khi nào chuyển tiền?", "chưa 1,500,000"),
            ("Còn kỳ sau?", "Chưa !1,500,000"),
            ("Học bổng HK2 2025-2026 của tôi là bao nhiêu?", "1,000,000 !1,500,000"),
            ("Học bổng HK2 2026-2027 của tôi?", "Chưa !1,500,000"),
            ("Học bổng HK1 2024-2025 của tôi?", "Chưa !1,500,000"),
            ("Học bổng kỳ này của mình?", "1,500,000"),
            ("Khi nào đăng ký học phần HK2?", "!1,500,000 !bổng"),
        ],
    ),
    (
        "1",
        "parent",
        [
            ("Cháu nhà bác được nhận học bổng bao nhiêu tiền?", "1,500,000 trừ Giỏi"),
            ("Khoản đó có trả bằng tiền mặt nữa không?", "Không 1,500,000"),
            ("Lịch sử học bổng hai kỳ của cháu?", "1,500,000 1,000,000 !2,500,000"),
        ],
    ),
    (
        "2",
        "student",
        [
            ("Tôi có nhận được học bổng không?", "đang xét chưa"),
            ("Em cần làm gì để đạt điều kiện xét học bổng?", "LG4013 2.50 0.30"),
            ("Học bổng của mình hiện nay bao nhiêu?", "đang xét 2,000,000 chưa"),
            ("Đã nhận chưa?", "chưa xét"),
            ("Còn kỳ trước?", "Chưa HK2 !2,000,000"),
        ],
    ),
    (
        "3",
        "student",
        [
            ("Tôi có nhận được học bổng không?", "chờ 2,500,000"),
            ("Tôi có học bổng không?", "2,500,000 chờ"),
            ("Tổng cả hai kỳ?", "1,500,000 !4,000,000"),
        ],
    ),
    (
        "guest",
        "guest",
        [
            ("Học bổng của trường là bao nhiêu?", "1.500.000 !đăng"),
            ("Có mấy suất học bổng cho một kỳ?", "120 60 40 20"),
            ("Tôi cần làm gì để đạt được điều kiện xét học bổng?", "14 2.80 rèn"),
            ("UTH có những loại học bổng gì?", "Giỏi Xuất doanh"),
            ("Học bổng tài năng doanh nghiệp bao nhiêu tiền?", "15.000.000 20.000.000"),
            ("Học bổng của tôi đã nhận được bao nhiêu?", "đăng nhập !1,500,000"),
            ("Học kỳ doanh nghiệp của ngành Logistics là gì?", "HKDN kho !bổng"),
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
                    "mssv": profiles[int(tag)]["mssv"],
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
