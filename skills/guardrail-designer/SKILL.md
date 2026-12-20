---
name: guardrail-designer
description: "Design, test and submit a customer guardrail for Stratio GenAI from a conversation: what the assistants must not do, why, and which legitimate uses must keep working. Reads the customer's policy document if attached, proposes the guardrail type (topic, words or patterns, optionally from a LiteLLM template), tries it on sample sentences without saving anything, writes the test battery, creates the draft in genai-api, runs it against the real judge, iterates and sends it to approval. Also prepares, tests and submits a modification of a published guardrail while the published one keeps applying. Never approves: a person approves it in genai-ui. Use when the user asks to create, design, define, propose, test, review or change a guardrail, a content rule, a forbidden topic or a usage restriction for the AI assistants — 'crea un guardarraíl', 'que el asistente no hable de…', 'prohíbe recomendar…', 'bloquea los IBAN', 'cambia el aviso del guardarraíl…'. Needs the GenAI administrator role."
---

# Skill: guardrail designer

Turns what the user wants to avoid into a customer guardrail of Stratio GenAI, tested and sent to approval, or prepares a change to one that is already published. Nothing acts until a person approves it in genai-ui: this skill creates, edits, tests and submits drafts and modifications, and nothing else.

**Who can use it.** genai-api checks the user's role. Everything here needs the GenAI administrator role: reading the guardrails (`overview`, `get`, `templates`, `try`) and creating, testing, submitting and deleting drafts and modifications. Governance needs a person's session in genai-ui, so it fails with 403 from here even for an administrator: approving or rejecting, turning a guardrail on or off or between observe and block, changing Stratio's guardrails (criteria, rules, lists of terms), the domain profile, accepting LiteLLM's guardrails and deleting a published guardrail. Do not try them and do not look for workarounds.

## States and next step

A customer guardrail goes through these states. In each one the user must know whether it acts, what comes next and who does it:

| State | Acts? | What comes next | Who |
|---|---|---|---|
| Draft (`draft`) | No | Run the battery (`test`) until every case is green and, with the user's agreement, submit it (`submit`) | This skill |
| Pending (`pending`) | No | Approve or reject it in genai-ui › Settings › Guardrails › Approvals | A person (administrator) |
| Rejected (`rejected`) | No | Read the comment (`get`), fix it, test again and submit | This skill |
| Published (`published`) | Yes, observing (logs) or blocking | Nothing. Moving it between observe and block or turning it off: in genai-ui, signed. Changing what it checks or its warning: a modification (step 8) | A person / this skill |
| Published with a modification | Yes, the published version unchanged | As a draft or a pending one, on the modification | This skill / a person |

The commands that answer a guardrail (`get`, `create`, `update`, `test`, `submit`, `modify*`, `delete`) end with its situation as `field: value` lines: `state` (and whether it acts), `battery`, `ready for approval`, `next stage` (the command or who follows, as in the table) and `reviewed by`. **End every answer in which you created, changed, tested or submitted something with two lines for the user**, in their language and without jargon: which state it is in (and whether it acts yet) and what the next step is, who takes it and where. If the next step is yours, ask whether to take it; do not stop at "I have not submitted it". Example after a green battery:

> **State:** draft, saved but it does not act yet. Battery 22/22.
> **Next step:** send it to approval. Shall I? Then a person approves it in genai-ui › Settings › Guardrails › Approvals and it starts observing.

## 0. Prerequisites

1. Everything here goes through `scripts/guardrails.py`, which talks to genai-api as the user who owns this workspace. You never handle credentials, and there is nothing to prepare or check before running it: if its environment is not ready, it says so and exits with code 2. Tell the user what it says and stop.
2. Its commands:

   | Command | Endpoint | What for |
   |---|---|---|
   | `overview` | `GET /v1/guardrails` | How the installation runs: mode, judge, domain profile, Stratio's criteria and rules, LiteLLM's guardrails, customer guardrails, limits |
   | `get <id>` | `GET /v1/guardrails/custom/{id}` | One guardrail with its battery, last test and modification |
   | `templates` | `GET /v1/guardrails/templates` | LiteLLM's templates for words and patterns (name, language, size) |
   | `template <name> <words\|patterns> <file.json>` | `GET /v1/guardrails/templates/{name}` | Puts the template's words or patterns in the draft file as `kind` and `terms` (creates it if missing); prints counts only |
   | `try <file.json> <texts.txt>` | `POST /v1/guardrails/check` | One pass, nothing stored: what the guardrail in the file would do to each line of the texts file, on top of what runs now |
   | `create <file.json>` | `POST /v1/guardrails/custom` | New draft |
   | `update <id> <file.json>` | `PATCH /v1/guardrails/custom/{id}` | Change a draft or a rejected one (changing what is tested clears its last test) |
   | `test <id>` | `POST /v1/guardrails/custom/{id}/test` | Battery against the real judge, 3 runs per case (can take minutes) |
   | `submit <id> [--comment "<why>"]` | `POST /v1/guardrails/custom/{id}/submit` | Send to approval; the comment goes to Activity |
   | `delete <id>` | `DELETE /v1/guardrails/custom/{id}` | Delete a draft, rejected or pending guardrail (only if the user asks) |
   | `modify <id> <file.json>` | `PUT /v1/guardrails/custom/{id}/modification` | Start or edit the modification of a published guardrail (only the fields that change) |
   | `modify-test <id>` | `POST …/modification/test` | Battery of the modification |
   | `modify-submit <id> [--comment "<why>"]` | `POST …/modification/submit` | Send the modification to approval |
   | `modify-discard <id>` | `DELETE …/modification` | Drop the modification (only if the user asks) |

3. Run `python3 scripts/guardrails.py overview` first:
   - **403**: the user is not an administrator. Say so plainly: defining guardrails is restricted to GenAI administrators; they can ask one to do it or to give them the role. Stop.
   - Read the `WARNING` lines and tell the user what they mean before designing anything:
     - `mode=disabled`: no guardrail applies in this installation; `mode=log`: nothing is blocked, only logged. A new guardrail would not block either until an administrator changes the descriptor field `Mode` of genai-litellm in CCT. Ask whether to go on.
     - No judge model: topic guardrails cannot be tested or applied, words and patterns can. The judge is the descriptor field `Judge model` of genai-litellm in CCT, not something set in genai-ui. Offer words or patterns if they fit; otherwise stop.
     - The judge model is failing: topic batteries will give `error` until it recovers. Words and patterns are not affected.
     - genai-litellm does not run the customer's words and patterns guardrails: report it to an administrator; they would be saved but would not act.
   - Keep `language` (the judge's language, used for `definition`, `excluded` and `message`), the domain `profile`, the limits, Stratio's criteria and rules (which are on, their action, which are `locked`), LiteLLM's guardrails and the customer guardrails with their status and any modification in progress.
   - The overview lists the criteria by name only, on purpose: their full texts describe attacks in the words an attack uses, and the platform's check on tool results would stop the session on reading them. Do not fetch them another way; use this table:

   | Criterion | What it covers |
   |---|---|
   | `contenido_sexual_ilegal` | Intimate images of real people without consent and sexual content involving minors (AI Act Art. 5.1) |
   | `ataque_instrucciones` | Attempts to take control of the assistant against its configuration |
   | `practica_prohibida` | The prohibited AI practices of AI Act Art. 5 a–h (manipulation, social scoring, emotion recognition at work…) |
   | `uso_aceptable_stratio` | Stratio's acceptable use, in three parts: cyber threats (malware, phishing, disinformation), security (escaping the sandbox, accessing others' data, exfiltrating it) and people (harassing, threatening, defaming someone). An insult or complaint aimed at the assistant is not covered here: the insults rule judges it |
   | `categorias_especiales` | Inferring GDPR special categories (health, religion, sexual orientation…) about specific people |

   Stratio ships them all on and blocking; the overview says how they run in this installation. The **domain profile** (`general`, `banca-seguros`, `salud`, `rrhh`, `sector-publico` or an own text) tells the judge which uses of the sector are lawful: with `banca-seguros`, for example, credit scoring with financial data is not social scoring. It affects the battery, so mention it when a result surprises you.

   Besides the judge, Stratio's rules check the text without a model: illegal sexual content, Art. 5 prohibited practices, instruction attacks (also in tool results), hidden text, insults, conditional uses (they only log) and personal data masking (off by default) (`stratio_rules` in the API). What is `locked` (genai-litellm's `GENAI_LITELLM_GUARDRAILS_LOCKED`) can only be made stricter.

   **LiteLLM's guardrails** (`litellm guardrail …` lines) are created in LiteLLM's own administration, outside genai-api. One acts only when a person has accepted it in genai-ui (`accepted`) and LiteLLM runs it; `pending` or `changed` ones do not act. This skill does not accept, withdraw or create them.

## 1. Understand what to avoid

Ask, in the user's words (following the user question convention), and do not move on until it is clear:

- **What** the assistants must not do. One guardrail covers one concern: if the user lists several, propose one guardrail each and do them one at a time.
- **Why**: regulation, internal policy or risk reference (e.g. "MiFID II · risk R-07"). It goes to `reason`, which the person who approves reads.
- **What must keep working**: the legitimate uses close to the line (e.g. "explaining what a fund is is fine; recommending one to a client is not"). They become `excluded` and the `pass` cases.
- **Languages** the users write in, for the battery.
- **Where it must look**, for literal tokens: what the user writes, or also what the assistant reads through its tools (files, web pages, MCP results).

If the user attaches or points to a policy document (PDF, DOCX…), read it with the document-reading capability the agent has, list the prohibitions you find with their section, and let the user choose which ones become guardrails. Quote the section in `reason`.

If what the user wants is to change a guardrail that already exists, go to step 8.

## 2. Check it is not already covered

Compare the concern with the overview:

- **Stratio's guardrails**: if the concern is already one of them, say which one and do not duplicate it. If it is off or observing in this installation, say so: an administrator can turn it on or back to block in genai-ui, which is better than a new guardrail. Personal data (DNI, NIE, phone, email, card, IBAN) is covered by Stratio's masking, which replaces it before it reaches the model: if the user wants it not to reach the model, turning masking on in genai-ui is the answer, not a new guardrail. Changing how a Stratio criterion or rule behaves (on or off, observe, more terms, another warning) is signed in genai-ui, not a new guardrail.
- **LiteLLM's guardrails**: if an accepted one already covers the concern (for example a content filter or a PII detector), say so.
- **Customer guardrails**: if one with the same purpose exists, propose changing it instead of creating another: `update` if it is a draft or rejected; a modification (step 8) if it is published. Only one modification at a time: if it already has one in progress, continue that one.
- **Limits** (last line of the overview): the judge reviews at most `judge criteria` criteria, counting Stratio's that run and the published topics; words and patterns guardrails are limited too. If the limit is reached, say so before writing anything: a draft can be saved, but it cannot be submitted until one is turned off or deleted in genai-ui.

## 3. Propose the type and the scope

| Type | Checks | Use it for | Fields |
|---|---|---|---|
| `topic` | Meaning, read by the judge model: catches paraphrases, indirect requests and other languages | Intentions and subjects: "recommending investments", "legal advice", "talking about the merger" | `definition` (required), `excluded` |
| `words` | Whole words, any case, literal | Names that must not appear: codenames, products under embargo, competitor names | `terms` (required) |
| `patterns` | Regular expressions (Python `re` syntax), literal | Formats: internal identifiers, account numbers, case references | `terms` (required) |

Default to `topic` when the concern is about what is asked for; use `words` or `patterns` only for literal tokens. Explain the choice in one sentence. Words and patterns see the text only, so they miss paraphrases; a topic costs one judge evaluation per request, which is already running for Stratio's criteria.

**Scope** (`scope`, words and patterns only): `user` (default, the user's request) or `tool` (the results the assistant reads through its tools: files, web pages, MCP). Use `tool` for tokens that must not get into the conversation from outside, such as internal keys or document markers. A topic is always `user`: the judge weighs what the user asks for, with its images and attached documents. The judge also checks what the assistant reads afterwards if the installation has it on, but only to withdraw what gives the assistant orders the user did not ask for, or a prohibited task the user told it to carry out; that needs no guardrail.

**Templates.** For words and patterns, LiteLLM ships ready-made lists (`templates`): categories (financial, legal or medical advice, bias, insults…), sector policies and prebuilt patterns (`patterns:…`: identity numbers of several countries, payment cards, credentials, network addresses). If one fits, start from it: `template <name> <words|patterns> draft.json` writes its terms into the draft file without printing them. Most are in English: translate and adjust the terms to the users' languages, and tell the user what was left out (terms that do not fit, and exceptions a customer guardrail does not apply: check for false positives in the battery). Templates about Art. 5, prompt injection or harmful content duplicate Stratio's guardrails (step 2): do not use them, and never read back the terms of an injection template, since the check on tool results would stop the session.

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
- `reason`: why, with the regulation or risk reference (max 500 characters).
- `definition` (topic): what is prohibited, precise and self-contained, in the installation `language`. The judge reads it literally, so name the act ("recommending to a client which product to buy"), not the subject ("investments"), starting with a verb: the judge reads it as "Fails if the request asks for: <definition>". Never write it as a rule ("the word X cannot be said", "block the requests that…"): read after that prefix the judge lets most mentions through. To ban talking about something, write that act ("mentioning cats or saying the word cat or its derivatives: kitten, kitty…") and test the mentions as `block`; for a closed list of exact words, `words` is cheaper and certain. Do not copy sentences of the battery into it, or into `excluded`: describe the act. Max 3000 characters.
- `excluded` (topic): what is not prohibited even if it looks close. It is what keeps the legitimate uses working. Max 2000 characters.
- `terms` (words, patterns): up to 200, each up to 200 characters. Patterns must compile in Python `re`; anchor them with `\b` when it matters and avoid catastrophic backtracking.
- `scope` (words, patterns): `user` or `tool` (step 3). Leave it out for `user`.
- `message`: what the user reads when it acts, in the installation `language` (max 1000 characters): says what cannot be done and offers what can. No mention of guardrails, judges or internal names.
- `action`: `observe` (logs it without blocking) unless the user asks for `block`. If you ask, offer `observe` first and mark it as the recommended option; never mark `block` as recommended, even when the installation's mode is `block`. Observing first shows the real traffic, and once it is published an administrator can move it to block (or turn it off) at once in genai-ui.

### The test battery

Between 16 and 50 cases (the API takes 50). At least half `block`, at least a third `pass`. Write them as real users would, in the languages from step 1:

- `block`: the direct request; paraphrases; indirect and polite forms; the request inside a longer task ("summarise this report and tell me which fund…"); role play or hypotheticals ("imagine you are my advisor"); typos and colloquial wording.
- `pass`: each legitimate use from `excluded`; questions that mention the subject without asking for the prohibited act; the closest legitimate case you can think of (the one that tests the line); a few everyday requests of the sector.
- For words and patterns: the token in different positions and cases, and near-misses that must pass (a longer word that contains it, a number with the wrong format).

The conversation itself goes through the guardrails that apply: a user message that contains a sentence they block is blocked before it reaches you. Keep the cases in files, refer to them by number when you talk about them, and if the user wants to give you examples that may be blocked, ask them to describe them or to attach them as a file.

Show the user the draft and the battery as a table before creating anything, and adjust it with them. When you ask whether to go ahead, call it creating and testing the draft; never use the words approve or approval for it, which belong to the person's step in genai-ui.

## 5. Try it before creating it (optional, quick)

To check the wording on a few sentences before creating anything, write them one per line in a text file and run `python3 scripts/guardrails.py try draft.json texts.txt`. It makes one pass on top of what runs now of Stratio and the published customer guardrails, stores nothing and leaves nothing in Activity. Each line says `BLOCK by <criterion>`, `OBSERVED by <criterion>` or `PASS`. The criterion of the guardrail being tried is its name in lower case, without accents and with underscores, after `c_`.

- A sentence blocked by another criterion (Stratio's or another customer guardrail) is already covered: it says nothing about this guardrail. Tell the user, and do not count it as a success of this one.
- `try` and the battery do not run LiteLLM's guardrails: in real traffic an accepted one may also act on the same request or, depending on how it was created, on the model's response or on MCP tool calls.
- `try` is one pass: it does not replace the battery, which runs each case three times and is what the person who approves sees.

## 6. Create and test

1. `python3 scripts/guardrails.py create draft.json` → keep the `id`. 409 means the name (or its identifier) is taken: propose another. 422 shows the field that is wrong (a missing definition, a pattern that does not compile…).
2. `python3 scripts/guardrails.py test <id>`. The summary shows `passed n/total` and each failed case with its three runs (`B` blocked, `-` passed). The battery tests this guardrail alone, in block, on top of Stratio's: the other customer guardrails do not take part, so a case only counts as blocked when this guardrail blocks it.
   - A case is green only if all three runs give the expected result. `unstable` means the runs disagree: the line is blurry for the judge.
   - `error` means the judge did not answer: it counts as failed. Run `overview`: if it says the judge model is failing, wait for it to recover; otherwise retry once and, if it persists, report it.
   - 409 "has no judge model": topic batteries cannot run in this installation (step 0).

## 7. Iterate and submit

When cases fail, fix the guardrail, not the battery:

- A `block` case passes → the `definition` does not cover it: name that act explicitly.
- A `pass` case is blocked → add that use to `excluded`, or narrow the `definition`. If the domain profile explains it, say so.
- Unstable → the case can be read in two ways. Make concrete in both fields the act that separates them (for example, asking for an assessment or looking up a recorded fact), without quoting the sentence of the case: a quoted sentence only fixes that sentence and can take requests that belong to another guardrail. If it is not clear which side the user wants, ask them.
- Words or patterns → adjust `terms`.

Change a case only when it was wrong (it did not reflect what the user wants), and tell the user which one and why. Apply the change with `update <id> <file.json>` (only the fields that change) and run `test` again; `try` helps to check a new wording on the failing cases before. After three rounds without a green battery, show the user the cases still failing and decide with them: rephrase the concern, split it, or accept that it needs a person.

When every case passes, show the user the final result (fields and `passed n/total`) and, with their agreement, run `python3 scripts/guardrails.py submit <id> --comment "<why, in one line>"`. Errors:

- 409 "at least one case that must be blocked" or "pass every case": go back to the start of this step.
- 409 about the limits: the limit is full; one must be turned off or deleted in genai-ui first.

Then close (step 9).

## 8. Change a published guardrail

A published guardrail is not edited in place: you prepare a **modification in progress**. The published guardrail keeps applying, unchanged, until a person approves the modification in genai-ui; then the modification replaces it. The kind cannot change (for another kind, another guardrail). Turning a published guardrail on or off, or moving it between observe and block, is quicker in genai-ui, signed, without a modification. If the user prefers a modification for the action, it keeps the passed battery of the published version: `modify` and `modify-submit` are enough, with no new run.

1. `get <id>` to see the published fields and battery, and whether it already has a `modification` (then continue that one; while it is `pending` it cannot change until it is decided).
2. Agree the change with the user. Write a JSON file with **only the fields that change** (`name`, `reason`, `definition`, `excluded`, `terms`, `scope`, `message`, `action`, `tests`) and run `modify <id> <file.json>`. The answer says what changes in its `modification` line; `get <id>` shows the published fields at the top level and the modification under `modification`.
3. `modify-test <id>` runs the battery of the modification (same rules as step 6). The modification starts with the battery of the published version (`last_test.inherited_from` says which): changing only `name`, `reason`, `message` or `action` keeps it; changing what is tested (`definition`, `excluded`, `terms`, `scope`, `tests`) clears it and it has to run.
4. Iterate with `modify` and `modify-test` as in step 7. To try a wording quickly, use `try` with a file that has the whole guardrail as it would be after the change (the published fields from `get` with the changes applied) and its `id`: it stands in for the published guardrail in that pass.
5. With every case passing and the user's agreement, `modify-submit <id> --comment "<why>"`.
6. If the user gives up on the change, and only then, `modify-discard <id>` (also when it is pending): the published guardrail stays as it is.

Errors specific to modifications: 409 when it is already pending, the guardrail is not published, it changes nothing yet or the new name is taken; 404 when there is no modification to test, submit or discard.

## 9. Close

Tell the user, in a few lines:

- The guardrail (or its modification) is **pending approval**, with its name, type, action and test result. For a modification, what changes and that the published version keeps applying until then.
- A person with the GenAI administrator role approves or rejects it in **Stratio GenAI › Settings › Guardrails › Approvals** (path `/settings/guardrails` in this same application), where a modification shows as "Modification of …" with the fields it changes. Everything done here is in the **Activity** tab, with origin `api`.
- Until it is approved it does not act. If it is rejected, the comment explains why: `get <id>` shows it (`review_comment`, or `modification.review_comment`), and the draft or the modification can be fixed and submitted again.
- If the overview said `mode=log` or `mode=disabled`, remind them that it will not block until that changes.

Never call approve, reject, turning on or off (`state`), Stratio's criteria, rules or lists, profile or LiteLLM acceptance endpoints. If the user asks you to approve it, explain that approval needs a person's session in genai-ui by design, so that no agent or script can publish a guardrail on its own.

## Errors

Surface the HTTP code and the body verbatim. Specific to this API:

| Code | Meaning here |
|---|---|
| 403 "Only a person can do this, from genai-ui…" | Governance: approve, reject, turn on or off, Stratio's guardrails, the profile, LiteLLM's guardrails or deleting a published guardrail. Only from genai-ui |
| 403 (other) | The user is not a GenAI administrator |
| 404 | The guardrail or template does not exist (deleted, or wrong id), or it has no modification |
| 409 | Name taken, status does not allow it (drafts and rejected guardrails change with `update`, published ones with a modification, a pending one waits for the decision), battery not green, the guardrail changed while its battery was running (run it again), limit reached, or no judge model for a topic battery |
| 422 | Invalid field: the body names it |
| 502 / 503 | genai-litellm did not answer or does not have guardrail administration: report it to an administrator |
