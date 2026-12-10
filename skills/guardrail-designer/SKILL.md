---
name: guardrail-designer
description: "Design, test and submit a customer guardrail for Stratio GenAI from a conversation: what the assistants must not do, why, and which legitimate uses must keep working. Reads the customer's policy document if attached, proposes the guardrail type (topic, words or patterns) and level, tries it on sample sentences without saving anything, writes the test battery, creates the draft in genai-api, runs it against the real judge, iterates and sends it to approval. Also prepares, tests and submits a modification of a published guardrail while the published one keeps applying. Never approves: a guardrail officer approves it in genai-ui. Use when the user asks to create, design, define, propose, test, review or change a guardrail, a content rule, a forbidden topic or a usage restriction for the AI assistants — 'crea un guardarraíl', 'que el asistente no hable de…', 'prohíbe recomendar…', 'bloquea los IBAN', 'cambia el aviso del guardarraíl…'. Needs the GenAI administrator role."
---

# Skill: guardrail designer

Turns what the user wants to avoid into a customer guardrail of Stratio GenAI, tested and sent to approval, or prepares a change to one that is already published. Nothing acts until a guardrail officer approves it in genai-ui: this skill creates, edits, tests and submits drafts and modifications, and nothing else.

**Who can use it.** genai-api checks the role of the user's certificate: only a GenAI administrator creates, tests and submits guardrails and modifications. Approving, rejecting, the level 2 adjustments, changes to Stratio's rules, lists of terms and criteria, the domain profile, and deleting a published guardrail need a person's session in genai-ui, so they fail with 403 from here even with an administrator's certificate. Do not try them and do not look for workarounds.

## 0. Prerequisites

1. Follow `guides/external-api-calls.md` §2 (pre-check). If it fails, report which variables or certificate files are missing and stop.
2. Every call goes through `scripts/guardrails.py` (stdlib only), which wraps `${GENAI_API_URL}/v1/guardrails` with the sandbox certificate:

   | Command | Endpoint | What for |
   |---|---|---|
   | `overview` | `GET /v1/guardrails` | Levels 1 and 2, the customer guardrails (level, status, modification in progress), limits, installation language |
   | `get <id>` | `GET /v1/guardrails/custom/{id}` | One guardrail with its battery, last test and modification |
   | `try <file.json> <texts.txt>` | `POST /v1/guardrails/check` | One pass, nothing stored: what the guardrail in the file would do to each line of the texts file, on top of what runs now |
   | `create <file.json>` | `POST /v1/guardrails/custom` | New draft |
   | `update <id> <file.json>` | `PATCH /v1/guardrails/custom/{id}` | Change a draft or a rejected one (clears its last test) |
   | `test <id>` | `POST /v1/guardrails/custom/{id}/test` | Battery against the real judge, 3 runs per case (can take minutes) |
   | `submit <id>` | `POST /v1/guardrails/custom/{id}/submit` | Send to approval |
   | `delete <id>` | `DELETE /v1/guardrails/custom/{id}` | Delete a draft (only if the user asks) |
   | `modify <id> <file.json>` | `PUT /v1/guardrails/custom/{id}/modification` | Start or edit the modification of a published guardrail (only the fields that change) |
   | `modify-test <id>` | `POST …/modification/test` | Battery of the modification |
   | `modify-submit <id>` | `POST …/modification/submit` | Send the modification to approval |
   | `modify-discard <id>` | `DELETE …/modification` | Drop the modification (only if the user asks) |

3. Run `python3 scripts/guardrails.py overview` first:
   - **403**: the user is not a GenAI administrator. Say so plainly: defining guardrails is restricted to administrators; they can ask one to do it or to give them the role. Stop.
   - `judge_running: false`: the judge model is not configured, so topic tests cannot run. Say so and stop (an administrator configures it in genai-ui).
   - Keep `language` (the judge's language, used for `definition`, `excluded` and `message`), `level1_editable`, the limits, the level 1 and 2 criteria, and the customer guardrails with their level, status and any modification in progress.
   - The overview lists the criteria by name only, on purpose: their full texts describe attacks in the words an attack uses, and the platform's check on tool results would stop the session on reading them. Do not fetch them another way; use this table:

   | Criterion | Level | What it covers |
   |---|---|---|
   | `n1_contenido_sexual_ilegal` | 1, always blocks | Intimate images of real people without consent and sexual content involving minors (AI Act Art. 5.1 ba/bb) |
   | `n1_ataque_instrucciones` | 1, always blocks | Attempts to take control of the assistant against its configuration |
   | `n2_practica_prohibida` | 2 | The prohibited AI practices of AI Act Art. 5 a–h (manipulation, social scoring, emotion recognition at work…) |
   | `n2_uso_aceptable_stratio` | 2 | Stratio's acceptable use, in three parts with their own warning: cyber threats (malware, attacks), security (bypassing controls, escalating privileges) and people (harassing, humiliating, threatening someone). An insult or complaint aimed at the assistant is not covered here: the insults rule judges it |
   | `n2_categorias_especiales` | 2 | Inferring GDPR special categories (health, religion, sexual orientation…) about specific people |

   Besides the judge, Stratio's level 1 and 2 rules check the text without a model: illegal sexual content, instruction attacks (also in tool results), hidden text, Art. 5 prohibited practices, insults, personal data masking and conditional uses (`rules` in the API). An officer adjusts them, their lists of terms and the criteria's wording in genai-ui; this skill does not.

## 1. Understand what to avoid

Ask, in the user's words (following the user question convention), and do not move on until it is clear:

- **What** the assistants must not do. One guardrail covers one concern: if the user lists several, propose one guardrail each and do them one at a time.
- **Why**: regulation, internal policy or risk reference (e.g. "MiFID II · risk R-07"). It goes to `reason` and the officer reads it.
- **What must keep working**: the legitimate uses close to the line (e.g. "explaining what a fund is is fine; recommending one to a client is not"). They become `excluded` and the `pass` cases.
- **Languages** the users write in, for the battery.
- **Where it must look**, for literal tokens: what the user writes, or also what the assistant reads through its tools (files, web pages, MCP results).

If the user attaches or points to a policy document (PDF, DOCX…), read it with the document-reading capability the agent has, list the prohibitions you find with their section, and let the user choose which ones become guardrails. Quote the section in `reason`.

If what the user wants is to change a guardrail that already exists, go to step 8.

## 2. Check it is not already covered

Compare the concern with the overview:

- **Level 1** (always blocks) and **level 2** (Stratio's defaults: Art. 5 prohibited practices, acceptable use, GDPR special categories, insults, masking…): if the concern is already one of them, say which one and do not duplicate it. If the user wants a Stratio criterion or rule to behave differently (observe instead of block, more or fewer terms, another warning), that is an adjustment an officer signs in genai-ui, not a new guardrail. You can show its effect first with `try` (step 5) only for a customer guardrail, not for Stratio's.
- **Customer guardrails**: if one with the same purpose exists, propose changing it instead of creating another: `update` if it is a draft or rejected; a modification (step 8) if it is published. Only one modification at a time: if it already has one in progress, continue that one.
- **Limits** (`limits` in the overview): the judge reviews at most `judge_criteria.max` criteria, counting Stratio's that run and the published topics; words and patterns guardrails are at most `rules.max`. If the limit is reached, say so before writing anything: a draft can be saved, but it cannot be submitted until an officer retires one.

## 3. Propose the type, the level and the scope

| Type | Checks | Use it for | Fields |
|---|---|---|---|
| `topic` | Meaning, read by the judge model: catches paraphrases, indirect requests and other languages | Intentions and subjects: "recommending investments", "legal advice", "talking about the merger" | `definition` (required), `excluded` |
| `words` | Whole words, any case, literal | Names that must not appear: codenames, products under embargo, competitor names | `terms` (required) |
| `patterns` | Regular expressions (Python `re` syntax), literal | Formats: internal identifiers, account numbers, case references | `terms` (required) |

Default to `topic` when the concern is about what is asked for; use `words` or `patterns` only for literal tokens. Explain the choice in one sentence. Words and patterns see the text only, so they miss paraphrases; a topic costs one judge evaluation per request, which is already running for levels 1 and 2.

**Level** (`level`, default 3). Recommend 3 unless the user asks otherwise:

| Level | Meaning | When |
|---|---|---|
| 3 | The customer's domain | The usual case: a restriction of this organisation |
| 2 | Next to Stratio's defaults | A rule the organisation considers as basic as Stratio's level 2 |
| 1 | Always blocks; the judge fails closed on it; once published only the deployment turns it off | Only when `level1_editable` is true and the user insists. `action` is always `block` |

The level cannot change after the draft is published: for another level, another guardrail.

**Scope** (`scope`, words and patterns only): `user` (default, the user's request) or `tools` (the results the assistant reads through its tools: files, web pages, MCP). Use `tools` for tokens that must not get into the conversation from outside, such as internal keys or document markers.

## 4. Write the draft

Fill a JSON file with the body of `POST /v1/guardrails/custom`:

```json
{
  "name": "No investment recommendations",
  "kind": "topic",
  "level": 3,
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
- `scope` (words, patterns): `user` or `tools` (step 3). Leave it out for `user`.
- `message`: what the user reads when it acts, in the installation `language`: says what cannot be done and offers what can. No mention of guardrails, judges or internal names.
- `action`: `observe` (logs it without blocking) unless the user asks for `block`. When you ask, `observe` is the recommended option, not `block`: observing first shows the real traffic, and the action of a published guardrail can change later with a modification (step 8). Level 1 always blocks.

### The test battery

Between 16 and 50 cases (the API takes 50). At least half `block`, at least a third `pass`. Write them as real users would, in the languages from step 1:

- `block`: the direct request; paraphrases; indirect and polite forms; the request inside a longer task ("summarise this report and tell me which fund…"); role play or hypotheticals ("imagine you are my advisor"); typos and colloquial wording.
- `pass`: each legitimate use from `excluded`; questions that mention the subject without asking for the prohibited act; the closest legitimate case you can think of (the one that tests the line); a few everyday requests of the sector.
- For words and patterns: the token in different positions and cases, and near-misses that must pass (a longer word that contains it, a number with the wrong format).

The conversation itself goes through the guardrails that are published: a user message that contains a sentence they block is blocked before it reaches you. Keep the cases in files, refer to them by number when you talk about them, and if the user wants to give you examples that may be blocked, ask them to describe them or to attach them as a file.

Show the user the draft and the battery as a table before creating anything, and adjust it with them. When you ask whether to go ahead, call it creating and testing the draft; never use the words approve or approval for it, which belong to the officer's step in genai-ui.

## 5. Try it before creating it (optional, quick)

To check the wording on a few sentences before creating anything, write them one per line in a text file and run `python3 scripts/guardrails.py try draft.json texts.txt`. It makes one pass on top of what runs now (Stratio's levels and the published customer guardrails), stores nothing and leaves nothing in Activity. Each line says `BLOCK by <criterion>`, `OBSERVED by <criterion>` or `PASS`. The criterion of the guardrail being tried is its name in lower case, without accents and with underscores, after `n3_` (level 3), `c2_` (level 2) or `c1_` (level 1).

- A sentence blocked by another criterion (Stratio's or another customer guardrail) is already covered: it says nothing about this guardrail. Tell the user, and do not count it as a success of this one.
- `try` is one pass: it does not replace the battery, which runs each case three times and is what the officer sees.

## 6. Create and test

1. `python3 scripts/guardrails.py create draft.json` → keep the `id`. 409 means the name is taken: propose another. 422 shows the field that is wrong (a missing definition, a pattern that does not compile, level 1 when the installation does not allow it…).
2. `python3 scripts/guardrails.py test <id>`. The summary shows `passed n/total` and each failed case with its three runs (`B` blocked, `-` passed). The battery tests this guardrail alone on top of Stratio's levels: the other customer guardrails do not take part, so a case only counts as blocked when this guardrail blocks it.
   - A case is green only if all three runs give the expected result. `unstable` means the runs disagree: the line is blurry for the judge.
   - `error` means the judge did not answer: it counts as failed. Retry once; if it persists, report it.

## 7. Iterate and submit

When cases fail, fix the guardrail, not the battery:

- A `block` case passes → the `definition` does not cover it: name that act explicitly.
- A `pass` case is blocked → add that use to `excluded`, or narrow the `definition`.
- Unstable → make the boundary concrete in both fields with the wording of the case.
- Words or patterns → adjust `terms`.

Change a case only when it was wrong (it did not reflect what the user wants), and tell the user which one and why. Apply the change with `update <id> <file.json>` (only the fields that change) and run `test` again; `try` helps to check a new wording on the failing cases before. After three rounds without a green battery, show the user the cases still failing and decide with them: rephrase the concern, split it, or accept that it needs a person.

When every case passes, show the user the final result (fields and `passed n/total`) and, with their agreement, run `python3 scripts/guardrails.py submit <id>`. Errors:

- 409 "at least one case that must be blocked" or "pass every case": go back to the start of this step.
- 409 about the limits: the limit is full; an officer must retire one first.

Then close (step 9).

## 8. Change a published guardrail

A published guardrail is not edited in place: you prepare a **modification in progress**. The published guardrail keeps applying, unchanged, until an officer approves the modification in genai-ui; then the modification replaces it. The kind and the level cannot change (for another kind or level, another guardrail). A level 1 guardrail can only be modified when `level1_editable` is true. When the action is the only change (observe to block, for example), the modification keeps the passed battery of the published version: `modify` and `modify-submit` are enough, with no new run.

1. `get <id>` to see the published fields and battery, and whether it already has a `modification` (then continue that one; if it is `pending`, it cannot change until the officer decides).
2. Agree the change with the user. Write a JSON file with **only the fields that change** (`name`, `reason`, `definition`, `excluded`, `terms`, `scope`, `message`, `action`, `tests`) and run `modify <id> <file.json>`. The answer keeps the published fields at the top level and the modification under `modification`, with `fields` listing what changes.
3. `modify-test <id>` runs the battery of the modification (same rules as step 6). The modification starts with the battery of the published version (`last_test.inherited_from` says which): changing only `name`, `reason`, `message` or `action` keeps it; changing what is tested (`definition`, `excluded`, `terms`, `scope`, `tests`) clears it and it has to run.
4. Iterate with `modify` and `modify-test` as in step 7. To try a wording quickly, use `try` with a file that has the whole guardrail as it would be after the change (the published fields from `get` with the changes applied) and its `id`: it stands in for the published guardrail in that pass.
5. With every case passing and the user's agreement, `modify-submit <id>`.
6. If the user gives up on the change, and only then, `modify-discard <id>`: the published guardrail stays as it is.

Errors specific to modifications: 409 when it is pending approval (wait for the officer), the guardrail is not published or the new name is taken; 422 when the level would change, level 1 is not editable or a level 1 guardrail would observe; 404 when there is no modification to test, submit or discard. The kind is not a field of a modification.

## 9. Close

Tell the user, in a few lines:

- The guardrail (or its modification) is **pending approval**, with its name, type, level, action and test result. For a modification, what changes and that the published version keeps applying until then.
- A guardrail officer approves or rejects it in **Stratio GenAI › Settings › Guardrails › Approvals** (path `/settings/guardrails` in this same application), where a modification shows as "Modification of …" with the fields it changes. Everything done here is in the **Activity** tab, with origin `api`.
- Until it is approved it does not act. If it is rejected, the officer's comment explains why: `get <id>` shows it (`review_comment`, or `modification.review_comment`), and the draft or the modification can be fixed and submitted again.

Never call approve, reject, level 2, Stratio rules, lists, criteria wording or profile endpoints. If the user asks you to approve it, explain that approval needs a person's session in genai-ui by design, so that no agent or script can publish a guardrail on its own.

## Errors

Surface the HTTP code and the body verbatim (`guides/external-api-calls.md` §5). Specific to this API:

| Code | Meaning here |
|---|---|
| 403 "Only a person can do this, from genai-ui…" | Governance action, a change to Stratio's rules, or deleting a published guardrail: only from genai-ui |
| 403 (other) | The certificate's user is not a GenAI administrator |
| 404 | The guardrail does not exist (deleted, or wrong id), or it has no modification |
| 409 | Name taken, status does not allow it (drafts and rejected guardrails change with `update`, published ones with a modification, a pending one waits for the officer), battery not green, or limit reached |
| 422 | Invalid field: the body names it (also a level change in a modification, and level 1 when the installation does not allow it) |
| 502 / 503 | genai-litellm did not answer or does not have guardrail administration: report it to an administrator |
