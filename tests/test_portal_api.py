"""Functional checks for the disposable SQLite copy made by run_isolated.py."""
import os
from pathlib import Path

assert os.environ.get("APP_ENV") == "test" and os.environ.get("DATABASE_URL") == "sqlite://"
os.environ["BOTUTH_SCHEDULER"] = "0"
os.environ["BOTUTH_BACKUP_DIR"] = str(Path.cwd() / "backend/data/qa-backups")
from fastapi.testclient import TestClient
from backend.app.main import app, is_postgres
from backend.app.db.session import engine

assert not is_postgres and Path(engine.url.database).resolve().is_relative_to(Path.cwd())
client = TestClient(app, raise_server_exceptions=False)
failures = []


def call(method, path, token="", payload=None, expected=200):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = client.request(method, "/api/v1/" + path, headers=headers, json=payload)
    data = r.json() if "application/json" in r.headers.get("content-type", "") else {}
    if r.status_code != expected or (expected == 200 and data.get("success") is False):
        failures.append((method, path, r.status_code, expected, str(data.get("detail", ""))[:140]))
        print("FAIL", failures[-1])
    return data


m = "056205001234"
student = call("POST", "auth/login", payload={"username": m, "password": "123456"})["token"]
parent = call("POST", "parent/verify", payload={"mssv": m, "birthDate": "15/08/2005"})["token"]
admin = call("POST", "auth/login", payload={"username": "admin", "password": "Admin@123"})["token"]
a = call("GET", "student/assignments", student)["data"][0]["id"]
call("POST", f"student/assignments/{a}/submit", student, {"submissionNote": "QA"})
assert call("GET", "student/dashboard", student)["data"]["assignments"][0]["status"] == "submitted"
for path in ("students", "stats", "config", "knowledge", "knowledge/duplicates", "audit-logs", "system/metrics", "backup/history", "backup/dashboard"):
    call("GET", "admin/" + path, admin)
test = {"mssv": "056299999991", "name": "QA Student"}
call("POST", "admin/students", admin, test)
path = "admin/students/" + test["mssv"]
call("GET", path, admin)
call("PUT", path, admin, {"name": "QA Updated"})
call("DELETE", path, admin)
call("POST", "admin/students/batch", admin, {"students": [{**test, "mssv": "056299999992"}]})
doc = {"question": "Bài kiểm thử thử nghiệm UTH?", "answer": "Dữ liệu kiểm thử UTH", "category": "QA", "keywords": ["test"]}
kid = call("POST", "admin/knowledge", admin, doc)["data"]["id"]
call("PUT", "admin/knowledge/" + kid, admin, {**doc, "answer": "Updated"})
call("POST", "admin/knowledge/batch", admin, [{**doc, "question": "QA import tài liệu khác"}])
call("POST", "admin/knowledge/resolve-duplicate", admin, {"action": "dismiss", "keep_id": kid})
call("DELETE", "admin/knowledge/" + kid, admin)
call("POST", "admin/config", admin, {"temperature": 0.2})
call("POST", "admin/test-query", admin, {"query": "Xin chào", "role": "guest"})
for action in ["train-knowledge", "security/reset", "system/flush-audit"]:
    call("POST", "admin/" + action, admin, {})
assert call("GET", "admin/backup/config", admin)["data"]["scheduler_available"] is False
call("POST", "admin/backup/config", admin, {"auto_backup_enabled": False})
bid = call("POST", "admin/backup/create", admin, {"scope": "full"})["data"]["id"]
base = "admin/backup/" + bid
call("POST", base + "/verify", admin)
call("GET", base + "/download", admin)
call("POST", base + "/restore", admin, {"mode": "dry_run"})
call("POST", base + "/restore", admin, {"mode": "invalid"}, 422)
call("POST", base + "/restore", admin, {"mode": "live"}, 400)
call("POST", base + "/restore", admin, {"mode": "live", "confirmationText": "XAC NHAN KHOI PHUC"})
call("DELETE", base, admin)
call("GET", "parent/student-summary", parent)
call("GET", "student/dashboard", parent, expected=403)
call("GET", "admin/config", expected=401)
call("GET", "admin/knowledge", student, expected=403)
call("POST", "auth/sync-admin-token", expected=401)
call("POST", "auth/quick-login", payload={"role":"admin"}, expected=403)
from datetime import datetime
from backend.app.services.backup_service import scheduled_today

assert scheduled_today("weekly", datetime(2026, 6, 1))
assert scheduled_today("monthly", datetime(2026, 6, 1))
assert not scheduled_today("weekly", datetime(2026, 6, 2))
assert not scheduled_today("monthly", datetime(2026, 6, 8))
from unittest.mock import patch
from backend.app.api.v1.chat import security_shield

# Exercise routing without exhausting the per-user quota in this in-process test.
for question, target in [
    ("Dẫn mình tới bảng điểm", "grades"),
    ("Mở giúp mình thời khóa biểu", "full-schedule"),
    ("mo muc dang ky hoc phan", "course-registration"),
    ("Mình nộp bài ở đâu?", "elearning"),
    ("Mở thẻ sinh viên", "card"),
    ("Mở giúp mình mục công nợ", "debt"),
    ("Đưa mình đến hỗ trợ trực tuyến", "service"),
    ("Mở chương trình khung", "curriculum"),
    ("Mở thông báo", "notifications"),
    ("Mở trang thanh toán", "payment"),
    ("Mở giúp mình luôn", "grades"),
]:
    with patch.object(security_shield, "check_access", return_value=(True, "", 0)):
        response = call("POST", "chat/student", student, {
            "message": question, "role": "student", "studentContext": {"mssv": m},
            "history": [{"role": "user", "text": "GPA của mình thế nào?"}]
        })
    assert (response["data"]["metadata"].get("action") or {}).get("target") == target, question
assert not failures, failures
print("Portal API tests OK")
