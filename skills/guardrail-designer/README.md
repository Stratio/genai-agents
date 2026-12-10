# guardrail-designer

Shared skill that designs a customer guardrail of Stratio GenAI from a conversation and leaves it tested and pending approval, or prepares the modification of a published one. It is the creation accelerator of the guardrails module: genai-api stores and applies the guardrails, genai-ui keeps the editor and the governance (approval, level 2 adjustments, Stratio's rules, domain profile, activity), and this skill helps a GenAI administrator get from "the assistant must not do X" to a draft whose test battery passes against the real judge.

## What it does

1. Checks the user's role and the judge (`GET /v1/guardrails`): a user who is not a GenAI administrator gets 403 and the skill stops.
2. Asks what to avoid, why and which legitimate uses must keep working; can read the customer's policy document and list its prohibitions.
3. Checks the concern is not already covered by level 1, level 2 or another customer guardrail, and that the installation's limits (judge criteria, words and patterns guardrails) allow one more.
4. Proposes the type (`topic`, `words`, `patterns`), the level (3 by default; 2, or 1 when the installation allows it) and, for words and patterns, whether it checks the request or the tool results; writes the fields and a battery of 16–50 cases (block and legitimate uses), and shows them to the user.
5. Can try the guardrail on a few sentences without saving anything (`/check`). Creates the draft, runs the battery against the real judge (3 runs per case), fixes the guardrail until every case passes, and submits it.
6. To change a published guardrail (its action included), prepares a modification in progress (only the fields that change), runs its battery (a change of the action alone keeps the published one) and submits it; the published one keeps applying until it is approved.
7. Ends with the link to genai-ui (Settings › Guardrails › Approvals) where a guardrail officer approves it.

It never approves, rejects, adjusts level 2 or Stratio's rules, changes the profile, or deletes a published guardrail: genai-api only accepts those from a person's session in genai-ui, so they fail with 403 from the sandbox even with an administrator's certificate. Everything the skill does appears in genai-ui's Activity tab with origin `api`.

## When to use

When a GenAI administrator wants to create, design, test, review or change a customer guardrail: a forbidden topic, a usage restriction, words or formats that must not go through the assistants.

Not for: approving guardrails, adjusting Stratio's level 1 and 2 criteria, rules and lists of terms, or the domain profile (genai-ui); not for the guardrails themselves at runtime (LiteLLM).

## Shared guides

- `external-api-calls.md` — declared in `guides`: environment variables, pre-check and error table for calls to `genai-api` with the sandbox certificate.

## MCPs

None. The skill talks to `genai-api` over HTTPS with mTLS.

## Scripts

- `scripts/guardrails.py` — CLI over `/v1/guardrails` (`overview`, `get`, `try`, `create`, `update`, `test`, `submit`, `delete`, `modify`, `modify-test`, `modify-submit`, `modify-discard`). Python standard library only. Prints the JSON body and `HTTP <code>`; `overview`, `try` and the batteries add a short summary.
- `scripts/test_guardrails.py` — unit tests of the CLI with the HTTP layer mocked (`python3 -m pytest scripts/`).

## Requirements

- `GENAI_API_URL` and the sandbox certificate (`USER_CERT_PATH`, `USER_KEY_PATH`, `CA_CERT_PATH`).
- genai-api with customer guardrails (`/v1/guardrails`, with `/check` and modifications) and genai-litellm with the three-level guardrails.
- The GenAI administrator role for the user, and the judge model configured.
- To read a policy document, a document-reading capability in the agent (for example a PDF or DOCX reader skill). Without it, the user can paste the relevant text.
