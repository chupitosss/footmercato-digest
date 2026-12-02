"""Mise en forme des messages (HTML Telegram)."""

from __future__ import annotations

import html

from footmercato_digest.models import Summary, Video

MAX_MESSAGE_LENGTH = 4096


def _text(value: str) -> str:
    """Échappe <, > et & (les apostrophes restent lisibles hors attributs)."""
    return html.escape(value, quote=False)


def format_summary(video: Video, summary: Summary) -> str:
    """Message HTML Telegram. Tout le contenu dynamique est échappé."""
    lines = [f"⚽ <b>{_text(summary.headline)}</b>", ""]
    lines += [f"• {_text(b)}" for b in summary.bullets]
    lines += ["", f'▶️ <a href="{html.escape(video.short_url)}">{_text(video.title)}</a>']
    return "\n".join(lines)[:MAX_MESSAGE_LENGTH]


def format_alert(text: str) -> str:
    return f"⚠️ <b>FootMercato Digest</b>\n{_text(text)}"[:MAX_MESSAGE_LENGTH]
