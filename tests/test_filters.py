from __future__ import annotations

from datetime import timedelta

from conftest import NOW, make_video

from footmercato_digest.filters import is_short, select_videos
from footmercato_digest.state import State

MAX_AGE = timedelta(hours=48)


def test_is_short() -> None:
    assert is_short(make_video(url="https://www.youtube.com/shorts/xyz"))
    assert not is_short(make_video())


def test_select_excludes_shorts_old_and_done_videos() -> None:
    state = State()
    state.mark_sent("done", NOW)
    videos = [
        make_video("ok"),
        make_video("short", url="https://www.youtube.com/shorts/short"),
        make_video("old", hours_ago=72),
        make_video("done"),
    ]

    selected = select_videos(videos, state, now=NOW, max_age=MAX_AGE, limit=10)

    assert [v.video_id for v in selected] == ["ok"]


def test_select_keeps_pending_retries() -> None:
    state = State()
    state.mark_failure("retry", "err", NOW, max_attempts=3)

    selected = select_videos([make_video("retry")], state, now=NOW, max_age=MAX_AGE, limit=10)

    assert [v.video_id for v in selected] == ["retry"]


def test_select_orders_oldest_first_and_limits() -> None:
    videos = [make_video("new", hours_ago=1), make_video("mid", 5), make_video("oldest", 10)]

    selected = select_videos(videos, State(), now=NOW, max_age=MAX_AGE, limit=2)

    assert [v.video_id for v in selected] == ["oldest", "mid"]
