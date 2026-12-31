import json
from pathlib import Path

from backend.app.core.security import security_shield
from backend.app.main import app
from backend.app.services.brief_answers import answer
from tests.chat_sessions import authenticated_client

profiles = json.loads(Path("backend/data/students_seed.json").read_text("utf8"))

assert answer("Điểm này xét học bổng được không?", [], {}, "guest")[1].startswith(
    "Mình chưa"
)
assert (
    answer("Tôi còn nợ học phí không và bài nào cần nộp?", [], profiles[0], "student")
    is None
)
assert answer(
    "Tôi có đủ tín chỉ chưa?", [], dict(profiles[0], accumulatedCredits=145), "student"
)[1].startswith("Bạn đã đủ")
sessions = [
    (
        "0",
        "student",
        [
            ("điểm này tôi xét học bổng được không", "Chưa 3.88 13/14"),
            ("Vậy mình còn thiếu gì?", "1 khoa"),
            ("Tôi còn nợ học phí không?", "Không 0"),
            ("Đủ tín chỉ để tốt nghiệp chưa?", "Chưa 89"),
            ("Kỳ này tôi có rớt môn nào không?", "Không qua"),
            ("Tôi còn bài tập nào chưa nộp không?", "Có IT3041"),
            ("Hôm nay tôi có lịch học không?", "ngày"),
            ("Với GPA này mình có đủ điều kiện xét học bổng không?", "Chưa 13/14"),
        ],
    ),
    (
        "2",
        "student",
        [
            ("Điểm này xét học bổng được không?", "Chưa LG4013 0.30"),
            ("Mình có rớt môn nào không?", "Có LG4013"),
            ("Mình còn nợ học phí không?", "Có 4,650,000"),
            ("Đã đóng đủ học phí chưa?", "Chưa 4,650,000"),
            ("Tôi đủ tín chỉ ra trường chưa?", "Chưa 63"),
            ("Mình có bài nào chưa nộp không?", "Có LG4011"),
        ],
    ),
    (
        "1",
        "parent",
        [
            ("Điểm này cháu có được xét học bổng không?", "Có sơ 14"),
            ("Cháu còn nợ học phí không?", "Không 0"),
            ("Cháu có đủ tín chỉ để tốt nghiệp chưa?", "Chưa 85"),
            ("Cháu còn bài tập nào chưa nộp không?", "Có SE3011"),
        ],
    ),
    ("guest", "guest", [("điểm này tôi xét học bổng được không", "chưa đăng nhập")]),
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
            if len(answer) > 330 or "đồng thời 4 điều kiện" in answer:
                passed = False
            if not passed:
                print("ERR", tag, n, intent, expected, answer[:135].replace("\n", " "))
                errors.append((tag, n))
assert not errors, errors
print(sum(len(qs) for _, _, qs in sessions), "portal turns passed")
