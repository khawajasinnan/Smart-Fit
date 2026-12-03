"""The stylist chat on NVIDIA Nemotron with Gemini as backup (2 Dec 2026, the user's choice)."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

import services.chat_orchestrator.main as chat_main
from services.chat_orchestrator import gemini_client, llm
from shared.config import settings
from shared.schemas.chat import ChatRequest
from shared.schemas.errors import AppError


@pytest.fixture
def keys(monkeypatch):
    monkeypatch.setattr(settings, "nvidia_api_key", "nv-test")
    monkeypatch.setattr(settings, "gemini_api_key", "g-test")


def nvidia_ok(seen: list):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        assert request.headers["authorization"] == "Bearer nv-test"
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": '[MOOD: excited]\nMehndi ke liye kurta! [SMARTFIT_SEARCH: {"garment": "kurta"}]',
            "reasoning_content": "hidden thoughts"}}]})
    return handler


def run(handler, req: ChatRequest):
    async def go():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
            return await llm.generate_reply(c, req)
    return asyncio.run(go())


def test_nvidia_answers_first_with_the_stylist_prompt_history_and_photo(keys):
    seen: list = []
    req = ChatRequest(message="kurta for mehndi", stylist="aiza", profile_context="Gender: Female",
                      history=[{"role": "user", "text": "hi"}, {"role": "model", "text": "Hello!"}],
                      images=[{"mime_type": "image/jpeg", "data_base64": "AAAA"}])
    reply = run(nvidia_ok(seen), req)
    assert reply.model == settings.nvidia_chat_model and "[SMARTFIT_SEARCH" in reply
    assert "hidden thoughts" not in reply  # the model's reasoning never reaches the user
    body = seen[0]
    assert body["model"] == settings.nvidia_chat_model
    assert body["chat_template_kwargs"] == {"enable_thinking": False}  # 2.6 s instead of 23 s
    roles = [m["role"] for m in body["messages"]]
    assert roles == ["system", "user", "assistant", "user"]
    assert "Aiza" in body["messages"][0]["content"]
    last = body["messages"][-1]["content"]
    assert last[0]["type"] == "text" and "Gender: Female" in last[0]["text"] and "kurta for mehndi" in last[0]["text"]
    assert last[1] == {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}}


@pytest.mark.parametrize("failure", [429, 500, 503, "timeout", "empty"])
def test_gemini_takes_over_when_nvidia_fails(keys, monkeypatch, failure):
    def handler(request: httpx.Request) -> httpx.Response:
        if failure == "timeout":
            raise httpx.ReadTimeout("slow")
        if failure == "empty":
            return httpx.Response(200, json={"choices": [{"message": {"content": ""}}]})
        return httpx.Response(failure, json={"detail": "busy"})

    async def gemini(_client, _req):
        return "[MOOD: happy] Gemini here"

    monkeypatch.setattr(gemini_client, "generate_reply", gemini)
    reply = run(handler, ChatRequest(message="hi"))
    assert reply == "[MOOD: happy] Gemini here" and reply.model == settings.gemini_model


def test_without_a_gemini_key_an_nvidia_failure_is_a_clear_error(keys, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with pytest.raises(AppError) as err:
        run(lambda r: httpx.Response(429, json={}), ChatRequest(message="hi"))
    assert err.value.status_code == 429


def test_without_an_nvidia_key_gemini_answers_as_before(monkeypatch):
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "g-test")

    async def gemini(_client, _req):
        return "Gemini only"

    monkeypatch.setattr(gemini_client, "generate_reply", gemini)
    reply = run(lambda r: pytest.fail("NVIDIA must not be called"), ChatRequest(message="hi"))
    assert reply == "Gemini only" and reply.model == settings.gemini_model


def test_no_key_at_all_says_so(monkeypatch):
    monkeypatch.setattr(settings, "nvidia_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with pytest.raises(AppError) as err:
        run(lambda r: httpx.Response(200), ChatRequest(message="hi"))
    assert err.value.status_code == 503


def test_the_chat_response_names_the_model_that_answered(monkeypatch):
    async def fake(_client, _req):
        return llm.Reply("[MOOD: wink] Done", "nvidia/test-model")

    monkeypatch.setattr(chat_main, "generate_reply", fake)
    with TestClient(chat_main.app) as c:
        body = c.post("/chat", json={"message": "hi"}).json()
        health = c.get("/health").json()
    assert body["model"] == "nvidia/test-model" and body["mood"] == "wink" and body["reply"] == "Done"
    assert "nvidia_configured" in health
