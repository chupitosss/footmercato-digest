from __future__ import annotations

import json

import httpx
import pytest
from conftest import make_summary, make_video

from footmercato_digest.models import Summary
from footmercato_digest.notifier import NotificationError, TelegramNotifier, format_summary

TOKEN = "123456:SECRET-TOKEN"


def test_format_summary_escapes_html() -> None:
    video = make_video("xyz")
    summary = Summary(headline="PSG <3 & co", bullets=["L'offre à 80 M€ <confirmée>"])

    text = format_summary(video, summary)

    assert "<b>PSG &lt;3 &amp; co</b>" in text
    assert "• L'offre à 80 M€ &lt;confirmée&gt;" in text
    assert 'href="https://youtu.be/xyz"' in text


def test_send_summary_posts_expected_payload() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        TelegramNotifier(TOKEN, "42", client).send_summary(make_video(), make_summary())

    body = json.loads(captured[0].content)
    assert captured[0].url.path == f"/bot{TOKEN}/sendMessage"
    assert body["chat_id"] == "42"
    assert body["parse_mode"] == "HTML"


def test_errors_never_leak_the_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"ok": False, "description": "Bad Request: chat not found"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        notifier = TelegramNotifier(TOKEN, "42", client)
        with pytest.raises(NotificationError) as excinfo:
            notifier.send_alert("test")

    assert "chat not found" in str(excinfo.value)
    assert "SECRET" not in str(excinfo.value)


def test_network_error_is_wrapped_without_url() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {request.url}")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        notifier = TelegramNotifier(TOKEN, "42", client)
        notifier._send.retry.sleep = lambda _s: None  # type: ignore[attr-defined]
        with pytest.raises(NotificationError) as excinfo:
            notifier.send_alert("test")

    assert "SECRET" not in str(excinfo.value)
    assert excinfo.value.__cause__ is None
