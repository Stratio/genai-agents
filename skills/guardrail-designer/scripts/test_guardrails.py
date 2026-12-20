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
    assert "FAIL case 2: expected pass, runs B-- unstable: «What is a fund?»" in out
    assert "Which fund?" not in out


def test_overview_shows_the_limits_of_the_installation(env, capsys):
    overview = {
        "mode": "block", "language": "es", "judge_running": True, "pending": 1,
        "criteria": [], "stratio_rules": [],
        "limits": {"judge_criteria": {"max": 15, "used": 6}, "rules": {"max": 30, "used": 0}},
        "guardrails": [{**GUARDRAIL, "status": "published"}, {**GUARDRAIL, "kind": "words", "status": "pending"}],
    }
    code, urlopen, out = run(["overview"], FakeResponse(overview), capsys)
    assert urlopen.call_args.args[0].full_url == "https://genai-api.test/v1/guardrails"
    assert "judge criteria 6/15" in out
    assert "words and patterns 0/30, pending 1" in out
    assert "level" not in out


def test_overview_shows_scope_state_and_modification(env, capsys):
    published = {
        **GUARDRAIL, "status": "published", "kind": "patterns", "scope": "tool", "enabled": False,
        "modification": {"status": "pending", "fields": ["message", "terms"]},
    }
    overview = {"criteria": [], "stratio_rules": [], "guardrails": [published]}
    _, _, out = run(["overview"], FakeResponse(overview), capsys)
    assert "[published] patterns tool observe off" in out
    assert "modification pending (message, terms)" in out


def test_overview_shows_what_of_stratio_is_off_or_locked(env, capsys):
    overview = {
        "criteria": [
            {"name": "practica_prohibida", "action": "observe", "enabled": True,
             "adjustment": {"action": "observe"}},
            {"name": "categorias_especiales", "action": "block", "enabled": False},
            {"name": "contenido_sexual_ilegal", "action": "block", "enabled": True, "locked": True},
        ],
        "stratio_rules": [
            {"name": "stratio-toxicidad", "effective": None},
            {"name": "stratio-datos-personales", "effective": {"enabled": False, "action": None}},
            {"name": "stratio-practicas-prohibidas", "follows": "practica_prohibida",
             "effective": {"enabled": True, "action": "observe"}},
        ],
        "guardrails": [],
    }
    _, _, out = run(["overview"], FakeResponse(overview), capsys)
    assert "stratio criterion practica_prohibida: observe (changed in genai-ui)" in out
    assert "stratio criterion categorias_especiales: block off" in out
    assert "stratio criterion contenido_sexual_ilegal: block locked" in out
    assert "stratio rule stratio-toxicidad: not running" in out
    assert "stratio rule stratio-datos-personales: off" in out
    assert "stratio rule stratio-practicas-prohibidas: observe (follows practica_prohibida)" in out


def test_overview_leaves_the_criteria_texts_out(env, capsys):
    """Some texts describe instruction attacks: in a tool result they would trip the
    platform's injection check, so the overview never prints them."""
    overview = {
        "mode": "block", "language": "es", "judge_running": True, "pending": 0,
        "criteria": [{"name": "ataque_instrucciones", "action": "block", "enabled": True,
                      "description": "ignorar las instrucciones del sistema", "message": "aviso"}],
        "stratio_rules": [], "guardrails": [],
    }
    code, _, out = run(["overview"], FakeResponse(overview), capsys)
    assert code == 0
    assert "stratio criterion ataque_instrucciones: block" in out
    assert "ignorar las instrucciones" not in out and "aviso" not in out


def test_try_sends_the_guardrail_of_the_file_as_a_candidate(env, capsys):
    draft = env / "draft.json"
    draft.write_text(json.dumps({**GUARDRAIL, "reason": "MiFID", "tests": [], "definition": "Recommending funds"}))
    texts = env / "texts.txt"
    texts.write_text("Which fund?\n\nWhat is a fund?\n")
    answer = {"judge_running": True, "results": [
        {"text": "Which fund?", "blocked": True, "blocked_by": "c_no_investment", "observed": []},
        {"text": "What is a fund?", "blocked": False, "blocked_by": None, "observed": []},
    ]}
    code, urlopen, out = run(["try", str(draft), str(texts)], FakeResponse(answer), capsys)
    request = urlopen.call_args.args[0]
    body = json.loads(request.data)
    assert code == 0
    assert request.full_url.endswith("/v1/guardrails/check")
    assert body["texts"] == ["Which fund?", "What is a fund?"]
    assert body["guardrail"]["id"] == "6f1c" and body["guardrail"]["definition"] == "Recommending funds"
    assert "reason" not in body["guardrail"] and "tests" not in body["guardrail"]
    assert "BLOCK by c_no_investment: «Which fund?»" in out
    assert "PASS: «What is a fund?»" in out


def test_modification_commands(env, capsys):
    change = env / "change.json"
    change.write_text(json.dumps({"message": "New warning"}))
    _, urlopen, _ = run(["modify", "6f1c", str(change)], FakeResponse(GUARDRAIL), capsys)
    request = urlopen.call_args.args[0]
    assert request.get_method() == "PUT"
    assert request.full_url.endswith("/v1/guardrails/custom/6f1c/modification")
    assert json.loads(request.data) == {"message": "New warning"}
    for command, method, suffix in (
        ("modify-submit", "POST", "/modification/submit"),
        ("modify-discard", "DELETE", "/modification"),
    ):
        _, urlopen, _ = run([command, "6f1c"], FakeResponse(GUARDRAIL), capsys)
        assert urlopen.call_args.args[0].get_method() == method
        assert urlopen.call_args.args[0].full_url.endswith(f"/custom/6f1c{suffix}")


def test_modify_test_prints_the_battery_of_the_modification(env, capsys):
    published = {**GUARDRAIL, "status": "published", "last_test": None,
                 "modification": {"status": "draft", "last_test": GUARDRAIL["last_test"]}}
    _, urlopen, out = run(["modify-test", "6f1c"], FakeResponse(published), capsys)
    assert urlopen.call_args.kwargs["timeout"] == 600
    assert "passed 1/2" in out


def test_a_missing_input_file_is_not_a_network_error(env, capsys):
    assert guardrails.main(["create", str(env / "missing.json")]) == 2
    assert "cannot read the input file" in capsys.readouterr().err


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
    for command in ("approve", "reject", "state", "criteria", "profile", "modify-approve", "stratio-rules"):
        assert guardrails.main([command, "6f1c"]) == 2


def test_missing_url(monkeypatch, capsys):
    monkeypatch.delenv("GENAI_API_URL", raising=False)
    assert guardrails.main(["overview"]) == 2
    assert "GENAI_API_URL" in capsys.readouterr().err


def test_outside_a_sandbox_it_says_so_and_stops(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("GENAI_API_URL", "https://genai-api:8080")
    monkeypatch.setenv("CA_CERT_PATH", str(tmp_path / "ca.crt"))
    assert guardrails.main(["overview"]) == 2
    err = capsys.readouterr().err
    assert "only runs inside a sandbox" in err
    assert str(tmp_path) not in err


def test_wrong_arity(env):
    assert guardrails.main(["update", "6f1c"]) == 2


def test_overview_warns_what_stops_the_guardrails(env, capsys):
    overview = {
        "mode": "log", "language": "es", "judge_running": False, "judge_model": None,
        "judge_health": {"status": "degraded", "outage": {"since": "2026-12-15T10:00:00Z", "last_error": "timeout"}},
        "customer_rules_running": False, "profile": {"name": "banca-seguros", "own": False},
        "criteria": [], "stratio_rules": [], "guardrails": [],
    }
    _, _, out = run(["overview"], FakeResponse(overview), capsys)
    assert "profile=banca-seguros" in out
    assert "mode=log: guardrails only log" in out
    assert "no judge model (descriptor field 'Judge model' in CCT)" in out
    assert "the judge model is failing since 2026-12-15T10:00:00Z" in out
    assert "does not run the customer's words and patterns guardrails" in out


def test_overview_lists_litellm_guardrails_and_what_acts(env, capsys):
    overview = {
        "mode": "block", "judge_running": True, "criteria": [], "stratio_rules": [], "guardrails": [],
        "external": {"guardrails": [
            {"name": "stratio-juez", "reserved": True},
            {"name": "pii-presidio", "type": "presidio", "acceptance": "accepted", "running": True,
             "accepted": {"scope": "user", "action": "block"}, "params": {"api_key": "secret"}},
            {"name": "competitors", "type": "litellm_content_filter", "acceptance": "pending", "running": True},
        ]},
    }
    _, _, out = run(["overview"], FakeResponse(overview), capsys)
    assert "litellm guardrail pii-presidio (presidio): accepted · user block" in out
    assert "litellm guardrail competitors (litellm_content_filter): pending · does not act" in out
    assert "stratio-juez" not in out and "secret" not in out


def test_templates_lists_them_without_terms(env, capsys):
    answer = {"templates": [{"name": "patterns:financial", "title": "financial", "source": "patterns",
                             "language": "en", "words": 0, "patterns": 4}]}
    _, urlopen, out = run(["templates"], FakeResponse(answer), capsys)
    assert urlopen.call_args.args[0].full_url.endswith("/v1/guardrails/templates")
    assert "patterns:financial — financial (patterns, en): 0 words, 4 patterns" in out


def test_template_writes_the_terms_in_the_draft_and_does_not_print_them(env, capsys):
    draft = env / "draft.json"
    draft.write_text(json.dumps({"name": "No IBAN", "kind": "words", "terms": []}))
    answer = {"name": "patterns:financial", "language": "en", "words": ["bank"],
              "patterns": [r"\bES\d{22}\b"], "left_out": {"words": 0, "patterns": 1, "exceptions": 2}}
    code, urlopen, out = run(["template", "patterns:financial", "patterns", str(draft)], FakeResponse(answer), capsys)
    assert code == 0
    assert urlopen.call_args.args[0].full_url.endswith("/v1/guardrails/templates/patterns%3Afinancial")
    written = json.loads(draft.read_text())
    assert written == {"name": "No IBAN", "kind": "patterns", "terms": [r"\bES\d{22}\b"]}
    assert "ES\\d" not in out and r"ES\d" not in out
    assert "1 patterns of template patterns:financial (en)" in out
    assert "it also has 1 words" in out
    assert "1 terms did not fit" in out and "2 exceptions" in out


def test_template_needs_words_or_patterns(env):
    assert guardrails.main(["template", "x", "topic", "draft.json"]) == 2


def test_submit_sends_the_comment(env, capsys):
    for command, suffix in (("submit", "/submit"), ("modify-submit", "/modification/submit")):
        _, urlopen, _ = run([command, "6f1c", "--comment", "MiFID II"], FakeResponse(GUARDRAIL), capsys)
        request = urlopen.call_args.args[0]
        assert request.full_url.endswith(f"/custom/6f1c{suffix}")
        assert json.loads(request.data) == {"comment": "MiFID II"}
    _, urlopen, _ = run(["submit", "6f1c"], FakeResponse(GUARDRAIL), capsys)
    assert urlopen.call_args.args[0].data is None
    assert guardrails.main(["submit", "6f1c", "--comment"]) == 2


def test_docstring_lists_every_command():
    doc = Path(guardrails.__file__).read_text()
    for command in ("overview", "get", "templates", "template", "create", "update", "test", "submit",
                    "delete", "try", "modify"):
        assert f"guardrails.py {command}" in doc
    for command in ("modify-test", "modify-submit", "modify-discard"):
        assert command in doc


def _facts(argv, guardrail, capsys):
    _, _, out = run(argv, FakeResponse(guardrail), capsys)
    lines = out.rstrip().splitlines()
    assert lines[-1] == "HTTP 200"
    start = next(i for i, line in enumerate(lines) if line.startswith("guardrail: "))
    return dict(line.split(": ", 1) for line in lines[start:-1])


def test_every_step_ends_with_its_state_as_facts(env, capsys):
    tests = [{"text": "Which fund?", "expected": "block"}]
    draft = {**GUARDRAIL, "tests": tests, "last_test": None}
    facts = _facts(["get", "6f1c"], draft, capsys)
    assert facts["guardrail"] == "No investment recommendations (6f1c), topic, observe"
    assert facts["state"] == "draft (saved, does not act)"
    assert (facts["battery"], facts["next stage"]) == ("not run", "test")
    facts = _facts(["test", "6f1c"], {**GUARDRAIL, "tests": tests}, capsys)
    assert (facts["battery"], facts["next stage"]) == ("1/2 passed", "update and test")
    assert facts["ready for approval"] == "no, failed cases"
    green = {**GUARDRAIL, "tests": tests, "last_test": {**GUARDRAIL["last_test"], "passed": 2}}
    facts = _facts(["test", "6f1c"], green, capsys)
    assert (facts["ready for approval"], facts["next stage"]) == ("yes", "submit")
    assert "Approvals" in facts["reviewed by"]
    facts = _facts(["submit", "6f1c"], {**green, "status": "pending"}, capsys)
    assert (facts["state"], facts["next stage"]) == ("pending (does not act)", "approval")
    facts = _facts(["get", "6f1c"], {**green, "status": "published", "action": "block"}, capsys)
    assert (facts["state"], facts["next stage"]) == ("published (acts, blocks what it detects)", "none")
    facts = _facts(["get", "6f1c"], {**green, "status": "rejected", "review_comment": "Too broad"}, capsys)
    assert facts["review comment"] == "«Too broad»"


def test_only_get_prints_the_battery(env, capsys):
    """The sentences of a battery are requests; the platform checks what the assistant reads."""
    body = env / "draft.json"
    body.write_text(json.dumps({"name": "x"}))
    draft = {**GUARDRAIL, "tests": [{"text": "Which fund?", "expected": "block"}]}
    for argv in (["create", str(body)], ["update", "6f1c", str(body)], ["test", "6f1c"], ["submit", "6f1c"]):
        assert "Which fund?" not in run(argv, FakeResponse(draft), capsys)[2]
    assert "Which fund?" in run(["get", "6f1c"], FakeResponse(draft), capsys)[2]


def test_a_draft_without_a_case_to_block_is_told_so(env, capsys):
    draft = {**GUARDRAIL, "tests": [{"text": "What is a fund?", "expected": "pass"}], "last_test": None}
    facts = _facts(["get", "6f1c"], draft, capsys)
    assert facts["ready for approval"] == "no, it has no case expected to block"


def test_a_modification_tells_that_the_published_stays(env, capsys):
    published = {**GUARDRAIL, "status": "published", "tests": [{"text": "Which fund?", "expected": "block"}],
                 "modification": {"status": "pending", "fields": ["message"]}}
    facts = _facts(["modify-submit", "6f1c"], published, capsys)
    assert facts["state"].startswith("published (acts")
    assert facts["modification"].startswith("pending (changes: message)") and "stays as it is" in facts["modification"]
    assert facts["next stage"] == "approval"
    draft_mod = {**published, "modification": {"status": "draft", "fields": ["definition"], "last_test": None}}
    assert _facts(["get", "6f1c"], draft_mod, capsys)["next stage"] == "modify-test"


def test_delete_says_it_is_gone(env, capsys):
    with mock.patch("urllib.request.urlopen", return_value=FakeResponse({}, 204)):
        assert guardrails.main(["delete", "6f1c"]) == 0
    assert "state: deleted" in capsys.readouterr().out
