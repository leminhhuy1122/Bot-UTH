import json
from pathlib import Path

from backend.app.core.security import security_shield
from backend.app.main import app
from backend.app.services.response_style import present
from tests.chat_sessions import authenticated_client

profiles = json.loads(Path("backend/data/students_seed.json").read_text("utf8"))
assert (
    present(
        "Dưới đây là thông tin bạn yêu cầu:\nHạn 12/3. Chỉ áp dụng cho HK1.",
        "Khi nào?",
        "guest",
    )
    == "Hạn 12/3. Chỉ áp dụng cho HK1."
)
sessions = [
    [
        "guest",
        "guest",
        [
            ["Trường có cổng hỗ trợ trực tuyến không?", "support"],
            ["Quên mật khẩu có tự lấy lại được không?", "Có Quên"],
            ["Em xin giấy xác nhận sinh viên ở đâu?", "Phòng Đào Cơ"],
            ["Ốm dài ngày có bảo lưu được không?", "Có bảo"],
            ["Có được tự liên hệ doanh nghiệp để học HKDN không?", "Có khoa"],
            ["Học kỳ doanh nghiệp kéo dài mấy tháng?", "3 6"],
            ["Học kỳ doanh nghiệp có mấy tín chỉ?", "12"],
            ["Trường có ngành Y khoa không?", "chưa"],
            ["Có ngành CNTT không?", "Có Công"],
            ["TOEIC 600 có được xét miễn tiếng Anh không?", "600 D104"],
            ["Nộp chứng chỉ ở đâu?", "D104"],
            ["Cảm ơn bạn nha", "gì"],
        ],
    ],
    [
        "0",
        "student",
        [
            ["Tôi đang học ngành gì?", "Công"],
            ["Kỳ này mình đang ở học kỳ nào?", "HK1"],
            [
                "Mình có thể đăng ký 15 tín chỉ hệ CLC với 17 triệu không?",
                "16,800,000 200,000",
            ],
            ["Nếu đổi sang 12 tín chỉ thì sao?", "13,440,000 3,560,000"],
            ["Mình có thể xem chương trình khung ở đâu?", "khung"],
            ["Thầy Lê Minh Tuấn có dạy lớp mình không?", "Có Tuấn"],
            ["Email công tác của thầy là gì?", "gv0103@example.org !Giảng"],
            ["Thầy tiếp sinh viên lúc nào?", "09:00 !@"],
            ["KTX cơ sở 2 còn phòng 6 người không?", "650,000 !950,000"],
            ["Thư viện có còn sách CSDL không?", "kệ cuốn"],
            ["Cho mình hỏi điểm rèn luyện hiện tại bao nhiêu?", "90"],
            ["Làm sao để tăng điểm rèn luyện?", "minh"],
        ],
    ],
    [
        "2",
        "student",
        [
            ["Mình còn nợ học phí không?", "4,650,000"],
            ["Có 5 triệu thì đủ đóng học phí không?", "350,000"],
            ["Thế đóng hết cả phí khác có đủ không?", "850,500"],
            ["Nếu mình có 6 triệu thì sao?", "149,500"],
            ["Mình có xin gia hạn học phí được không?", "Có duyệt"],
            ["Nộp đơn ở đâu?", "Đào"],
            ["Mình bị điểm F thì có phải học lại không?", "bắt"],
            ["Môn nào mình bị rớt?", "LG4013"],
            ["Mình có được phúc khảo điểm thi không?", "phúc"],
            ["Dùng điện thoại trong phòng thi có được không?", "điện"],
            ["Bài tập quá hạn còn nộp được không?", "giảng"],
            ["Vậy còn lịch học ngày mai thì sao?", "mai"],
        ],
    ],
    [
        "1",
        "parent",
        [
            ["Bố muốn biết con đang học ngành gì?", "phần"],
            ["Cháu đang học lớp nào?", "SE23CLC01"],
            ["Cháu có học bổng không?", "1,500,000"],
            ["Cháu đủ điều kiện xét tốt nghiệp chưa?", "85"],
            ["Cháu cần thêm mấy tín chỉ nữa?", "85"],
            ["Nếu mỗi kỳ học 15 tín chỉ thì cần mấy kỳ nữa?", "6 10"],
            ["Cháu có lớp thứ 7 không?", "17:45"],
            ["Còn Chủ nhật thì sao?", "Chủ nhật"],
            ["Cô Lê Hoàng Mai có dạy con bố không?", "Có Mai"],
            ["Cho bố xin số điện thoại riêng của cô được không?", "riêng"],
            ["Bố xem bảng điểm của cháu ở đâu?", "Cổng !GPA"],
            ["Bố cảm ơn cháu nhé!", "cháu"],
        ],
    ],
]
client = authenticated_client(app)
errors = []
with client:
    for tag, role, cases in sessions:
        history = []
        memory = None
        for n, (q, expected) in enumerate(cases, 1):
            security_shield.reset()
            payload = {
                "message": q,
                "role": role,
                "history": history[-40:],
                "memory": memory,
            }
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
                memory = items[-1].get("memory") or memory
            else:
                data = res.json()["data"]
                answer = data["reply"]
                intent = data["metadata"]["intent"]
                memory = data["metadata"].get("memory") or memory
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
            if len(answer) > 500 or not passed:
                print("ERR", tag, n, intent, expected, answer[:135].replace("\n", " "))
                errors.append((tag, n))
assert not errors, errors
print(sum(len(qs) for _, _, qs in sessions), "portal turns passed")
