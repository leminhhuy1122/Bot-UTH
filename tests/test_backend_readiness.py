"""Run with tests/run_isolated.py. Never call the hosted database in this suite."""

import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from backend.app.db import session
from backend.app.main import app


class BackendReadiness(unittest.TestCase):
    def test_render_and_monitor_paths(self):
        client = TestClient(app)
        for path in ("/", "/api/health"):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["status"], "healthy")
                head = client.head(path, headers={"Origin": "https://botuth.xyz"})
                self.assertEqual(head.status_code, 200)
                self.assertEqual(head.content, b"")
                self.assertEqual(head.headers["access-control-allow-origin"], "https://botuth.xyz")
                self.assertEqual(client.post(path).status_code, 405)

    def test_unavailable_database_is_not_healthy(self):
        client = TestClient(app)
        with patch.object(session.engine, "connect", side_effect=OperationalError("hidden", {}, Exception())):
            for path in ("/", "/api/health"):
                self.assertEqual(client.head(path).status_code, 503)
                response = client.get(path)
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("hidden", response.text)
                self.assertNotIn("healthy", response.text)
            self.assertEqual(client.post("/api/v1/auth/login", json={"username":"test","password":"test"}).status_code, 503)
        self.assertEqual(client.get("/api/health").status_code, 200)

    def test_production_never_uses_local_files(self):
        for url in ("", "sqlite://", "bad-url", "postgresql://"):
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                session.postgres_url(url, "", production=True)
        direct = "postgres://user@direct.example/db"
        self.assertEqual(session.postgres_url("", direct, production=True).host, "direct.example")
        self.assertEqual(session.postgres_url("postgresql://user@pool.example/db", direct, production=True).host, "pool.example")
        self.assertIsNone(session.postgres_url("sqlite://", "", production=False))

    def test_retry_transient_connect_only(self):
        import psycopg2

        connection = object()
        dialect = Mock()
        dialect.connect.side_effect = [psycopg2.OperationalError("timeout"), connection]
        with patch("time.sleep") as sleep:
            self.assertIs(session.connect_with_retry(dialect, None, [], {}), connection)
            sleep.assert_called_once()
            dialect.connect.reset_mock()
            dialect.connect.side_effect = psycopg2.OperationalError("timeout")
            with self.assertRaises(psycopg2.OperationalError):
                session.connect_with_retry(dialect, None, [], {})
            self.assertEqual(dialect.connect.call_count, 3)


if __name__ == "__main__":
    unittest.main()
