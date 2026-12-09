#!/usr/bin/env python3
"""
guardrails.py — Customer guardrails of Stratio GenAI from the sandbox, through genai-api's
``/v1/guardrails`` API, authenticating with the sandbox client certificate over mTLS. Every
call runs as the operating user (the certificate's CN): genai-api only lets a GenAI
administrator create, edit, test, submit and delete drafts, and prepare, test, submit and
discard the modification of a published guardrail.

Approving, rejecting, adjusting level 2 and Stratio's rules and the domain profile are not
here on purpose: genai-api only accepts them from a person's session in genai-ui
(Settings › Guardrails).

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
    python3 guardrails.py try    <file.json> <texts.txt>
                                                   # one pass, nothing stored: what the guardrail
                                                   # in the file would do to each line of texts.txt
    python3 guardrails.py modify         <id> <file.json>  # modification of a published one (PUT)
    python3 guardrails.py modify-test    <id>              # battery of the modification
    python3 guardrails.py modify-submit  <id>              # send the modification to approval
    python3 guardrails.py modify-discard <id>              # drop the modification

OUTPUT
    The response body as JSON on stdout (``test`` prints a summary first; ``overview``
    prints only a summary: names, actions and status; ``try`` prints one line per text first),
    then ``HTTP <code>`` on the last line. Exit code 1 when the API answers
    an error, 2 when the environment is not ready.
"""

import json
import os
import ssl
import sys
import urllib.error
import urllib.request

TIMEOUTS = {  # seconds; reads: 30
    "test": 600,
    "modify-test": 600,
    "create": 60,
    "update": 60,
    "submit": 60,
    "modify": 60,
    "modify-submit": 60,
    "try": 120,
}
# Fields of a guardrail that /check takes as a candidate (a draft file has more: reason, tests).
CANDIDATE_FIELDS = ("id", "name", "kind", "level", "scope", "definition", "excluded", "terms", "message", "action")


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
    lines.append(
        f"level1_editable={d.get('level1_editable')} (a new level 1 guardrail is only possible when true)"
    )
    for g in guardrails:
        scope = " tools" if g.get("scope") == "tools" else ""
        mod = g.get("modification") or {}
        mod_txt = f" · modification {mod.get('status')} ({', '.join(mod.get('fields') or [])})" if mod else ""
        lines.append(
            f"  customer {g['id']} [{g['status']}] level {g.get('level', 3)} {g['kind']}{scope} "
            f"{g['action']} — {g['name']}{mod_txt}"
        )
    limits = d.get("limits") or {}
    judge, rules = limits.get("judge_criteria") or {}, limits.get("rules") or {}
    lines.append(
        f"judge criteria {judge.get('used')}/{judge.get('max')} (Stratio's that run + published topics), "
        f"words and patterns {rules.get('used')}/{rules.get('max')}, pending {d.get('pending', 0)}"
    )
    if d.get("policy_error"):
        lines.append(f"policy_error: {d['policy_error']}")
    return "\n".join(lines)


def _test_summary(d: dict, modification: bool = False) -> str:
    run = ((d.get("modification") or {}) if modification else d).get("last_test") or {}
    lines = [f"passed {run.get('passed')}/{run.get('total')} ({run.get('repetitions')} runs per case)"]
    for r in run.get("results", []):
        if r["ok"]:
            continue
        got = "".join("B" if b else "-" for b in r["blocked"])
        note = f" error: {r['error']}" if r.get("error") else (" unstable" if r.get("unstable") else "")
        lines.append(f"  FAIL expected {r['expected']}, runs {got}{note}: {r['text'][:120]}")
    return "\n".join(lines)


def _check_summary(d: dict) -> str:
    """One line per text: what would happen to it, and who would act."""
    lines = [] if d.get("judge_running", True) else ["judge not running: only the rules were checked"]
    for r in d.get("results", []):
        if r.get("error"):
            got = f"ERROR {r['error']}"
        elif r.get("blocked"):
            got = f"BLOCK by {r.get('blocked_by')}"
        elif r.get("observed"):
            got = f"OBSERVED by {', '.join(r['observed'])}"
        else:
            got = "PASS"
        masked = f" · reaches the model as: {r['masked'][:120]}" if r.get("masked") else ""
        lines.append(f"  {got}{masked}: {r['text'][:120]}")
    return "\n".join(lines)


def _read(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _check_body(guardrail_file: str, texts_file: str) -> dict:
    """Body of POST /check: the texts and the guardrail of the file as a candidate (with ``id``,
    it stands in for that published guardrail; without it, it is a new one)."""
    draft = _read(guardrail_file)
    with open(texts_file, encoding="utf-8") as f:
        texts = [line.strip() for line in f if line.strip()]
    candidate = {k: draft[k] for k in CANDIDATE_FIELDS if draft.get(k) not in (None, "")}
    return {"texts": texts, "guardrail": candidate}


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
        "try": ("POST", lambda: "/check", lambda: _check_body(args[0], args[1])),
        "modify": ("PUT", lambda: f"/custom/{args[0]}/modification", lambda: _read(args[1])),
        "modify-test": ("POST", lambda: f"/custom/{args[0]}/modification/test", None),
        "modify-submit": ("POST", lambda: f"/custom/{args[0]}/modification/submit", None),
        "modify-discard": ("DELETE", lambda: f"/custom/{args[0]}/modification", None),
    }
    arity = {
        "overview": 0,
        "get": 1,
        "create": 1,
        "update": 2,
        "test": 1,
        "submit": 1,
        "delete": 1,
        "try": 2,
        "modify": 2,
        "modify-test": 1,
        "modify-submit": 1,
        "modify-discard": 1,
    }
    if cmd not in routes or len(args) != arity[cmd]:
        print(f"ERROR: usage: guardrails.py {cmd} … (see --help)", file=sys.stderr)
        return 2
    method, path, body = routes[cmd]
    try:
        payload = body() if body else None
    except (OSError, ValueError) as e:
        print(f"ERROR: cannot read the input file: {e}", file=sys.stderr)
        return 2
    try:
        code, data = call(method, path(), payload, TIMEOUTS.get(cmd, 30))
    except SystemExit as e:
        print(e, file=sys.stderr)
        return 2
    except (urllib.error.URLError, OSError) as e:
        print(f"ERROR: genai-api not reachable: {e}", file=sys.stderr)
        return 2
    if code < 300 and isinstance(data, dict) and cmd == "overview":
        print(_overview_summary(data))  # the summary only (see _overview_summary)
    else:
        if code < 300 and isinstance(data, dict) and cmd in ("test", "modify-test"):
            print(_test_summary(data, modification=cmd == "modify-test"))
        if code < 300 and isinstance(data, dict) and cmd == "try":
            print(_check_summary(data))
        print(json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data)
    print(f"HTTP {code}")
    return 0 if code < 300 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
