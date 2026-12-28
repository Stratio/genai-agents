#!/usr/bin/env python3
"""Stratio Actions from inside a Cowork project: a draft built from the project's own
setup, then edited and published.

Standard library only, and the same authentication as the artifacts skill: the pod's
certificate, whose CN is the project's owner, so this script already *is* that user.
Never send X-Client-UID, and never call the genai-proxy. Managing actions is admin-only.
"""

import argparse
import http.client
import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import NoReturn

DEFAULT_CERT = "/vault/secrets/cert.crt"
DEFAULT_KEY = "/vault/secrets/cert.key"
DEFAULT_CA = "/stratio/certs/ca.crt"

# This skill: an action that carried it could create actions when called.
_OWN_SKILL = "action-creator"

# genai-api core/actions.py, SMALL_MODEL_ALIAS: a plugin's model that names no model.
_SMALL_MODEL_ALIAS = "@small"

# The project's deployment settings an action version has too.
_SHARED_SETTINGS = (
    "model_group_name",
    "small_model",
    "reasoning_effort",
    "caveman_mode",
    "extra_env",
    "headroom",
    "graphify",
)


def _die(message: str) -> NoReturn:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def _context() -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(os.environ.get("CA_CERT_PATH", DEFAULT_CA))
    ctx.load_cert_chain(
        os.environ.get("USER_CERT_PATH", DEFAULT_CERT),
        os.environ.get("USER_KEY_PATH", DEFAULT_KEY),
    )
    return ctx


def _call(method: str, path: str, payload: dict | None = None):
    base = os.environ.get("GENAI_API_URL")
    if not base:
        _die("GENAI_API_URL is not set; this script only runs inside a sandbox.")
    headers = {"Accept": "application/json"}
    body = None
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(f"{base.rstrip('/')}{path}", data=body, headers=headers, method=method)
    try:
        context = _context()
    except OSError as e:  # ssl.SSLError included
        _die(f"The pod's certificate could not be loaded ({e}): this script only runs inside a sandbox.")
    try:
        with urllib.request.urlopen(request, context=context, timeout=60) as response:
            content = response.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        if e.code == 403:
            _die(f"{method} {path} was refused (403): only GenAI administrators can manage actions. Do not retry. {detail}")
        _die(f"{method} {path} failed with {e.code}: {detail}")
    except urllib.error.URLError as e:
        _die(f"{method} {path} could not reach the API: {e.reason}")
    except (OSError, http.client.HTTPException) as e:
        _die(f"{method} {path} got no complete answer from the API: {e}")
    return json.loads(content) if content else None


def _spec(path: str | None) -> dict:
    """The part of a version the agent writes: ``endpoints`` and ``settings``."""
    if not path:
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            spec = json.load(f)
    except (OSError, ValueError) as e:
        _die(f"Cannot read the spec file {path}: {e}")
    if not isinstance(spec, dict) or set(spec) - {"endpoints", "settings"}:
        _die('The spec is a JSON object with "endpoints" and/or "settings", nothing else.')
    return spec


def _action_harnesses() -> list:
    return _call("GET", "/v1/harness?scope=action&page_size=200")["harnesses"]


def _action_harness(wanted: str | None) -> dict:
    """The harness the action runs on. Never the project's: a harness is for projects or for actions."""
    harnesses = _action_harnesses()
    names = ", ".join(h["name"] for h in harnesses) or "none"
    if not wanted and len(harnesses) == 1:
        return harnesses[0]
    found = next((h for h in harnesses if h["name"] == wanted), None)
    if not found:
        _die(f"Ask the person which harness the action runs on and pass --harness. Action harnesses: {names}.")
    return found


def _granted_models(settings: dict, allowed: list) -> list:
    """Drop from the settings the models the harness does not grant, and return their names."""
    dropped = []
    for key in ("model_group_name", "small_model"):
        if settings.get(key) and settings[key] not in allowed:
            dropped.append(settings.pop(key))
            if key == "model_group_name":
                settings.pop("reasoning_effort", None)  # chosen for the model that is gone
    for key in ("ltm_plugin", "graphify"):
        model = (settings.get(key) or {}).get("llm_model")
        if model and model != _SMALL_MODEL_ALIAS and model not in allowed:
            dropped.append(model)
            settings[key] = {k: v for k, v in settings[key].items() if k != "llm_model"}
    return dropped


def _project_version(project: dict, harness: dict) -> tuple[dict, list]:
    """The version PATCH that makes an action run what the project runs, and the notes
    on what could not be carried over."""
    notes = []
    patch: dict = {}
    if project.get("agent_id"):
        patch["agent_id"] = project["agent_id"]
        # A project that follows the latest published version pins none; an action must.
        patch["agent_version_id"] = project.get("agent_version_id") or project.get("effective_agent_version_id")

    assigned = project.get("settings") or {}
    drafts = []
    for kind, id_key, extra in (("skills", "skill_id", ()), ("subagents", "subagent_id", ("role",))):
        rows = assigned.get(f"{kind}_assigned") or []
        if kind == "skills":
            # Left out; one the agent version brings has to be sent disabled, or it stays.
            rows = [
                {**r, "enabled": False, "is_published": True} if r["name"] == _OWN_SKILL else r
                for r in rows
                if r["name"] != _OWN_SKILL or r.get("origin") == "agent"
            ]
        patch[f"{kind}_assigned"] = [
            {id_key: r[id_key], "version": r["version"], "enabled": r.get("enabled", True), **{k: r[k] for k in extra}}
            for r in rows
        ]
        drafts += [f"{r['name']} v{r['version']}" for r in rows if not r.get("is_published", True)]
    if drafts:
        notes.append(f"Draft versions, to publish before the action can be: {', '.join(drafts)}.")

    grants = harness["settings"]["mcps"]
    mcps = assigned.get("mcp_server_assigned") or []
    custom = assigned.get("mcp_custom_server_assigned") or []
    patch["mcp_server_assigned"] = [
        {"external_id": r["external_id"], "tools": r.get("assigned_tools") or [], "enabled": r.get("enabled", True)}
        for r in mcps
        if r["external_id"] in grants["system"]
    ]
    patch["mcp_custom_server_assigned"] = [
        {"custom_mcp_id": r["custom_mcp_id"], "enabled": r.get("enabled", True)}
        for r in custom
        if r["custom_mcp_id"] in grants["custom"]
    ]
    left_out = [r.get("name") or r["external_id"] for r in mcps if r["external_id"] not in grants["system"]]
    left_out += [r.get("name") or r["custom_mcp_id"] for r in custom if r["custom_mcp_id"] not in grants["custom"]]
    if left_out:
        notes.append(f"MCP servers the action harness does not grant, left out: {', '.join(left_out)}.")

    deployment = project.get("deployment_settings") or {}
    settings = {k: deployment[k] for k in _SHARED_SETTINGS if deployment.get(k) is not None}
    memory = deployment.get("ltm_plugin")
    if memory:
        # An action has no 'project' or 'agent' memory bank: its own takes their place.
        if memory.get("bank_scope") in ("project", "agent"):
            memory = {**memory, "bank_scope": "action"}
        settings["ltm_plugin"] = memory
    allowed = harness["settings"]["models"]["allowed"]
    dropped = _granted_models(settings, allowed)
    if dropped:
        notes.append(f"Models the action harness does not grant, left to its default: {', '.join(dropped)}.")
    if not allowed:
        notes.append("The action harness grants no model: it cannot be published until it grants one.")
    patch["settings"] = settings

    secrets = sorted(deployment.get("secret_env") or {})
    if secrets:
        notes.append(f"Project secrets are not carried over: {', '.join(secrets)}.")
    notes.append("The project's files and this conversation are not part of the action.")
    return patch, notes


def _version_summary(version: dict) -> dict:
    keys = ("id", "action_id", "version", "is_published", "harness_name", "agent_name", "agent_version_number")
    summary = {k: version.get(k) for k in keys}
    summary["skills"] = [r["name"] for r in version.get("skills_assigned") or [] if r.get("enabled", True)]
    summary["subagents"] = [r["name"] for r in version.get("subagents_assigned") or [] if r.get("enabled", True)]
    summary["mcp_servers"] = [
        r.get("name") or r.get("external_id")
        for r in (version.get("mcp_server_assigned") or []) + (version.get("mcp_custom_server_assigned") or [])
        if r.get("enabled", True)
    ]
    summary["settings"] = version.get("settings")
    summary["endpoints"] = version.get("endpoints")
    return summary


def _project() -> dict:
    project_id = os.environ.get("PROJECT_ID")
    if not project_id:
        _die("PROJECT_ID is not set: an action is drafted from a Cowork project, and this is not one.")
    return _call("GET", f"/v1/projects/{project_id}")


def cmd_options(args) -> dict:
    """What there is to choose from before drafting."""
    project = _project()
    assigned = project.get("settings") or {}
    system = assigned.get("mcp_server_assigned") or []
    custom = assigned.get("mcp_custom_server_assigned") or []
    mcps = system + custom

    def left_out(grants: dict) -> list:
        missing = [r for r in system if r["external_id"] not in grants["system"]]
        missing += [r for r in custom if r["custom_mcp_id"] not in grants["custom"]]
        return [r.get("name") or r.get("external_id") or r.get("custom_mcp_id") for r in missing]

    return {
        "harnesses": [
            {
                "name": h["name"],
                "description": h.get("description"),
                "models": h["settings"]["models"]["allowed"],
                "default_model": h["settings"]["models"].get("default_model"),
                "mcp_servers": h["settings"]["mcps"]["system"],
                # Taking the project's setup does not bring these to this harness.
                "project_mcp_servers_left_out": left_out(h["settings"]["mcps"]),
            }
            for h in _action_harnesses()
        ],
        "project": {
            "agent": project.get("agent_name"),
            "model": (project.get("deployment_settings") or {}).get("model_group_name"),
            "skills": [r["name"] for r in assigned.get("skills_assigned") or [] if r["name"] != _OWN_SKILL],
            "subagents": [r["name"] for r in assigned.get("subagents_assigned") or []],
            "mcp_servers": [r.get("name") or r.get("external_id") for r in mcps],
        },
    }


def cmd_draft(args) -> dict:
    spec = _spec(args.spec)  # before anything is created
    project = None if args.without_project_setup else _project()
    harness = _action_harness(args.harness)
    if project is None:
        patch, notes = {"settings": {}}, ["Nothing was taken from this project."]
    else:
        patch, notes = _project_version(project, harness)
    notes.insert(0, f"It runs on the action harness '{harness['name']}'.")
    if "settings" in spec:
        patch["settings"] = {**patch["settings"], **spec["settings"]}
    if "endpoints" in spec:
        patch["endpoints"] = spec["endpoints"]

    payload = {"name": args.name, "harness_id": harness["id"]}
    if args.description:
        payload["description"] = args.description
    action = _call("POST", "/v1/actions", payload)
    try:
        version_id = _call("GET", f"/v1/actions/{action['id']}/versions")["versions"][0]["id"]
        version = _call("PATCH", f"/v1/actions/versions/{version_id}", patch)
    except SystemExit:
        # A half-configured action would keep the name and look like a real draft.
        _call("DELETE", f"/v1/actions/{action['id']}")
        print(f"The action '{args.name}' was removed: nothing was left behind.", file=sys.stderr)
        raise
    return {
        "action_id": action["id"],
        "name": action["name"],
        "public_url": action.get("public_url"),
        **_version_summary(version),
        "notes": notes,
    }


def cmd_list(args) -> list:
    query = {"page": args.page, "page_size": 30}
    if args.search:
        query["search"] = args.search
    answer = _call("GET", f"/v1/actions?{urllib.parse.urlencode(query)}")
    keys = ("id", "name", "description", "has_published", "versions_count", "is_archived", "user_id", "public_url")
    return [{k: a.get(k) for k in keys} for a in answer["actions"]]


def cmd_get(args) -> dict:
    action = _call("GET", f"/v1/actions/{args.action_id}")
    versions = _call("GET", f"/v1/actions/{args.action_id}/versions")["versions"]
    return {
        "id": action["id"],
        "name": action["name"],
        "public_url": action.get("public_url"),
        "versions": [_version_summary(v) for v in versions],
    }


def cmd_update(args) -> dict:
    spec = _spec(args.spec)
    return _version_summary(_call("PATCH", f"/v1/actions/versions/{args.version_id}", spec))


def cmd_publish(args) -> dict:
    return _version_summary(_call("POST", f"/v1/actions/versions/{args.version_id}/publish"))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Stratio Actions from a Cowork project")
    commands = parser.add_subparsers(dest="command", required=True)

    options = commands.add_parser("options", help="the action harnesses and what this project would bring")
    options.set_defaults(run=cmd_options)

    draft = commands.add_parser("draft", help="create a draft action")
    draft.add_argument("--name", required=True)
    draft.add_argument("--description")
    draft.add_argument("--harness", help="name of the action harness; needed when there is more than one")
    draft.add_argument(
        "--without-project-setup", action="store_true", help="take no agent, skills, subagents, MCPs or model from it"
    )
    draft.add_argument("--spec", help="JSON file with endpoints and settings")
    draft.set_defaults(run=cmd_draft)

    listing = commands.add_parser("list", help="list actions")
    listing.add_argument("--search")
    listing.add_argument("--page", type=int, default=1)
    listing.set_defaults(run=cmd_list)

    get = commands.add_parser("get", help="an action and its versions")
    get.add_argument("action_id")
    get.set_defaults(run=cmd_get)

    update = commands.add_parser("update", help="edit a draft version")
    update.add_argument("version_id")
    update.add_argument("--spec", required=True)
    update.set_defaults(run=cmd_update)

    publish = commands.add_parser("publish", help="publish a draft version")
    publish.add_argument("version_id")
    publish.set_defaults(run=cmd_publish)
    return parser


def main(argv: list | None = None) -> None:
    args = _parser().parse_args(argv)
    print(json.dumps(args.run(args), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
