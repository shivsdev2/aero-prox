import importlib.util
import io
import json
from pathlib import Path
from unittest.mock import Mock

import pytest


@pytest.fixture
def reviewer(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("PR_NUMBER", "1")

    script = (
        Path(__file__).parents[1]
        / ".github"
        / "scripts"
        / "ai_pr_review.py"
    )
    spec = importlib.util.spec_from_file_location("ai_pr_review", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def response_with_content(content):
    result = {"choices": [{"message": {"content": content}}]}
    return io.BytesIO(json.dumps(result).encode())


def test_call_openrouter_retries_empty_completion(reviewer, monkeypatch):
    urlopen = Mock(
        side_effect=[
            response_with_content(None),
            response_with_content('{"summary": "ok", "comments": []}'),
        ]
    )
    monkeypatch.setattr(reviewer.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(reviewer.time, "sleep", Mock())

    result = reviewer.call_openrouter({}, [])

    assert result == {"summary": "ok", "comments": []}
    assert urlopen.call_count == 2


def test_call_openrouter_fails_after_empty_completions(reviewer, monkeypatch):
    urlopen = Mock(
        side_effect=[
            response_with_content(None),
            response_with_content(None),
            response_with_content(None),
        ]
    )
    monkeypatch.setattr(reviewer.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(reviewer.time, "sleep", Mock())

    with pytest.raises(RuntimeError, match="after 3 attempts"):
        reviewer.call_openrouter({}, [])

    assert urlopen.call_count == 3
