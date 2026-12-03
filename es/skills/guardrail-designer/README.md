# guardrail-designer

Skill compartida que diseña un guardarraíl del cliente (nivel 3) de Stratio GenAI desde una conversación y lo deja probado y pendiente de aprobación. Es el acelerador de creación del módulo de guardarraíles: genai-api guarda y aplica los guardarraíles, genai-ui mantiene el editor y el gobierno (aprobación, ajustes del nivel 2, perfil del dominio, actividad), y esta skill ayuda a un administrador de GenAI a pasar de «el asistente no debe hacer X» a un borrador cuya batería de pruebas pasa contra el juez real.

## Qué hace

1. Comprueba el rol del usuario y el juez (`GET /v1/guardrails`): un usuario que no es administrador de GenAI recibe 403 y la skill para.
2. Pregunta qué evitar, por qué y qué usos legítimos deben seguir funcionando; puede leer el documento de política del cliente y enumerar sus prohibiciones.
3. Comprueba que la preocupación no está ya cubierta por el nivel 1, el nivel 2 u otro guardarraíl del cliente, y que los límites (10 temas, 20 palabras o patrones publicados) admiten uno más.
4. Propone el tipo (`topic`, `words`, `patterns`), escribe los campos y una batería de 16–50 casos (bloqueos y usos legítimos) y se los enseña al usuario.
5. Crea el borrador, ejecuta la batería contra el juez real (3 pasadas por caso), corrige el guardarraíl hasta que pasen todos los casos y lo envía.
6. Termina con el enlace a genai-ui (Configuración › Guardarraíles › Aprobaciones), donde lo aprueba un responsable de guardarraíles.

Nunca aprueba, rechaza, ajusta el nivel 2 ni cambia el perfil: genai-api solo los acepta desde la sesión de una persona en genai-ui, así que desde el sandbox fallan con 403 aunque el certificado sea de un administrador. Todo lo que hace la skill aparece en la pestaña Actividad de genai-ui con origen `api`.

## Cuándo usarla

Cuando un administrador de GenAI quiere crear, diseñar, probar o revisar un guardarraíl del cliente: un tema prohibido, una restricción de uso, palabras o formatos que no deben pasar por los asistentes.

No sirve para: aprobar guardarraíles, ajustar los criterios de nivel 1 y 2 de Stratio o el perfil del dominio (genai-ui); ni para los guardarraíles en ejecución (LiteLLM).

## Guías compartidas

- `external-api-calls.md` — declarada en `guides`: variables de entorno, comprobación previa y tabla de errores de las llamadas a `genai-api` con el certificado del sandbox.

## MCPs

Ninguno. La skill habla con `genai-api` por HTTPS con mTLS.

## Scripts

- `scripts/guardrails.py` — CLI sobre `/v1/guardrails` (`overview`, `get`, `create`, `update`, `test`, `submit`, `delete`). Solo biblioteca estándar de Python. Imprime el cuerpo JSON y `HTTP <código>`; `overview` y `test` añaden un resumen corto.
- `scripts/test_guardrails.py` — pruebas unitarias del CLI con la capa HTTP simulada (`python3 -m pytest scripts/`).

## Requisitos

- `GENAI_API_URL` y el certificado del sandbox (`USER_CERT_PATH`, `USER_KEY_PATH`, `CA_CERT_PATH`).
- genai-api con guardarraíles del cliente (`/v1/guardrails`) y genai-litellm con los guardarraíles de tres niveles.
- El rol de administrador de GenAI para el usuario y el modelo juez configurado.
- Para leer un documento de política, una capacidad de lectura de documentos en el agente (por ejemplo una skill lectora de PDF o DOCX). Sin ella, el usuario puede pegar el texto relevante.
