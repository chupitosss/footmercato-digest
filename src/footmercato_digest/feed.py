"""Lecture du flux RSS (Atom) YouTube."""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from datetime import datetime

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from footmercato_digest.models import Video

log = logging.getLogger(__name__)

_NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


class FeedError(RuntimeError):
    pass


class FeedUnavailableError(FeedError):
    """Indisponibilité passagère du flux (5xx, 429, réseau) : le run suivant rattrapera."""


# Codes que YouTube renvoie quand il est surchargé : temporaires par nature.
_TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})


def parse_feed(xml: str | bytes) -> list[Video]:
    """Transforme le XML du flux en vidéos. Les entrées incomplètes sont ignorées."""
    try:
        root = ET.fromstring(xml)  # flux YouTube ; expat ne résout pas les entités externes
    except ET.ParseError as exc:
        raise FeedError(f"Flux RSS invalide : {exc}") from exc

    videos: list[Video] = []
    for entry in root.findall("atom:entry", _NS):
        video_id = entry.findtext("yt:videoId", namespaces=_NS)
        title = entry.findtext("atom:title", namespaces=_NS)
        published = entry.findtext("atom:published", namespaces=_NS)
        link = entry.find("atom:link[@rel='alternate']", _NS)
        if not (video_id and title and published and link is not None):
            log.warning("Entrée de flux incomplète ignorée (id=%s)", video_id)
            continue
        videos.append(
            Video(
                video_id=video_id,
                title=title.strip(),
                url=link.get("href") or f"https://www.youtube.com/watch?v={video_id}",
                published=datetime.fromisoformat(published),
                description=entry.findtext("media:group/media:description", "", _NS).strip(),
            )
        )
    return videos


@retry(
    retry=retry_if_exception_type(FeedUnavailableError),
    stop=stop_after_attempt(4),
    wait=wait_exponential(multiplier=5, max=30),  # ~5 s, 10 s, 20 s
    reraise=True,
)
def fetch_feed(client: httpx.Client, url: str) -> list[Video]:
    """Lève FeedUnavailableError si le flux reste indisponible après les retries,
    FeedError pour une erreur durable (404, XML invalide…)."""
    try:
        response = client.get(url)
    except httpx.TransportError as exc:
        log.warning("Flux RSS injoignable : %s", exc)
        raise FeedUnavailableError(f"Flux RSS injoignable : {exc}") from exc
    if response.status_code in _TRANSIENT_STATUS:
        log.warning("Flux RSS temporairement indisponible (HTTP %d)", response.status_code)
        raise FeedUnavailableError(f"Flux RSS indisponible (HTTP {response.status_code})")
    if response.status_code != httpx.codes.OK:
        raise FeedError(f"Flux RSS indisponible (HTTP {response.status_code})")
    return parse_feed(response.content)
