from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest

from footmercato_digest.feed import FeedError, fetch_feed, parse_feed


def test_parse_feed_extracts_complete_entries(feed_xml: bytes) -> None:
    videos = parse_feed(feed_xml)

    assert [v.video_id for v in videos] == ["DBNgeGLkgtY", "bliaIm29rxs", "vruv_ZV66VY"]
    first = videos[0]
    assert first.url == "https://www.youtube.com/watch?v=DBNgeGLkgtY"
    assert first.published == datetime(2026, 12, 2, 16, 26, 30, tzinfo=UTC)
    assert "Nico Williams" in first.description
    assert videos[1].title.startswith("Gros CLASH entre Mbappé et un streamer & Neymar")


def test_parse_feed_rejects_invalid_xml() -> None:
    with pytest.raises(FeedError):
        parse_feed(b"<not-xml")


def test_fetch_feed_raises_on_http_error() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    with httpx.Client(transport=transport) as client, pytest.raises(FeedError, match="500"):
        fetch_feed(client, "https://example.test/feed")


def test_fetch_feed_ok(feed_xml: bytes) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=feed_xml))
    with httpx.Client(transport=transport) as client:
        assert len(fetch_feed(client, "https://example.test/feed")) == 3
