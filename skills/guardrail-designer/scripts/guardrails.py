#!/usr/bin/env python3
"""
guardrails.py — Customer guardrails (level 3) of Stratio GenAI from the sandbox, through
genai-api's ``/v1/guardrails`` API, authenticating with the sandbox client certificate
over mTLS. Every call runs as the operating user (the certificate's CN): genai-api only
lets a GenAI administrator create, edit, test, submit and delete drafts.

Approving, rejecting, adjusting level 2 and the domain profile are not here on purpose:
genai-api only accepts them from a person's session in genai-ui (Settings › Guardrails).

ENVIRONMENT
    GENAI_API_URL    Base URL of genai-api. Required.
    USER_CERT_PATH   Client certificate (default /vault/secrets/cert.crt)
    USER_KEY_PATH    Client private key   (default /vault/secrets/cert.key)
    CA_CERT_PATH     CA bundle            (default /stratio/certs/ca.crt)

USAGE
    python3 guardrails.py overview                 # levels, customer guardrails, limits
    python3 guardrails.py get    <id>
    python3 guardrails.py create <file.json>       # body of POST /v1/guardrails/custom
    python3 guardrails.py update <id> <file.json>  # partial body (PATCH)
    python3 guardrails.py test   <id>              # each case 3 times against the judge
    python3 guardrails.py submit <id>              # send to approval
    python3 guardrails.py delete <id>              # drafts only

OUTPUT
    The response body as JSON on stdout (``test`` prints a summary first; ``overview``
    prints only a summary: names, actions and status), then ``HTTP <code>`` on the last
    line. Exit code 1 when the API answers
    an error, 2 when the environment is not ready.
"""

import json
import os
import ssl
import sys
import urllib.error
import urllib.request

TIMEOUTS = {"test": 600, "create": 60, "update": 60, "submit": 60}  # seconds; reads: 30


def _context() -> ssl.SSLContext:
    cert = os.environ.get("USER_CERT_PATH", "/vault/secrets/cert.crt")
    key = os.environ.get("USER_KEY_PATH", "/vault/secrets/cert.key")
    ca = os.environ.get("CA_CERT_PATH", "/stratio/certs/ca.crt")
    missing = [p for p in (cert, key, ca) if not os.path.isfile(p)]
    if missing:
        raise SystemExit(f"ERROR: missing certificate files: {', '.join(missing)}")
    ctx = ssl.create_default_context(cafile=ca)
    ctx.load_cert_chain(cert, key)
    return ctx


def call(method: str, path: str, body: dict | None = None, timeout: int = 30) -> tuple[int, object]:
    """One request to genai-api; returns (HTTP code, parsed body)."""
    base = os.environ.get("GENAI_API_URL", "").rstrip("/")
    if not base:
        raise SystemExit("ERROR: GENAI_API_URL is not set")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{base}/v1/guardrails{path}",
        method=method,
        data=data,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, context=_context(), timeout=timeout) as resp:
            raw = resp.read()
            code = resp.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    try:
        return code, json.loads(raw) if raw else {}
    except ValueError:
        return code, raw.decode(errors="replace")


def _overview_summary(d: dict) -> str:
    """Names, actions and status only. The criteria's descriptions and warnings stay out on
    purpose: the level 1 ones describe instruction attacks in the words an attack uses, and
    the platform's injection check on tool results would stop the session on reading them."""
    lines = [
        f"mode={d.get('mode')} language={d.get('language')} judge_running={d.get('judge_running')} "
        f"saas={d.get('saas')}"
    ]
    for level in ("level1", "level2"):
        for c in d.get(level, []):
            adjusted = " (adjusted in genai-ui)" if c.get("adjustment") else ""
            enabled = "" if c.get("enabled", True) else " disabled"
            lines.append(f"  {level} {c['name']}: {c['action']}{enabled}{adjusted}")
    guardrails = d.get("guardrails", [])
    for g in guardrails:
        lines.append(f"  customer {g['id']} [{g['status']}] {g['kind']} {g['action']} — {g['name']}")
    published = [g for g in guardrails if g["status"] == "published"]
    topics = sum(g["kind"] == "topic" for g in published)
    lines.append(
        f"published topics {topics}/10, published words or patterns {len(published) - topics}/20, "
        f"pending {d.get('pending', 0)}"
    )
    if d.get("policy_error"):
        lines.append(f"policy_error: {d['policy_error']}")
    return "\n".join(lines)


def _test_summary(d: dict) -> str:
    run = d.get("last_test") or {}
    lines = [f"passed {run.get('passed')}/{run.get('total')} ({run.get('repetitions')} runs per case)"]
    for r in run.get("results", []):
        if r["ok"]:
            continue
        got = "".join("B" if b else "-" for b in r["blocked"])
        note = f" error: {r['error']}" if r.get("error") else (" unstable" if r.get("unstable") else "")
        lines.append(f"  FAIL expected {r['expected']}, runs {got}{note}: {r['text'][:120]}")
    return "\n".join(lines)


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    routes = {
        "overview": ("GET", lambda: "", None),
        "get": ("GET", lambda: f"/custom/{args[0]}", None),
        "create": ("POST", lambda: "/custom", lambda: _read(args[0])),
        "update": ("PATCH", lambda: f"/custom/{args[0]}", lambda: _read(args[1])),
        "test": ("POST", lambda: f"/custom/{args[0]}/test", None),
        "submit": ("POST", lambda: f"/custom/{args[0]}/submit", None),
        "delete": ("DELETE", lambda: f"/custom/{args[0]}", None),
    }
    arity = {"overview": 0, "get": 1, "create": 1, "update": 2, "test": 1, "submit": 1, "delete": 1}
    if cmd not in routes or len(args) != arity[cmd]:
        print(f"ERROR: usage: guardrails.py {cmd} … (see --help)", file=sys.stderr)
        return 2
    method, path, body = routes[cmd]
    try:
        code, data = call(method, path(), body() if body else None, TIMEOUTS.get(cmd, 30))
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    except (urllib.error.URLError, OSError) as e:
        print(f"ERROR: genai-api not reachable: {e}", file=sys.stderr)
        return 2
    if code < 300 and isinstance(data, dict) and cmd == "overview":
        print(_overview_summary(data))  # the summary only (see _overview_summary)
    else:
        if code < 300 and isinstance(data, dict) and cmd == "test":
            print(_test_summary(data))
        print(json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data)
    print(f"HTTP {code}")
    return 0 if code < 300 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
