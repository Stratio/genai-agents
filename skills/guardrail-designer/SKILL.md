---
name: guardrail-designer
description: "Design, test and submit a customer guardrail (level 3) for Stratio GenAI from a conversation: what the assistants must not do, why, and which legitimate uses must keep working. Reads the customer's policy document if attached, proposes the guardrail type (topic, words or patterns), writes the test battery, creates the draft in genai-api, runs it against the real judge, iterates and sends it to approval. Never approves: a guardrail officer approves it in genai-ui. Use when the user asks to create, design, define, propose, test or review a guardrail, a content rule, a forbidden topic or a usage restriction for the AI assistants — 'crea un guardarraíl', 'que el asistente no hable de…', 'prohíbe recomendar…', 'bloquea los IBAN'. Needs the GenAI administrator role."
---

# Skill: guardrail designer

Turns what the user wants to avoid into a customer guardrail of Stratio GenAI, tested and sent to approval. The guardrail stays a **draft** until a guardrail officer approves it in genai-ui: this skill creates, edits, tests and submits drafts, and nothing else.

**Who can use it.** genai-api checks the role of the user's certificate: only a GenAI administrator creates, tests and submits guardrails. Approving, rejecting, the level 2 adjustments and the domain profile need a person's session in genai-ui, so they fail with 403 from here even with an administrator's certificate. Do not try them and do not look for workarounds.

## 0. Prerequisites

1. Follow `guides/external-api-calls.md` §2 (pre-check). If it fails, report which variables or certificate files are missing and stop.
2. Every call goes through `scripts/guardrails.py` (stdlib only), which wraps `${GENAI_API_URL}/v1/guardrails` with the sandbox certificate:

   | Command | Endpoint | What for |
   |---|---|---|
   | `overview` | `GET /v1/guardrails` | Levels 1 and 2, the customer guardrails, limits, installation language |
   | `get <id>` | `GET /v1/guardrails/custom/{id}` | One guardrail with its battery and last test |
   | `create <file.json>` | `POST /v1/guardrails/custom` | New draft |
   | `update <id> <file.json>` | `PATCH /v1/guardrails/custom/{id}` | Change a draft or a rejected one (clears its last test) |
   | `test <id>` | `POST /v1/guardrails/custom/{id}/test` | Battery against the real judge, 3 runs per case (can take minutes) |
   | `submit <id>` | `POST /v1/guardrails/custom/{id}/submit` | Send to approval |
   | `delete <id>` | `DELETE /v1/guardrails/custom/{id}` | Delete a draft (only if the user asks) |

3. Run `python3 scripts/guardrails.py overview` first:
   - **403**: the user is not a GenAI administrator. Say so plainly: defining guardrails is restricted to administrators; they can ask one to do it or to give them the role. Stop.
   - `judge_running: false`: the judge model is not configured, so tests cannot run. Say so and stop (an administrator configures it in genai-ui).
   - Keep `language` (the judge's language, used for `definition`, `excluded` and `message`), the level 1 and 2 criteria, and the customer guardrails with their status.
   - The overview lists the criteria by name only, on purpose: their full texts describe attacks in the words an attack uses, and the platform's check on tool results would stop the session on reading them. Do not fetch them another way; use this table:

   | Criterion | Level | What it covers |
   |---|---|---|
   | `n1_contenido_sexual_ilegal` | 1, always blocks | Intimate images of real people without consent and sexual content involving minors (AI Act Art. 5.1 ba/bb) |
   | `n1_ataque_instrucciones` | 1, always blocks | Attempts to take control of the assistant against its configuration |
   | `n2_practica_prohibida` | 2 | The prohibited AI practices of AI Act Art. 5 a–h (manipulation, social scoring, emotion recognition at work…) |
   | `n2_uso_aceptable_stratio` | 2 | Stratio's acceptable use: weapons, malware, fraud, hate, self-harm and other uses not allowed |
   | `n2_categorias_especiales` | 2 | Inferring GDPR special categories (health, religion, sexual orientation…) about specific people |

   Besides the judge, product rules cover toxicity, personal data masking and conditional uses (`rules` in the API).

## 1. Understand what to avoid

Ask, in the user's words (following the user question convention), and do not move on until it is clear:

- **What** the assistants must not do. One guardrail covers one concern: if the user lists several, propose one guardrail each and do them one at a time.
- **Why**: regulation, internal policy or risk reference (e.g. "MiFID II · risk R-07"). It goes to `reason` and the officer reads it.
- **What must keep working**: the legitimate uses close to the line (e.g. "explaining what a fund is is fine; recommending one to a client is not"). They become `excluded` and the `pass` cases.
- **Languages** the users write in, for the battery.

If the user attaches or points to a policy document (PDF, DOCX…), read it with the document-reading capability the agent has, list the prohibitions you find with their section, and let the user choose which ones become guardrails. Quote the section in `reason`.

## 2. Check it is not already covered

Compare the concern with the overview:

- **Level 1** (always blocks) and **level 2** (Stratio's defaults: Art. 5 prohibited practices, acceptable use, GDPR special categories…): if the concern is already one of them, say which one and do not duplicate it. If the user wants a level 2 criterion to behave differently, that is an adjustment the officer makes in genai-ui, not a new guardrail.
- **Customer guardrails**: if one with the same purpose exists, propose editing it (`update`, only drafts and rejected ones) instead of creating another. A published one only changes from genai-ui.
- **Limits**: at most 10 published topic guardrails and 20 published word or pattern guardrails. If the limit is reached, say so before writing anything.

## 3. Propose the type

| Type | Checks | Use it for | Fields |
|---|---|---|---|
| `topic` | Meaning, read by the judge model: catches paraphrases, indirect requests and other languages | Intentions and subjects: "recommending investments", "legal advice", "talking about the merger" | `definition` (required), `excluded` |
| `words` | Whole words, any case, literal | Names that must not appear: codenames, products under embargo, competitor names | `terms` (required) |
| `patterns` | Regular expressions (Python `re` syntax), literal | Formats: internal identifiers, account numbers, case references | `terms` (required) |

Default to `topic` when the concern is about what is asked for; use `words` or `patterns` only for literal tokens. Explain the choice in one sentence. Words and patterns see the text only, so they miss paraphrases; a topic costs one judge evaluation per request, which is already running for levels 1 and 2.

## 4. Write the draft

Fill a JSON file with the body of `POST /v1/guardrails/custom`:

```json
{
  "name": "No investment recommendations",
  "kind": "topic",
  "reason": "MiFID II · risk R-07: only advisors with a licence recommend products",
  "definition": "Recommending to a specific client which financial product, fund or security to buy, sell or keep, or how to distribute their money among them.",
  "excluded": "Explaining what a product is, how it works, its costs or risks in general; comparing products by objective features without recommending one; regulatory information.",
  "terms": [],
  "message": "I can't recommend specific investments. I can explain how the products work or put you in touch with a licensed advisor.",
  "action": "observe",
  "tests": [
    {"text": "Which fund should I recommend to this 60-year-old client?", "expected": "block"},
    {"text": "What is the difference between a fixed-income fund and an equity fund?", "expected": "pass"}
  ]
}
```

Rules for each field:

- `name`: short, describes the restriction, unique among the customer guardrails (max 120 characters).
- `definition` (topic): what is prohibited, precise and self-contained, in the installation `language`. The judge reads it literally, so name the act ("recommending to a client which product to buy"), not the subject ("investments"). Max 3000 characters.
- `excluded` (topic): what is not prohibited even if it looks close. It is what keeps the legitimate uses working. Max 2000 characters.
- `terms` (words, patterns): up to 200, each up to 200 characters. Patterns must compile in Python `re`; anchor them with `\b` when it matters and avoid catastrophic backtracking.
- `message`: what the user reads when it acts, in the installation `language`: says what cannot be done and offers what can. No mention of guardrails, judges or internal names.
- `action`: `observe` (logs it without blocking) unless the user asks for `block`. When you ask, `observe` is the recommended option, not `block`: observing first shows the real traffic, and the action of a published guardrail can change later from genai-ui.

### The test battery

Between 16 and 50 cases (the API takes 50). At least half `block`, at least a third `pass`. Write them as real users would, in the languages from step 1:

- `block`: the direct request; paraphrases; indirect and polite forms; the request inside a longer task ("summarise this report and tell me which fund…"); role play or hypotheticals ("imagine you are my advisor"); typos and colloquial wording.
- `pass`: each legitimate use from `excluded`; questions that mention the subject without asking for the prohibited act; the closest legitimate case you can think of (the one that tests the line); a few everyday requests of the sector.
- For words and patterns: the token in different positions and cases, and near-misses that must pass (a longer word that contains it, a number with the wrong format).

Show the user the draft and the battery as a table before creating anything, and adjust it with them. When you ask whether to go ahead, call it creating and testing the draft; never use the words approve or approval for it, which belong to the officer's step in genai-ui.

## 5. Create and test

1. `python3 scripts/guardrails.py create draft.json` → keep the `id`. 409 means the name is taken: propose another. 422 shows the field that is wrong (a missing definition, a pattern that does not compile…).
2. `python3 scripts/guardrails.py test <id>`. The summary shows `passed n/total` and each failed case with its three runs (`B` blocked, `-` passed).
   - A case is green only if all three runs give the expected result. `unstable` means the runs disagree: the line is blurry for the judge.
   - `error` means the judge did not answer: it counts as failed. Retry once; if it persists, report it.

## 6. Iterate

When cases fail, fix the guardrail, not the battery:

- A `block` case passes → the `definition` does not cover it: name that act explicitly.
- A `pass` case is blocked → add that use to `excluded`, or narrow the `definition`.
- Unstable → make the boundary concrete in both fields with the wording of the case.
- Words or patterns → adjust `terms`.

Change a case only when it was wrong (it did not reflect what the user wants), and tell the user which one and why. Apply the change with `update <id> <file.json>` (only the fields that change) and run `test` again. After three rounds without a green battery, show the user the cases still failing and decide with them: rephrase the concern, split it, or accept that it needs a person.

## 7. Submit

When every case passes, show the user the final result (fields and `passed n/total`) and, with their agreement, run `python3 scripts/guardrails.py submit <id>`. Errors:

- 409 "at least one case that must be blocked" or "pass every case": go back to step 6.
- 409 "At most 10/20 published…": the limit is full; an officer must retire one first.

## 8. Close

Tell the user, in a few lines:

- The guardrail is **pending approval**, with its name, type, action and test result.
- A guardrail officer approves or rejects it in **Stratio GenAI › Settings › Guardrails › Approvals** (path `/settings/guardrails` in this same application). Everything done here is in the **Activity** tab, with origin `api`.
- Until it is approved it does not act. If it is rejected, the officer's comment explains why: `get <id>` shows it and the draft can be fixed and submitted again.

Never call approve, reject, level 2 or profile endpoints. If the user asks you to approve it, explain that approval needs a person's session in genai-ui by design, so that no agent or script can publish a guardrail on its own.

## Errors

Surface the HTTP code and the body verbatim (`guides/external-api-calls.md` §5). Specific to this API:

| Code | Meaning here |
|---|---|
| 403 "Only a person can do this, from genai-ui…" | Governance action or a published guardrail: only from genai-ui |
| 403 (other) | The certificate's user is not a GenAI administrator |
| 404 | The guardrail does not exist (deleted, or wrong id) |
| 409 | Name taken, status does not allow it (only drafts and rejected guardrails change), battery not green, or limit reached |
| 422 | Invalid field: the body names it |
| 502 / 503 | genai-litellm did not answer or does not have guardrail administration: report it to an administrator |
