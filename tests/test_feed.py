from __future__ import annotations

from datetime import UTC, datetime

import httpx
import pytest
from tenacity import wait_none

from footmercato_digest.feed import FeedError, FeedUnavailableError, fetch_feed, parse_feed

# Même politique de retry, sans les attentes.
fetch_feed_fast = fetch_feed.retry_with(wait=wait_none())  # type: ignore[attr-defined]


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


def test_fetch_feed_does_not_retry_permanent_error() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with (
        httpx.Client(transport=transport) as client,
        pytest.raises(FeedError, match="404") as excinfo,
    ):
        fetch_feed_fast(client, "https://example.test/feed")
    assert not isinstance(excinfo.value, FeedUnavailableError)
    assert len(calls) == 1


def test_fetch_feed_retries_transient_error_then_succeeds(feed_xml: bytes) -> None:
    responses = iter(
        [httpx.Response(503), httpx.Response(503), httpx.Response(200, content=feed_xml)]
    )
    transport = httpx.MockTransport(lambda request: next(responses))
    with httpx.Client(transport=transport) as client:
        assert len(fetch_feed_fast(client, "https://example.test/feed")) == 3


def test_fetch_feed_gives_up_with_unavailable_error() -> None:
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(503)

    transport = httpx.MockTransport(handler)
    with (
        httpx.Client(transport=transport) as client,
        pytest.raises(FeedUnavailableError, match="503"),
    ):
        fetch_feed_fast(client, "https://example.test/feed")
    assert len(calls) == 4


def test_fetch_feed_wraps_transport_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    transport = httpx.MockTransport(handler)
    with (
        httpx.Client(transport=transport) as client,
        pytest.raises(FeedUnavailableError, match="injoignable"),
    ):
        fetch_feed_fast(client, "https://example.test/feed")


def test_fetch_feed_ok(feed_xml: bytes) -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=feed_xml))
    with httpx.Client(transport=transport) as client:
        assert len(fetch_feed(client, "https://example.test/feed")) == 3
