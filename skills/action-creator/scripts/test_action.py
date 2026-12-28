# The actions skill: the version it builds from a project, and that a
# draft that fails leaves no action behind.

import importlib.util
import json
from pathlib import Path

import pytest

_CLI = Path(__file__).resolve().with_name("action.py")

def _harness(name="default_action_harness", models=("gpt",), system=("sql",), custom=("c1",)):
    settings = {"models": {"allowed": list(models)}, "mcps": {"system": list(system), "custom": list(custom)}}
    return {"id": f"id-{name}", "name": name, "settings": settings}


_PROJECT = {
    "harness_id": "h1",
    "agent_id": "a1",
    "agent_version_id": None,  # follows the latest published
    "effective_agent_version_id": "av3",
    "settings": {
        "skills_assigned": [
            {"skill_id": "s1", "name": "docx", "version": 2, "enabled": False, "is_published": False}
        ],
        "subagents_assigned": [{"subagent_id": "sa1", "name": "sql", "version": 1, "role": "all"}],
        "mcp_server_assigned": [
            {"external_id": "sql", "assigned_tools": [{"name": "q", "permission": "allow"}]},
            {"external_id": "gov"},
        ],
        "mcp_custom_server_assigned": [{"custom_mcp_id": "c1", "name": "crm"}],
    },
    "deployment_settings": {
        "model_group_name": "gpt",
        "small_model": None,
        "ltm_plugin": {"enabled": True, "bank_scope": "project"},
        "enable_goal_mode": True,
        "secret_env": {"TOKEN": True},
    },
}


def _load():
    spec = importlib.util.spec_from_file_location("action_cli", _CLI)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def cli(monkeypatch):
    module = _load()
    monkeypatch.setenv("PROJECT_ID", "p1")
    module.calls = []
    module.project = _PROJECT
    module.harnesses = [_harness()]
    module.patch_fails = False
    module.public_url = "https://host/genai-ui/actions/act1"

    def _fake_call(method, path, payload=None):
        module.calls.append((method, path, payload))
        if path.startswith("/v1/harness?"):
            return {"harnesses": module.harnesses}
        if path.startswith("/v1/projects/"):
            return module.project
        if method == "POST" and path == "/v1/actions":
            return {"id": "act1", "name": payload["name"], "public_url": module.public_url}
        if path == "/v1/actions/act1/versions":
            return {"versions": [{"id": "v1"}]}
        if method == "PATCH" and module.patch_fails:
            raise SystemExit(1)
        return {"id": "v1", "action_id": "act1", "version": 1}

    monkeypatch.setattr(module, "_call", _fake_call)
    return module


def _patch(cli):
    return next(payload for method, _, payload in cli.calls if method == "PATCH")


def test_draft_carries_the_project_over(cli, capsys):
    cli.main(["draft", "--name", "Sales"])

    assert ("POST", "/v1/actions", {"name": "Sales", "harness_id": "id-default_action_harness"}) in cli.calls
    assert _patch(cli) == {
        "agent_id": "a1",
        "agent_version_id": "av3",
        "skills_assigned": [{"skill_id": "s1", "version": 2, "enabled": False}],
        "subagents_assigned": [{"subagent_id": "sa1", "version": 1, "enabled": True, "role": "all"}],
        "mcp_server_assigned": [
            {"external_id": "sql", "tools": [{"name": "q", "permission": "allow"}], "enabled": True}
        ],
        "mcp_custom_server_assigned": [{"custom_mcp_id": "c1", "enabled": True}],
        "settings": {"model_group_name": "gpt", "ltm_plugin": {"enabled": True, "bank_scope": "action"}},
    }
    notes = " ".join(json.loads(capsys.readouterr().out)["notes"])
    assert "docx v2" in notes and "gov" in notes and "TOKEN" in notes


def test_a_project_with_nothing_assigned(cli):
    cli.project = {"harness_id": "h1", "agent_id": None, "settings": None, "deployment_settings": {}}

    cli.main(["draft", "--name", "Sales"])

    assert _patch(cli) == {
        "skills_assigned": [],
        "subagents_assigned": [],
        "mcp_server_assigned": [],
        "mcp_custom_server_assigned": [],
        "settings": {},
    }


def test_the_spec_adds_endpoints_and_overrides_settings(cli, tmp_path):
    spec = tmp_path / "spec.json"
    endpoints = [{"name": "Summary", "input_schema": {}}]
    spec.write_text(json.dumps({"endpoints": endpoints, "settings": {"model_group_name": "other"}}))

    cli.main(["draft", "--name", "Sales", "--spec", str(spec)])

    patch = _patch(cli)
    assert patch["endpoints"] == endpoints
    assert patch["settings"]["model_group_name"] == "other"
    assert patch["settings"]["ltm_plugin"]["bank_scope"] == "action"


def test_a_failed_draft_removes_the_action(cli):
    cli.patch_fails = True

    with pytest.raises(SystemExit):
        cli.main(["draft", "--name", "Sales"])

    assert cli.calls[-1][:2] == ("DELETE", "/v1/actions/act1")


@pytest.mark.parametrize("content", ['{"name": "x"}', "not json", "[]"])
def test_a_bad_spec_creates_nothing(cli, tmp_path, content):
    spec = tmp_path / "spec.json"
    spec.write_text(content)

    with pytest.raises(SystemExit):
        cli.main(["draft", "--name", "Sales", "--spec", str(spec)])

    assert cli.calls == []


def test_outside_a_project_there_is_no_draft(cli, monkeypatch):
    monkeypatch.delenv("PROJECT_ID")

    with pytest.raises(SystemExit):
        cli.main(["draft", "--name", "Sales"])

    assert cli.calls == []


# None, and an API that does not send the field at all, both leave the link out.
@pytest.mark.parametrize("url", ["https://host/genai-ui/actions/act1", None])
def test_draft_hands_over_the_link_the_api_gives(cli, capsys, url):
    cli.public_url = url

    cli.main(["draft", "--name", "Sales"])

    assert json.loads(capsys.readouterr().out)["public_url"] == url


@pytest.mark.parametrize(
    "origin, expected",
    [("manual", []), ("agent", [{"skill_id": "s9", "version": 1, "enabled": False}])],
)
def test_the_action_does_not_get_this_skill(cli, origin, expected):
    row = {"skill_id": "s9", "name": "action-creator", "version": 1, "origin": origin}
    cli.project = {"harness_id": "h1", "settings": {"skills_assigned": [row]}}

    cli.main(["draft", "--name", "Sales"])

    # A row the agent version brings comes back unless sent as disabled.
    assert _patch(cli)["skills_assigned"] == expected


def _created_on(cli):
    return next(payload for method, path, payload in cli.calls if (method, path) == ("POST", "/v1/actions"))


@pytest.mark.parametrize(
    "harnesses, args, expected",
    [
        (["only"], [], "only"),
        (["other", "default_action_harness"], ["--harness", "other"], "other"),
    ],
)
def test_the_action_harness(cli, harnesses, args, expected):
    cli.harnesses = [_harness(name) for name in harnesses]

    cli.main(["draft", "--name", "Sales", *args])

    assert _created_on(cli)["harness_id"] == f"id-{expected}"


@pytest.mark.parametrize(
    "harnesses, args",
    [([], []), (["a", "default_action_harness"], []), (["a"], ["--harness", "missing"])],
)
def test_without_an_action_harness_nothing_is_created(cli, capsys, harnesses, args):
    cli.harnesses = [_harness(name) for name in harnesses]

    with pytest.raises(SystemExit):
        cli.main(["draft", "--name", "Sales", *args])

    assert all(method == "GET" for method, _, _ in cli.calls)
    assert "Action harnesses:" in capsys.readouterr().err


def test_what_the_action_harness_does_not_grant_is_left_out(cli, capsys):
    cli.harnesses = [_harness(models=(), system=(), custom=())]
    deployment = {
        "model_group_name": "gpt",
        "small_model": "mini",
        "reasoning_effort": "high",
        "ltm_plugin": {"enabled": True, "llm_model": "@small"},
        "graphify": {"enabled": True, "llm_model": "big"},
    }
    cli.project = {**_PROJECT, "deployment_settings": deployment}

    cli.main(["draft", "--name", "Sales"])

    patch = _patch(cli)
    assert patch["mcp_server_assigned"] == [] and patch["mcp_custom_server_assigned"] == []
    assert patch["settings"] == {
        "ltm_plugin": {"enabled": True, "llm_model": "@small"},
        "graphify": {"enabled": True},
    }
    notes = " ".join(json.loads(capsys.readouterr().out)["notes"])
    for name in ("sql", "gov", "crm", "gpt", "mini", "big", "grants no model"):
        assert name in notes


def test_options_show_what_there_is_to_choose(cli, capsys):
    cli.main(["options"])

    options = json.loads(capsys.readouterr().out)
    assert options["harnesses"] == [
        {
            "name": "default_action_harness",
            "description": None,
            "models": ["gpt"],
            "default_model": None,
            "mcp_servers": ["sql"],
            "project_mcp_servers_left_out": ["gov"],
        }
    ]
    assert options["project"] == {
        "agent": None,
        "model": "gpt",
        "skills": ["docx"],
        "subagents": ["sql"],
        "mcp_servers": ["sql", "gov", "crm"],
    }


def test_a_draft_without_the_project_setup(cli, tmp_path, monkeypatch):
    monkeypatch.delenv("PROJECT_ID")
    spec = tmp_path / "spec.json"
    endpoints = [{"name": "Summary", "input_schema": {}}]
    spec.write_text(json.dumps({"endpoints": endpoints}))

    cli.main(["draft", "--name", "Sales", "--spec", str(spec), "--without-project-setup"])

    assert _patch(cli) == {"settings": {}, "endpoints": endpoints}
    assert not any(path.startswith("/v1/projects/") for _, path, _ in cli.calls)
