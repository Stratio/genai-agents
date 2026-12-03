# guardrail-designer

Shared skill that designs a customer guardrail (level 3) of Stratio GenAI from a conversation and leaves it tested and pending approval. It is the creation accelerator of the guardrails module: genai-api stores and applies the guardrails, genai-ui keeps the editor and the governance (approval, level 2 adjustments, domain profile, activity), and this skill helps a GenAI administrator get from "the assistant must not do X" to a draft whose test battery passes against the real judge.

## What it does

1. Checks the user's role and the judge (`GET /v1/guardrails`): a user who is not a GenAI administrator gets 403 and the skill stops.
2. Asks what to avoid, why and which legitimate uses must keep working; can read the customer's policy document and list its prohibitions.
3. Checks the concern is not already covered by level 1, level 2 or another customer guardrail, and that the limits (10 topics, 20 words or patterns published) allow one more.
4. Proposes the type (`topic`, `words`, `patterns`), writes the fields and a battery of 16–50 cases (block and legitimate uses), and shows them to the user.
5. Creates the draft, runs the battery against the real judge (3 runs per case), fixes the guardrail until every case passes, and submits it.
6. Ends with the link to genai-ui (Settings › Guardrails › Approvals) where a guardrail officer approves it.

It never approves, rejects, adjusts level 2 or changes the profile: genai-api only accepts those from a person's session in genai-ui, so they fail with 403 from the sandbox even with an administrator's certificate. Everything the skill does appears in genai-ui's Activity tab with origin `api`.

## When to use

When a GenAI administrator wants to create, design, test or review a customer guardrail: a forbidden topic, a usage restriction, words or formats that must not go through the assistants.

Not for: approving guardrails, adjusting Stratio's level 1 and 2 criteria, or the domain profile (genai-ui); not for the guardrails themselves at runtime (LiteLLM).

## Shared guides

- `external-api-calls.md` — declared in `guides`: environment variables, pre-check and error table for calls to `genai-api` with the sandbox certificate.

## MCPs

None. The skill talks to `genai-api` over HTTPS with mTLS.

## Scripts

- `scripts/guardrails.py` — CLI over `/v1/guardrails` (`overview`, `get`, `create`, `update`, `test`, `submit`, `delete`). Python standard library only. Prints the JSON body and `HTTP <code>`; `overview` and `test` add a short summary.
- `scripts/test_guardrails.py` — unit tests of the CLI with the HTTP layer mocked (`python3 -m pytest scripts/`).

## Requirements

- `GENAI_API_URL` and the sandbox certificate (`USER_CERT_PATH`, `USER_KEY_PATH`, `CA_CERT_PATH`).
- genai-api with customer guardrails (`/v1/guardrails`) and genai-litellm with the three-level guardrails.
- The GenAI administrator role for the user, and the judge model configured.
- To read a policy document, a document-reading capability in the agent (for example a PDF or DOCX reader skill). Without it, the user can paste the relevant text.
