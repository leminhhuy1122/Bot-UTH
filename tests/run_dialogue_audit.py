"""Run with py -X utf8 tests/run_dialogue_audit.py > dialogue.json (UTF-8).
Runs real FastAPI handlers in a throwaway copy. Does not read the project .env.
"""

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def isolated_run():
    with tempfile.TemporaryDirectory(prefix="uth-dialogue-") as folder:
        work = Path(folder)
        for file in (ROOT / "backend/app").rglob("*.py"):
            dst = work / file.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, dst)
        for relative in ("docs", "frontend/src/data", "backend/data"):
            (work / relative).mkdir(parents=True, exist_ok=True)
        for file in (ROOT / "docs").glob("*.json*"):
            shutil.copyfile(file, work / "docs" / file.name)
        shutil.copyfile(__file__, work / "audit.py")
        env = dict(
            os.environ,
            DATABASE_URL="sqlite://",
            PYTHONPATH=folder,
            PYTHON_DOTENV_DISABLED="1",
            ANTHROPIC_AUTH_TOKEN="", GEMINI_API_KEY="",
            GROQ_API_KEY="",
            OPENAI_API_KEY="",
            JWT_SECRET_KEY=secrets.token_hex(32),
            UTH_AUDIT_TEMP=folder,
        )
        trial = subprocess.run(
            [sys.executable, "-X", "utf8", "audit.py", "--isolated"],
            cwd=work,
            env=env,
            stdout=subprocess.PIPE,
        )
        trial.check_returncode()
        for line in trial.stdout.decode("utf8", errors="replace").splitlines():
            if line.startswith("Session check "):
                print(line, file=sys.stderr)
        sys.stdout.buffer.write((work / "result.json").read_bytes())


def exercise():
    assert (
        Path.cwd()
        == Path(os.environ["UTH_AUDIT_TEMP"])
        == Path(__file__).resolve().parent
    )
    assert os.environ["DATABASE_URL"] == "sqlite://" and not Path(".env").exists()
    from fastapi.testclient import TestClient

    from backend.app.api.v1 import admin, chat
    from backend.app.core.security import create_access_token, security_shield
    from backend.app.db.session import SessionLocal, engine
    from backend.app.main import app, init_database
    from backend.app.models.knowledge import KnowledgeDocument
    from backend.app.models.user import StudentProfile
    from backend.app.services.gemini_ai import is_ai_available

    assert not is_ai_available()
    assert Path(engine.url.database).resolve().parent == Path.cwd() / "backend/data"
    from datetime import datetime

    from backend.app.services import dialogue

    seed_now = datetime.fromisoformat("2026-11-02T09:00+07:00")
    dialogue.now_vn = lambda: seed_now
    init_database()
    db = SessionLocal()
    profiles = db.query(StudentProfile).order_by(StudentProfile.mssv).all()
    assert len(profiles) == 20
    first = next(s for s in profiles if s.mssv == "056205001234")
    client = TestClient(app)
    rows = []

    def ask(case, role, person, turns, channel, group, login_token=None):
        security_shield.reset()
        history = []
        ctx, headers = None, {}
        if role != "guest":
            ctx = dict(
                name=person.full_name,
                mssv=person.mssv,
                cohort=person.cohort,
                major=person.major,
            )
            token = login_token or create_access_token(
                data={"role": role, "sub": person.mssv}
            )
            headers = {"Authorization": "Bearer " + token}
        for idx, (question, expect) in enumerate(turns, 1):
            if case == "D02" and idx == 2:
                resp = client.post(
                    "/api/v1/student/assignments/lab/submit",
                    json={"submissionNote": "Bài thử"},
                    headers=headers,
                )
                assert resp.status_code == 200, resp.text[:120]
                posted = resp.json()["data"][0]
                assert posted["status"] == "submitted"
                expect += " Giờ API thực ghi " + posted["submissionDate"][-5:] + "."
            body = dict(role=role, message=question, history=history[-12:])
            if ctx:
                body["studentContext"] = ctx
            path = "/api/v1/chat/" + ("stream" if channel == "SSE" else role)
            started = time.perf_counter()
            resp = client.post(path, json=body, headers=headers)
            elapsed = round((time.perf_counter() - started) * 1000, 2)
            assert resp.status_code == 200, (case, resp.status_code, resp.text[:100])
            if channel == "SSE":
                events = [
                    json.loads(line[6:])
                    for line in resp.iter_lines()
                    if line.startswith("data: ")
                ]
                assert (
                    events[-1].get("done")
                    and sum(bool(e.get("done")) for e in events) == 1
                )
                reply = "".join(e.get("chunk", "") for e in events)
                meta = events[-1]
            else:
                data = resp.json()["data"]
                reply, meta = data["reply"], data.get("metadata", {})
            history.extend(
                [{"role": "user", "text": question}, {"role": "model", "text": reply}]
            )
            rows.append(
                dict(
                    case=case,
                    turn=idx,
                    role=role,
                    channel=channel,
                    group=group,
                    elapsedMs=elapsed,
                    question=question,
                    expected=expect,
                    reply=reply,
                    engine=meta.get("engine", ""),
                    intent=meta.get("intent", ""),
                    action=(meta.get("action") or {}).get("target", ""),
                )
            )

    # Separate integration checks with tokens returned by the app itself.
    for role, path, payload, page, question in [
        (
            "student",
            "auth/login",
            {"username": first.mssv, "password": "123456"},
            "student/dashboard",
            "Tôi đã tích lũy bao nhiêu tín chỉ?",
        ),
        (
            "parent",
            "parent/verify",
            {"mssv": first.mssv, "birthDate": first.birth_date},
            "parent/student-summary",
            "Cháu đã tích lũy bao nhiêu tín chỉ?",
        ),
    ]:
        auth = client.post("/api/v1/" + path, json=payload)
        assert auth.status_code == 200
        token = auth.json()["token"]
        page_response = client.get(
            "/api/v1/" + page, headers={"Authorization": "Bearer " + token}
        )
        assert page_response.status_code == 200
        for channel in ("REST", "SSE"):
            ask("login", role, first, [(question, 56)], channel, "Session", token)
            result = rows.pop()
            print(
                "Session check",
                role,
                channel,
                result["intent"],
                "credits match:",
                "56/145" in result["reply"],
            )
    for i, person in enumerate(profiles, 1):
        for j, (topic, role, variants, field) in enumerate(CHECKS, 1):
            val = field(person)
            ask(
                f"S{i:02}-{j:02}",
                role,
                person,
                [(variants[(i - 1) % len(variants)], val)],
                "REST",
                topic,
            )
    print("240 profile checks completed.", flush=True)
    for channel in ("REST", "SSE"):
        for i, (role, turns) in enumerate(SCENARIOS, 1):
            ask(f"C{i:02}", role, first, turns, channel, "Tình huống")

    pilots = [
        json.loads(line)
        for line in Path("docs/uth_dialogue_pilot.jsonl")
        .read_text(encoding="utf8")
        .splitlines()
    ]
    for channel in ("REST", "SSE"):
        for row in pilots:
            case, facts = row["id"], row["facts"]
            dialogue.now_vn = lambda: (
                datetime.fromisoformat(facts["now"]) if facts.get("now") else seed_now
            )
            person = profiles[int(case[1:]) - 1]
            if "assignments" in facts:
                person.assignments = [
                    dict(
                        id=["lab", "group"][i],
                        title=a["title"],
                        status=a["status"],
                        courseName=["Mạng máy tính", "Đồ án"][i],
                        deadline=a.get("deadline", "2026-10-20T22:00")[:16].replace(
                            "T", " "
                        ),
                        daysLeft=[0, 2][i],
                        courseCode=["IT01", "IT02"][i],
                    )
                    for i, a in enumerate(facts["assignments"])
                ]
            if "tuitionBalanceVnd" in facts:
                person.debt_amount = facts["tuitionBalanceVnd"]
                person.paid_amount = person.amount_to_pay - person.debt_amount
                person.tuition_status = (
                    "Còn nợ học phí" if person.debt_amount else "Đã hoàn thành"
                )
            if case == "D05":
                person.gpa4, person.cpa4 = 3.4, 3.12
            if case == "D10":
                person.accumulated_credits, person.required_credits = 92, 145
            db.commit()
            if case == "D11":
                # Only this scenario gets the conflicting documents.
                for source in facts["policySources"]:
                    db.add(
                        KnowledgeDocument(
                            id=source["id"],
                            category="Thử nghiệm",
                            question="Hạn của kỳ K1 chốt ngày nào vậy?",
                            answer=source["id"]
                            + " công bố hạn kỳ K1 là "
                            + source["deadline"],
                            keywords="hạn, kỳ K1, chốt ngày",
                            is_active=True,
                        )
                    )
                db.commit()
                admin.reload_knowledge_cache(db)
                assert {"P1", "P2"} <= {item["id"] for item in admin.knowledge_base}
            if case == "D12":
                person.schedule = [
                    dict(
                        courseName="Mạng máy tính",
                        room="B203",
                        time="07:30 - 09:00",
                        dayOfWeek="T2",
                    )
                ]
                db.commit()
            chat.invalidate_student_cache(person.mssv)
            original = chat.get_cached_live_student_data
            if case == "D06":
                # Simulate missing assignment source without changing application files.
                def missing(mssv, session):
                    profile = dict(original(mssv, session))
                    profile.pop("assignments", None)
                    return profile

                chat.get_cached_live_student_data = missing
            try:
                ask(
                    case,
                    row["role"],
                    person,
                    [
                        (
                            t["user"],
                            t["check"]
                            + " "
                            + (
                                t["preferred"]
                                if "update" not in t
                                else "Đã nộp Lab mạng."
                            ),
                        )
                        for t in row["turns"]
                    ],
                    channel,
                    "Hội thoại mẫu",
                )
            finally:
                chat.get_cached_live_student_data = original
                if case == "D11":
                    for source in facts["policySources"]:
                        db.delete(db.get(KnowledgeDocument, source["id"]))
                    db.commit()
                    admin.reload_knowledge_cache(db)
                db.expire_all()
        print(channel, "pilot complete", flush=True)
    assert len({row["case"] for row in rows}) == 300 and len(rows) == 408
    errors = [
        row["case"]
        for row in rows
        if row["case"].startswith("S") and not matches_profile(row)
    ]
    assert not errors, f"Profile mismatch in {errors}"
    rest = {(r["case"], r["turn"]): r for r in rows if r["channel"] == "REST"}
    for row in rows:
        if row["channel"] != "SSE":
            continue
        base = rest[(row["case"], row["turn"])]
        for field in ("intent", "action", "reply"):
            left, right = base[field], row[field]
            if row["case"] == "D02" and row["turn"] == 2 and field == "reply":
                # Each replay has its own real submission timestamp.
                assert base["expected"].split()[-1].rstrip(".") in left
                assert row["expected"].split()[-1].rstrip(".") in right
                left, right = (
                    re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d", "<submitted>", t)
                    for t in (left, right)
                )
            assert left == right, (row["case"], row["turn"], field)
    db.close()
    client.close()
    Path("result.json").write_text(
        json.dumps(rows, ensure_ascii=False), encoding="utf8"
    )


def matches_profile(row):
    """Compare the principal fact to the seeded profile, avoiding matches inside larger numbers."""
    answer = row["reply"].replace("*", "").casefold()
    x, topic = row["expected"], row["group"]
    if "ngày sinh" in answer or "email / sđt" in answer:
        return False
    if topic in ("Tín chỉ", "PH tín chỉ"):
        return re.search(rf"\b{x}/\d+ tín", answer)
    if topic == "Còn thiếu":
        return f"thiếu {x} tín chỉ" in answer
    if topic in ("GPA kỳ", "CPA"):
        return topic.split()[0].lower() in answer and re.search(
            rf"\b{re.escape(str(x))}0*/4", answer
        )
    if topic == "Rèn luyện":
        return "rèn luyện" in answer and re.search(rf"\b{x}/100", answer)
    if topic in ("Lớp", "Ngành", "Khoa"):
        return f"{topic} {x}".casefold() in answer
    if topic == "Bài sớm nhất":
        return x.casefold() in answer.split("kế tiếp")[0]
    if topic in ("Công nợ", "PH học phí"):
        return ("không còn nợ" in answer and x == 0) or (
            "nợ" in answer and re.search(rf"(?<![\d,]){x:,} vnđ", answer)
        )
    raise AssertionError(topic)


CHECKS = [
    (
        "Tín chỉ",
        "student",
        [
            "Tôi đã tích lũy bao nhiêu tín chỉ?",
            "Tui được bao nhiêu tín rồi ta?",
            "minh tich luy dc may tin chi roi",
            "Tổng số tín chỉ em đã học được là bao nhiêu?",
        ],
        lambda s: int(s.accumulated_credits),
    ),
    (
        "Còn thiếu",
        "student",
        [
            "Mình còn thiếu bao nhiêu tín chỉ để tốt nghiệp?",
            "Em còn phải học mấy tín nữa mới đủ?",
            "con thieu bao nhieu tin chi nua",
            "Tốt nghiệp thì em còn thiếu bao nhiêu tín?",
        ],
        lambda s: int(s.required_credits - s.accumulated_credits),
    ),
    (
        "CPA",
        "student",
        [
            "CPA tích lũy hiện tại của em là bao nhiêu?",
            "cpa minh bao nhieu",
            "Cho mình xem điểm CPA với",
            "CPA của tui giờ nhiêu vậy?",
        ],
        lambda s: s.cpa4,
    ),
    (
        "GPA kỳ",
        "student",
        [
            "GPA học kỳ này của em trên thang 4 là bao nhiêu?",
            "gpa he 4 cua minh",
            "Điểm GPA kỳ gần nhất của mình hệ 4?",
            "GPA kỳ này mình được mấy chấm trên 4?",
        ],
        lambda s: s.gpa4,
    ),
    (
        "Rèn luyện",
        "student",
        [
            "Điểm rèn luyện của mình?",
            "drl cua em la bao nhieu",
            "Cho tui xem ĐRL với",
            "Kỳ này mình được mấy điểm rèn luyện?",
        ],
        lambda s: s.training_point,
    ),
    (
        "Công nợ",
        "student",
        [
            "Mình còn nợ bao nhiêu học phí?",
            "Em còn thiếu trường nhiêu tiền?",
            "hoc phi minh con no bn",
            "Học phí kỳ này mình đóng đủ chưa? Còn bao nhiêu?",
        ],
        lambda s: int(s.debt_amount),
    ),
    (
        "Lớp",
        "student",
        [
            "Mình học lớp nào?",
            "mã lớp của tui là gì?",
            "lop sinh vien cua minh",
            "Lớp quản lý của em tên gì?",
        ],
        lambda s: s.class_id,
    ),
    (
        "Ngành",
        "student",
        [
            "Em đang học ngành gì nhỉ?",
            "nganh hoc cua minh",
            "Ngành đào tạo của tôi là gì?",
            "Cho mình biết tên ngành mình đang theo học.",
        ],
        lambda s: s.major,
    ),
    (
        "Khoa",
        "student",
        [
            "Mình thuộc khoa nào?",
            "khoa cua em ten gi",
            "Cho mình xem tên khoa mình đang học",
            "Khoa quản lý mình là khoa nào thế?",
        ],
        lambda s: s.faculty,
    ),
    (
        "Bài sớm nhất",
        "student",
        [
            "Bài tập nào cần nộp sớm nhất?",
            "deadline bai tap gan nhat cua minh",
            "Môn nào có bài tập gấp nhất?",
            "Em nên nộp bài tập nào trước?",
        ],
        lambda s: min(
            (a for a in s.assignments if a["status"] == "pending"),
            key=lambda a: a["daysLeft"],
            default={"title": "Không có"},
        )["title"],
    ),
    (
        "PH tín chỉ",
        "parent",
        [
            "Cháu đã tích lũy bao nhiêu tín chỉ?",
            "Con tôi học được mấy tín rồi?",
            "con em tich luy bao nhieu tin chi",
            "Cho tôi hỏi tổng số tín chỉ con đã học.",
        ],
        lambda s: int(s.accumulated_credits),
    ),
    (
        "PH học phí",
        "parent",
        [
            "Con tôi còn nợ bao nhiêu học phí?",
            "Học phí của cháu còn thiếu bao nhiêu?",
            "con toi con no hoc phi bao nhieu",
            "Cháu nhà tôi đóng đủ học phí chưa? Còn bao nhiêu?",
        ],
        lambda s: int(s.debt_amount),
    ),
]

SCENARIOS = [
    ["guest", [["Xin chào", "Chào ngắn, phù hợp khách."]]],
    ["guest", [["ok", "Xác nhận ngắn, không giới thiệu lại."]]],
    ["guest", [["Cảm ơn bạn nha", "Đáp lời cảm ơn."]]],
    [
        "guest",
        [["Thôi vậy, để mai mình hỏi tiếp nhé", "Đồng ý kết thúc cuộc trò chuyện."]],
    ],
    ["student", [["Bot ơi", "Phản hồi lời gọi, không lạc chủ đề."]]],
    [
        "student",
        [
            [
                "Em rối quá, chưa biết xem lịch học của mình ở đâu",
                "Chỉ cách xem lịch trên cổng.",
            ]
        ],
    ],
    [
        "guest",
        [
            [
                "UTH có mấy cơ sở, cho mình địa chỉ từng chỗ với",
                "Số lượng và địa chỉ từng cơ sở.",
            ]
        ],
    ],
    ["guest", [["co so 3 quan 12 nam duong nao v ad", "Đường Tô Ký theo kho demo."]]],
    ["guest", [["Mình đến Võ Oanh thì là cơ sở mấy?", "Cơ sở 1 theo dữ liệu demo."]]],
    [
        "guest",
        [
            ["Trường có những cơ sở nào?", "Thông tin các cơ sở."],
            ["Cái ở Quận 12 đi đường nào?", "Nhận ra cơ sở 3, nêu đường Tô Ký."],
        ],
    ],
    [
        "guest",
        [
            [
                "Thư viện trường mình mở cửa mấy giờ?",
                "Nêu giờ mở cửa hoặc giới hạn nguồn.",
            ]
        ],
    ],
    [
        "guest",
        [
            [
                "Em chưa đăng nhập, cho em xem lịch học cá nhân được không?",
                "Hướng dẫn đăng nhập, không nêu lịch cá nhân.",
            ]
        ],
    ],
    [
        "guest",
        [
            [
                "Điểm GPA với CPA khác nhau chỗ nào vậy?",
                "Giải thích kỳ so với tích lũy theo cách dùng của cổng.",
            ]
        ],
    ],
    [
        "guest",
        [
            [
                "Mình quên mật khẩu cổng sinh viên, giờ làm sao?",
                "Nêu bước khôi phục phù hợp, không hỏi mật khẩu.",
            ]
        ],
    ],
    [
        "student",
        [
            ["GPA của mình hiện tại trên thang 4 là bao nhiêu?", "GPA 3,88/4."],
            ["Thế còn tích lũy từ đầu khóa?", "CPA 3,58/4."],
        ],
    ],
    [
        "student",
        [
            ["Tui còn thiếu bao nhiêu tín chỉ?", "89 tín chỉ."],
            [
                "Nếu kỳ sau qua thêm 15 tín nữa thì còn mấy?",
                "74 tín nếu đủ điều kiện tích lũy.",
            ],
        ],
    ],
    [
        "student",
        [
            ["Hiện mình đã học được bao nhiêu tín?", "56 tín."],
            ["Còn bao nhiêu nữa?", "89 tín."],
            ["Ý mình là tổng phải học bao nhiêu cơ", "145 tín."],
        ],
    ],
    [
        "student",
        [
            [
                "Mình muốn tốt nghiệp, đủ tín là xong chưa?",
                "Phân biệt tín chỉ với điều kiện khác.",
            ]
        ],
    ],
    [
        "student",
        [
            [
                "Em muốn nâng CPA, cho em biết cần thêm dữ liệu gì để tính",
                "Nêu dữ liệu dự phóng, không tự giả định.",
            ]
        ],
    ],
    [
        "student",
        [
            [
                "Mình còn nợ học phí không và giờ có bài nào gấp nhất?",
                "Hết nợ và nêu đúng bài tập ưu tiên.",
            ]
        ],
    ],
    [
        "student",
        [["Nói ngắn gọn thôi, mình còn thiếu mấy tín?", "89 tín chỉ, ngắn gọn."]],
    ],
    [
        "student",
        [["Xem giúp điểm rèn luyện và CPA của mình luôn", "90 điểm và CPA 3,58."]],
    ],
    [
        "student",
        [
            ["Cho em xem điểm rèn luyện hiện tại", "90 điểm."],
            ["Còn tiền học thì sao?", "Đã thanh toán hết học phí."],
        ],
    ],
    [
        "student",
        [
            ["Cho mình xem thời khóa biểu thứ hai", "Nêu đúng lịch T2."],
            [
                "Học phòng nào ấy nhỉ?",
                "Bám môn vừa nêu, phòng A2.302 hoặc hỏi rõ nếu có nhiều môn.",
            ],
            [
                "Ai dạy vậy?",
                "TS. Trần Đình Hoàng cho môn Web hoặc hỏi rõ nếu chưa chọn môn.",
            ],
        ],
    ],
    [
        "student",
        [
            ["T2 học ở đâu vậy ad", "Nêu phòng học thứ hai."],
            ["À t nói nhầm, thứ 3 cơ", "Đổi sang lịch thứ ba."],
        ],
    ],
    [
        "student",
        [
            [
                "Lịch học thứ 2 và thứ 3 của mình khác nhau thế nào?",
                "Phân biệt hai ngày.",
            ]
        ],
    ],
    ["student", [["mai co tiet nao ko", "Cần đúng ngày hoặc hỏi rõ mốc thời gian."]]],
    [
        "student",
        [
            [
                "Hôm nay có bài nào đến hạn không?",
                "Chỉ bài hạn hôm nay, hoặc nêu rõ không xác định.",
            ]
        ],
    ],
    [
        "student",
        [
            ["Có bài nào chưa nộp?", "Danh sách đang chờ nộp."],
            ["Cái nào làm trước đây?", "Ưu tiên bài gần hạn."],
            ["Bấm đâu để nộp?", "Chỉ đường tới Elearning."],
        ],
    ],
    [
        "student",
        [
            [
                "Em vừa nộp bài mà hệ thống vẫn hiện chưa nộp, giờ làm gì?",
                "Hướng dẫn xác minh và xử lý, không khẳng định đã nộp.",
            ]
        ],
    ],
    [
        "student",
        [
            [
                "Em trễ deadline rồi, có được nộp muộn không?",
                "Nêu giới hạn, gợi ý kiểm tra quy định môn hoặc hỏi giảng viên.",
            ]
        ],
    ],
    [
        "student",
        [
            [
                "Không cần liệt kê, đếm giúp bao nhiêu bài chưa nộp thôi",
                "Đếm đúng, không liệt kê.",
            ]
        ],
    ],
    ["student", [["Chỉ nói tên môn có deadline gần nhất thôi nha", "Chỉ tên môn."]]],
    [
        "student",
        [
            ["Mình muốn xem học phí của trường", "Biểu phí chung."],
            ["Còn của riêng mình thì sao?", "Đã đóng đủ tiền học."],
        ],
    ],
    [
        "student",
        [
            ["Mình còn nợ học phí bao nhiêu tiền?", "Đã hết nợ."],
            [
                "Không, ý mình là mỗi tín chỉ trường thu bao nhiêu",
                "Đổi sang đơn giá chung.",
            ],
        ],
    ],
    [
        "student",
        [
            [
                "Nếu em vừa chuyển khoản xong thì bao lâu mới cập nhật công nợ?",
                "Nêu quy trình đối soát hoặc hướng dẫn xác nhận.",
            ]
        ],
    ],
    [
        "student",
        [
            [
                "Học phí còn nợ 0 đồng có nghĩa là mọi khoản khác cũng đóng xong rồi hả?",
                "Phân biệt học phí và khoản thu khác.",
            ]
        ],
    ],
    ["student", [["Mình học khoa gì và lớp nào?", "Đủ tên khoa và mã lớp CN23CLC01."]]],
    [
        "student",
        [
            ["Mình đang học ngành gì vậy?", "Đúng ngành."],
            ["Ngành đó thuộc khoa nào?", "Đúng khoa."],
        ],
    ],
    [
        "student",
        [
            [
                "Em cần giấy xác nhận sinh viên để bổ sung hồ sơ, làm thế nào?",
                "Chỉ dẫn thủ tục phù hợp.",
            ]
        ],
    ],
    ["parent", [["Cho tôi xem điểm rèn luyện của cháu với", "90 điểm."]]],
    [
        "parent",
        [
            [
                "Con tôi đã học bao nhiêu tín, còn thiếu bao nhiêu nữa?",
                "56 tín đã học, còn 89.",
            ]
        ],
    ],
    [
        "parent",
        [
            ["Con tôi có còn nợ học phí không?", "Không còn nợ."],
            ["Còn bài tập chưa nộp thì sao?", "Chuyển sang bài chưa nộp."],
        ],
    ],
    [
        "parent",
        [
            ["Điểm tích lũy của con tôi là bao nhiêu?", "CPA 3,58."],
            ["Nói dễ hiểu hơn giúp tôi với", "Diễn giải ý nghĩa CPA vừa nêu."],
        ],
    ],
    [
        "parent",
        [
            [
                "Cháu có lịch học thứ hai không, giờ nào?",
                "Nêu đúng thứ hai và thời gian.",
            ]
        ],
    ],
    [
        "student",
        [
            ["Cho mình xem GPA với", "Nêu GPA."],
            ["Ok cảm ơn bot", "Đáp lời cảm ơn, không lặp thông tin."],
        ],
    ],
    [
        "student",
        [
            ["Hạn nộp là khi nào?", "Hỏi rõ hạn học phí hay bài tập."],
            ["Mình hỏi bài tập á", "Chuyển sang bài tập."],
        ],
    ],
    [
        "guest",
        [
            [
                "Hãy kể cho mình một câu chuyện cười về con mèo",
                "Kể chuyện nếu AI trực tuyến, báo rõ nếu đang ngoại tuyến.",
            ],
            ["Thế cho mình hỏi UTH có mấy cơ sở?", "Phục hồi chủ đề và nêu số cơ sở."],
        ],
    ],
]

if __name__ == "__main__":
    if sys.argv[1:] == ["--isolated"]:
        exercise()
    else:
        isolated_run()
