"""Opt-in integration checks with a disposable SQLite database.
py -X utf8 tests/run_chat_live.py demo-online  # interactive, billed API usage
py -X utf8 tests/run_chat_live.py demo  # local interactive demo without cloud keys
py -X utf8 tests/run_chat_live.py browser
py -X utf8 tests/run_chat_live.py openai   # 3 small paid calls, public synthetic facts
py -X utf8 tests/run_chat_live.py gemini
py -X utf8 tests/run_chat_live.py browser-openai  # 1 public test via Chrome and the normal cache path
"""

import argparse
import json
import logging
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAQ = [
    (
        "Đăng ký thẻ phòng đọc học liệu UTH ở đâu?",
        "Bạn đăng ký thẻ phòng đọc tại quầy học liệu tầng 2.",
        ["quầy", "tầng 2"],
    ),
    (
        "Hạn trả sách tham khảo của UTH là bao lâu?",
        "Bạn cần trả sách tham khảo trong vòng 7 ngày kể từ ngày mượn.",
        ["7 ngày"],
    ),
    (
        "Nhận giấy hẹn của câu lạc bộ nghiên cứu UTH thế nào?",
        "Bạn mang phiếu đăng ký đến phòng B204 để nhận giấy hẹn của câu lạc bộ nghiên cứu.",
        ["phiếu", "B204"],
    ),
]


def launch(mode):
    with tempfile.TemporaryDirectory(prefix="uth-qa-") as folder:
        wd = Path(folder)
        for src in [
            *(ROOT / "backend/app").rglob("*.py"),
            *(ROOT / "docs").glob("*.json*"),
        ]:
            dst = wd / src.relative_to(ROOT)
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(src, dst)
        for d in ("frontend/src/data", "backend/data"):
            (wd / d).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(__file__, wd / "qa.py")
        env = dict(
            os.environ,
            PYTHONUTF8="1",
            PYTHONPATH=folder,
            PYTHON_DOTENV_DISABLED="1",
            DATABASE_URL="sqlite://",
            DATABASE_URL_UNPOOLED="",
            RENDER="",
            RENDER_SERVICE_ID="",
            APP_ENV="test",
            JWT_SECRET_KEY=secrets.token_hex(32),
            OPENAI_API_KEY="",
            ANTHROPIC_AUTH_TOKEN="", GEMINI_API_KEY="",
            GROQ_API_KEY="",
            VITE_API_BASE_URL="",
            UTH_QA_DIR=folder,
        )
        if mode in ("demo", "demo-online") or mode.startswith("browser"):
            subprocess.run(
                [
                    "node",
                    "node_modules/vite/bin/vite.js",
                    "build",
                    "--outDir",
                    str(wd / "web"),
                ],
                cwd=ROOT / "frontend",
                env=env,
                check=True,
                stdout=subprocess.DEVNULL,
            )
        if mode not in ("browser", "demo"):
            from dotenv import dotenv_values

            keys = (
                ["OPENAI_API_KEY", "GEMINI_API_KEY"]
                if mode == "demo-online"
                else [mode.split("-")[-1].upper() + "_API_KEY"]
            )
            settings = dotenv_values(ROOT / ".env", interpolate=False)
            for key in keys:
                env[key] = os.getenv(key) or settings.get(key) or ""
            if not any(env[key] for key in keys):
                raise RuntimeError("Missing AI provider credentials")
        return subprocess.call(
            [sys.executable, "-X", "utf8", "qa.py", mode, "--isolated"], cwd=wd, env=env
        )


def online(app, mode):
    from fastapi.testclient import TestClient

    from backend.app.api.v1 import admin, chat
    from backend.app.services import gemini_ai

    with TestClient(app) as client:
        # Put the three public test documents into the temporary KB only.
        from backend.app.db.session import SessionLocal
        from backend.app.models.knowledge import KnowledgeDocument

        with SessionLocal() as db:
            db.add_all(
                [
                    KnowledgeDocument(
                        id=f"qa-{i}",
                        question=q,
                        answer=a,
                        category="Demo",
                        keywords="",
                        is_active=True,
                    )
                    for i, (q, a, _) in enumerate(FAQ)
                ]
            )
            db.commit()
            admin.reload_knowledge_cache(db)
            assert all(
                any(d["question"] == q for d in admin.knowledge_base) for q, _, _ in FAQ
            )
        chat.bot_config["enableFastCache"] = False
        original = chat.generate_response
        calls = []

        async def observe(**kwargs):
            assert not kwargs["history"] and not any(
                x in str(kwargs) for x in ("QA_PRIVATE", "056205001234", "Nguyễn Văn A")
            )
            assert any(
                q in kwargs["prompt"] and a in kwargs["system_instruction"]
                for q, a, _ in FAQ
            )
            calls.append(None)
            value = await original(**kwargs)
            calls[-1] = value
            return value

        chat.generate_response = observe
        passed = 0
        assert gemini_ai.is_ai_available()
        print(
            "QA provider",
            gemini_ai.OPENAI_MODEL
            if mode == "openai"
            else gemini_ai.CANDIDATE_GEMINI_MODELS[0],
            flush=True,
        )
        for i, (q, a, needs) in enumerate(FAQ):
            stream = i == 1
            count = len(calls)
            role = ["guest", "student", "parent"][i]
            payload = {
                "role": role,
                "message": q,
                "history": [{"role": "user", "text": "QA_PRIVATE"}],
            }
            headers = {}
            if role != "guest":
                code = "056205001234"
                path, body = (
                    ("auth/login", {"username": code, "password": "123456"})
                    if role == "student"
                    else ("parent/verify", {"mssv": code, "birthDate": "15/08/2005"})
                )
                token = client.post("/api/v1/" + path, json=body).json()["token"]
                headers["Authorization"] = "Bearer " + token
                payload["studentContext"] = {"name": "QA_PRIVATE", "mssv": code}
            start = time.monotonic()
            response = client.post(
                "/api/v1/chat/" + ("stream" if stream else role),
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            if stream:
                events = [
                    json.loads(l[6:])
                    for l in response.iter_lines()
                    if l.startswith("data: ")
                ]
                assert events[-1]["done"]
                reply = "".join(e.get("chunk", "") for e in events)
                engine = events[-1]["engine"]
            else:
                data = response.json()["data"]
                reply = data["reply"]
                engine = data["metadata"]["engine"]
            good = all(term.casefold() in reply.casefold() for term in needs)
            called = len(calls) > count
            live = (
                engine.startswith("UTH FAQ + LLM (") and called and calls[-1] == reply
            )
            passed += int(good and live)
            print(
                "QA",
                mode,
                i + 1,
                engine,
                round(time.monotonic() - start, 2),
                good,
                live,
                reply[:150],
                flush=True,
            )
            if called and not live:
                print("QA raw", str(calls[-1])[:180], flush=True)
        print("QA accepted", mode, passed, "/", len(FAQ), flush=True)
        return int(passed != len(FAQ))


def align_demo_week():
    """Only the interactive sandbox uses dates relative to the current Monday."""
    from datetime import timedelta
    from backend.app.db.init_db import init_database
    from backend.app.db.session import SessionLocal
    from backend.app.models.user import StudentProfile
    from backend.app.services.dialogue import now_vn

    init_database()
    today = now_vn().date()
    monday = today - timedelta(days=today.weekday())
    offsets = {**{f"T{i}": i - 2 for i in range(2, 8)}, "CN": 6}
    with SessionLocal() as db:
        for student in db.query(StudentProfile):
            events = []
            for row in student.schedule or []:
                day = monday + timedelta(days=offsets[row["dayOfWeek"]])
                events.append(dict(row, date=day.isoformat(), dayNumber=day.day))
            student.schedule = events
        db.commit()


def mount_demo_ui(app):
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles

    for path in ("/login", "/public", "/parent", "/portal", "/admin"):
        app.add_api_route(path, lambda: FileResponse("web/index.html"), methods=["GET"])
    app.mount("/", StaticFiles(directory="web"))


def login_recovery(browser, url, expect):
    """Simulate a cold deployment and gateway failures without calling live services."""
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.route("**/*", lambda route: route.continue_() if route.request.url.startswith(url + "/") else route.abort())
    probes = []
    logins = []

    def probe(route):
        probes.append(route.request.method)
        if len(probes) == 1:
            route.fulfill(status=503, json={"status": "unavailable"})
        elif len(probes) == 2:
            route.fulfill(status=200, content_type="text/html", body="Starting service")
        else:
            route.continue_()

    def login(route):
        logins.append(len(probes))
        if len(logins) == 1:
            route.fulfill(status=502, body="gateway")
        else:
            route.fulfill(status=401, json={"detail": "Sai thông tin đăng nhập"})

    try:
        page.route("**/api/health", probe)
        page.route("**/api/v1/auth/login", login)
        page.goto(url + "/login")
        expect(page.get_by_role("status").filter(has_text="kết nối")).to_be_visible(timeout=3000)
        page.get_by_placeholder("Tên người dùng", exact=True).fill("admin")
        page.get_by_placeholder("Mật khẩu", exact=True).fill("Admin@123")
        page.get_by_role("button", name="Đăng nhập", exact=True).click()
        expect(page.get_by_text("Sai thông tin đăng nhập")).to_be_visible(timeout=15000)
        assert logins == [3, 4] and probes == ["GET"] * 4, (logins, probes)
        assert page.url.endswith("/login")
        page.route("**/api/health", lambda r: r.fulfill(status=404), times=1)
        page.goto(url + "/parent")
        expect(page.get_by_role("button", name="Thử lại", exact=True)).to_be_visible()
        page.get_by_role("button", name="Thử lại", exact=True).click()
        expect(page.get_by_text("Máy chủ đã sẵn sàng")).to_be_visible()
        assert "chay_backend" not in page.locator("body").inner_text()
        print("QA login recovery ok", flush=True)
    finally:
        page.close()


def admin_check(browser, url, expect):
    """Verify the dashboard against the isolated seed, including mobile navigation."""
    page = browser.new_page(viewport={"width": 1366, "height": 820})
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url + "/") else r.abort())
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))

    def button(label):
        return page.get_by_role("button", name=label, exact=True)

    try:
        page.goto(url + "/login")
        page.get_by_placeholder("Tên người dùng", exact=True).fill("admin")
        page.get_by_placeholder("Mật khẩu", exact=True).fill("Admin@123")
        with page.expect_response("**/api/admin/stats") as response:
            button("Đăng nhập").click()
        stats = response.value.json()["stats"]
        expect(page.locator(".adm-total strong")).to_have_text(str(stats["totalStudents"]))
        assert sum(stats["facultyCounts"].values()) == stats["totalStudents"]
        faculty = next(iter(stats["facultyCounts"]))
        page.get_by_title("Xem sinh viên khoa " + faculty, exact=True).click()
        count = page.locator(".adm-search [role=status]")
        expect(count).to_have_text(f'{stats["facultyCounts"][faculty]} sinh viên')
        button("Tổng quan").click()
        page.locator(".adm-debt").click()
        expect(count).to_have_text(f'{stats["debtStudentsCount"]} sinh viên')
        button("Đặt lại").click()
        page.get_by_role("searchbox").fill("056205001234")
        expect(count).to_have_text("1 sinh viên")
        page.set_viewport_size({"width": 390, "height": 844})
        button("Nguyễn Văn A").click()
        expect(page.locator(".adm-grades").first).to_be_visible()
        button("Đóng hồ sơ").click()
        for tab in ("Kho tri thức", "Cấu hình bot", "Nhật ký & giám sát", "Sao lưu & khôi phục", "Tổng quan", "Sinh viên"):
            button("Mở menu").click()
            button(tab).click()
            if tab == "Kho tri thức":
                search = page.get_by_role("searchbox", name="Tìm tri thức")
                search.fill("thanh lap")
                expect(page.locator(".adm-docs")).to_contain_text("thành lập")
                search.clear()
            if tab == "Cấu hình bot":
                expect(page.get_by_label("Sinh viên kiểm thử")).to_have_value("056205001234")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), tab
        button("Mở menu").click()
        button("Đăng xuất").click()
        page.wait_for_url("**/login")
        assert not errors, errors
        print("Admin dashboard, filters, profile and mobile navigation passed", flush=True)
    finally:
        page.context.close()


def browser_check(app, mode):
    import uvicorn
    from playwright.sync_api import expect, sync_playwright

    from backend.app.core.security import security_shield

    mount_demo_ui(app)
    with socket.socket() as sock, sync_playwright() as pw:
        sock.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        server = uvicorn.Server(
            uvicorn.Config(app, log_level="error", access_log=False)
        )
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        for _ in range(250):
            if server.started:
                break
            time.sleep(0.1)
        assert server.started
        cloud = mode != "browser"
        if cloud:
            from backend.app.api.v1 import admin, chat
            from backend.app.db.session import SessionLocal
            from backend.app.models.knowledge import KnowledgeDocument

            public_question = "Địa điểm tiếp nhận và xử lý hồ sơ cấp lại thẻ không gian tự học của trường UTH là ở đâu?"
            public_answer = "Bạn nộp hồ sơ cấp lại thẻ tại quầy hỗ trợ tầng 2."
            with SessionLocal() as db:
                db.add(
                    KnowledgeDocument(
                        id="browser-test",
                        question=public_question,
                        answer=public_answer,
                        category="Demo",
                        keywords="",
                        is_active=True,
                    )
                )
                db.commit()
                admin.reload_knowledge_cache(db)
            original = chat.generate_response
            generated = []

            async def safe_generate(**kwargs):
                if (
                    generated
                    or kwargs["history"]
                    or public_question not in kwargs["prompt"]
                    or public_answer not in kwargs["system_instruction"]
                ):
                    return None
                generated.append(await original(**kwargs))
                return generated[0]

            chat.generate_response = safe_generate
            assert chat.bot_config.get("enableFastCache", True)
        browser = pw.chromium.launch(
            headless=True, channel=os.environ.get("UTH_QA_BROWSER", "chrome")
        )
        errors = []
        try:
            if not cloud:
                login_recovery(browser, url, expect)
                admin_check(browser, url, expect)
            devices = [
                ("guest", 1366, 820),
                ("student", 1366, 820),
                ("parent", 390, 844),
                ("student", 375, 740),
            ]
            for role, width, height in devices[:1] if cloud else devices:
                security_shield.reset()
                page = browser.new_page(
                    viewport={"width": width, "height": height},
                    has_touch=width < 500,
                    is_mobile=width < 500,
                    locale="vi-VN",
                )
                page.set_default_timeout(5000)
                page.route(
                    "**/*",
                    lambda route: (
                        route.continue_()
                        if route.request.url.startswith(url + "/")
                        else route.abort()
                    ),
                )
                page.on("pageerror", lambda exc: errors.append(type(exc).__name__))
                try:
                    page.goto(
                        url
                        + {
                            "guest": "/public",
                            "student": "/login",
                            "parent": "/parent",
                        }[role]
                    )
                    if role == "student":
                        page.get_by_placeholder("Tên người dùng", exact=True).fill(
                            "056205001234"
                        )
                        page.get_by_placeholder("Mật khẩu", exact=True).fill("123456")
                        page.get_by_role("button", name="Đăng nhập", exact=True).click()
                        page.wait_for_url("**/portal")
                    if role == "parent":
                        page.get_by_placeholder("Ví dụ: 056205001234", exact=True).fill(
                            "056205001234"
                        )
                        page.get_by_placeholder("Định dạng:", exact=False).fill(
                            "15/08/2005"
                        )
                        page.get_by_role(
                            "button", name="Tra cứu kết quả học tập"
                        ).click()
                        expect(
                            page.get_by_title("Thoát phiên làm việc phụ huynh")
                        ).to_be_visible()
                    launcher = page.get_by_title("Kéo thả đến bất cứ đâu", exact=False)
                    if width < 500:
                        launcher.tap()
                    else:
                        launcher.click()
                    field = page.get_by_placeholder("Bạn muốn hỏi gì?")
                    expect(field).to_be_visible()
                    questions = {
                        "guest": [
                            ("Chào bot, bạn giúp được gì?", "tuyển sinh"),
                            ("Trường UTH có mấy cơ sở?", "Tô Ký"),
                            ("Xem điểm kỳ này của tôi", "đăng nhập"),
                        ],
                        "student": [
                            ("giới thiệu về tôi", "CN23CLC01"),
                            ("hôm nay thứ mấy", "Hôm nay là"),
                            ("Còn ngày mai thì sao?", "Ngày mai là"),
                            ("2 + 3 x 4 bằng bao nhiêu?", "14"),
                            ("Mình còn thiếu bao nhiêu tín chỉ?", "89 tín chỉ"),
                            ("Nếu qua thêm 15 tín nữa thì sao?", "74 tín chỉ"),
                            ("Thứ hai mình học phòng nào?", "A2.302"),
                            ("À nhầm, thứ ba cơ", "Lab IT-204"),
                        ],
                        "parent": [
                            ("Điểm giữa kỳ và cuối kỳ môn Java của cháu?", "8.5/10"),
                            (
                                "lich hoc tuan nay cua chau co may buoi va hoc phong nao?",
                                "A3.401",
                            ),
                        ],
                    }[role]
                    if role == "student" and width < 500:
                        questions.extend(
                            [
                                ("Điểm môn Java của mình?", "IT2012"),
                                ("Giữa kỳ thì sao?", "8.0/10"),
                                ("Còn CK?", "8.5/10"),
                                ("Cảm ơn bạn", "Không có gì"),
                                ("Còn môn Lập trình Web?", "9.2/10"),
                                ("Điểm tổng kết môn đó?", "9.16/10"),
                                ("Học phí kỳ này mình còn nợ không?", "0 VNĐ"),
                                ("Cho mình xem lịch học thứ 5", "B1.105"),
                                ("Ai dạy vậy?", "Lê Minh Tuấn"),
                                ("Mấy giờ bắt đầu?", "09:15"),
                                ("Kết thúc lúc nào?", "11:45"),
                                ("Cơ sở mấy?", "Cơ sở 1"),
                                ("Nhầm, thứ 6 cơ", "A3.401"),
                                ("Phòng nào ấy nhỉ?", "A3.401"),
                                ("Bao giờ tan học?", "20:30"),
                                (
                                    "Quay lại môn lúc nãy mình hỏi điểm, giữa kỳ được mấy?",
                                    "IT3041",
                                ),
                                ("Còn điểm cuối kỳ?", "9.2/10"),
                                ("Quay lại lịch lúc nãy, ai dạy vậy?", "Phạm Ngọc Ánh"),
                                (
                                    "Giờ xem điểm môn Pháp luật đại cương",
                                    "chưa tìm thấy",
                                ),
                                ("Còn giữa kỳ môn đó?", "chưa tìm thấy"),
                            ]
                        )
                    if role == "student" and width < 500:
                        questions.extend(
                            [
                                ("hello", "Chào bạn"),
                                ("tuần này có môn học gì không", "4 môn"),
                                ("Hôm nào học về trễ nhất?", "20:30"),
                                (
                                    "Thứ 2 đi làm từ 09:30 tới 12:00 có trùng lịch không?",
                                    "11:00",
                                ),
                                ("Còn thứ 5 thì sao?", "11:45"),
                                ("Đổi sang 11h45 - 14h thì sao?", "không trùng"),
                                ("Vậy thứ 3?", "16:30"),
                                ("Em vắng 12/45 tiết thì bị cấm thi không?", "26,67%"),
                            ]
                        )
                    if cloud:
                        questions = [
                            (
                                "Em làm mất thẻ rồi, muốn cấp lại thì ghé chỗ nào bên UTH để nhờ chỉ dẫn nhỉ?",
                                "thẻ sinh viên",
                            ),
                            (
                                "Mình muốn cấp lại thẻ không gian tự học ở UTH, nói ngắn gọn giúp mình nộp hồ sơ ở đâu?",
                                "tầng 2",
                            ),
                        ]
                    for i, (question, expected) in enumerate(questions):
                        await_response = "**/api/v1/chat/stream"
                        if i and i % 7 == 0:
                            time.sleep(1.6)  # stay within the real burst limit
                        field.fill(question)
                        with page.expect_response(await_response) as event:
                            if width < 500:
                                page.get_by_title("Gửi câu hỏi").tap()
                            else:
                                field.press("Enter")
                        res = event.value
                        assert res.status == 200
                        req = res.request
                        assert ("authorization" in req.all_headers()) == (
                            role != "guest"
                        )
                        assert req.post_data_json["role"] == role
                        if role == "student" and width < 500:
                            turns = req.post_data_json["history"]
                            assert len(turns) == min(2 * i, 40)
                            assert [m["text"] for m in turns[::2]] == [
                                q for q, _ in questions[max(0, i - 20) : i]
                            ]
                        events = [
                            json.loads(l[6:])
                            for l in res.text().splitlines()
                            if l.startswith("data: ")
                        ]
                        answer = "".join(e.get("chunk", "") for e in events)
                        assert events[-1]["done"]
                        print(
                            "QA",
                            role,
                            width,
                            i + 1,
                            events[-1].get("intent"),
                            answer[:90],
                            flush=True,
                        )
                        if cloud and i == 0:
                            assert not generated and events[-1]["intent"] == "CLARIFY"
                        if cloud and i == 1:
                            print(
                                "QA cloud",
                                events[-1]["engine"],
                                len(generated),
                                events[-1].get("latencyMs"),
                                str(generated[0])[:160] if generated else "no response",
                                flush=True,
                            )
                            assert (
                                len(generated) == 1
                                and generated[0] == answer
                                and "LLM" in events[-1]["engine"]
                            )
                        assert expected.casefold() in answer.casefold(), expected
                        latest = (
                            page.get_by_role("log", name="Hội thoại UTH Assistant")
                            .locator('[data-sender="bot"]')
                            .last
                        )
                        expect(latest).to_contain_text(
                            re.compile(re.escape(expected), re.IGNORECASE)
                        )
                        expect(latest).to_be_visible()
                        expect(field).to_be_enabled()
                        for target in [field, page.get_by_title("Gửi câu hỏi")]:
                            box = target.bounding_box()
                            assert (
                                box
                                and box["x"] >= 0
                                and box["x"] + box["width"] <= width + 1
                                and box["y"] + box["height"] <= height + 1
                            ), box
                    if role == "student" and width < 500:
                        page.get_by_text("Tài liệu đối chiếu", exact=True).click()
                        expect(latest.locator("details li")).to_have_count(2)
                    if role == "guest" and not cloud:
                        # End the HTTP body before the final SSE event, as on a dropped connection.
                        page.route(
                            "**/api/v1/chat/stream",
                            lambda route: route.fulfill(
                                content_type="text/event-stream",
                                body='data: {"chunk":"Sai dữ liệu thử","done":false}\n\n',
                            ),
                            times=1,
                        )
                        field.fill("Tra cứu lại")
                        field.press("Enter")
                        expect(field).to_be_enabled()
                        expect(
                            page.get_by_text("phản hồi bị gián đoạn", exact=False)
                        ).to_be_visible()
                        expect(page.get_by_text("Sai dữ liệu thử")).to_have_count(0)
                        field.fill("Cảm ơn nha")
                        field.press("Enter")
                        expect(page.get_by_text("Không có gì nha!")).to_be_visible()
                    if role == "student" and width > 500:
                        # Start this independent queue test in a fresh 1.5 s burst window.
                        time.sleep(1.6)
                        # Hold one real request while the user sends two shorter follow-ups.
                        held = []
                        sent = []
                        page.on(
                            "request",
                            lambda r: (
                                sent.append(r.post_data_json)
                                if r.url.endswith("/chat/stream")
                                else None
                            ),
                        )
                        page.route(
                            await_response, lambda route: held.append(route), times=1
                        )
                        burst = [
                            "Lịch học thứ 5 của mình?",
                            "Ai dạy vậy?",
                            "Còn thứ 6?",
                        ]
                        field.fill(burst[0])
                        with page.expect_request(await_response):
                            field.press("Enter")
                        expect(field).to_be_enabled(timeout=2000)
                        for msg in burst[1:]:
                            field.fill(msg)
                            field.press("Enter")
                        expect(page.get_by_text("2 tin đang chờ")).to_be_visible()
                        assert len(sent) == 1
                        held[0].continue_()
                        expect(latest).to_contain_text("A3.401", timeout=10000)
                        expect(page.get_by_role("log")).to_have_attribute(
                            "aria-busy", "false"
                        )
                        assert [r["message"] for r in sent] == burst
                        for idx, expected_text in enumerate(
                            ["B1.105", "Lê Minh Tuấn"], 1
                        ):
                            prev = sent[idx]["history"]
                            assert prev[-2]["text"] == burst[idx - 1]
                            assert expected_text in prev[-1]["text"], prev[-1]
                        print("QA ordered burst", len(sent), flush=True)
                        page.route(
                            await_response, lambda route: held.append(route), times=1
                        )
                        field.fill("Xem GPA của mình")
                        with page.expect_request(await_response):
                            field.press("Enter")
                        field.fill("Hỏi thêm về GPA")
                        field.press("Enter")
                        page.get_by_text("Hủy hàng chờ").click()
                        page.get_by_title("Dừng phản hồi").click()
                        expect(
                            page.get_by_text("Đã dừng phản hồi", exact=False)
                        ).to_be_visible()
                        held[-1].abort()
                        field.fill("Phòng nào ấy nhỉ?")
                        field.press("Enter")
                        expect(latest).to_contain_text("A3.401")
                        assert (
                            len(sent) == 5
                            and sent[-1]["history"][-2]["text"] == burst[-1]
                        )
                        print("QA cancelled turn excluded", flush=True)
                        page.get_by_role(
                            "button", name="Mở ngay", exact=True
                        ).last.click()
                        expect(
                            page.get_by_text(
                                "Thời Khóa Biểu & Lịch Học UTH", exact=True
                            )
                        ).to_be_visible()
                        print("QA completed schedule action", flush=True)
                        continue
                    if role == "parent":
                        expect(
                            page.get_by_role("button", name="Mở ngay", exact=True)
                        ).to_have_count(0)
                    page.get_by_title("Đóng trợ lý ảo").click()
                    expect(field).to_be_hidden()
                    if role == "parent":
                        for sample in ["056205008345", "056204001234"]:
                            page.get_by_title("Thoát phiên làm việc phụ huynh").click()
                            page.get_by_role("button", name=re.compile(sample)).click()
                            page.get_by_role(
                                "button", name="Tra cứu kết quả học tập"
                            ).click()
                            expect(
                                page.get_by_title("Thoát phiên làm việc phụ huynh")
                            ).to_be_visible()
                            launcher.tap()
                            expect(field).to_be_visible()
                            expect(
                                page.get_by_text(
                                    "Điểm giữa kỳ và cuối kỳ môn Java của cháu?",
                                    exact=True,
                                )
                            ).to_have_count(0)
                            page.get_by_title("Đóng trợ lý ảo").click()
                    if role == "student" and width < 500:
                        launcher.press("Enter")
                        expect(field).to_be_visible()
                    print("QA completed", role, width, flush=True)
                except Exception as exc:
                    errors.append((role, width, type(exc).__name__))
                    print("QA ERROR", role, width, str(exc)[:465], flush=True)
                finally:
                    page.close()
        finally:
            browser.close()
            server.should_exit = True
            thread.join(timeout=5)
        print("QA errors", errors, flush=True)
        return int(bool(errors))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode",
        choices=[
            "demo",
            "demo-online",
            "browser",
            "openai",
            "gemini",
            "browser-openai",
            "browser-gemini",
        ],
    )
    parser.add_argument("--isolated", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.isolated:
        sys.exit(launch(args.mode))
    assert (
        Path(os.environ["UTH_QA_DIR"]) == Path.cwd() == Path(__file__).parent
        and os.environ["DATABASE_URL"] == "sqlite://"
    )
    logging.disable(logging.CRITICAL)
    from backend.app.db.session import engine
    from backend.app.main import app

    assert Path(engine.url.database).resolve().parent == Path.cwd() / "backend/data"
    if args.mode in ("demo", "demo-online"):
        import uvicorn

        if args.mode == "demo-online":
            from backend.app.services.gemini_ai import is_ai_available
            from backend.app.api.v1.admin import bot_config

            if not is_ai_available():
                raise RuntimeError("AI clients unavailable")
            bot_config["enableFastCache"] = False
        align_demo_week()
        mount_demo_ui(app)
        print("UTH demo: http://127.0.0.1:8765/login (Ctrl+C to stop)", flush=True)
        logging.disable(logging.NOTSET)
        uvicorn.run(app, host="127.0.0.1", port=8765, access_log=False)
        sys.exit(0)
    sys.exit(
        browser_check(app, args.mode)
        if args.mode.startswith("browser")
        else online(app, args.mode)
    )
