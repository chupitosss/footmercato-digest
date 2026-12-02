"""Configuration typée, lue depuis les variables d'environnement (ou un fichier .env en local)."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

FOOT_MERCATO_CHANNEL_ID = "UCrzDtXyuSBch2u_31JJj-Dw"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    youtube_channel_id: str = Field(default=FOOT_MERCATO_CHANNEL_ID, pattern=r"^UC[\w-]{22}$")

    gemini_api_key: SecretStr
    gemini_model: str = "gemini-3.8-flash"
    # Utilisé si le modèle principal est surchargé (503) ou en quota dépassé (429).
    gemini_fallback_model: str = "gemini-3.6-flash"

    # Optionnels pour permettre un --dry-run sans bot Telegram configuré.
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None

    state_file: Path = Path("state/state.json")
    max_attempts: int = Field(default=3, ge=1)
    max_videos_per_run: int = Field(default=3, ge=1)
    max_video_age_hours: int = Field(default=48, ge=1)
    http_timeout_seconds: float = Field(default=20.0, gt=0)

    @property
    def feed_url(self) -> str:
        """Flux RSS de la playlist « vidéos longues » (UULF) : YouTube y exclut Shorts et lives."""
        playlist_id = "UULF" + self.youtube_channel_id.removeprefix("UC")
        return f"https://www.youtube.com/feeds/videos.xml?playlist_id={playlist_id}"
