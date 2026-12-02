"""Objets métier partagés."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from pydantic import BaseModel, Field


@dataclass(frozen=True, slots=True)
class Video:
    video_id: str
    title: str
    url: str
    published: datetime
    description: str = ""

    @property
    def short_url(self) -> str:
        return f"https://youtu.be/{self.video_id}"


class Summary(BaseModel):
    """Format de sortie imposé au LLM (structured output)."""

    headline: str = Field(description="L'info principale en une phrase courte (12 mots max).")
    bullets: list[str] = Field(
        description="3 à 6 puces factuelles, 20 mots max chacune.",
        min_length=1,
        max_length=8,
    )
