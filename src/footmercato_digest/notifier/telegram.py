"""Envoi des résumés via un bot Telegram (API Bot, gratuite)."""

from __future__ import annotations

import logging

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from footmercato_digest.models import Summary, Video
from footmercato_digest.notifier.base import NotificationError
from footmercato_digest.notifier.formatting import format_alert, format_summary

log = logging.getLogger(__name__)

_API = "https://api.telegram.org"


class _TransientTelegramError(NotificationError):
    pass


class TelegramNotifier:
    def __init__(self, token: str, chat_id: str, client: httpx.Client) -> None:
        self._url = f"{_API}/bot{token}/sendMessage"
        self._chat_id = chat_id
        self._client = client

    def send_summary(self, video: Video, summary: Summary) -> None:
        self._send(format_summary(video, summary))
        log.info("Résumé envoyé sur Telegram : %s", video.video_id)

    def send_alert(self, text: str) -> None:
        self._send(format_alert(text))

    @retry(
        retry=retry_if_exception(lambda e: isinstance(e, _TransientTelegramError)),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, max=30),
        reraise=True,
    )
    def _send(self, text: str) -> None:
        payload = {
            "chat_id": self._chat_id,
            "text": text,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        # Les erreurs httpx contiennent l'URL, donc le token : on ne les propage jamais.
        try:
            response = self._client.post(self._url, json=payload)
        except httpx.TransportError as exc:
            reason = type(exc).__name__
            raise _TransientTelegramError(f"Erreur réseau Telegram ({reason})") from None

        if response.status_code == httpx.codes.OK:
            return
        description = _safe_description(response)
        message = f"Telegram HTTP {response.status_code} : {description}"
        if response.status_code == httpx.codes.TOO_MANY_REQUESTS or response.status_code >= 500:
            raise _TransientTelegramError(message)
        raise NotificationError(message)


def _safe_description(response: httpx.Response) -> str:
    try:
        return str(response.json().get("description", ""))
    except ValueError:
        return ""
