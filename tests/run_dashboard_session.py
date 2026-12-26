"""Run with Python Playwright and Chrome after npm run build in frontend."""
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

DIST = Path(__file__).resolve().parents[1] / "frontend/dist"
ORIGIN = "https://portal.test"


def check(browser, mode):
    page = browser.new_page()
    page.set_default_timeout(9000)
    calls = []
    student = {"mssv": "056205001234", "name": "Test Student"}
    saved = {"student": student, "role": "student", "loginTime": "2026-01-01"}
    page.add_init_script("""localStorage.setItem('uth_session_data', JSON.stringify(%s));
        localStorage.setItem('uth_session_auth','true');
        localStorage.setItem('uth_user_role','student');
        %s""" % (json.dumps(saved), "" if mode == "missing" else
                 "localStorage.setItem('uth_jwt_token','test-session');"))

    def route(r):
        path = urlsplit(r.request.url).path
        if path.startswith("/api/"):
            calls.append(path)
            if path.endswith("/auth/me"):
                assert r.request.headers.get("authorization") == "Bearer test-session"
                if mode == "offline" and calls.count(path) == 1:
                    return r.fulfill(status=503, json={})
                return r.fulfill(json={"authenticated": mode != "stale",
                                       "user": {"role": "student"}, "student": student})
            if path.endswith("/dashboard"):
                assert r.request.headers.get("authorization") == "Bearer test-session"
                if mode == "expired":
                    return r.fulfill(status=401, json={})
                return r.fulfill(json={"success": True, "data": {
                    "profile": student, "schedule": [], "assignments": [], "grades": {"semesters": []}}})
            return r.fulfill(json={})
        if not r.request.url.startswith(ORIGIN + "/"):
            return r.abort()
        file = DIST / path.lstrip("/")
        if not file.resolve().is_relative_to(DIST.resolve()):
            return r.abort()
        r.fulfill(path=file if file.is_file() else DIST / "index.html")

    page.route("**/*", route)
    page.goto(ORIGIN + "/portal", wait_until="domcontentloaded")
    if mode == "offline":
        page.get_by_text("Thử lại", exact=True).click()
    if mode in ("valid", "offline"):
        page.locator('button[title^="Tài khoản:"]').wait_for()
        page.wait_for_timeout(400)
        assert page.evaluate("localStorage.getItem('uth_jwt_token')") == "test-session"
    else:
        page.get_by_text("Phiên đăng nhập không còn hợp lệ.", exact=False).wait_for()
        assert page.evaluate("localStorage.getItem('uth_jwt_token')") is None
        assert page.evaluate("localStorage.getItem('uth_session_data')") is None
    assert calls.count("/api/v1/student/dashboard") == int(mode in ("valid", "offline", "expired")), calls
    page.close()
    print(mode, "OK")


if __name__ == "__main__":
    assert (DIST / "index.html").exists()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        for case in ("missing", "stale", "expired", "valid", "offline"):
            check(browser, case)
        browser.close()
