"""Orchestration : flux -> sélection -> résumé -> notification -> état.

Ne dépend que des interfaces (Summarizer, Notifier) : testable sans réseau.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from footmercato_digest.filters import select_videos
from footmercato_digest.models import Video
from footmercato_digest.notifier.base import Notifier
from footmercato_digest.state import State
from footmercato_digest.summarizer.base import Summarizer

log = logging.getLogger(__name__)


@dataclass
class RunReport:
    sent: list[str] = field(default_factory=list)
    retry_later: list[str] = field(default_factory=list)
    gave_up: list[str] = field(default_factory=list)
    bootstrapped: list[str] = field(default_factory=list)


def bootstrap(state: State, videos: Sequence[Video], now: datetime) -> list[str]:
    """Premier lancement : on ignore l'historique du flux, sauf la vidéo la plus récente
    (qui sert de test de bout en bout). Évite de recevoir 15 résumés d'un coup."""
    if state.is_initialized:
        return []
    state.initialized_at = now
    history = sorted(videos, key=lambda v: v.published)[:-1]
    for video in history:
        state.mark_skipped(video.video_id, now)
    return [v.video_id for v in history]


def process_video(
    video: Video,
    *,
    summarizer: Summarizer,
    notifier: Notifier,
) -> None:
    summary = summarizer.summarize(video)
    notifier.send_summary(video, summary)


def run(
    videos: Sequence[Video],
    state: State,
    *,
    summarizer: Summarizer,
    notifier: Notifier,
    now: datetime,
    max_age: timedelta,
    max_videos: int,
    max_attempts: int,
    checkpoint: Callable[[State], None] = lambda _state: None,
) -> RunReport:
    report = RunReport(bootstrapped=bootstrap(state, videos, now))
    selected = select_videos(videos, state, now=now, max_age=max_age, limit=max_videos)
    log.info("%d vidéo(s) dans le flux, %d à traiter", len(videos), len(selected))

    for video in selected:
        try:
            process_video(video, summarizer=summarizer, notifier=notifier)
        # Isole chaque vidéo : un échec (quel qu'il soit) ne bloque pas les suivantes.
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
            log.warning("Échec pour %s : %s", video.video_id, error)
            if state.mark_failure(video.video_id, error, now, max_attempts):
                report.gave_up.append(video.video_id)
                _alert(notifier, f"Abandon après {max_attempts} essais : {video.title}\n{error}")
            else:
                report.retry_later.append(video.video_id)
        else:
            state.mark_sent(video.video_id, now)
            report.sent.append(video.video_id)
        checkpoint(state)  # persiste après chaque vidéo : pas de doublon si le job est tué

    state.prune()
    return report


def _alert(notifier: Notifier, text: str) -> None:
    try:
        notifier.send_alert(text)
    except Exception:
        log.exception("Impossible d'envoyer l'alerte")
