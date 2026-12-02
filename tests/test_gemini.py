from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest
from conftest import make_summary, make_video
from google.genai import errors

from footmercato_digest.summarizer import GeminiSummarizer, SummarizationError


class _FakeModels:
    def __init__(self, response: Any, overloaded: set[str] | None = None) -> None:
        self.response = response
        self.overloaded = overloaded or set()
        self.kwargs: dict[str, Any] = {}
        self.calls: list[str] = []

    def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs["model"])
        if kwargs["model"] in self.overloaded:
            raise errors.ServerError(503, {"error": {"code": 503, "message": "high demand"}})
        self.kwargs = kwargs
        return self.response


@pytest.fixture(autouse=True)
def _no_retry_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(GeminiSummarizer._summarize_with.retry, "sleep", lambda _s: None)  # type: ignore[attr-defined]


def _summarizer(
    response: Any, models: list[str] | None = None, overloaded: set[str] | None = None
) -> tuple[GeminiSummarizer, _FakeModels]:
    fake = _FakeModels(response, overloaded)
    client = SimpleNamespace(models=fake)
    summarizer = GeminiSummarizer(api_key="k", models=models or ["gemini-test"], client=client)
    return summarizer, fake


def test_falls_back_to_next_model_when_overloaded() -> None:
    expected = make_summary()
    summarizer, fake = _summarizer(
        SimpleNamespace(parsed=expected, text=None),
        models=["primary", "backup"],
        overloaded={"primary"},
    )

    assert summarizer.summarize(make_video()) == expected
    assert fake.calls == ["primary", "primary", "backup"]


def test_raises_when_all_models_overloaded() -> None:
    summarizer, _ = _summarizer(None, models=["a", "b"], overloaded={"a", "b"})

    with pytest.raises(errors.ServerError):
        summarizer.summarize(make_video())


def test_uses_parsed_response_and_sends_youtube_url() -> None:
    expected = make_summary()
    summarizer, models = _summarizer(SimpleNamespace(parsed=expected, text=None))

    assert summarizer.summarize(make_video("vid1")) == expected
    assert models.kwargs["model"] == "gemini-test"
    part = models.kwargs["contents"].parts[0]
    assert part.file_data.file_uri == "https://www.youtube.com/watch?v=vid1"


def test_falls_back_to_json_text() -> None:
    text = '{"headline": "Titre", "bullets": ["a", "b"]}'
    summarizer, _ = _summarizer(SimpleNamespace(parsed=None, text=text))

    assert summarizer.summarize(make_video()).bullets == ["a", "b"]


@pytest.mark.parametrize("text", [None, "", "pas du json"])
def test_invalid_response_raises(text: str | None) -> None:
    summarizer, _ = _summarizer(SimpleNamespace(parsed=None, text=text))

    with pytest.raises(SummarizationError):
        summarizer.summarize(make_video())
