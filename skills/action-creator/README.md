# action-creator

Creates a Stratio Action from a Cowork project: it asks the person what each endpoint does,
receives and returns, shows the prompts and schemas it wrote, and creates a draft on an
action harness, with the project's agent, skills, subagents, MCP servers and model unless
told otherwise. It also lists, edits and publishes actions.

GenAI UI installs it; a person adds it to the projects where they want it. It is a skill
and not an agent on purpose: an agent of its own would replace the project's, and the
action would copy that one instead.

## What it needs

- A project sandbox (`PROJECT_ID`, `GENAI_API_URL` and the pod's certificate).
- A GenAI administrator: genai-api refuses anyone else with a 403.

## Endpoints it calls

`GET /v1/projects/{id}`, `GET /v1/harness`, `GET|POST /v1/actions`, `GET|DELETE /v1/actions/{id}`,
`GET /v1/actions/{id}/versions`, `PATCH /v1/actions/versions/{id}` and
`POST /v1/actions/versions/{id}/publish`. The link it hands over is the action's
`public_url`; a genai-api without that field gets the action named instead.

## Tests

`scripts/test_action.py` (pytest, not shipped): `python -m pytest skills/action-creator`.

## MCPs, Python and system dependencies

None: standard library only.
