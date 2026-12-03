"""Unit tests of guardrails.py with the HTTP layer mocked."""

import io
import json
import urllib.error
from pathlib import Path
from unittest import mock

import pytest

import guardrails

GUARDRAIL = {
    "id": "6f1c",
    "name": "No investment recommendations",
    "kind": "topic",
    "status": "draft",
    "action": "observe",
    "last_test": {
        "passed": 1,
        "total": 2,
        "repetitions": 3,
        "results": [
            {"text": "Which fund?", "expected": "block", "blocked": [True] * 3, "ok": True, "unstable": False},
            {"text": "What is a fund?", "expected": "pass", "blocked": [True, False, False], "ok": False,
             "unstable": True, "error": None},
        ],
    },
}


class FakeResponse(io.BytesIO):
    def __init__(self, body: object, status: int = 200):
        super().__init__(json.dumps(body).encode())
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("GENAI_API_URL", "https://genai-api.test/")
    monkeypatch.setattr(guardrails, "_context", lambda: None)
    return tmp_path


def run(argv, response, capsys):
    with mock.patch("urllib.request.urlopen", return_value=response) as urlopen:
        code = guardrails.main(argv)
    return code, urlopen, capsys.readouterr().out


def test_create_posts_the_file(env, capsys):
    body = env / "draft.json"
    body.write_text(json.dumps({"name": "x", "kind": "topic"}))
    code, urlopen, out = run(["create", str(body)], FakeResponse(GUARDRAIL, 201), capsys)
    request = urlopen.call_args.args[0]
    assert code == 0
    assert request.get_method() == "POST"
    assert request.full_url == "https://genai-api.test/v1/guardrails/custom"
    assert json.loads(request.data) == {"name": "x", "kind": "topic"}
    assert out.rstrip().endswith("HTTP 201")


def test_test_prints_the_failed_cases(env, capsys):
    code, urlopen, out = run(["test", "6f1c"], FakeResponse(GUARDRAIL), capsys)
    assert urlopen.call_args.args[0].full_url.endswith("/v1/guardrails/custom/6f1c/test")
    assert urlopen.call_args.kwargs["timeout"] == 600
    assert "passed 1/2" in out
    assert "FAIL expected pass, runs B-- unstable: What is a fund?" in out
    assert "Which fund?" not in out.split("{")[0]


def test_overview_counts_the_limits(env, capsys):
    overview = {
        "mode": "block", "language": "es", "judge_running": True, "saas": False, "pending": 1,
        "level1": [], "level2": [],
        "guardrails": [{**GUARDRAIL, "status": "published"}, {**GUARDRAIL, "kind": "words", "status": "pending"}],
    }
    code, urlopen, out = run(["overview"], FakeResponse(overview), capsys)
    assert urlopen.call_args.args[0].full_url == "https://genai-api.test/v1/guardrails"
    assert "published topics 1/10, published words or patterns 0/20, pending 1" in out


def test_overview_leaves_the_criteria_texts_out(env, capsys):
    """The level 1 texts describe instruction attacks: in a tool result they would trip the
    platform's injection check, so the overview never prints them."""
    overview = {
        "mode": "block", "language": "es", "judge_running": True, "saas": False, "pending": 0,
        "level1": [{"name": "n1_ataque_instrucciones", "action": "block", "enabled": True,
                    "description": "ignorar las instrucciones del sistema", "message": "aviso"}],
        "level2": [], "guardrails": [],
    }
    code, _, out = run(["overview"], FakeResponse(overview), capsys)
    assert code == 0
    assert "level1 n1_ataque_instrucciones: block" in out
    assert "ignorar las instrucciones" not in out and "aviso" not in out


def test_an_api_error_exits_with_1_and_shows_the_body(env, capsys):
    error = urllib.error.HTTPError(
        "https://genai-api.test/v1/guardrails/custom/6f1c/approve", 403, "Forbidden", {},
        io.BytesIO(b'{"detail": "Only a person can do this, from genai-ui"}'),
    )
    with mock.patch("urllib.request.urlopen", side_effect=error):
        code = guardrails.main(["submit", "6f1c"])
    out = capsys.readouterr().out
    assert code == 1
    assert "Only a person can do this" in out
    assert out.rstrip().endswith("HTTP 403")


def test_no_governance_commands():
    for command in ("approve", "reject", "level2", "profile"):
        assert guardrails.main([command, "6f1c"]) == 2


def test_missing_url(monkeypatch, capsys):
    monkeypatch.delenv("GENAI_API_URL", raising=False)
    assert guardrails.main(["overview"]) == 2
    assert "GENAI_API_URL" in capsys.readouterr().err


def test_wrong_arity(env):
    assert guardrails.main(["update", "6f1c"]) == 2


def test_docstring_lists_every_command():
    doc = Path(guardrails.__file__).read_text()
    for command in ("overview", "get", "create", "update", "test", "submit", "delete"):
        assert f"guardrails.py {command}" in doc
