"""Résumé via l'API Gemini, qui analyse directement la vidéo YouTube à partir de son URL.

Aucun téléchargement ni transcript côté runner : on évite ainsi le blocage des IP de
datacenter (GitHub Actions) par YouTube.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from google import genai
from google.genai import errors, types
from pydantic import ValidationError
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from footmercato_digest.models import Summary, Video
from footmercato_digest.summarizer.base import SummarizationError

log = logging.getLogger(__name__)

_TRANSIENT_CODES = frozenset({429, 500, 502, 503, 504})

PROMPT_TEMPLATE = """\
Tu es un journaliste football spécialiste du mercato. Résume cette vidéo de la chaîne \
Foot Mercato pour un lecteur pressé qui veut l'essentiel en 20 secondes.

Règles :
- headline : l'information principale en une phrase de 12 mots maximum, factuelle, sans \
clickbait ni majuscules d'emphase.
- bullets : 3 à 6 puces, 20 mots maximum chacune, une information par puce.
- Donne les faits concrets : joueurs, clubs, montants, durées de contrat, échéances.
- Précise le niveau de certitude quand il est mentionné (officiel, avancé, simple rumeur).
- N'invente rien : si une info n'est pas dans la vidéo, ne l'écris pas.
- Ignore l'autopromotion, les sponsors et les appels à s'abonner.
- Écris en français.

Titre de la vidéo : {title}

Description (peut contenir les chapitres) :
{description}
"""


def _is_transient(exc: BaseException) -> bool:
    return isinstance(exc, errors.APIError) and exc.code in _TRANSIENT_CODES


class GeminiSummarizer:
    """Essaie chaque modèle dans l'ordre : on passe au suivant si le précédent est
    surchargé (503) ou hors quota (429) malgré les retries."""

    def __init__(self, api_key: str, models: Sequence[str], client: Any | None = None) -> None:
        if not models:
            raise ValueError("Au moins un modèle Gemini est requis")
        self._client = client or genai.Client(api_key=api_key)
        self._models = list(dict.fromkeys(models))  # dédoublonne en gardant l'ordre

    def summarize(self, video: Video) -> Summary:
        for index, model in enumerate(self._models):
            try:
                return self._summarize_with(model, video)
            except errors.APIError as exc:
                if not _is_transient(exc) or index == len(self._models) - 1:
                    raise
                log.warning("%s indisponible (%s), bascule sur le modèle suivant", model, exc.code)
        raise AssertionError("unreachable")

    @retry(
        retry=retry_if_exception(_is_transient),
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=10, max=60),
        reraise=True,
    )
    def _summarize_with(self, model: str, video: Video) -> Summary:
        prompt = PROMPT_TEMPLATE.format(
            title=video.title, description=video.description[:3000] or "(vide)"
        )
        log.info("Gemini (%s) : analyse de %s", model, video.video_id)
        response = self._client.models.generate_content(
            model=model,
            contents=types.Content(
                role="user",
                parts=[
                    types.Part(file_data=types.FileData(file_uri=video.url)),
                    types.Part(text=prompt),
                ],
            ),
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=Summary,
                # Basse résolution : suffisant pour du contenu parlé, ~3x moins de tokens.
                media_resolution=types.MediaResolution.MEDIA_RESOLUTION_LOW,
            ),
        )
        return self._parse(response)

    @staticmethod
    def _parse(response: Any) -> Summary:
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, Summary):
            return parsed
        text = getattr(response, "text", None)
        if not text:
            raise SummarizationError("Réponse Gemini vide (vidéo indisponible ou bloquée ?)")
        try:
            return Summary.model_validate_json(text)
        except ValidationError as exc:
            raise SummarizationError(f"Réponse Gemini non conforme : {exc}") from exc
