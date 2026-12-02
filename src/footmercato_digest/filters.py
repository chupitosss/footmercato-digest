"""Sélection des vidéos à traiter."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

from footmercato_digest.models import Video
from footmercato_digest.state import State


def is_short(video: Video) -> bool:
    """Garde-fou : le flux UULF exclut déjà les Shorts, on revérifie via l'URL."""
    return "/shorts/" in video.url


def select_videos(
    videos: Iterable[Video],
    state: State,
    *,
    now: datetime,
    max_age: timedelta,
    limit: int,
) -> list[Video]:
    """Vidéos nouvelles, récentes, non-Shorts, de la plus ancienne à la plus récente."""
    candidates = [
        v
        for v in videos
        if not is_short(v) and not state.is_done(v.video_id) and now - v.published <= max_age
    ]
    candidates.sort(key=lambda v: v.published)
    return candidates[:limit]
