# guardrail-designer

Shared skill that designs a customer guardrail of Stratio GenAI from a conversation and leaves it tested and pending approval, or prepares the modification of a published one. It is the creation accelerator of the guardrails module: genai-api stores and applies the guardrails, genai-ui keeps the editor and the governance (approval, turning guardrails on and off, Stratio's guardrails, domain profile, accepting LiteLLM's guardrails, activity), and this skill helps a GenAI administrator get from "the assistant must not do X" to a draft whose test battery passes against the real judge.

## What it does

1. Checks the user's role and how the installation runs (`GET /v1/guardrails`): mode, judge model and its health, domain profile, LiteLLM's guardrails. A user without the role gets 403 and the skill stops; it warns when the mode does not block, there is no judge (topics cannot be tested) or the judge is failing.
2. Asks what to avoid, why and which legitimate uses must keep working; can read the customer's policy document and list its prohibitions.
3. Checks the concern is not already covered by Stratio's guardrails (and whether they are on in this installation, masking included), an accepted LiteLLM guardrail or another customer guardrail, and that the installation's limits (judge criteria, words and patterns guardrails) allow one more.
4. Proposes the type (`topic`, `words`, `patterns`) and, for words and patterns, whether it checks the request or the tool results, optionally starting from a LiteLLM template; writes the fields and a battery of 16–50 cases (block and legitimate uses), and shows them to the user.
5. Can try the guardrail on a few sentences without saving anything (`/check`). Creates the draft, runs the battery against the real judge (3 runs per case), fixes the guardrail until every case passes, and submits it with a comment for the activity.
6. To change a published guardrail (its action included), prepares a modification in progress (only the fields that change), runs its battery (a change of the action alone keeps the published one) and submits it; the published one keeps applying until it is approved.
7. Ends with the link to genai-ui (Settings › Guardrails › Approvals) where a person with the administrator role approves it.

It never approves, rejects, turns guardrails on or off, changes Stratio's guardrails or the profile, accepts LiteLLM's guardrails or deletes a published guardrail: genai-api only accepts those from a person's session in genai-ui, so they fail with 403 from the sandbox even for an administrator. Everything the skill does appears in genai-ui's Activity tab with origin `api`.

## When to use

When a GenAI administrator wants to create, design, test, review or change a customer guardrail: a forbidden topic, a usage restriction, words or formats that must not go through the assistants.

Not for: approving guardrails, turning them on or off, changing Stratio's criteria, rules and lists of terms, the domain profile or LiteLLM's guardrails (genai-ui); not for the guardrails themselves at runtime (LiteLLM).

## Shared guides

None. `scripts/guardrails.py` authenticates on its own, as the `artifacts` skill does, so the agent never handles credentials.

## MCPs

None. The skill talks to `genai-api` over HTTPS with mTLS.

## Scripts

- `scripts/guardrails.py` — CLI over `/v1/guardrails` (`overview`, `get`, `templates`, `template`, `try`, `create`, `update`, `test`, `submit`, `delete`, `modify`, `modify-test`, `modify-submit`, `modify-discard`). Python standard library only. Prints the state of the guardrail as `field: value` lines and `HTTP <code>`; only `get` prints the whole guardrail as JSON. `overview`, `templates` and `template` print a summary (a template's terms go to the draft file, not to the output), and `try` and the batteries, their results. What it prints are facts, never orders or the battery's sentences: the platform checks what the assistant reads and takes out what gives it orders.
- `scripts/test_guardrails.py` — unit tests of the CLI with the HTTP layer mocked (`python3 -m pytest scripts/`).

## Requirements

- A Cowork sandbox: `GENAI_API_URL` and the identity of the user who owns the project, which the script loads on its own.
- genai-api with customer guardrails (`/v1/guardrails`, with `/check`, modifications, templates and LiteLLM's guardrails) and genai-litellm with Stratio's guardrails (without levels; `GENAI_LITELLM_GUARDRAILS_LOCKED` locks what can only be made stricter).
- The GenAI administrator role for the user, and, for topic guardrails, the judge model (genai-litellm's `Judge model` in CCT).
- To read a policy document, a document-reading capability in the agent (for example a PDF or DOCX reader skill). Without it, the user can paste the relevant text.
