"""Contrat commun aux canaux de notification."""

from __future__ import annotations

from typing import Protocol

from footmercato_digest.models import Summary, Video
from footmercato_digest.notifier.formatting import format_alert, format_summary


class NotificationError(RuntimeError):
    pass


class Notifier(Protocol):
    def send_summary(self, video: Video, summary: Summary) -> None: ...

    def send_alert(self, text: str) -> None: ...


class ConsoleNotifier:
    """Affiche les messages au lieu de les envoyer (mode --dry-run)."""

    def send_summary(self, video: Video, summary: Summary) -> None:
        print(f"\n----- {video.video_id} -----\n{format_summary(video, summary)}\n")

    def send_alert(self, text: str) -> None:
        print(f"\n{format_alert(text)}\n")
