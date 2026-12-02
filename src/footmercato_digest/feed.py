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
    retry=retry_if_exception_type(httpx.TransportError),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, max=20),
    reraise=True,
)
def fetch_feed(client: httpx.Client, url: str) -> list[Video]:
    response = client.get(url)
    if response.status_code != httpx.codes.OK:
        raise FeedError(f"Flux RSS indisponible (HTTP {response.status_code})")
    return parse_feed(response.content)
