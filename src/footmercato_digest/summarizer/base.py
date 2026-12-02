"""Contrat commun à tous les moteurs de résumé (Gemini aujourd'hui, autre demain)."""

from __future__ import annotations

from typing import Protocol

from footmercato_digest.models import Summary, Video


class SummarizationError(RuntimeError):
    pass


class Summarizer(Protocol):
    def summarize(self, video: Video) -> Summary: ...
