# guardrail-designer

Skill compartida que diseña un guardarraíl del cliente de Stratio GenAI desde una conversación y lo deja probado y pendiente de aprobación, o prepara la modificación de uno publicado. Es el acelerador de creación del módulo de guardarraíles: genai-api guarda y aplica los guardarraíles, genai-ui mantiene el editor y el gobierno (aprobación, encender y apagar guardarraíles, los de Stratio, perfil del dominio, aceptar los de LiteLLM, actividad), y esta skill ayuda a un administrador de GenAI a pasar de «el asistente no debe hacer X» a un borrador cuya batería de pruebas pasa contra el juez real.

## Qué hace

1. Comprueba el rol del usuario y cómo funciona la instalación (`GET /v1/guardrails`): modo, modelo juez y su salud, perfil del dominio, guardarraíles de LiteLLM. Un usuario sin el rol recibe 403 y la skill para; avisa si el modo no bloquea, si no hay juez (los temas no se pueden probar) o si el juez está fallando.
2. Pregunta qué evitar, por qué y qué usos legítimos deben seguir funcionando; puede leer el documento de política del cliente y enumerar sus prohibiciones.
3. Comprueba que la preocupación no está ya cubierta por los guardarraíles de Stratio (y si están encendidos en esta instalación, el enmascarado incluido), por uno de LiteLLM aceptado u otro guardarraíl del cliente, y que los límites de la instalación (criterios del juez, guardarraíles de palabras y patrones) admiten uno más.
4. Propone el tipo (`topic`, `words`, `patterns`) y, para palabras y patrones, si revisa la petición o los resultados de herramientas, si encaja partiendo de una plantilla de LiteLLM; escribe los campos y una batería de 16–50 casos (bloqueos y usos legítimos) y se los enseña al usuario.
5. Puede probar el guardarraíl con unas frases sin guardar nada (`/check`). Crea el borrador, ejecuta la batería contra el juez real (3 pasadas por caso), corrige el guardarraíl hasta que pasen todos los casos y lo envía con un comentario para la actividad.
6. Para cambiar un guardarraíl publicado (también su acción), prepara una modificación en curso (solo los campos que cambian), pasa su batería (si solo cambia la acción, conserva la de lo publicado) y la envía; el publicado sigue aplicando hasta que se aprueba.
7. Termina con el enlace a genai-ui (Configuración › Guardarraíles › Aprobaciones), donde lo aprueba una persona con rol de administrador.

Nunca aprueba, rechaza, enciende ni apaga guardarraíles, cambia los de Stratio ni el perfil, acepta los de LiteLLM ni borra un guardarraíl publicado: genai-api solo los acepta desde la sesión de una persona en genai-ui, así que desde el sandbox fallan con 403 aunque el usuario sea administrador. Todo lo que hace la skill aparece en la pestaña Actividad de genai-ui con origen `api`.

## Cuándo usarla

Cuando un administrador de GenAI quiere crear, diseñar, probar, revisar o cambiar un guardarraíl del cliente: un tema prohibido, una restricción de uso, palabras o formatos que no deben pasar por los asistentes.

No sirve para: aprobar guardarraíles, encenderlos o apagarlos, cambiar los criterios, reglas y listas de términos de Stratio, el perfil del dominio o los guardarraíles de LiteLLM (genai-ui); ni para los guardarraíles en ejecución (LiteLLM).

## Guías compartidas

Ninguna. `scripts/guardrails.py` se autentica por su cuenta, como la skill `artifacts`, así que el agente nunca maneja credenciales.

## MCPs

Ninguno. La skill habla con `genai-api` por HTTPS con mTLS.

## Scripts

- `scripts/guardrails.py` — CLI sobre `/v1/guardrails` (`overview`, `get`, `templates`, `template`, `try`, `create`, `update`, `test`, `submit`, `delete`, `modify`, `modify-test`, `modify-submit`, `modify-discard`). Solo biblioteca estándar de Python. Imprime la situación del guardarraíl en líneas `campo: valor` y `HTTP <código>`; solo `get` imprime el guardarraíl entero en JSON. `overview`, `templates` y `template` imprimen un resumen (los términos de una plantilla van al fichero del borrador, no a la salida), y `try` y las baterías, sus resultados. Lo que imprime son hechos, nunca órdenes ni las frases de la batería: la plataforma revisa lo que lee el asistente y retira lo que le da órdenes.
- `scripts/test_guardrails.py` — pruebas unitarias del CLI con la capa HTTP simulada (`python3 -m pytest scripts/`).

## Requisitos

- Un sandbox de Cowork: `GENAI_API_URL` y la identidad del usuario dueño del proyecto, que el script carga por su cuenta.
- genai-api con guardarraíles del cliente (`/v1/guardrails`, con `/check`, modificaciones, plantillas y los guardarraíles de LiteLLM) y genai-litellm con los guardarraíles de Stratio (sin niveles; `GENAI_LITELLM_GUARDRAILS_LOCKED` pone candado a lo que solo se puede endurecer).
- El rol de administrador de GenAI para el usuario y, para los guardarraíles de tema, el modelo juez (`Judge model` de genai-litellm en CCT).
- Para leer un documento de política, una capacidad de lectura de documentos en el agente (por ejemplo una skill lectora de PDF o DOCX). Sin ella, el usuario puede pegar el texto relevante.
