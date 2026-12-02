from __future__ import annotations

from datetime import timedelta

from conftest import NOW, FakeNotifier, FakeSummarizer, make_video

from footmercato_digest.pipeline import run
from footmercato_digest.state import State


def _run(state: State, videos: list, summarizer: FakeSummarizer, notifier: FakeNotifier):  # type: ignore[no-untyped-def]
    return run(
        videos,
        state,
        summarizer=summarizer,
        notifier=notifier,
        now=NOW,
        max_age=timedelta(hours=48),
        max_videos=3,
        max_attempts=2,
    )


def test_first_run_only_processes_latest_video() -> None:
    state = State()
    videos = [make_video("old", 5), make_video("latest", 1), make_video("mid", 3)]
    notifier = FakeNotifier()

    report = _run(state, videos, FakeSummarizer(), notifier)

    assert notifier.summaries == ["latest"]
    assert sorted(report.bootstrapped) == ["mid", "old"]
    assert state.is_initialized
    assert all(state.is_done(v.video_id) for v in videos)


def test_new_video_is_sent_once() -> None:
    state = State(initialized_at=NOW)
    notifier = FakeNotifier()
    videos = [make_video("new")]

    _run(state, videos, FakeSummarizer(), notifier)
    _run(state, videos, FakeSummarizer(), notifier)

    assert notifier.summaries == ["new"]
    assert state.videos["new"].status == "sent"


def test_failure_is_retried_then_alerted() -> None:
    state = State(initialized_at=NOW)
    notifier = FakeNotifier()
    summarizer = FakeSummarizer(fail_for={"bad"})
    videos = [make_video("bad", 2), make_video("good", 1)]

    first = _run(state, videos, summarizer, notifier)
    assert first.retry_later == ["bad"]
    assert first.sent == ["good"]  # l'échec n'a pas bloqué la vidéo suivante
    assert notifier.alerts == []

    second = _run(state, videos, summarizer, notifier)
    assert second.gave_up == ["bad"]
    assert len(notifier.alerts) == 1
    assert "boom" in notifier.alerts[0]

    _run(state, videos, summarizer, notifier)
    assert summarizer.calls.count("bad") == 2  # plus de nouvelle tentative


def test_checkpoint_called_after_each_video() -> None:
    state = State(initialized_at=NOW)
    calls: list[int] = []

    run(
        [make_video("a", 2), make_video("b", 1)],
        state,
        summarizer=FakeSummarizer(),
        notifier=FakeNotifier(),
        now=NOW,
        max_age=timedelta(hours=48),
        max_videos=3,
        max_attempts=2,
        checkpoint=lambda s: calls.append(len(s.videos)),
    )

    assert calls == [1, 2]
