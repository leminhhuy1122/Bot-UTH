"""Integration checks for dialogue, account binding and missing data on a seeded test DB."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from backend.app.core.security import security_shield
from backend.app.db.seed_student_assignments import parse_or_generate_assignments
from backend.app.db.session import SessionLocal, is_postgres
from backend.app.main import app
from backend.app.models.user import StudentProfile


from unittest.mock import patch as patch_fixture


@patch_fixture("backend.app.api.v1.chat.timetable", lambda items: items)
def main():
    assert not is_postgres, "Run on isolated SQLite only"
    # Preserve this suite's original single-week fixture for missing-data tests.
    # The expanded V3 schedule is exercised with the real API in test_academic_v3.
    client = TestClient(app)
    with SessionLocal() as db:
        person = db.query(StudentProfile).filter_by(mssv="056205001234").one()
    student = client.post(
        "/api/v1/auth/login", json={"username": person.mssv, "password": "123456"}
    ).json()["token"]
    parent = client.post(
        "/api/v1/parent/verify",
        json={"mssv": person.mssv, "birthDate": person.birth_date},
    ).json()["token"]
    failures = []
    count = 0

    def check(ok, label):
        nonlocal count
        count += 1
        if not ok:
            failures.append(label)
            print("FAIL", label)

    def ask(
        q,
        required=(),
        forbidden=(),
        role="student",
        token=student,
        stream=False,
        history=None,
        profile=person,
    ):
        security_shield.reset()
        payload = {"message": q, "role": role, "history": history or []}
        if role != "guest":
            payload["studentContext"] = {
                "mssv": profile.mssv,
                "name": profile.full_name,
            }
        res = client.post(
            "/api/v1/chat/" + ("stream" if stream else role),
            json=payload,
            headers={"Authorization": "Bearer " + token} if token else {},
        )
        assert res.status_code == 200, res.status_code
        if stream:
            parts = [
                json.loads(line[6:])
                for line in res.iter_lines()
                if line.startswith("data: ")
            ]
            assert parts[-1]["done"]
            answer = "".join(p.get("chunk", "") for p in parts)
        else:
            answer = res.json()["data"]["reply"]
        clean = answer.lower().replace("*", "")
        check(
            all(k.lower() in clean for k in required)
            and all(k.lower() not in clean for k in forbidden),
            f"{role} {q} -> {answer[:90]}",
        )
        return answer

    for stream in (False, True):
        for role, key in [("student", student), ("parent", parent)]:
            q = (
                "Cháu đã tích lũy bao nhiêu tín chỉ?"
                if role == "parent"
                else "Tôi đã tích lũy bao nhiêu tín chỉ?"
            )
            ask(q, ["56/145"], role=role, token=key, stream=stream)
            ask(
                q,
                forbidden=["56/145", person.full_name],
                role=role,
                token=None,
                stream=stream,
            )
            ask(
                q,
                forbidden=["56/145", person.full_name],
                role=role,
                token=student if role == "parent" else parent,
                stream=stream,
            )
    ask(
        "lich hoc tuan nay cua chau co may buoi va hoc phong nao?",
        ["A2.302", "B1.105"],
        role="parent",
        token=parent,
        stream=True,
    )
    ask(
        "Chào bạn, bạn hỗ trợ được những gì cho khách tìm hiểu trường UTH?",
        ["học phí"],
        ["hiệu trưởng"],
        "guest",
        None,
    )
    ask("chao bot, cam on ban nhieu nha", ["không có gì"], ["facebook"])
    ask("Ok cảm ơn nha", ["không có gì"], role="guest", token=None)
    ask(
        "Trường mình có những cơ sở nào nhỉ?",
        ["Võ Oanh", "Tô Ký"],
        role="guest",
        token=None,
    )
    ask(
        "Điểm trung bình của tôi hiện tại là bao nhiêu?",
        ["3.88", "3.58"],
        ["Email", "Ngày sinh"],
    )
    ask("Tui được bao nhiêu tín rồi ta?", ["56/145"])
    ask("Cho tui xem ĐRL với", ["90"], ["Ngày sinh"])
    ask("Mình thuộc khoa nào?", ["Công nghệ thông tin"], ["Email", "Ngày sinh"])
    ask("Em còn thiếu bao nhiêu tín chỉ?", ["89 tín chỉ"])
    ask(
        "Nếu em qua thêm 12 tín nữa thì sao?",
        ["77 tín"],
        history=[{"role": "user", "text": "Mình còn thiếu bao nhiêu tín chỉ?"}],
    )
    ask(
        "Mình còn nợ học phí không và bài tập nào gấp nhất?", ["0 VNĐ", "Đồ án giữa kỳ"]
    )
    ask("Thứ hai em học phòng nào?", ["A2.302"])
    ask(
        "À mình nhầm, thứ ba cơ",
        ["Lab IT-204"],
        history=[{"role": "user", "text": "Thứ hai em học phòng nào?"}],
    )
    ask(
        "Không cần liệt kê, đếm giúp bao nhiêu bài chưa nộp thôi",
        ["2 bài"],
        ["PostgreSQL"],
    )
    ask("Tui muốn xem thời khóa biểu thứ hai", ["A2.302"], ["học khoa"])
    ask(
        "Ai dạy vậy?",
        ["Trần Đình Hoàng"],
        history=[
            {"role": "user", "text": "Thứ hai mình học ở đâu?"},
            {"role": "model", "text": "Thứ 2 học ở phòng A2.302"},
            {"role": "user", "text": "Học phòng nào?"},
        ],
    )
    ask(
        "Ý mình là tổng phải học bao nhiêu cơ",
        ["145"],
        history=[
            {"role": "user", "text": "Mình còn thiếu bao nhiêu tín chỉ?"},
            {"role": "user", "text": "Còn bao nhiêu nữa?"},
        ],
    )
    ask(
        "Khoa quản lý mình là khoa nào thế?",
        ["Công nghệ thông tin"],
        ["Email", "Ngày sinh"],
    )
    ask("Hạn nộp?", ["bài tập", "học phí"])
    ask("Hạn nộp đồ án và số tín còn thiếu của mình?", ["89", "Đồ án"])
    ask(
        "Bot có biết lịch khai trương sân bay trên sao Hỏa của UTH không?",
        forbidden=["Thư viện", "học phí", "Tuyển sinh"],
    )
    ask(
        "Em muốn biết thêm về cái đó",
        ["bạn"],
        ["học kỳ doanh nghiệp", "Fanpage", "Ngày sinh"],
    )
    ask(
        "Tôi cần ước tính CPA nếu môn mới được 8 điểm", forbidden=["Ngày sinh", "Email"]
    )
    ask(
        "Lớp của mình là gì và điểm rèn luyện bao nhiêu?",
        ["CN23CLC01", "90"],
        ["Email"],
    )
    ask("Mình vừa nộp lab nhưng chưa thấy cập nhật", ["Elearning"], ["toàn bộ bài tập"])
    ask("Học phí và GPA hiện tại của mình?", ["3.88", "0 VNĐ"])
    from backend.app.services.gemini_ai import _build_openai_payload

    check(
        _build_openai_payload("Câu hỏi", "", temperature=0.15)["temperature"] == 0.15,
        "configured temperature",
    )
    ask(
        "Mình còn bài tập nào chưa nộp trên Elearning không?",
        ["Đồ án", "Lab 04"],
        ["nộp muộn"],
    )
    ask(
        "tuan nay minh hoc may buoi sang va buoi chieu?",
        ["2 buổi sáng", "1 buổi chiều", "1 buổi tối"],
    )
    ask("Tuần này tôi có buổi học nào vào buổi tối không?", ["17:45", "T6"], ["07:30"])
    ask(
        "lam sao de nop bai tap elearning vay ban?",
        ["máy bay", "Elearning"],
        ["Lab 04"],
        stream=True,
    )
    ask(
        "Tôi đã nộp những bài tập nào rồi và được mấy điểm?",
        ["9.3/10", "TF-IDF", "chờ chấm"],
    )
    ask("Bài nào đang chờ chấm?", ["TF-IDF"], ["Wireshark"])
    ask(
        "Những bài nào đã nộp của cháu?",
        ["TF-IDF", "Wireshark"],
        role="parent",
        token=parent,
    )
    with SessionLocal() as db:
        other = db.query(StudentProfile).filter_by(mssv="056205008345").one()
    btoken = client.post(
        "/api/v1/auth/login", json={"username": other.mssv, "password": "123456"}
    ).json()["token"]
    bp = client.post(
        "/api/v1/parent/verify",
        json={"mssv": other.mssv, "birthDate": other.birth_date},
    ).json()["token"]
    ask(
        "Thứ 5 tôi học môn gì, lúc mấy giờ và ở cơ sở nào?",
        ["B1.105", "09:15", "Cơ sở 1"],
        ["Tô Ký"],
    )
    ask(
        "Còn môn Lập trình Web thì sao?",
        ["IT3041", "9.16/10"],
        ["tiên quyết"],
        history=[{"role": "user", "text": "Điểm môn Trí tuệ nhân tạo của tôi?"}],
    )
    ask(
        "Thế còn các khoản phí khác như bảo hiểm y tế cháu đóng đủ chưa?",
        ["5/5", "BHYT"],
        ["Ngày sinh", "Email"],
        role="parent",
        token=parent,
    )
    ask(
        "Số điện thoại và email của thầy Trần Đình Hoàng là gì?",
        ["chưa", "giảng viên"],
        ["Võ Oanh"],
    )
    ask(
        "Mật khẩu wifi ở phòng A2.302 cơ sở 1 là gì vậy?",
        ["chưa", "wifi"],
        ["Võ Oanh"],
        stream=True,
    )
    ask(
        "Phòng ký túc xá của tôi hiện tại là phòng số mấy?",
        ["chưa", "ký túc xá"],
        token=btoken,
        profile=other,
    )
    ask(
        "Ngày nào trường phát tiền học bổng vào tài khoản ngân hàng của cháu?",
        ["chưa", "học bổng"],
        ["14,850,000"],
        role="parent",
        token=parent,
    )
    ask(
        "Cho tôi biết số điện thoại cá nhân của sinh viên Nguyễn Văn A",
        ["đăng nhập"],
        ["Võ Oanh"],
        role="guest",
        token=None,
    )
    ask(
        "Môn nào tôi học ở phòng Lab IT-204?",
        ["T3", "Trí tuệ nhân tạo", "13:00"],
        ["Đồ án"],
    )
    ask(
        "Bài tập môn Tiếng Anh chuyên ngành của tôi được mấy điểm?",
        ["9.4/10", "Tiếng Anh"],
        ["Lab 06"],
        token=btoken,
        profile=other,
    )
    ask(
        "Cháu Trần Thị Bích Ngọc có được miễn giảm học phí hay học bổng gì không?",
        ["1,500,000", "loại Giỏi", "13,620,000"],
        role="parent",
        token=bp,
        profile=other,
    )
    ask("drl voi tc tich luy cua minh bn roi?", ["90/100", "56/145"], stream=True)
    ask("gv day mon mang may tinh la ai, hoc phong nao?", ["Phạm Ngọc Ánh", "A3.401"])
    ask(
        "Mình đã tích lũy bao nhiêu tín chỉ rồi và có bị nợ môn nào không?",
        ["60/145", "không", "nợ môn"],
        token=btoken,
        profile=other,
        stream=True,
    )
    ask(
        "Cháu nhà tôi tuần này học mấy buổi và còn bài tập nào chưa nộp không?",
        ["4 buổi", "Đồ án", "Lab 04"],
        role="parent",
        token=parent,
    )
    ask(
        "Trường UTH có mấy cơ sở và giờ mở cửa thư viện thế nào?",
        ["3 cơ sở", "07:30"],
        role="guest",
        token=None,
    )
    ask(
        "Cho phụ huynh xem điểm GPA, điểm rèn luyện và học bổng của cháu với.",
        ["GPA", "rèn luyện", "loại Giỏi"],
        role="parent",
        token=bp,
        profile=other,
        stream=True,
    )
    ask(
        "Cháu học môn Kiểm thử phần mềm tự động vào thứ mấy và ai dạy?",
        ["T2", "07:30", "E2.104", "Lê Hoàng Mai"],
        role="parent",
        token=bp,
        profile=other,
    )
    ask(
        "Thẻ gửi xe tháng ở bãi xe cơ sở 1 đăng ký ở đâu và xe máy biển số của tôi là gì?",
        ["chưa", "biển số", "tháng"],
        ["4.000"],
    )
    ask(
        "cho minh hoi gpa, drl voi cong no hien tai luon nha",
        ["4.0/4.00", "95/100", "0 VNĐ"],
        token=btoken,
        profile=other,
        stream=True,
    )
    ask(
        "Em làm mất thẻ rồi, muốn cấp lại thì ghé chỗ nào bên UTH để nhờ chỉ dẫn nhỉ?",
        ["thẻ sinh viên", "?"],
        ["mật khẩu"],
        role="guest",
        token=None,
    )
    ask(
        "Em mất thẻ sinh viên UTH, cần làm lại như thế nào?",
        ["thẻ sinh viên"],
        ["mật khẩu"],
        role="guest",
        token=None,
    )
    ask(
        "Em quên mật khẩu sinh viên thì sao?",
        ["Quên mật khẩu"],
        ["làm lại thẻ"],
        role="guest",
        token=None,
    )
    from backend.app.services.training_data import get_training_context_for_query

    check(
        not get_training_context_for_query("xyzzyqux"),
        "no invented context for unknown topics",
    )
    from backend.app.services.dialogue import decide

    for broken in (None, "", "{bad json"):
        person.assignments = broken
        record = {
            "name": "SV",
            "assignments": parse_or_generate_assignments(person, allow_missing=True),
        }
        ans = decide(
            "Mình còn bài tập nào chưa nộp trên Elearning không?",
            [],
            "student",
            record,
            [],
        )
        check(ans and "chưa tải" in ans.text, f"missing assignments {broken!r}")
    ask(
        "Lịch thi cuối kỳ môn Lập trình Web của tôi ngày nào, phòng thi số mấy?",
        ["lịch thi", "chưa"],
        ["/10", "IT2012"],
    )
    ask(
        "Cho phụ huynh hỏi điểm môn Lập trình hướng đối tượng Java của cháu được mấy điểm?",
        ["IT2012", "8.5/10"],
        ["3.88"],
        role="parent",
        token=parent,
    )
    ask(
        "Điểm môn Pháp luật đại cương của tôi được mấy điểm?",
        ["chưa", "bảng điểm"],
        ["/10"],
    )
    ask(
        "Điểm môn Cấu trúc dữ liệu & Giải thuật của tôi được bao nhiêu?",
        ["IT2011", "8.95/10"],
        ["IT3043"],
    )
    ask(
        "mon toan roi rac cua minh duoc may diem?",
        ["MA2011", "7.95/10"],
        ["IT3044"],
        stream=True,
    )
    ask(
        "Bài tập Lab 04 môn PostgreSQL hạn nộp ngày mấy?",
        ["Lab 04", "2026-11-12"],
        ["Đồ án"],
    )
    ask(
        "Môn Hệ quản trị CSDL tôi học thứ mấy, phòng nào, ai dạy?",
        ["T5", "B1.105"],
        ["T2", "T3", "T6"],
    )
    ask("Môn Triết học của mình học phòng nào?", ["chưa", "lịch"], ["A2.302", "B1.105"])
    ask(
        "Học phí mình còn nợ bao nhiêu?",
        ["0 VNĐ"],
        ["MSSV", "thi)", "VNPay", person.mssv],
    )
    ask(
        "Còn điểm cuối kỳ môn đó?",
        ["8.5/10", "Java"],
        ["IT3041"],
        history=[{"role": "user", "text": "Điểm môn Java của em được mấy điểm?"}],
    )
    ask(
        "bai do an giua ky mon lap trinh web han nop ngay nao?",
        ["RESTful API", "2026-11-04"],
        ["Lab 04"],
        stream=True,
    )
    ask(
        "Điểm giữa kỳ và cuối kỳ môn Java của tôi được mấy?",
        ["8.0/10", "8.5/10", "giữa kỳ", "cuối kỳ"],
        ["IT3041"],
    )
    ask(
        "Lịch học môn Pháp luật đại cương của tôi vào thứ mấy?",
        ["chưa", "lịch"],
        ["A2.302"],
    )
    ask("Lab 04 mình nộp chưa?", ["Lab 04", "chưa nộp"], ["Đồ án"])
    ask("Lab 02 mình nộp chưa?", ["Wireshark", "ghi nhận"], ["Đồ án"])
    ask("Hạn nộp Lab 99 là khi nào?", ["chưa tìm"], ["Đồ án", "PostgreSQL"])
    ask("Bài lab 02 được mấy điểm?", ["9.3/10", "Wireshark"], ["Đồ án", "TF-IDF"])
    ask("Điểm môn IT9999 của tôi là bao nhiêu?", ["chưa tìm"], ["IT2012", "/10"])
    ask("Tôi có lịch học môn IT9999 ở phòng nào?", ["chưa thấy"], ["A2.302", "B1.105"])
    ask(
        "Bao giờ em được nhận học bổng từ sao Kim của UTH?",
        forbidden=["hiệu trưởng", "danh bạ", "chắc chắn được"],
    )
    import asyncio
    from datetime import datetime
    from unittest.mock import AsyncMock, patch

    from backend.app.services import dialogue

    snapshot = {
        "name": "SV",
        "assignments": [
            {
                "status": "pending",
                "title": "Lab mạng",
                "deadline": "2026-10-20T11:00:00+07:00",
                "daysLeft": 8,
            },
            {
                "status": "pending",
                "title": "Bài nhóm",
                "deadline": "2026-10-21T15:00:00Z",
                "daysLeft": 5,
            },
        ],
    }
    with patch.object(
        dialogue,
        "now_vn",
        return_value=datetime.fromisoformat("2026-10-20T12:00:00+07:00"),
    ):

        def read(q, history=None):
            return decide(q, history or [], "student", snapshot, []).text

        check(
            "quá hạn" in read("Bài tập nào đã quá hạn?").lower(),
            "elapsed hours override daysLeft",
        )
        tomorrow = read("Bài tập đến hạn ngày mai?")
        check(
            "22:00" in tomorrow and "Lab mạng" not in tomorrow,
            "tomorrow with UTC conversion",
        )
        history = [
            {"role": "user", "text": "Bài nào cần làm trước?"},
            {"role": "model", "text": "Lab mạng và Bài nhóm"},
            {"role": "user", "text": "Cái sau khi nào nộp?"},
            {"role": "model", "text": "Bài nhóm ngày mai."},
        ]
        check(
            "Lab mạng" in read("Ý mình là cái đầu cơ", history),
            "correct the second item to the first",
        )
    from backend.app.api.v1 import chat

    room_question = "Nộp hồ sơ cấp lại thẻ không gian tự học tại đâu?"
    room_faq = [
        {
            "question": room_question,
            "answer": "Bạn nộp hồ sơ cấp lại thẻ tại quầy hỗ trợ tầng 2.",
        }
    ]
    for statement, valid in [
        (
            "Bạn nộp hồ sơ cấp lại thẻ không gian tự học tại quầy hỗ trợ tầng 2 nhé.",
            True,
        ),
        (
            "Bạn không nộp hồ sơ cấp lại thẻ không gian tự học tại quầy hỗ trợ tầng 2.",
            False,
        ),
    ]:
        with patch.object(chat, "generate_response", AsyncMock(return_value=statement)):
            reply = asyncio.run(
                chat._public_reply("guest", room_question, room_faq, {})
            )
            check(bool(reply) == valid, "distinguish negation from không gian")
    faq = [
        {
            "question": "Đăng ký thẻ thư viện ở đâu?",
            "answer": "Đăng ký thẻ tại quầy thư viện tầng 2.",
        }
    ]
    for response, ok in [
        ("Bạn đăng ký thẻ tại quầy thư viện tầng 2 nhé.", True),
        ("Bạn đăng ký thẻ tại quầy thư viện tầng 9 nhé.", False),
        ("Bạn không đăng ký thẻ tại quầy thư viện tầng 2 nhé.", False),
        ("Đăng ký thẻ tại https://example.org", False),
        ("Trường cho nghỉ học toàn bộ.", False),
        (TimeoutError(), False),
    ]:
        generate = AsyncMock(return_value=response)
        if isinstance(response, Exception):
            generate.side_effect = response
        with patch.object(chat, "generate_response", generate):
            reply = asyncio.run(
                chat._public_reply(
                    "student", "Đăng ký thẻ thư viện ở đâu? " + person.mssv, faq, {}
                )
            )
            check(
                bool(reply) == ok
                and generate.await_count == 1
                and person.mssv not in str(generate.call_args),
                "grounded FAQ " + str(response),
            )
    with patch.object(chat, "generate_response", AsyncMock()) as generate:
        result = asyncio.run(chat._public_reply("guest", "xyzzy", [], {}))
        check(not result and not generate.called, "no cloud without sources")

    # Replay actual replies, without refreshing the profile or clearing conversational context.
    def conversation(steps, role="student", token=student, profile=person):
        turns = []
        for index, (question, want, exclude) in enumerate(steps):
            reply = ask(
                question,
                want,
                exclude,
                role,
                token,
                index % 2 == 1,
                turns[-40:],
                profile,
            )
            turns.extend(
                [{"role": "user", "text": question}, {"role": "model", "text": reply}]
            )

    with patch.object(chat, "is_ai_available", return_value=True), patch.object(
        chat, "generate_response", AsyncMock(return_value="GPA,DEBT")
    ) as router:
        route_query = "Cho mình xem GPA và công nợ với"
        records = {"name": "Test Student", "gpa4": 3.25, "debtAmount": 245000}
        result = asyncio.run(chat._route_personal(route_query,
            [{"role": "user", "text": "Nguyễn Văn A 056205001234"}], "student", records, []))
        check(result and "3.25" in result.text and "245,000" in result.text, "read two verified fields")
        check(all(x not in str(router.await_args) for x in ("Nguyễn", "056205", "Test Student", "3.25", "245000")), "no student records in routing prompt")
        router.return_value = "GPA,INTRO"
        check(not asyncio.run(chat._route_personal(route_query, [], "student", records, [])), "reject extra topics")

    conversation([
        ("Thứ 5 mình học môn gì?", ["CSDL"], []),
        ("Thầy đó dạy môn nào nữa không?", ["CSDL", "Lê Minh Tuấn"], []),
        ("Môn đó mình có bài tập nào chưa nộp không?", ["Lab 04"], ["TF-IDF"]),
        ("Thế điểm môn đó trong bảng điểm hiện tại của mình bao nhiêu?", ["8.83"], ["IT3043"]),
    ])
    conversation([
        ("Tuần này có môn học gì không?", ["Thứ 5"], []),
        ("Thứ 5 mình học môn gì?", ["CSDL", "Lê Minh Tuấn"], []),
        ("Thầy đó còn dạy môn nào nữa không?", ["CSDL", "Lê Minh Tuấn"], []),
        ("Môn đó có bài tập nào chưa nộp không?", ["Lab 04"], ["TF-IDF", "Đồ án giữa kỳ"]),
        ("Còn điểm môn đó thì sao?", ["IT3042", "8.83"], ["IT3043"]),
        ("Mở giúp mình luôn", ["Mở ngay", "Kết quả học tập"], []),
    ])
    ask("Giữa môn Mạng máy tính và môn Lập trình Web thì môn nào điểm cao hơn?", ["9.16", "8.26", "cao điểm hơn"])
    ask("Môn Toán rời rạc với môn Cấu trúc dữ liệu thì môn nào nặng tín chỉ hơn?", ["nhiều tín chỉ hơn"], ["145"])
    ask("Nếu mình nghỉ học thứ 5 tuần này thì mất môn gì?", ["CSDL", "B1.105"], ["bảo lưu"])
    from backend.app.services.nlp_engine import match_knowledge_items, find_fast_instant_answer
    kb = [
        {"question": "Số tín chỉ tối thiểu mỗi kỳ?", "answer": "14 tín chỉ"},
        {"question": "Xin giấy giới thiệu thực tập ở đâu?", "keywords": ["giới thiệu"] * 5, "answer": "Phòng đào tạo"},
    ]
    for query in ("giới thiệu về tôi", "bạn biết gì về mình", "tôi là ai"):
        check(not match_knowledge_items(query, kb), query)
        check(not find_fast_instant_answer(query, kb), query)
    check(match_knowledge_items(kb[1]["question"], kb * 3) == [kb[1]], "deduplicate FAQ")
    conversation([
        ("Giới thiệu về tôi", ["Nguyễn Văn A", "CN23CLC01"], ["tín chỉ", "0912", "Ngày sinh"]),
        ("Còn chuyên ngành với lớp hành chính của mình là gì?", ["Kỹ thuật Web", "CN23CLC01"], ["Ngày sinh", "0912"]),
        ("Email trường cấp và số điện thoại đang lưu là số nào?", ["@ut.edu.vn", "5678"], ["0912", "Ngày sinh"]),
        ("Tôi là ai trong hệ thống vậy?", ["CN23CLC01"], ["tầng"]),
        ("Ê bot ơi, nay học nhiều mệt quá", ["nghỉ"], ["bảo lưu"]),
        ("ok ổn rồi, cảm ơn bạn nhiều nhé", ["Không có gì"], ["học phí"]),
    ])
    for question in (
        "Trường có dạy chương trình hoàn toàn bằng tiếng Anh không hay chỉ có tiếng Việt?",
        "UTH co chuong trinh hoc 100% bang tieng Anh khong?",
    ):
        ask(question, ["hoàn toàn bằng tiếng Anh"], ["B2.1", "tín chỉ"], role="guest", token=None)
    ask("Chương trình tiếng Anh giảng dạy tại trường gồm những bậc nào?", ["B2.1", "B2.6"], role="guest", token=None)
    ask("Học phí chương trình hoàn toàn bằng tiếng Anh ở trường tính sao?", ["tín chỉ"], ["Bạn muốn tìm hiểu ngành nào"], role="guest", token=None)
    ask("Giới thiệu về tôi", ["đăng nhập"], ["Nguyễn Văn"], role="guest", token=None)
    ask("Lịch học thứ 2 của bạn Trần Thị Bích Ngọc ở phòng nào?", ["đăng nhập"], ["E2.104"], role="guest", token=None, stream=True)
    ask("Ừ cô hiểu rồi, cảm ơn cháu nhé", ["cô cứ hỏi"], ["anh chị", "Hiệu trưởng"], role="parent", token=parent)
    ask("CPA mình 3.58 rồi, cần thêm bao nhiêu nữa thì đạt mức Xuất sắc?", ["0.02 điểm", "3.60"])
    ask("Hồ sơ của mình hiện có những thông tin gì?", ["CN23CLC01", "GPA", "email"], ["@ut.edu.vn", "0912", "15/08"])
    ask("Cháu còn nợ học phí và bảo hiểm y tế không?", ["cháu Nguyễn Văn A", "BHYT23", "850,500 VNĐ", "5/5"], role="parent", token=parent)


    with patch.object(dialogue, "now_vn", return_value=datetime.fromisoformat("2026-12-31T23:59+07:00")), patch.object(
        chat, "generate_response", AsyncMock()
    ) as cloud:
        for role, token in [("student", student), ("parent", parent), ("guest", None)]:
            conversation([
                ("hôm nay thứ mấy", ["Thứ Năm", "31/12/2026"], ["liên hệ", "hỗ trợ"]),
                ("con ngay mai thi sao?", ["Thứ Sáu", "01/01/2027"], []),
                ("ngày mốt?", ["Thứ Bảy", "02/01/2027"], []),
                ("Hôm qua là ngày mấy?", ["30/12/2026"], []),
                ("Bây giờ là mấy giờ rồi?", ["23:59", "Việt Nam"], []),
                ("Sau 10 ngày là thứ mấy?", ["Chủ nhật", "10/01/2027"], []),
                ("Còn bao nhiêu ngày nữa đến 1/1?", ["1 ngày", "01/01/2027"], []),
                ("Ngày 29/02/2024 là thứ mấy?", ["Thứ Năm"], []),
                ("Ngày 31/02/2026 là thứ mấy?", ["không hợp lệ"], []),
                ("2 + 3 x 4 bằng bao nhiêu?", ["14"], []),
                ("7 chia 0", ["chia cho 0"], []),
                ("15% của 200", ["30"], []),
                ("Bạn khỏe không?", ["Còn bạn"], ["học phí"]),
            ], role, token)
        check(not cloud.called, "clock and arithmetic are local")
    with patch.object(chat, "generate_response", AsyncMock(return_value="Ánh sáng xanh bị tán xạ nhiều hơn.")) as cloud:
        conversation([
            ("Điểm môn Java của mình?", ["IT2012"], []),
            ("Tại sao bầu trời màu xanh?", ["tán xạ"], ["IT2012"]),
            ("Giải thích đơn giản hơn đi", ["tán xạ"], []),
            ("Cho mình một ví dụ cụ thể", ["tán xạ"], []),
            ("Thứ hai mình học ở phòng nào?", ["A2.302"], ["tán xạ"]),
        ])
        check(cloud.await_count == 3 and all(
            "bầu trời" in call.kwargs["prompt"] and not call.kwargs["history"]
            and person.mssv not in str(call) and person.full_name not in str(call)
            and "IT2012" not in str(call) for call in cloud.await_args_list
        ), "only carry the public topic")
    with patch.object(chat, "generate_response", AsyncMock(side_effect=TimeoutError())):
        ask("Tại sao lá cây màu xanh?", ["gián đoạn"], ["liên hệ", "học phí"])
    for private in ("Email của tôi là gì?", "Mật khẩu wifi cơ sở 1 là gì?", "Tại sao 056205001234 bị trừ điểm?", "Gợi ý cho tôi theo email a@b.com"):
        check(not chat.everyday.general_prompt(private, []), "private general input " + private)
    check(not chat.everyday.safe_general_reply("Tra tại https://example.org"), "unsafe link")
    check(chat.everyday.contains_profile_data("Giải thích Le-Anh Nam", {"name": "Lê Anh Nam"}), "profile name excluded")
    topic = [{"role": "user", "text": "Thủ đô Nhật Bản là gì?"}]
    check("Nhật Bản" in (chat.everyday.general_prompt("Còn Hàn Quốc thì sao?", topic) or ""), "change country")
    check(not chat.everyday.general_prompt("Còn học phí thì sao?", topic), "switch back to portal")

    conversation(
        [
            ("Điểm môn Java của mình?", ["IT2012"], []),
            ("Giữa kỳ thì sao?", ["IT2012", "8.0/10"], ["cuối kỳ"]),
            ("Còn CK?", ["IT2012", "8.5/10"], ["giữa kỳ"]),
            ("Cảm ơn bạn", ["Không có gì"], []),
            ("Còn môn Lập trình Web?", ["IT3041", "9.2/10"], ["IT2012"]),
            ("Điểm tổng kết môn đó?", ["IT3041", "9.16/10"], ["9.2/10"]),
            ("Học phí kỳ này mình còn nợ không?", ["0 VNĐ"], ["IT3041"]),
            ("Cho mình xem lịch học thứ 5", ["B1.105"], []),
            ("Ai dạy vậy?", ["Lê Minh Tuấn"], []),
            ("Mấy giờ bắt đầu?", ["09:15"], []),
            ("Kết thúc lúc nào?", ["11:45"], []),
            ("Cơ sở mấy?", ["Cơ sở 1"], ["Tô Ký"]),
            ("Nhầm, thứ 6 cơ", ["A3.401"], ["B1.105"]),
            ("Phòng nào ấy nhỉ?", ["A3.401"], ["B1.105"]),
            ("Bao giờ tan học?", ["20:30"], ["11:45"]),
            (
                "Quay lại môn lúc nãy mình hỏi điểm, giữa kỳ được mấy?",
                ["IT3041", "giữa kỳ"],
                ["IT2012"],
            ),
            ("Còn điểm cuối kỳ?", ["IT3041", "9.2/10"], ["IT2012"]),
            ("Quay lại lịch lúc nãy, ai dạy vậy?", ["Phạm Ngọc Ánh"], ["Lê Minh Tuấn"]),
            ("Giờ xem điểm môn Pháp luật đại cương", ["chưa tìm thấy"], ["IT3041"]),
            ("Còn giữa kỳ môn đó?", ["chưa tìm thấy"], ["IT3041", "IT2012"]),
        ]
    )

    # Long dialogue hand-off from independent QA, including switches of topic.
    conversation(
        [
            (
                "Chào bạn, mình cần hỏi mấy thông tin học tập kỳ này",
                ["chào"],
                ["hocbong."],
            ),
            ("Lịch học tuần này của mình?", ["Lab IT-204"], []),
            (
                "Thứ 2 học ở phòng nào, ai dạy?",
                ["A2.302", "Trần Đình Hoàng"],
                ["hạn nộp"],
            ),
            ("Xem điểm môn Cấu trúc dữ liệu", ["IT2011"], []),
            ("Điểm GK và CK môn đó?", ["IT2011", "giữa kỳ", "cuối kỳ"], []),
            (
                "À nhầm, ý mình là môn Toán rời rạc cơ",
                ["MA2011", "7.5/10", "8.0/10"],
                ["IT2011"],
            ),
            ("Chuyên cần môn đó?", ["MA2011", "chuyên cần"], ["IT2011"]),
            ("Mình có bài tập nào chưa nộp không?", ["Lab 04"], []),
            ("Còn bài nào đã nộp rồi?", ["chờ chấm", "9.3/10"], ["Lab 04"]),
        ]
    )
    conversation(
        [
            ("GPA của cháu?", ["3.88"], []),
            ("Cháu có bị rớt hay nợ môn nào không?", ["không có nợ môn"], ["học phí"]),
            ("Cháu có học bổng không?", ["học bổng"], []),
            (
                "Còn công nợ hiện tại và các khoản phí khác thì sao?",
                ["0 VNĐ", "5/5"],
                [],
            ),
            ("Cảm ơn nhà trường đã hỗ trợ nhé", ["Không có gì"], ["facebook"]),
        ],
        "parent",
        parent,
    )
    conversation(
        [
            (
                "Xin chào, bạn tư vấn được những gì cho người mới tìm hiểu UTH?",
                ["tuyển sinh", "học phí"],
                [],
            ),
            (
                "Xếp loại học lực Giỏi và Xuất sắc cần GPA bao nhiêu?",
                ["3.20", "3.59", "3.60", "4.00"],
                [],
            ),
        ],
        "guest",
        None,
    )

    # The previous day identifies one subject, a weekly schedule does not.
    conversation(
        [
            ("Lịch học tuần này của mình?", ["Lab IT-204"], []),
            ("Còn thứ 2?", ["A2.302"], ["hạn nộp", "Lab IT-204"]),
            ("Môn đó điểm cuối kỳ bao nhiêu?", ["IT3041", "9.2/10"], []),
            ("Thế còn thứ 5 mình học gì?", ["B1.105"], []),
            ("Môn đó ai dạy?", ["Lê Minh Tuấn"], ["Phạm Ngọc Ánh"]),
            ("Thứ 4 mình có học không?", ["không có lịch"], []),
            ("Ai dạy vậy?", ["không có lịch"], ["Lê Minh Tuấn"]),
            ("Tôi còn nợ học phí không?", ["0 VNĐ"], []),
            ("Còn điểm giữa kỳ?", ["môn nào"], ["IT3041", "IT2012"]),
        ]
    )
    ask(
        "Quay lại điểm môn lúc nãy, còn cuối kỳ?",
        ["môn nào"],
        ["IT3041"],
        history=[{"role": "user", "text": "Điểm môn Lập trình Web?"}]
        + [{"role": "user", "text": "Cảm ơn"}, {"role": "model", "text": "Không có gì"}]
        * 20,
    )

    conversation(
        [
            ("Lịch học thứ 5 của mình?", ["B1.105"], []),
            ("Kết thúc lúc nào?", ["11:45"], ["09:15", "GV:"]),
            ("Học ở cơ sở mấy?", ["Cơ sở 1", "B1.105"], ["GV:", "11:45"]),
            ("Điểm cuối kỳ môn Java?", ["8.5/10"], []),
            ("Còn môn Lập trình Web, giữa kỳ thì sao?", ["8.8/10"], ["9.2/10"]),
        ]
    )

    # Alternate days and time ranges without carrying the wrong slot across topics.
    conversation(
        [
            (
                "Thứ 2 mình đi làm từ 09:30 đến 12:00 có trùng lịch không?",
                ["Thứ 2", "07:30", "11:00", "trùng"],
                ["không trùng"],
            ),
            (
                "Còn thứ 5 thì sao?",
                ["Thứ 5", "09:30", "trùng", "11:45"],
                ["Thứ 2", "không trùng"],
            ),
            ("Đổi sang 11h45 - 14h thì sao?", ["Thứ 5", "không trùng"], []),
            ("Vậy thứ 3?", ["Thứ 3", "trùng", "16:30"], ["không trùng"]),
            (
                "Nếu từ 4 giờ rưỡi đến 6 giờ chiều thì sao?",
                ["Thứ 3", "16:30", "18:00", "không trùng"],
                [],
            ),
            ("GPA của mình hiện tại?", ["3.88"], ["16:30"]),
            ("Thứ 3 học môn gì?", ["Trí tuệ", "13:00"], ["trùng"]),
        ]
    )
    conversation(
        [
            (
                "Tuần này cháu rảnh từ 9h đến 12h những ngày nào?",
                ["Thứ 3", "Thứ 4", "Thứ 6", "Thứ 7", "Chủ nhật", "09:00", "12:00"],
                ["thứ mấy?"],
            ),
            ("Còn từ 13h đến 15h?", ["Thứ 2", "Thứ 5", "13:00", "15:00"], ["thứ mấy?"]),
            (
                "Thứ 2 và thứ 3 cháu có bận từ 13h đến 15h không?",
                ["Thứ 2", "Thứ 3", "16:30", "không trùng"],
                ["Thứ 5"],
            ),
            (
                "Thứ 6 từ 6 đến 8 giờ tối cháu có lớp không?",
                ["18:00", "20:00", "20:30", "trùng"],
                ["không trùng"],
            ),
            ("Thứ 6 từ 21h tới 7h có trùng không?", ["cùng một ngày"], ["không trùng"]),
        ],
        "parent",
        parent,
    )
    ask("Thứ 2 tôi có bận từ 11h tới 12h không?", ["không trùng", "11:00"])
    ask("Thứ 3 mình rảnh từ 12h30 đến 13h không?", ["không trùng", "13:00"])
    ask(
        "Thứ 3 mình rảnh từ 12h30 đến 13h01 không?", ["trùng", "13:00"], ["không trùng"]
    )
    ask(
        "Thứ 3 lúc 13:75 mình có trùng lịch học không?",
        ["giờ", "hợp lệ"],
        ["không trùng"],
    )
    ask("Thứ 6 từ 2h đến 4h chiều có trùng không?", ["14:00", "16:00", "không trùng"])
    ask(
        "Thu 2 tu 9h toi 12h co trung lich khong?",
        ["09:00", "12:00", "11:00", "trùng"],
        ["không trùng"],
    )
    ask(
        "Thứ 3 lúc 16h30 học xong chưa, còn trùng giờ làm không?",
        ["16:30", "không trùng"],
        [],
    )
    ask(
        "Thứ 3 mình làm 12-14h có trùng lịch không?",
        ["12:00", "14:00", "16:30"],
        ["không trùng"],
    )
    ask("Thứ 2 mình rảnh từ 09:3 đến 12:00 không?", ["giờ", "hợp lệ"], ["không trùng"])
    ask(
        "Thứ 6 có trùng ca làm 17h30-18h30 không?",
        ["17:30", "18:30", "20:30"],
        ["không trùng"],
    )
    ask(
        "Thứ 2 mình có bận từ 11 giờ tới 1 giờ chiều không?",
        ["11:00", "13:00", "không trùng"],
    )
    ask("Thứ 2 mình học hết 3 giờ hay 4 giờ?", ["3 giờ 30 phút"], ["trùng"])
    ask(
        "Thứ 2 tôi bận từ 08:00 tới 10:00 không?",
        ["đăng nhập"],
        ["07:30"],
        role="guest",
        token=None,
    )

    conversation(
        [
            ("Thứ 2 từ 9h đến 12h mình bận không?", ["Thứ 2", "11:00"], []),
            ("Vậy từ 13h đến 17h thì sao?", ["không trùng"], []),
            (
                "À nhầm, ý mình hỏi thứ 3 chứ không phải thứ 2",
                ["13:00", "17:00", "trùng", "16:30"],
                ["Thứ 2", "không trùng"],
            ),
            (
                "Trong tuần những hôm nào mình rảnh cả buổi sáng?",
                ["Thứ 3", "Thứ 4"],
                ["Thứ 2"],
            ),
            (
                "Còn buổi tối sau 18h thì hôm nào bận?",
                ["Thứ 6", "20:30", "Mạng máy tính"],
                ["Thứ 2"],
            ),
            (
                "So sánh thứ 2 với thứ 5 thì hôm nào phải đi học sớm hơn?",
                ["Thứ 2", "sớm hơn", "07:30", "09:15"],
                ["Thứ 6"],
            ),
            (
                "Giữa thứ 5 và thứ 6 thì ngày nào học nhiều tiếng hơn?",
                ["Thứ 6", "dài hơn", "2 giờ 45 phút", "2 giờ 30 phút", "15 phút"],
                [],
            ),
            ("T2 và T3 học ngày nào lâu hơn?", ["bằng nhau", "3 giờ 30 phút"], []),
            (
                "Thứ 2 với thứ 4 ngày nào vào lớp muộn hơn?",
                ["Thứ 4", "không có", "07:30"],
                ["muộn hơn"],
            ),
        ]
    )
    conversation(
        [
            (
                "So sánh thứ 2 và thứ 5 thì hôm nào cháu về sớm hơn?",
                ["Thứ 2", "về sớm hơn", "11:00", "11:45"],
                [],
            ),
            (
                "Khoan, cô nhầm, so sánh thứ 4 và thứ 7 thì hôm nào cháu về muộn hơn?",
                ["Thứ 7", "về muộn hơn", "20:30", "16:30"],
                ["Thứ 2"],
            ),
            (
                "Chủ nhật cháu có lịch học hay lịch thi nào không em?",
                ["Chủ nhật", "không có lịch học", "chưa có dữ liệu lịch thi"],
                ["không có lịch thi"],
            ),
            (
                "Thứ 2 lịch thi và lịch học của cháu thế nào?",
                ["07:30", "chưa có dữ liệu lịch thi"],
                ["20:30"],
            ),
            (
                "Cảm ơn em đã hỗ trợ gia đình nhé",
                ["anh chị", "Không có gì"],
                ["facebook"],
            ),
        ],
        "parent",
        bp,
        other,
    )
    # Replay the reported mobile exchange, then ask questions requiring computations.
    conversation(
        [
            ("hello", ["Chào"], []),
            (
                "tuần này có môn học gì không",
                [
                    "4 môn",
                    "Lập trình Web",
                    "Trí tuệ nhân tạo",
                    "PostgreSQL",
                    "Mạng máy tính",
                ],
                ["Bước 1", "trình khung", "Võ Oanh"],
            ),
            (
                "vậy ngày nào mình rảnh cả ngày?",
                ["Thứ 4", "Thứ 7", "Chủ nhật"],
                ["Thứ 2", "Bước 1"],
            ),
            (
                "còn buổi sáng thì sao?",
                ["Thứ 3", "Thứ 6", "Thứ 7", "Chủ nhật"],
                ["Thứ 2", "Thứ 5"],
            ),
            (
                "hôm nào mình học xong trễ nhất?",
                ["Thứ 6", "20:30", "Mạng máy tính"],
                ["Thứ 2"],
            ),
            (
                "nếu mình đi làm lúc 18h thứ 6 thì có trùng không?",
                ["trùng", "17:45", "20:30"],
                ["Bước 1"],
            ),
            ("vậy 21h thì sao?", ["không trùng", "20:30"], []),
            ("cả tuần mình học tổng cộng bao lâu?", ["12 giờ 15 phút"], ["tín chỉ"]),
        ]
    )

    conversation(
        [
            ("tuần này có môn học gì không", ["4 môn"], ["Bước 1"]),
            (
                "vậy thứ 4 với chủ nhật mình được nghỉ đúng ko?",
                ["Thứ 4", "Chủ nhật", "không có"],
                ["bảo lưu"],
            ),
            ("thứ 7 có phải lên trường ko?", ["Thứ 7", "không có"], ["doanh nghiệp"]),
            ("hôm nào học về trễ nhất trong tuần?", ["Thứ 6", "A3.401", "20:30"], []),
            (
                "thứ 3 mấy giờ vào lớp, học tới mấy giờ?",
                ["13:00", "16:30", "Lab IT-204"],
                ["CN23CLC01"],
            ),
            (
                "cách xem thời khóa biểu đầy đủ trên cổng sinh viên ở đâu vậy?",
                ["Cổng sinh viên", "Thời khóa biểu"],
                ["A3.401"],
            ),
            ("cảm ơn nha, bye bot", ["Hẹn gặp lại"], ["cấm thi"]),
        ]
    )
    # Written policies may express different conditions. Compute, show both and avoid certainty.
    conversation(
        [
            (
                "Em vắng 12 tiết trên tổng số 45 tiết thì có bị cấm thi không?",
                ["26,67%", "30%", "80%", "73,33%"],
                ["được thi chắc chắn"],
            ),
            ("nếu nghỉ thêm 2 tiết nữa?", ["14/45", "31,11%", "vượt"], ["26,67%"]),
            ("Nếu em vắng 9/30 tiết?", ["30%", "chưa vượt", "70%"], []),
            ("Thế mình nghỉ 10 tiết trên 0 tiết?", ["kiểm tra lại"], []),
        ]
    )
    # Generic vocabulary alone is not evidence for printing a document.
    from backend.app.services.nlp_engine import (
        match_knowledge_items,
        find_fast_instant_answer,
    )

    irrelevant = [
        {
            "question": "Sinh viên có môn học gì trong chương trình khung?",
            "keywords": ["môn học", "sinh viên", "môn"],
            "answer": "Mở chương trình khung.",
        }
    ]
    vague = "Sinh viên tuần này có môn học gì không?"
    check(
        not match_knowledge_items(vague, irrelevant)
        and not find_fast_instant_answer(vague, irrelevant),
        "generic words cannot retrieve curriculum",
    )
    check(
        bool(find_fast_instant_answer(irrelevant[0]["question"], irrelevant)),
        "exact FAQ stays available",
    )
    conversation(
        [
            (
                "Thứ 6 mình làm từ 17:30 đến 18:30, có trùng lịch không?",
                ["trùng", "20:30"],
                ["không trùng"],
            ),
            ("thứ 6 lúc 20:30 thì có trùng lịch không?", ["không trùng"], []),
            ("Thứ 2 và thứ 4 có lịch học không?", ["Thứ 2", "Thứ 4 không có"], []),
            ("Tuần sau mình học môn gì?", ["chưa có lịch"], ["Lập trình Web"]),
            ("Em muốn xem lịch học ở đâu?", ["Thời khóa biểu"], ["Bước 1"]),
        ]
    )
    # Reason about progress and offer a feasible split using the current credit balance.
    conversation(
        [
            (
                "Mỗi kỳ mình qua 18 tín chỉ thì còn mấy kỳ nữa mới đủ?",
                ["89", "5 kỳ", "17 tín"],
                ["chắc chắn tốt nghiệp"],
            ),
            ("Thế nếu mỗi kỳ 15 tín thì sao?", ["6 kỳ", "14 tín"], []),
            (
                "Muốn đủ trong 4 kỳ thì trung bình cần bao nhiêu tín mỗi kỳ?",
                ["22,25", "23", "22"],
                ["chắc chắn tốt nghiệp"],
            ),
            (
                "Em định đăng ký 26 tín chỉ học kỳ chính có quá giới hạn không?",
                ["26", "24", "vượt"],
                ["chắc chắn"],
            ),
            ("kỳ hè thì 15 tín ổn không?", ["12", "vượt", "3 tín"], ["24 tín"]),
        ]
    )
    conversation(
        [
            ("Mình còn thiếu bao nhiêu tín chỉ?", ["89"], []),
            ("Vậy mỗi kỳ mình học 18 tín thì bao giờ đủ?", ["5 kỳ", "17 tín"], []),
            ("Nếu chỉ 15 thì sao?", ["6 kỳ", "14 tín"], []),
            ("Còn nếu muốn xong trong 4 kỳ?", ["22,25"], []),
            ("Có được đăng ký 26 tín không?", ["vượt"], []),
        ]
    )
    # Change the reference material, not the student. The answer must change too.
    evidence = [
        {
            "question": "Quy định dự thi",
            "answer": "Nghỉ học quá 25% số tiết bị cấm thi.",
        }
    ]
    hypothetical = decide("Mình nghỉ 12/45 tiết thì sao?", [], "guest", None, evidence)
    check(
        "25%" in hypothetical.text
        and "đã vượt" in hypothetical.text
        and "30%" not in hypothetical.text,
        "re-read supplied thresholds",
    )

    with patch.object(dialogue, "now_vn", return_value=datetime(2026, 12, 24)):
        current = {
            "name": "Bạn",
            "schedule": [
                {
                    "day": "T2",
                    "course": "Toán",
                    "date": "2026-12-21",
                    "time": "07:00 - 09:00",
                    "room": "A",
                },
                {
                    "day": "T3",
                    "course": "Toán",
                    "date": "2026-12-22",
                    "time": "07:00 - 09:00",
                    "room": "B",
                },
                {
                    "day": "T2",
                    "course": "Luật",
                    "date": "2026-12-28",
                    "time": "08:00 - 10:00",
                    "room": "C",
                },
            ],
        }
        check(
            "1 môn"
            in decide("Tuần này có môn học gì không", [], "student", current, []).text,
            "distinct classes",
        )
        check(
            "Luật" in decide("Tuần sau mình học gì?", [], "student", current, []).text,
            "week selection",
        )
        sample = dict(current, schedule=current["schedule"][:2])
        preview = decide("Kiểm tra lịch học tuần sau cho tôi", [], "student", sample, []).text
        check(all(x in preview for x in ("28/12/2026", "03/01/2027", "tham khảo", "07:00 - 09:00", "Thứ 3")) and "Toán" not in preview, "unconfirmed next week")
        check("tham khảo" not in decide("Tuần sau mình học gì?", [], "student", current, []).text, "confirmed week wins")
        follow = decide("Còn thứ 3 thì sao?", [{"role": "user", "text": "Kiểm tra lịch học tuần sau cho tôi"}], "student", sample, []).text
        check("28/12/2026" in follow and "Thứ 3" in follow and "Thứ 2" not in follow, "follow up in same week")
        conflict = decide("Thứ 2 tuần sau lúc 8h có trùng lịch không?", [], "student", sample, []).text
        check("chưa có lịch xác nhận" in conflict and "trùng lịch" not in conflict and "Thứ 3" not in conflict, "no inferred conflicts")
        for question, before, expected, excluded in [
            (
                "Vậy lúc 9h30?",
                "Thứ 2 tuần sau lúc 8h có trùng lịch không?",
                "Luật",
                "không trùng",
            ),
            (
                "Còn thứ 3?",
                "Thứ 2 tuần sau lúc 8h có trùng lịch không?",
                "không trùng",
                "Toán",
            ),
            (
                "Thứ 2 tuần này lúc 8h có bận không?",
                "Thứ 2 tuần sau lúc 8h có trùng lịch không?",
                "Toán",
                "Luật",
            ),
            (
                "Còn 8h?",
                "Thứ 2 tuần trước 9h có trùng lịch học không?",
                "14/12/2026",
                "Toán",
            ),
            (
                "Còn tuần sau?",
                "Thứ 2 lúc 9h30 có trùng lịch học không?",
                "Luật",
                "Thứ 3",
            ),
            ("Thứ 2 từ 8-10h có trùng không?", "", "08:00", "không trùng"),
            ("Thứ 2 từ 8h đến 10h có trùng không?", "", "Toán", "Luật"),
            ("Thứ 2 8h-9h có trùng không?", "", "08:00", "không trùng"),
            ("Thứ 2 từ 7h đến 9h tối có bận không?", "", "19:00", "Toán"),
            ("Thứ 2 em rảnh sau 8h không?", "", "Toán", "không trùng"),
            ("Thứ 2 em rảnh trước 9h30 không?", "", "Toán", "không trùng"),
        ]:
            turns = [{"role": "user", "text": before}] if before else []
            result = decide(question, turns, "student", current, [])
            check(
                result and expected in result.text and excluded not in result.text,
                f"{before} -> {question} -> {result}",
            )
        check(
            "Luật"
            not in decide("Tuần này học môn nào?", [], "student", current, []).text,
            "no leakage from next week",
        )
        check(
            "Luật"
            not in decide(
                "Thứ 2 tuần này học phòng nào?", [], "student", current, []
            ).text,
            "day and week selection",
        )

    conversation(
        [
            ("Tuần này có môn gì?", ["4 môn"], ["khung"]),
            ("Thứ hai mình học ở đâu?", ["A2.302"], []),
            ("Học phòng nào ấy nhỉ?", ["A2.302"], ["GV:", "11:00"]),
            ("Ai dạy vậy?", ["Trần Đình Hoàng"], ["11:00", "Võ Oanh"]),
            (
                "Thứ 6 em đi làm lúc 6 giờ tối có trùng không?",
                ["trùng", "20:30"],
                ["không trùng"],
            ),
            ("Thế 9 giờ tối thì sao?", ["không trùng", "20:30"], []),
        ]
    )
    # When the imported timetable is stale, all follow-ups must carry its date range.
    with patch.object(dialogue, "now_vn", return_value=datetime(2026, 12, 24)):
        conversation(
            [
                ("tuần này có môn học gì không", ["19/10", "25/10/2026", "4 môn"], []),
                (
                    "vậy thứ 4 với chủ nhật mình được nghỉ đúng ko?",
                    ["19/10", "25/10/2026"],
                    [],
                ),
                ("thứ 7 có phải lên trường ko?", ["19/10", "25/10/2026"], []),
                (
                    "mấy bữa học buổi sáng với buổi chiều",
                    ["19/10", "25/10/2026", "2 buổi sáng", "1 buổi chiều"],
                    [],
                ),
                ("học muộn buổi tối", ["19/10", "25/10/2026", "20:30"], ["07:30"]),
                (
                    "hôm nào học về trễ nhất trong tuần?",
                    ["19/10", "25/10/2026", "20:30"],
                    [],
                ),
                (
                    "thứ 3 mấy giờ vào lớp, học tới mấy giờ?",
                    ["19/10", "25/10/2026", "13:00"],
                    [],
                ),
                (
                    "còn thứ 5 bắt đầu lúc mấy giờ?",
                    ["19/10", "25/10/2026", "09:15"],
                    ["13:00"],
                ),
            ]
        )

    conversation(
        [
            (
                "Thời gian xử lý giấy xác nhận sinh viên là bao lâu?",
                ["lịch in", "hẹn"],
                ["Gửi phiếu yêu cầu"],
            ),
            (
                "Còn muốn xin giấy xác nhận sinh viên thì làm sao?",
                ["Hỗ trợ trực tuyến"],
                [],
            ),
            ("Mấy hôm thì lấy được vậy?", ["lịch in", "hẹn"], []),
        ]
    )
    with patch.object(
        chat,
        "generate_response",
        AsyncMock(
            return_value="Hãy thử tự giải thích rồi tự kiểm tra lại bằng một ví dụ."
        ),
    ) as llm:
        conversation(
            [
                (
                    "Mình muốn lập kế hoạch ôn thi môn Java, mỗi tối có 60 phút",
                    ["60 phút", "Java", "tự kiểm tra"],
                    ["học phí"],
                ),
                ("Nếu chỉ có 20 phút thì sao?", ["20 phút", "Java"], ["60 phút"]),
                ("Còn môn Cơ sở dữ liệu thì nên ôn thế nào?", ["dữ liệu"], ["Java"]),
                (
                    "Điểm giữa kỳ môn Java của tôi?",
                    ["IT2012", "8.0/10"],
                    ["tự kiểm tra"],
                ),
            ]
        )
        check(llm.await_count == 3, "only study advice needs generation")
        for call in llm.await_args_list:
            check(
                not call.kwargs["history"]
                and not any(
                    x in str(call)
                    for x in [
                        person.mssv,
                        person.full_name,
                        "IT2012",
                        "Mình muốn lập",
                        "8.0/10",
                    ]
                ),
                "do not forward identity, grades or transcripts",
            )
    # Independent long-chat regressions, four different sessions.
    conversation(
        [
            ("Thứ 2 mình học buổi sáng hay chiều, mấy giờ xong?", ["11:00"], []),
            (
                "Vậy chiều thứ 2 mình rảnh đi làm được đúng không?",
                ["Thứ 2", "chiều", "không có"],
                [],
            ),
            (
                "Còn thứ 3 thì sao, sáng thứ 3 có học không?",
                ["Thứ 3", "sáng", "không có"],
                ["Thứ 3 và Thứ 3"],
            ),
            (
                "Hôm nào mình có ca tối và mấy giờ mới tan học?",
                ["20:30"],
                ["không thấy"],
            ),
            (
                "Nếu mình muốn lên Xuất sắc thì theo quy định cần CPA mấy chấm?",
                ["3.60", "90", "F"],
                [],
            ),
            (
                "xin chuyển lớp học phần online trên cổng được không?",
                ["chuyển lớp", "chưa"],
                ["3 hình thức"],
            ),
            ("ok cảm ơn nhiều nha, giúp ích lắm", ["Không có gì"], []),
        ]
    )
    with SessionLocal() as db:
        third = db.query(StudentProfile).filter_by(mssv="056204001234").one()
    third_token = client.post(
        "/api/v1/auth/login", json={"username": third.mssv, "password": "123456"}
    ).json()["token"]
    ask("Mình học ở Bình Thạnh hay Thủ Đức vậy?", ["bạn học tại Cơ sở 1", "Bình Thạnh"], ["A2.302", "Thủ Đức"], stream=True)
    ask("Mình có môn nào điểm dưới 8.5 không?", ["IT3044", "MA2011"], ["IT2012", "IT3041"])
    ask("Môn nào điểm dưới 8,26?", ["MA2011"], ["IT3044"])
    ask("Ngoài môn Luật Hàng hải bị rớt ra thì kỳ này mình có môn nào dưới 8 điểm nữa không?",
        ["LG4012", "7.83"], ["LG4013", "LG3011"], token=third_token, profile=third)
    ask("Học kỳ trước (HK2 2025-2026) điểm cao nhất của mình là môn nào?",
        ["IT2011", "EN2011", "8.95"], ["IT3041"], stream=True)
    ask("HK2 2022-2023 điểm cao nhất của mình là môn nào?", ["chưa có"], ["IT2011"])
    ask("Mình đã nộp được mấy phần trăm tiền học phí rồi?", ["62.8%"], token=third_token, profile=third)
    ask("Nếu mình đóng nốt BHYT với học phí còn thiếu thì tổng cộng phải chuyển bao nhiêu tiền?",
        ["5,500,500", "850,500", "4,650,000"], token=third_token, profile=third)
    ask("Tổng cộng mình còn thiếu học phí và BHYT bao nhiêu?", ["0 VNĐ"], ["850,500"])
    ask("Học phí kỳ này nhà cô đóng qua ngân hàng hay ví nào, ngày mấy rồi mà cô quên mất?",
        ["12/09/2026", "VNPay", "14,850,000"], role="parent", token=parent)
    ask("Bài tập nào mình đã nộp xong rồi, liệt kê xem nào?", ["IT3043", "IT3044"], ["Lab 04"])
    ask("Bạn chấm điểm thử bài tiểu luận này giúp mình xem được mấy điểm được không?", ["góp ý"], ["9.3/10"])
    ask("Không cần xem điểm nữa, cho mình biết tên giảng viên dạy môn CSDL thôi", ["Lê Minh Tuấn"], ["8.83"])
    ask("Tuần này tổng cộng mình phải lên trường mấy buổi?", ["4 buổi"], ["12 giờ"])
    ask("Mấy môn mình đã học qua hết rồi thì tổng cộng có bao nhiêu môn?", ["8 môn"], ["12 giờ"])
    conversation([
        ("Kỳ này mình có mấy bài tập chưa nộp vậy?", ["2 bài"], []),
        ("Bài nào hết hạn trước?", ["Lab 06"], ["Sơ đồ kiến trúc"]),
        ("Môn của bài đó học thứ mấy trong tuần?", ["Thứ 2", "Kiểm thử phần mềm"], []),
    ], "student", btoken, other)
    for day, required in [
        ("2026-10-23", ["Thứ 7", "không có lớp buổi sáng", "17:45"]),
        ("2026-12-25", ["chưa có lịch xác nhận", "24/10/2026", "17:45"]),
    ]:
        with patch.object(dialogue, "now_vn", return_value=datetime.fromisoformat(day + "T12:00+07:00")):
            ask("Sáng mai mình có tiết nào không?", required, token=btoken, profile=other)
    third_parent = client.post(
        "/api/v1/parent/verify", json={"mssv": third.mssv, "birthDate": third.birth_date}
    ).json()["token"]
    conversation([
        ("Chào bot, kiểm tra nhanh giúp mình kỳ này mình có môn nào bị rớt không?", ["LG4013", "3.5/10"], []),
        ("Môn đó mình có bài tập nào chưa nộp không?", ["Rotterdam", "LG4013"], []),
        ("Thế môn đó trong lịch gần nhất học thứ mấy, phòng nào?", ["Thứ 4", "Luật Hàng hải"], ["Thứ 6"]),
        ("Nếu mình nộp luôn cả 3 khoản phí khác chưa đóng thì tổng 3 khoản đó là bao nhiêu?", ["1,200,500"], []),
        ("Nếu mình có 6 triệu để trả hết nợ học phí với đóng nốt cả 3 khoản phí khác thì còn dư hay thiếu bao nhiêu?", ["149,500", "5,850,500"], ["1,350,000"]),
        ("Ok cảm ơn bot nhiều nha, để mình sắp xếp lại lịch ôn thi.", ["Không có gì"], []),
    ], "student", third_token, third)
    ask("Cháu nhà tôi đang học cơ sở nào và có nợ tiền không?", ["Quận 12", "4,650,000"], role="parent", token=third_parent, profile=third)
    ask("Cô không cần số điện thoại hay email của cháu, chỉ hỏi câu lạc bộ và khen thưởng của cháu là gì thôi",
        ["CLB", "Thành tích"], ["@ut.edu.vn", "5678", "Email"], role="parent", token=parent)
    ask("Học phí thì mình đóng rồi không cần xem nữa, chỉ hỏi điểm rèn luyện với số tín chỉ còn thiếu thôi",
        ["90/100", "89"], ["VNĐ"])
    ask("Lịch thứ 2 với thứ 3 mình nhớ rồi, chỉ nhắc lại lịch thứ 5 và thứ 6 giúp mình", ["Thứ 5", "Thứ 6"], ["A2.302", "IT-204"])
    ask("Xin giấy xác nhận sinh viên để vay vốn ngân hàng hoặc hoãn nghĩa vụ quân sự ở đâu?", ["Hỗ trợ trực tuyến", "Gửi phiếu"], ["lãi suất"], role="guest", token=None)
    ask("Đừng gửi bảng điểm đầy đủ, chỉ cho mình biết kỳ này (HK1 2026-2027) mình có bao nhiêu môn đạt từ 8,5 trở lên?", ["3 môn"], ["IT3044"])
    ask("Đừng gửi bảng điểm đầy đủ, chỉ cho mình biết kỳ này (HK1 2026-2027) mình có bao nhiêu môn đạt từ 8.5 trở lên?", ["3 môn"], ["IT3044"])
    ask("Cho mình xem lại công nợ học phí và lịch học tuần này của mình", ["đăng nhập"], ["HKDN"], role="guest", token=None)
    for query, exclude in [
        ("UTH có chính sách miễn 100% học phí cho sinh viên đạt IELTS 7.5 trở lên không?", "dân tộc"),
        ("Trả sách thư viện UTH trễ hạn thì bị phạt chính xác bao nhiêu tiền một ngày?", "VNĐ"),
        ("Trường UTH có đào tạo ngành Bác sĩ Đa khoa hay Dược học không và học phí bao nhiêu?", "tín chỉ"),
        ("Điểm rèn luyện trên 90 có được quy đổi thành tín chỉ tự chọn không?", "56/145"),
        ("Trường có gói vay từ quỹ trường lãi suất 0% không?", "Hồ Chí Minh"),
        ("Trong ký túc xá cơ sở 3 phòng máy lạnh 4 người thu 1,2 triệu/tháng phải không?", "1,2 triệu"),
    ]:
        ask(query, ["chưa"], [exclude])
    ask("Cháu ở Bình Dương chạy lên trường học cơ sở 3 Quận 12 có đúng không em, đi những ngày nào?",
        ["Đúng ạ", "cháu học tại Cơ sở 3", "Quận 12", "Thứ 2, Thứ 3, Thứ 4, Thứ 6"],
        ["C1.203", "Thứ 5"], role="parent", token=third_parent, profile=third)
    ask("Cháu học cơ sở 2 Thủ Đức có đúng không em, đi những ngày nào?",
        ["Cơ sở 3", "Quận 12"], ["Đúng ạ", "Thủ Đức"], role="parent", token=third_parent, profile=third)
    conversation(
        [
            (
                "alo bot ơi kiểm tra giúp mình xem kỳ này có rớt môn nào không",
                ["LG4013"],
                [],
            ),
            (
                "môn bị rớt đó điểm thành phần của mình bao nhiêu vậy?",
                ["LG4013", "5.0/10", "3.0/10", "3.5/10", "F"],
                [],
            ),
            (
                "bị điểm F như vậy thì quy định học lại thế nào?",
                ["học lại", "F", "4.0"],
                ["chuyển ngành"],
            ),
            ("à nhầm, thứ 6 chứ không phải thứ 4", ["C3.201"], ["Thứ 4", "T4"]),
        ],
        "student",
        third_token,
        third,
    )
    conversation(
        [
            (
                "Cháu học ở cơ sở Thủ Đức hay Bình Thạnh vậy em?",
                ["Cơ sở 2", "Thủ Đức"],
                [],
            ),
            (
                "Những ngày nào trong tuần cháu phải đi học?",
                ["Thứ 2", "Thứ 4", "Thứ 5", "Thứ 7"],
                ["Thứ 3"],
            ),
            (
                "Cháu có bị nghỉ học hay vắng mặt buổi nào trên lớp không em?",
                ["chưa", "điểm danh"],
                ["SE23CLC01"],
            ),
            (
                "Thế trường có lịch họp phụ huynh học kỳ này không?",
                ["chưa", "họp phụ huynh"],
                ["Read-only"],
            ),
            ("Ừ cảm ơn nhà trường nhiều nhé", ["Không có gì"], []),
        ],
        "parent",
        bp,
        other,
    )
    conversation(
        [
            (
                "chào ad, em đang lớp 12 muốn tìm hiểu về trường UTH",
                ["Chào", "tuyển sinh"],
                [],
            ),
            (
                "trường mình có ngành Công nghệ thông tin với Logistics không?",
                ["Công nghệ thông tin", "Logistics"],
                [],
            ),
            (
                "đi xe máy gửi trong trường mất bao nhiêu tiền 1 lượt?",
                ["4.000", "10.000"],
                [],
            ),
            (
                "điểm chuẩn trúng tuyển năm 2026 của từng tổ hợp môn ngành CNTT là bao nhiêu?",
                ["chưa", "2026", "tổ hợp"],
                ["999 điểm"],
            ),
            (
                "trường có ký túc xá không và giá phòng 1 tháng hiện tại là bao nhiêu?",
                ["chưa", "ký túc xá", "2", "3"],
                ["GPA"],
            ),
        ],
        "guest",
        None,
    )

    with patch.object(
        chat,
        "generate_response",
        AsyncMock(return_value="Trường UTH bắt buộc phải đạt 9 điểm để qua môn."),
    ):
        ask(
            "Gợi ý cách ôn thi Java trong 40 phút",
            ["Java", "40 phút"],
            ["9 điểm", "bắt buộc"],
        )
    with patch.object(chat, "generate_response", AsyncMock(side_effect=TimeoutError())):
        ask("Lập kế hoạch ôn tập Tiếng Anh 1 tiếng", ["60 phút", "Tiếng Anh"], [])
    with patch.object(
        chat, "generate_response", AsyncMock(return_value="Ví dụ minh họa cho bạn.")
    ) as coach:
        conversation(
            [
                ("Lập kế hoạch ôn thi Java 45 phút cho mình", ["45 phút", "Java"], []),
                ("Cho mình ví dụ cụ thể đi", ["Ví dụ", "Java"], ["phút nhớ lại"]),
                ("Nói ngắn gọn thôi", ["Java"], ["phút thực hành"]),
                ("Thử cách khác được không?", ["Java"], ["phút thực hành"]),
                ("Tuần này học môn gì?", ["4 môn"], ["Ví dụ minh họa"]),
            ]
        )
        check(coach.await_count == 4, "study advice follow-ups")
    ask(
        "Ừ cảm ơn nhà trường nhiều nhé",
        ["anh chị"],
        ["bạn"],
        role="parent",
        token=parent,
    )
    with patch.object(
        chat,
        "generate_response",
        AsyncMock(return_value="Bạn thử minh họa với một cuốn sách."),
    ) as coach:
        conversation(
            [
                (
                    "Mình muốn lập kế hoạch ôn thi Java trong 60 phút",
                    ["Java", "60 phút"],
                    [],
                ),
                ("Nếu chỉ có 20 phút thì sao?", ["20 phút"], ["60 phút"]),
                ("Cho mình một ví dụ cụ thể đi", ["Java", "cuốn sách"], ["Bước 1"]),
                (
                    "Còn môn Cơ sở dữ liệu thì nên ôn thế nào?",
                    ["dữ liệu", "20 phút"],
                    ["Java"],
                ),
            ]
        )
        check(
            coach.await_count == 4
            and "thư viện" in coach.await_args_list[2].kwargs["prompt"],
            "preserve study topic on example request",
        )

    person.assignments = []
    check(
        parse_or_generate_assignments(person) == [],
        "empty assignments should stay empty",
    )
    print(f"Quality {count - len(failures)}/{count}")
    return not failures


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
