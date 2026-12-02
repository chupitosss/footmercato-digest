from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from conftest import NOW

from footmercato_digest.state import State, load_state, save_state


def test_load_missing_file_returns_empty_state(tmp_path: Path) -> None:
    state = load_state(tmp_path / "absent.json")
    assert state.videos == {}
    assert not state.is_initialized


def test_roundtrip(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "state.json"
    state = State(initialized_at=NOW)
    state.mark_sent("b", NOW)
    state.mark_skipped("a", NOW)

    save_state(path, state)
    loaded = load_state(path)

    assert loaded == state
    assert list(loaded.videos) == ["a", "b"]  # trié pour des diffs stables
    assert not path.with_suffix(".json.tmp").exists()


def test_failures_give_up_after_max_attempts() -> None:
    state = State()
    assert state.mark_failure("v", "e1", NOW, max_attempts=3) is False
    assert not state.is_done("v")
    assert state.mark_failure("v", "e2", NOW, max_attempts=3) is False
    assert state.mark_failure("v", "e3", NOW, max_attempts=3) is True
    assert state.is_done("v")
    assert state.videos["v"].status == "failed"
    assert state.videos["v"].last_error == "e3"


def test_prune_keeps_most_recent() -> None:
    state = State()
    for i in range(5):
        state.mark_sent(f"v{i}", NOW + timedelta(minutes=i))

    state.prune(keep=2)

    assert set(state.videos) == {"v3", "v4"}
