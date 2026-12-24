"""Attach signed test identities for legacy functional cases, preserving explicit headers."""

import json

from fastapi.testclient import TestClient

from backend.app.core.security import create_access_token


def authenticated_client(app):
    # Legacy scripts run as separate processes. Their sample assignments are dated
    # relative to November 2, not the machine clock.
    from datetime import datetime

    from backend.app.services import dialogue

    dialogue.now_vn = lambda: datetime.fromisoformat("2026-11-02T09:00+07:00")

    def attach_session(request):
        if "authorization" in request.headers or request.method != "POST":
            return
        data = json.loads(request.content)
        code = (data.get("studentContext") or {}).get("mssv")
        role = data.get("role") or request.url.path.split("/")[-1]
        if code and role in ("student", "parent"):
            token = create_access_token({"role": role, "sub": code})
            request.headers["authorization"] = f"Bearer {token}"

    client = TestClient(app)
    client.event_hooks["request"].append(attach_session)
    return client
