"""Offline provider routing and token isolation."""
import asyncio
import os
from unittest.mock import patch

import httpx
from backend.app.services import gemini_ai as ai


async def check():
    with patch.object(ai.time, "monotonic", return_value=0) as clock:
        circuit = ai.CircuitBreaker(transient_seconds=12)
        for _ in range(3):
            circuit.record_failure()
        assert not circuit.can_execute()
        clock.return_value = 12
        assert circuit.can_execute() and not circuit.can_execute()
        circuit.record_failure()
        clock.return_value = 35
        assert not circuit.can_execute()
        clock.return_value = 36
        assert circuit.can_execute()
        circuit.record_success()
        assert circuit.can_execute()
        circuit.record_failure(is_quota_exceeded=True)
        clock.return_value = 95
        assert not circuit.can_execute()
        clock.return_value = 96
        assert circuit.can_execute()

    calls = []
    status = 200

    async def post(client, url, *, headers, json):
        calls.append(url)
        request = httpx.Request("POST", url)
        if url == "https://api.fableaiapi.com/v1/messages":
            assert headers["Authorization"] == "Bearer fake-fable"
            assert json["system"] == "rules" and json["messages"][-1]["content"] == "hello"
            return httpx.Response(status, request=request, json={"content": [
                {"type": "thinking", "thinking": "hidden"}, {"type": "text", "text": "Fable"}]})
        assert headers["Authorization"] == "Bearer fake-other"
        return httpx.Response(200, request=request, json={"choices": [{"message": {"content": "backup"}}]})

    with patch.object(httpx.AsyncClient, "post", post), patch.multiple(
        ai, FABLE_TOKEN="fake-fable", OPENAI_API_KEY="fake-other", GROQ_API_KEY="",
        _gemini_client=None, breakers={p: ai.CircuitBreaker() for p in ai.DEFAULT_ORDER}
    ), patch.dict(os.environ, AI_PROVIDER_PRIORITY="fable,openai,fable"):
        args = dict(prompt="hello", system_instruction="rules", use_cache=False)
        assert await ai.generate_response(**args) == "Fable"
        assert ai.last_model.get() == ai.FABLE_MODEL
        assert len(calls) == 1
        os.environ["AI_PROVIDER_PRIORITY"] = "openai,fable"
        assert await ai.generate_response(**args) == "backup"
        assert len(calls) == 2
        os.environ["AI_PROVIDER_PRIORITY"] = "fable,openai"
        status = 429
        assert "".join([s async for s in ai.generate_stream_response(**args)]) == "backup"
        assert len(calls) == 4
        assert await ai.generate_response(**args) == "backup" and len(calls) == 5
        ai.OPENAI_API_KEY = ""
        assert await ai.generate_response(**args) is None
        ai.FABLE_TOKEN = ""
        assert not ai.is_ai_available()


if __name__ == "__main__":
    asyncio.run(check())
    print("Routing OK")
