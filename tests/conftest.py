from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from footmercato_digest.models import Summary, Video

FIXTURES = Path(__file__).parent / "fixtures"
NOW = datetime(2026, 12, 2, 18, 0, tzinfo=UTC)


@pytest.fixture
def feed_xml() -> bytes:
    return (FIXTURES / "feed.xml").read_bytes()


def make_video(video_id: str = "abc123", hours_ago: float = 1, url: str | None = None) -> Video:
    from datetime import timedelta

    return Video(
        video_id=video_id,
        title=f"Titre {video_id}",
        url=url or f"https://www.youtube.com/watch?v={video_id}",
        published=NOW - timedelta(hours=hours_ago),
    )


def make_summary() -> Summary:
    return Summary(headline="Le PSG relance Nico Williams", bullets=["Point 1", "Point 2"])


class FakeSummarizer:
    def __init__(self, fail_for: set[str] | None = None) -> None:
        self.fail_for = fail_for or set()
        self.calls: list[str] = []

    def summarize(self, video: Video) -> Summary:
        self.calls.append(video.video_id)
        if video.video_id in self.fail_for:
            raise RuntimeError("boom")
        return make_summary()


class FakeNotifier:
    def __init__(self) -> None:
        self.summaries: list[str] = []
        self.alerts: list[str] = []

    def send_summary(self, video: Video, summary: Summary) -> None:
        self.summaries.append(video.video_id)

    def send_alert(self, text: str) -> None:
        self.alerts.append(text)
