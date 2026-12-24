#!/usr/bin/env python3
"""
guardrails.py — Customer guardrails of Stratio GenAI from the sandbox, through genai-api's
``/v1/guardrails`` API, authenticating with the sandbox client certificate over mTLS. Every
call runs as the operating user (the certificate's CN): genai-api only lets a GenAI
administrator create, edit, test, submit and delete drafts, and prepare, test, submit and
discard the modification of a published guardrail.

Approving, rejecting, turning a guardrail on or off, changing Stratio's guardrails, the
domain profile, accepting LiteLLM's guardrails and deleting a published guardrail are not here
on purpose: genai-api only accepts them from a person's session in genai-ui
(Settings › Guardrails).

ENVIRONMENT
    GENAI_API_URL    Base URL of genai-api. Required.
    USER_CERT_PATH   Client certificate (default /vault/secrets/cert.crt)
    USER_KEY_PATH    Client private key   (default /vault/secrets/cert.key)
    CA_CERT_PATH     CA bundle            (default /stratio/certs/ca.crt)

USAGE
    python3 guardrails.py overview                 # how the installation runs: mode, judge,
                                                   # profile, Stratio's, LiteLLM's and customer
                                                   # guardrails, limits
    python3 guardrails.py get    <id>
    python3 guardrails.py templates                # LiteLLM's templates for words and patterns
    python3 guardrails.py template <name> <words|patterns> <file.json>
                                                   # put a template's terms in a draft file
                                                   # (created if missing); prints counts only
    python3 guardrails.py create <file.json>       # body of POST /v1/guardrails/custom
    python3 guardrails.py update <id> <file.json>  # partial body (PATCH)
    python3 guardrails.py test   <id>              # each case 3 times against the judge
    python3 guardrails.py submit <id> [--comment "<why>"]   # send to approval
    python3 guardrails.py delete <id>              # a draft, rejected or pending one
    python3 guardrails.py try    <file.json> <texts.txt>
                                                   # one pass, nothing stored: what the guardrail
                                                   # in the file would do to each line of texts.txt
    python3 guardrails.py modify         <id> <file.json>  # modification of a published one (PUT)
    python3 guardrails.py modify-test    <id>              # battery of the modification
    python3 guardrails.py modify-submit  <id> [--comment "<why>"]  # send it to approval
    python3 guardrails.py modify-discard <id>              # drop the modification

OUTPUT
    The response body as JSON on stdout (``test`` prints a summary first; ``overview``,
    ``templates`` and ``template`` print only a summary; ``try`` prints one line per text first),
    then, for a command that answers a customer guardrail, a ``STATE:`` line (where it is in its
    lifecycle and whether it acts) and a ``NEXT:`` line (what comes next and who does it), and
    ``HTTP <code>`` on the last line. Exit code 1 when the API answers
    an error, 2 when the environment is not ready.
"""

import json
import os
import ssl
import sys
import urllib.error
import urllib.parse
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
CANDIDATE_FIELDS = ("id", "name", "kind", "scope", "definition", "excluded", "terms", "message", "action")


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


def _health_lines(d: dict) -> list[str]:
    """What stops the guardrails from acting as published, in words."""
    lines = []
    mode = d.get("mode")
    if mode == "disabled":
        lines.append("WARNING mode=disabled: no guardrail applies in this installation")
    elif mode == "log":
        lines.append("WARNING mode=log: guardrails only log, nothing is blocked")
    if not d.get("judge_running"):
        lines.append(
            "WARNING no judge model (descriptor field 'Judge model' in CCT): topic guardrails "
            "cannot be tested or applied; words and patterns can"
        )
    outage = (d.get("judge_health") or {}).get("outage")
    if outage:
        lines.append(
            f"WARNING the judge model is failing since {outage.get('since')} "
            f"(last error: {str(outage.get('last_error') or '')[:120]}): topic batteries "
            "will give errors until it recovers"
        )
    if d.get("customer_rules_running") is False:
        lines.append(
            "WARNING genai-litellm does not run the customer's words and patterns guardrails"
        )
    if d.get("policy_error"):
        lines.append(f"WARNING policy_error: {d['policy_error']}")
    return lines


def _external_lines(d: dict) -> list[str]:
    """LiteLLM's own guardrails (created in LiteLLM, outside genai-api): name, type, scope,
    acceptance. Their parameters stay out (they are configuration, not needed here)."""
    external = d.get("external")
    if external is None:
        return ["  litellm guardrails: could not be read"]
    lines = []
    for g in external.get("guardrails") or []:
        if g.get("reserved"):
            continue  # Stratio's own, listed above
        accepted = g.get("accepted") or {}
        acts = g.get("acceptance") == "accepted" and g.get("running")
        how = (
            f"{accepted.get('scope', 'user')} {accepted.get('action', '')}".strip()
            if acts
            else "does not act"
        )
        lines.append(
            f"  litellm guardrail {g.get('name')} ({g.get('type')}): "
            f"{g.get('acceptance')} · {how}"
        )
    return lines


def _overview_summary(d: dict) -> str:
    """Names, actions and status only. The criteria's descriptions and warnings stay out on
    purpose: some describe instruction attacks in the words an attack uses, and the
    platform's injection check on tool results would stop the session on reading them."""
    profile = d.get("profile") or {}
    own = " (own text)" if profile.get("own") else ""
    lines = [
        f"mode={d.get('mode')} language={d.get('language')} "
        f"judge_running={d.get('judge_running')} judge={d.get('judge_model')} "
        f"profile={profile.get('name')}{own}"
    ]
    lines += _health_lines(d)
    for c in d.get("criteria", []):
        adjusted = " (changed in genai-ui)" if c.get("adjustment") else ""
        enabled = "" if c.get("enabled", True) else " off"
        lock = " locked" if c.get("locked") else ""
        lines.append(f"  stratio criterion {c['name']}: {c['action']}{enabled}{lock}{adjusted}")
    for r in d.get("stratio_rules", []):
        effective = r.get("effective")
        if effective is None:
            state = "not running"
        else:
            state = effective.get("action") if effective.get("enabled") else "off"
        follows = f" (follows {r['follows']})" if r.get("follows") else ""
        adjusted = " (changed in genai-ui)" if r.get("adjustment") else ""
        lock = " locked" if r.get("locked") else ""
        lines.append(f"  stratio rule {r['name']}: {state}{follows}{lock}{adjusted}")
    lines += _external_lines(d)
    for g in d.get("guardrails", []):
        scope = " tool" if g.get("scope") == "tool" else ""
        off = " off" if g.get("enabled") is False else ""
        mod = g.get("modification") or {}
        fields = ", ".join(mod.get("fields") or [])
        mod_txt = f" · modification {mod.get('status')} ({fields})" if mod else ""
        lines.append(
            f"  customer {g['id']} [{g['status']}] {g['kind']}{scope} {g['action']}{off} "
            f"— {g['name']}{mod_txt}"
        )
    limits = d.get("limits") or {}
    judge, rules = limits.get("judge_criteria") or {}, limits.get("rules") or {}
    lines.append(
        f"judge criteria {judge.get('used')}/{judge.get('max')} (Stratio's that run + published topics), "
        f"words and patterns {rules.get('used')}/{rules.get('max')}, pending {d.get('pending', 0)}"
    )
    return "\n".join(lines)


def _templates_summary(d: dict) -> str:
    """One line per template: name, title, where it comes from, language and size."""
    lines = []
    for t in d.get("templates") or []:
        lines.append(
            f"  {t.get('name')} — {t.get('title')} ({t.get('source')}, {t.get('language')}): "
            f"{t.get('words')} words, {t.get('patterns')} patterns"
        )
    return "\n".join(lines) or "no templates (this genai-litellm has none)"


def _left_out(t: dict) -> str:
    left = t.get("left_out") or {}
    notes = []
    if left.get("words") or left.get("patterns"):
        notes.append(f"{left.get('words', 0) + left.get('patterns', 0)} terms did not fit")
    if left.get("conditional"):
        notes.append("its two-words-in-one-sentence logic did not fit")
    if left.get("exceptions"):
        notes.append(f"{left['exceptions']} exceptions a customer guardrail does not apply")
    return "; ".join(notes)


def _apply_template(t: dict, kind: str, path: str) -> str:
    """Put the template's words or patterns in the draft file as ``kind`` and ``terms``; the
    terms are not printed (some templates quote what an attack writes)."""
    terms = t.get(kind) or []
    draft = _read(path) if os.path.isfile(path) else {}
    draft.update(kind=kind, terms=terms)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(draft, f, ensure_ascii=False, indent=2)
    other = "patterns" if kind == "words" else "words"
    lines = [
        f"{len(terms)} {kind} of template {t.get('name')} ({t.get('language')}) written to {path}"
    ]
    if t.get(other):
        lines.append(f"  it also has {len(t[other])} {other}: run it again with '{other}' to use them")
    note = _left_out(t)
    if note:
        lines.append(f"  left out: {note}")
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


APPROVALS = "genai-ui › Settings › Guardrails › Approvals"
# Commands whose answer is a customer guardrail: their output ends with its state and next step.
GUARDRAIL_COMMANDS = ("get", "create", "update", "test", "submit", "modify", "modify-test", "modify-submit",
                      "modify-discard")


def _acting(d: dict) -> str:
    if d.get("enabled") is False:
        return "turned off, it does nothing"
    return "blocks what it detects" if d.get("action") == "block" else "observes (logs what it detects, blocks nothing)"


def _battery_next(run: dict | None, tests: list, test_cmd: str, submit_cmd: str, update_cmd: str) -> str:
    """The next step of a draft (or a modification) by its battery."""
    if not any(t.get("expected") == "block" for t in tests or []):
        return f"NEXT: add at least one case that must be blocked to the battery (`{update_cmd}`), then `{test_cmd}`."
    if not run:
        return f"NEXT: run the battery, `{test_cmd}` (required to submit; changing what is tested clears it)."
    if run.get("passed") != run.get("total"):
        return (f"NEXT: fix the guardrail, not the battery (`{update_cmd}`), and run `{test_cmd}` again; "
                "after three rounds without green, decide with the user.")
    return (f"NEXT: show the user the result and, with their agreement, send it to approval: `{submit_cmd}`. "
            f"Then a person approves or rejects it in {APPROVALS}.")


def _next_step(d: dict) -> str:
    """Where a customer guardrail is in its lifecycle, whether it acts, and what comes next and who does it:
    the skill closes every step with it, so the user always knows what follows."""
    gid, status, mod = d.get("id"), d.get("status"), d.get("modification") or {}
    review = d.get("review_comment")
    if status == "published" and mod:
        fields = ", ".join(mod.get("fields") or []) or "nothing yet"
        state = (f"STATE: published, {_acting(d)}; modification {mod.get('status')} (changes: {fields}). "
                 "The published version keeps applying until a person approves the modification.")
        if mod.get("status") == "pending":
            nxt = (f"NEXT: a person approves or rejects the modification in {APPROVALS} (shown as "
                   "«Modification of …»). Nothing to do here meanwhile.")
        else:
            if mod.get("status") == "rejected" and mod.get("review_comment"):
                state += f" Rejected with: {mod['review_comment']}"
            nxt = _battery_next(mod.get("last_test"), mod.get("tests", d.get("tests")), f"modify-test {gid}",
                                f'modify-submit {gid} --comment "<why>"', f"modify {gid} <file.json>")
    elif status == "published":
        state = f"STATE: published, acting now: {_acting(d)}."
        nxt = ("NEXT: nothing pending. Blocking, observing or turning it on or off is done by a person, signed, in "
               "genai-ui › Settings › Guardrails › this guardrail › «Change state». To change what it checks or "
               f"its warning: `modify {gid} <file.json>` (approved again).")
    elif status == "pending":
        state = "STATE: pending approval, it does not act yet."
        nxt = (f"NEXT: a person approves or rejects it in {APPROVALS}. Once approved it is published and "
               f"{_acting(d)}; a person can then switch it between observe and block in genai-ui. If it is "
               "rejected, `get` shows why and it can be fixed and submitted again.")
    elif status in ("draft", "rejected"):
        state = "STATE: draft, saved but it does not act." if status == "draft" else (
            f"STATE: rejected, it does not act. Reviewer's comment: {review or '(none)'}")
        nxt = _battery_next(d.get("last_test"), d.get("tests"), f"test {gid}", f'submit {gid} --comment "<why>"',
                            f"update {gid} <file.json>")
    else:
        return ""
    return f"{state}\n{nxt}"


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


def _comment(args: list[str]) -> tuple[list[str], dict | None]:
    """``--comment "<why>"`` of submit and modify-submit: the body it sends (None without it)."""
    if "--comment" not in args:
        return args, None
    i = args.index("--comment")
    if i + 1 >= len(args):
        raise ValueError("--comment needs a text")
    return args[:i] + args[i + 2 :], {"comment": args[i + 1]}


def main(argv: list[str]) -> int:  # pylint: disable=too-many-return-statements,too-many-branches
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    comment = None
    if cmd in ("submit", "modify-submit"):
        try:
            args, comment = _comment(args)
        except ValueError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 2
    routes = {
        "overview": ("GET", lambda: "", None),
        "get": ("GET", lambda: f"/custom/{args[0]}", None),
        "templates": ("GET", lambda: "/templates", None),
        "template": ("GET", lambda: f"/templates/{urllib.parse.quote(args[0], safe='')}", None),
        "create": ("POST", lambda: "/custom", lambda: _read(args[0])),
        "update": ("PATCH", lambda: f"/custom/{args[0]}", lambda: _read(args[1])),
        "test": ("POST", lambda: f"/custom/{args[0]}/test", None),
        "submit": ("POST", lambda: f"/custom/{args[0]}/submit", lambda: comment),
        "delete": ("DELETE", lambda: f"/custom/{args[0]}", None),
        "try": ("POST", lambda: "/check", lambda: _check_body(args[0], args[1])),
        "modify": ("PUT", lambda: f"/custom/{args[0]}/modification", lambda: _read(args[1])),
        "modify-test": ("POST", lambda: f"/custom/{args[0]}/modification/test", None),
        "modify-submit": ("POST", lambda: f"/custom/{args[0]}/modification/submit", lambda: comment),
        "modify-discard": ("DELETE", lambda: f"/custom/{args[0]}/modification", None),
    }
    arity = {
        "overview": 0,
        "get": 1,
        "templates": 0,
        "template": 3,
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
    if cmd == "template" and args[1] not in ("words", "patterns"):
        print("ERROR: the kind is 'words' or 'patterns'", file=sys.stderr)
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
    ok = code < 300 and isinstance(data, dict)
    if ok and cmd == "overview":
        print(_overview_summary(data))  # the summary only (see _overview_summary)
    elif ok and cmd == "templates":
        print(_templates_summary(data))
    elif ok and cmd == "template":
        try:
            print(_apply_template(data, args[1], args[2]))
        except (OSError, ValueError) as e:
            print(f"ERROR: cannot write the draft file: {e}", file=sys.stderr)
            return 2
    else:
        if ok and cmd in ("test", "modify-test"):
            print(_test_summary(data, modification=cmd == "modify-test"))
        if ok and cmd == "try":
            print(_check_summary(data))
        print(json.dumps(data, ensure_ascii=False, indent=2) if not isinstance(data, str) else data)
        if ok and cmd in GUARDRAIL_COMMANDS and _next_step(data):
            print(_next_step(data))
    if code < 300 and cmd == "delete":
        print("STATE: deleted. NEXT: nothing; it is in Activity.")
    print(f"HTTP {code}")
    return 0 if code < 300 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
