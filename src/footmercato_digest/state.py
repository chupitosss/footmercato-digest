"""État persistant (vidéos déjà traitées), stocké en JSON et versionné dans le repo."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

Status = Literal["sent", "failed", "skipped", "pending"]
_TERMINAL: frozenset[Status] = frozenset({"sent", "failed", "skipped"})


class VideoRecord(BaseModel):
    status: Status
    attempts: int = 0
    updated_at: datetime
    last_error: str | None = None


class State(BaseModel):
    version: int = 1
    initialized_at: datetime | None = None
    videos: dict[str, VideoRecord] = Field(default_factory=dict)

    @property
    def is_initialized(self) -> bool:
        return self.initialized_at is not None

    def is_done(self, video_id: str) -> bool:
        record = self.videos.get(video_id)
        return record is not None and record.status in _TERMINAL

    def mark_sent(self, video_id: str, now: datetime) -> None:
        attempts = self._attempts(video_id) + 1
        self.videos[video_id] = VideoRecord(status="sent", attempts=attempts, updated_at=now)

    def mark_skipped(self, video_id: str, now: datetime) -> None:
        self.videos[video_id] = VideoRecord(status="skipped", updated_at=now)

    def mark_failure(self, video_id: str, error: str, now: datetime, max_attempts: int) -> bool:
        """Enregistre un échec. Retourne True si on abandonne définitivement cette vidéo."""
        attempts = self._attempts(video_id) + 1
        gave_up = attempts >= max_attempts
        self.videos[video_id] = VideoRecord(
            status="failed" if gave_up else "pending",
            attempts=attempts,
            updated_at=now,
            last_error=error[:500],
        )
        return gave_up

    def prune(self, keep: int = 300) -> None:
        """Garde les `keep` entrées les plus récentes pour que le fichier reste petit."""
        if len(self.videos) <= keep:
            return
        recent = sorted(self.videos.items(), key=lambda kv: kv[1].updated_at, reverse=True)
        self.videos = dict(recent[:keep])

    def _attempts(self, video_id: str) -> int:
        record = self.videos.get(video_id)
        return record.attempts if record else 0


def load_state(path: Path) -> State:
    if not path.exists():
        return State()
    return State.model_validate_json(path.read_text(encoding="utf-8"))


def save_state(path: Path, state: State) -> None:
    """Écriture atomique : jamais de fichier à moitié écrit, même si le job est tué."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    videos = dict(sorted(state.videos.items()))  # ordre stable => diffs git lisibles
    payload = state.model_copy(update={"videos": videos}).model_dump_json(indent=2)
    tmp.write_text(payload + "\n", encoding="utf-8")
    tmp.replace(path)
