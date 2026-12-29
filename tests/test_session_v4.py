"""Regression: keep preferences separate from school data across a long chat."""

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

from backend.app.services import session_v4 as v
from backend.app.services.uth_scope import allowed

students = json.loads(
    Path("backend/data/students_seed.json").read_text(encoding="utf8")
)
a, b = students[:2]
a["mssv"] = "111111111111"
b["mssv"] = "222222222222"
history = [
    dict(role="user", text="Hồ sơ xin phúc khảo ở đâu?"),
    dict(role="model", text="Tra trên cổng."),
] * 20


async def call(q, t=None, student=a, role="student"):
    assert allowed(q, history), q
    result = await v.respond(q, history, role, student, t)
    assert result, q
    (answer, _, _), token = result
    return answer.text, token or t


async def test():
    text, token = await call(
        "Kế hoạch đăng ký kỳ tới 12 tín chỉ, ngân sách 14 triệu, ưu tiên Kiến trúc Microservices, tránh thứ 6."
    )
    assert token and "13,440,000" in text and "Thứ 6" not in text, text
    text, token = await call(
        "Đổi từ tránh thứ 6 sang tránh thứ 3, nâng lên 15 tín chỉ, ngân sách 17 triệu, ưu tiên Điện toán đám mây AWS.",
        token,
    )
    assert "Thứ 3" not in text and "16,800,000" in text and "V01035" in text, text
    text, _ = await call(
        "Chốt lại giúp mình bộ ràng buộc đăng ký mới nhất sau khi mình vừa đổi ý gồm những gì?",
        token,
    )
    assert "thứ 3" in text and "thứ 6" not in text and "AWS" in text, text
    text, _ = await call("Nhắc lại ràng buộc đăng ký ban đầu trước khi đổi ý?", token)
    assert "thứ 6" in text and "14,000,000" in text, text
    text, _ = await call(
        "Áp dụng bộ ràng buộc đã chốt, gợi ý lịch đăng ký kèm dự trù học phí", token
    )
    assert "16,800,000" in text and "Thứ 3" not in text, text
    for role, profile, t in [
        ("student", b, token),
        ("parent", a, token),
        ("student", a, token + "corrupt"),
    ]:
        assert not v.restore(t, role, profile, [], v.ac.snapshot(profile)).initial
    assert not allowed("Giải hộ mình bài tập này để nộp lấy điểm", history)
    g, t = await call(
        "Hệ đại trà ngân sách mỗi kỳ 9 triệu 300 nghìn. Nếu học 17 tín chỉ thì hết bao nhiêu?",
        None,
        None,
        "guest",
    )
    assert "545,000" in g, g
    g, t = await call(
        "Nếu thêm một tín chỉ nữa thì còn vừa ngân sách mình vừa nói không?",
        t,
        None,
        "guest",
    )
    assert "30,000" in g, g
    g, t = await call(
        "Mỗi kỳ mình có 8 triệu rưỡi, học được tối đa mấy tín chỉ hệ đó?",
        t,
        None,
        "guest",
    )
    assert "16 TC" in g, g
    g, t = await call(
        "Nếu tăng lên 17 tín chỉ thì thiếu bao nhiêu so với khoản đó?", t, None, "guest"
    )
    assert "255,000" in g, g
    with (
        patch.object(v.ai, "is_ai_available", return_value=True),
        patch.object(
            v.ai,
            "generate_response",
            AsyncMock(
                return_value='{"tool":"plan","priority":"V01034","days":"clear"}'
            ),
        ) as model,
    ):
        text, _ = await call("Áp dụng kế hoạch đã chốt để xếp lịch đăng ký", token)
        assert "Thứ 3" not in text and "16,800,000" in text, text
        assert (
            model.called
            and a["mssv"] not in str(model.call_args)
            and a["name"] not in str(model.call_args)
        )


asyncio.run(test())
