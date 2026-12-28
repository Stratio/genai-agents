# action-creator

Crea una Action de Stratio desde un proyecto de Cowork: pregunta a la persona qué hace, qué
recibe y qué devuelve cada endpoint, enseña los prompts y schemas que ha redactado y crea un
borrador en un harness de actions, con el agente, las skills, los subagentes, los servidores
MCP y el modelo del proyecto salvo que se diga lo contrario. También lista, edita y publica
actions.

GenAI UI la instala; cada persona la añade a los proyectos donde la quiera. Es una skill y
no un agente a propósito: un agente propio sustituiría al del proyecto y la action copiaría
ese en su lugar.

## Qué necesita

- Un sandbox de proyecto (`PROJECT_ID`, `GENAI_API_URL` y el certificado del pod).
- Un administrador de GenAI: genai-api rechaza a cualquier otro con un 403.

## Endpoints que llama

`GET /v1/projects/{id}`, `GET /v1/harness`, `GET|POST /v1/actions`, `GET|DELETE /v1/actions/{id}`,
`GET /v1/actions/{id}/versions`, `PATCH /v1/actions/versions/{id}` y
`POST /v1/actions/versions/{id}/publish`. El enlace que entrega es el `public_url` de la
action; con un genai-api sin ese campo, se nombra la action.

## Tests

`scripts/test_action.py` (pytest, no se empaqueta): `python -m pytest skills/action-creator`.

## MCPs, dependencias de Python y de sistema

Ninguna: solo la librería estándar.
