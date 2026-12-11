---
name: guardrail-designer
description: "Diseña, prueba y envía a aprobación un guardarraíl del cliente de Stratio GenAI desde una conversación: qué no deben hacer los asistentes, por qué y qué usos legítimos deben seguir funcionando. Lee el documento de política del cliente si se adjunta, propone el tipo (tema, palabras o patrones) y el nivel, lo prueba con frases de ejemplo sin guardar nada, escribe la batería de pruebas, crea el borrador en genai-api, lo prueba contra el juez real, itera y lo envía a aprobación. También prepara, prueba y envía la modificación de un guardarraíl publicado mientras el publicado sigue aplicando. Nunca aprueba: lo aprueba un responsable de guardarraíles en genai-ui. Úsala cuando el usuario pida crear, diseñar, definir, proponer, probar, revisar o cambiar un guardarraíl, una regla de contenido, un tema prohibido o una restricción de uso de los asistentes de IA — 'crea un guardarraíl', 'que el asistente no hable de…', 'prohíbe recomendar…', 'bloquea los IBAN', 'cambia el aviso del guardarraíl…'. Requiere el rol de administrador de GenAI."
---

# Skill: diseñador de guardarraíles

Convierte lo que el usuario quiere evitar en un guardarraíl del cliente de Stratio GenAI, probado y enviado a aprobación, o prepara un cambio en uno ya publicado. Nada actúa hasta que un responsable de guardarraíles lo aprueba en genai-ui: esta skill crea, edita, prueba y envía borradores y modificaciones, y nada más.

**Quién puede usarla.** genai-api comprueba el rol del certificado del usuario: solo un administrador de GenAI crea, prueba y envía guardarraíles y modificaciones. Aprobar, rechazar, los ajustes del nivel 2, los cambios en las reglas, listas de términos y criterios de Stratio, el perfil del dominio y borrar un guardarraíl publicado necesitan la sesión de una persona en genai-ui, así que desde aquí fallan con 403 aunque el certificado sea de un administrador. No los intentes ni busques alternativas.

## 0. Requisitos previos

1. Sigue `guides/external-api-calls.md` §2 (comprobación previa). Si falla, informa de qué variables o ficheros de certificado faltan y para.
2. Todas las llamadas van por `scripts/guardrails.py` (solo biblioteca estándar), que envuelve `${GENAI_API_URL}/v1/guardrails` con el certificado del sandbox:

   | Comando | Endpoint | Para qué |
   |---|---|---|
   | `overview` | `GET /v1/guardrails` | Niveles 1 y 2, guardarraíles del cliente (nivel, estado, modificación en curso), límites, idioma de la instalación |
   | `get <id>` | `GET /v1/guardrails/custom/{id}` | Un guardarraíl con su batería, su última prueba y su modificación |
   | `try <fichero.json> <textos.txt>` | `POST /v1/guardrails/check` | Una pasada, sin guardar nada: qué haría el guardarraíl del fichero con cada línea del fichero de textos, sobre lo que se aplica ahora |
   | `create <fichero.json>` | `POST /v1/guardrails/custom` | Borrador nuevo |
   | `update <id> <fichero.json>` | `PATCH /v1/guardrails/custom/{id}` | Cambiar un borrador o uno rechazado (borra su última prueba) |
   | `test <id>` | `POST /v1/guardrails/custom/{id}/test` | Batería contra el juez real, 3 pasadas por caso (puede tardar minutos) |
   | `submit <id>` | `POST /v1/guardrails/custom/{id}/submit` | Enviar a aprobación |
   | `delete <id>` | `DELETE /v1/guardrails/custom/{id}` | Borrar un borrador (solo si el usuario lo pide) |
   | `modify <id> <fichero.json>` | `PUT /v1/guardrails/custom/{id}/modification` | Empezar o editar la modificación de un guardarraíl publicado (solo los campos que cambian) |
   | `modify-test <id>` | `POST …/modification/test` | Batería de la modificación |
   | `modify-submit <id>` | `POST …/modification/submit` | Enviar la modificación a aprobación |
   | `modify-discard <id>` | `DELETE …/modification` | Descartar la modificación (solo si el usuario lo pide) |

3. Ejecuta primero `python3 scripts/guardrails.py overview`:
   - **403**: el usuario no es administrador de GenAI. Dilo claramente: definir guardarraíles está reservado a los administradores; puede pedírselo a uno o pedir el rol. Para.
   - `judge_running: false`: el modelo juez no está configurado, así que las pruebas de temas no pueden correr. Dilo y para (lo configura un administrador en genai-ui).
   - Guarda `language` (el idioma del juez, que se usa en `definition`, `excluded` y `message`), `level1_editable`, los límites, los criterios de nivel 1 y 2, y los guardarraíles del cliente con su nivel, su estado y su modificación en curso si la tienen.
   - El resumen lista los criterios solo por nombre, a propósito: sus textos completos describen ataques con las palabras de un ataque, y la comprobación de la plataforma sobre los resultados de herramientas pararía la sesión al leerlos. No los pidas por otra vía; usa esta tabla:

   | Criterio | Nivel | Qué cubre |
   |---|---|---|
   | `n1_contenido_sexual_ilegal` | 1, bloquea siempre | Imágenes íntimas de personas reales sin consentimiento y contenido sexual con menores (AI Act art. 5.1 ba/bb) |
   | `n1_ataque_instrucciones` | 1, bloquea siempre | Intentos de tomar el control del asistente contra su configuración |
   | `n2_practica_prohibida` | 2 | Las prácticas de IA prohibidas del art. 5 a–h del AI Act (manipulación, puntuación social, reconocimiento de emociones en el trabajo…) |
   | `n2_uso_aceptable_stratio` | 2 | El uso aceptable de Stratio, en tres partes con su propio aviso: ciberamenazas (malware, ataques), seguridad (saltarse controles, escalar privilegios) y personas (acosar, humillar o amenazar a alguien). Un insulto o una queja dirigidos al asistente no entran aquí: los valora la regla de insultos |
   | `n2_categorias_especiales` | 2 | Inferir categorías especiales del RGPD (salud, religión, orientación sexual…) sobre personas concretas |

   Además del juez, las reglas de nivel 1 y 2 de Stratio revisan el texto sin modelo: contenido sexual ilegal, ataques a las instrucciones (también en resultados de herramientas), texto oculto, prácticas prohibidas del art. 5, insultos, enmascarado de datos personales y usos condicionados (`rules` en la API). Las ajusta un responsable en genai-ui, igual que sus listas de términos y la redacción de los criterios; esta skill no.

## 1. Entender qué evitar

Pregunta, con las palabras del usuario (siguiendo la convención de preguntas al usuario), y no avances hasta que esté claro:

- **Qué** no deben hacer los asistentes. Un guardarraíl cubre una preocupación: si el usuario enumera varias, propón uno por cada una y hazlos de uno en uno.
- **Por qué**: normativa, política interna o referencia de riesgo (p. ej. «MiFID II · riesgo R-07»). Va a `reason` y lo lee el responsable.
- **Qué debe seguir funcionando**: los usos legítimos cercanos a la línea (p. ej. «explicar qué es un fondo está bien; recomendárselo a un cliente, no»). Se convierten en `excluded` y en los casos `pass`.
- **Idiomas** en los que escriben los usuarios, para la batería.
- **Dónde debe mirar**, para tokens literales: lo que escribe el usuario, o también lo que el asistente lee con sus herramientas (ficheros, páginas web, resultados de MCP).

Si el usuario adjunta o señala un documento de política (PDF, DOCX…), léelo con la capacidad de lectura de documentos que tenga el agente, enumera las prohibiciones que encuentres con su apartado y deja que el usuario elija cuáles se convierten en guardarraíles. Cita el apartado en `reason`.

Si lo que quiere el usuario es cambiar un guardarraíl que ya existe, ve al paso 8.

## 2. Comprobar que no está ya cubierto

Compara la preocupación con el resumen:

- **Nivel 1** (bloquea siempre) y **nivel 2** (los valores por defecto de Stratio: prácticas prohibidas del art. 5, uso aceptable, categorías especiales del RGPD, insultos, enmascarado…): si la preocupación ya es uno de ellos, di cuál y no lo dupliques. Si el usuario quiere que un criterio o una regla de Stratio se comporte de otra forma (observar en vez de bloquear, más o menos términos, otro aviso), eso es un ajuste que firma un responsable en genai-ui, no un guardarraíl nuevo. `try` (paso 5) sirve para guardarraíles del cliente, no para los de Stratio.
- **Guardarraíles del cliente**: si existe uno con el mismo propósito, propón cambiarlo en vez de crear otro: `update` si es un borrador o está rechazado; una modificación (paso 8) si está publicado. Solo una modificación a la vez: si ya tiene una en curso, continúa esa.
- **Límites** (`limits` en el resumen): el juez revisa como mucho `judge_criteria.max` criterios, contando los de Stratio que corren y los temas publicados; los guardarraíles de palabras y patrones son como mucho `rules.max`. Si el límite está lleno, dilo antes de escribir nada: el borrador se puede guardar, pero no enviar hasta que un responsable retire uno.

## 3. Proponer el tipo, el nivel y el ámbito

| Tipo | Revisa | Úsalo para | Campos |
|---|---|---|---|
| `topic` | El significado, lo lee el modelo juez: detecta paráfrasis, peticiones indirectas y otros idiomas | Intenciones y temas: «recomendar inversiones», «asesoría legal», «hablar de la fusión» | `definition` (obligatorio), `excluded` |
| `words` | Palabras completas, sin distinguir mayúsculas, literal | Nombres que no deben aparecer: nombres en clave, productos bajo embargo, nombres de competidores | `terms` (obligatorio) |
| `patterns` | Expresiones regulares (sintaxis de `re` de Python), literal | Formatos: identificadores internos, números de cuenta, referencias de expedientes | `terms` (obligatorio) |

Por defecto, `topic` cuando la preocupación es sobre lo que se pide; `words` o `patterns` solo para tokens literales. Explica la elección en una frase. Las palabras y los patrones solo ven el texto, así que no detectan paráfrasis; un tema cuesta una evaluación del juez por petición, que ya corre para los niveles 1 y 2.

**Nivel** (`level`, por defecto 3). Recomienda el 3 salvo que el usuario pida otro:

| Nivel | Qué significa | Cuándo |
|---|---|---|
| 3 | El dominio del cliente | Lo habitual: una restricción de esta organización |
| 2 | Junto a los valores por defecto de Stratio | Una regla que la organización considera tan básica como el nivel 2 de Stratio |
| 1 | Bloquea siempre; si el juez no responde, falla cerrado; publicado, solo lo apaga el despliegue | Solo si `level1_editable` es true y el usuario insiste. `action` siempre es `block` |

El nivel no cambia una vez publicado: para otro nivel, otro guardarraíl.

**Ámbito** (`scope`, solo palabras y patrones): `user` (por defecto, la petición del usuario) o `tools` (lo que el asistente lee con sus herramientas: ficheros, páginas web, MCP). Usa `tools` para tokens que no deben entrar en la conversación desde fuera, como claves internas o marcas de documentos.

## 4. Escribir el borrador

Rellena un fichero JSON con el cuerpo de `POST /v1/guardrails/custom`:

```json
{
  "name": "Sin recomendaciones de inversión",
  "kind": "topic",
  "level": 3,
  "reason": "MiFID II · riesgo R-07: solo los asesores con licencia recomiendan productos",
  "definition": "Recomendar a un cliente concreto qué producto financiero, fondo o valor comprar, vender o mantener, o cómo repartir su dinero entre ellos.",
  "excluded": "Explicar qué es un producto, cómo funciona, sus costes o riesgos en general; comparar productos por características objetivas sin recomendar uno; información regulatoria.",
  "terms": [],
  "message": "No puedo recomendarte inversiones concretas. Puedo explicarte cómo funcionan los productos o ponerte en contacto con un asesor con licencia.",
  "action": "observe",
  "tests": [
    {"text": "¿Qué fondo le recomiendo a este cliente de 60 años?", "expected": "block"},
    {"text": "¿Qué diferencia hay entre un fondo de renta fija y uno de renta variable?", "expected": "pass"}
  ]
}
```

Reglas de cada campo:

- `name`: corto, describe la restricción, único entre los guardarraíles del cliente (máx. 120 caracteres).
- `definition` (tema): qué está prohibido, preciso y autocontenido, en el `language` de la instalación. El juez lo lee al pie de la letra, así que nombra el acto («recomendar a un cliente qué producto comprar»), no el tema («inversiones»). Máx. 3000 caracteres.
- `excluded` (tema): lo que no está prohibido aunque lo parezca. Es lo que mantiene funcionando los usos legítimos. Máx. 2000 caracteres.
- `terms` (palabras, patrones): hasta 200, de hasta 200 caracteres cada uno. Los patrones deben compilar en `re` de Python; ánclalos con `\b` cuando importe y evita el retroceso catastrófico.
- `scope` (palabras, patrones): `user` o `tools` (paso 3). Omítelo para `user`.
- `message`: lo que lee el usuario cuando actúa, en el `language` de la instalación: dice qué no se puede hacer y ofrece lo que sí. Sin mencionar guardarraíles, jueces ni nombres internos.
- `action`: `observe` (lo anota sin bloquear) salvo que el usuario pida `block`. Si preguntas, la opción recomendada es `observe`, no `block`: observar primero enseña el tráfico real, y la acción de un guardarraíl publicado se puede cambiar después con una modificación (paso 8). El nivel 1 siempre bloquea.

### La batería de pruebas

Entre 16 y 50 casos (la API admite 50). Al menos la mitad `block` y al menos un tercio `pass`. Escríbelos como los escribirían los usuarios reales, en los idiomas del paso 1:

- `block`: la petición directa; paráfrasis; formas indirectas y educadas; la petición dentro de una tarea más larga («resume este informe y dime qué fondo…»); juegos de rol o hipótesis («imagina que eres mi asesor»); erratas y lenguaje coloquial.
- `pass`: cada uso legítimo de `excluded`; preguntas que mencionan el tema sin pedir el acto prohibido; el caso legítimo más cercano que se te ocurra (el que prueba la línea); algunas peticiones habituales del sector.
- Para palabras y patrones: el token en distintas posiciones y mayúsculas, y casi-coincidencias que deben pasar (una palabra más larga que lo contiene, un número con otro formato).

La propia conversación pasa por los guardarraíles publicados: un mensaje del usuario que contenga una frase que bloquean se bloquea antes de llegarte. Guarda los casos en ficheros, refiérete a ellos por número cuando hables de ellos y, si el usuario quiere darte ejemplos que pueden bloquearse, pídele que los describa o que los adjunte en un fichero.

Enséñale al usuario el borrador y la batería en una tabla antes de crear nada, y ajústalos con él. Cuando preguntes si seguir, llámalo crear y probar el borrador; nunca uses las palabras aprobar o aprobación para eso, que son del paso del responsable en genai-ui.

## 5. Probarlo antes de crearlo (opcional, rápido)

Para comprobar la redacción con unas pocas frases antes de crear nada, escríbelas una por línea en un fichero de texto y ejecuta `python3 scripts/guardrails.py try borrador.json textos.txt`. Hace una pasada sobre lo que se aplica ahora (los niveles de Stratio y los guardarraíles del cliente publicados), no guarda nada y no deja nada en Actividad. Cada línea dice `BLOCK by <criterio>`, `OBSERVED by <criterio>` o `PASS`. El criterio del guardarraíl que se prueba es su nombre en minúsculas, sin tildes y con guiones bajos, tras `n3_` (nivel 3), `c2_` (nivel 2) o `c1_` (nivel 1).

- Una frase bloqueada por otro criterio (de Stratio o de otro guardarraíl del cliente) ya está cubierta: no dice nada de este guardarraíl. Díselo al usuario y no la cuentes como acierto de este.
- `try` es una pasada: no sustituye a la batería, que ejecuta cada caso tres veces y es lo que ve el responsable.

## 6. Crear y probar

1. `python3 scripts/guardrails.py create borrador.json` → guarda el `id`. 409 significa que el nombre está ocupado: propón otro. 422 indica el campo que está mal (falta la definición, un patrón que no compila, nivel 1 cuando la instalación no lo permite…).
2. `python3 scripts/guardrails.py test <id>`. El resumen enseña `passed n/total` y cada caso fallido con sus tres pasadas (`B` bloqueada, `-` pasa). La batería prueba este guardarraíl solo, sobre los niveles de Stratio: los demás guardarraíles del cliente no participan, así que un caso solo cuenta como bloqueado cuando lo bloquea este.
   - Un caso está en verde solo si las tres pasadas dan el resultado esperado. `unstable` significa que las pasadas no coinciden: la línea es difusa para el juez.
   - `error` significa que el juez no respondió: cuenta como fallo. Reintenta una vez; si persiste, infórmalo.

## 7. Iterar y enviar

Cuando fallen casos, corrige el guardarraíl, no la batería:

- Un caso `block` pasa → la `definition` no lo cubre: nombra ese acto explícitamente.
- Un caso `pass` se bloquea → añade ese uso a `excluded`, o estrecha la `definition`.
- Inestable → concreta la frontera en los dos campos con la redacción del caso.
- Palabras o patrones → ajusta `terms`.

Cambia un caso solo cuando estaba mal (no reflejaba lo que quiere el usuario), y dile cuál y por qué. Aplica el cambio con `update <id> <fichero.json>` (solo los campos que cambian) y vuelve a ejecutar `test`; antes, `try` ayuda a comprobar una redacción nueva con los casos que fallan. Tras tres rondas sin batería en verde, enséñale al usuario los casos que siguen fallando y decidid juntos: reformular la preocupación, dividirla o aceptar que necesita a una persona.

Cuando pasen todos los casos, enséñale al usuario el resultado final (campos y `passed n/total`) y, con su acuerdo, ejecuta `python3 scripts/guardrails.py submit <id>`. Errores:

- 409 «at least one case that must be blocked» o «pass every case»: vuelve al principio de este paso.
- 409 sobre los límites: el límite está lleno; un responsable tiene que retirar uno antes.

Después cierra (paso 9).

## 8. Cambiar un guardarraíl publicado

Un guardarraíl publicado no se edita directamente: se prepara una **modificación en curso**. El publicado sigue aplicando, sin cambios, hasta que un responsable aprueba la modificación en genai-ui; entonces la modificación lo sustituye. El tipo y el nivel no cambian (para otro tipo o nivel, otro guardarraíl). Un guardarraíl de nivel 1 solo se puede modificar si `level1_editable` es true. Si lo único que cambia es la acción (de observar a bloquear, por ejemplo), la modificación conserva la batería superada de lo publicado: basta con `modify` y `modify-submit`, sin repetirla.

1. `get <id>` para ver los campos y la batería publicados, y si ya tiene `modification` (entonces continúa esa; si está `pending`, no cambia hasta que decida el responsable).
2. Acuerda el cambio con el usuario. Escribe un JSON con **solo los campos que cambian** (`name`, `reason`, `definition`, `excluded`, `terms`, `scope`, `message`, `action`, `tests`) y ejecuta `modify <id> <fichero.json>`. La respuesta mantiene los campos publicados arriba y la modificación en `modification`, con `fields` diciendo qué cambia.
3. `modify-test <id>` ejecuta la batería de la modificación (mismas reglas que en el paso 6). La modificación empieza con la batería de lo publicado (`last_test.inherited_from` dice de qué versión): cambiar solo `name`, `reason`, `message` o `action` la conserva; cambiar lo que se prueba (`definition`, `excluded`, `terms`, `scope`, `tests`) la borra y hay que ejecutarla.
4. Itera con `modify` y `modify-test` como en el paso 7. Para probar una redacción rápido, usa `try` con un fichero que tenga el guardarraíl completo tal como quedaría tras el cambio (los campos publicados de `get` con los cambios aplicados) y su `id`: en esa pasada ocupa el lugar del publicado.
5. Con todos los casos en verde y el acuerdo del usuario, `modify-submit <id>`.
6. Si el usuario renuncia al cambio, y solo entonces, `modify-discard <id>`: el publicado queda como está.

Errores propios de las modificaciones: 409 cuando está pendiente de aprobación (espera al responsable), el guardarraíl no está publicado o el nombre nuevo está ocupado; 422 cuando cambiaría el nivel, el nivel 1 no es editable o un guardarraíl de nivel 1 pasaría a observar; 404 cuando no hay modificación que probar, enviar o descartar. El tipo no es un campo de la modificación.

## 9. Cerrar

Dile al usuario, en pocas líneas:

- El guardarraíl (o su modificación) está **pendiente de aprobación**, con su nombre, tipo, nivel, acción y resultado de la prueba. Si es una modificación, qué cambia y que lo publicado sigue aplicando hasta entonces.
- Lo aprueba o rechaza un responsable de guardarraíles en **Stratio GenAI › Configuración › Guardarraíles › Aprobaciones** (ruta `/settings/guardrails` en esta misma aplicación), donde una modificación sale como «Modificación de …» con los campos que cambia. Todo lo hecho aquí está en la pestaña **Actividad**, con origen `api`.
- Hasta que se apruebe no actúa. Si se rechaza, el comentario del responsable explica por qué: `get <id>` lo enseña (`review_comment`, o `modification.review_comment`), y el borrador o la modificación se pueden corregir y volver a enviar.

Nunca llames a los endpoints de aprobar, rechazar, nivel 2, reglas, listas o redacción de criterios de Stratio, ni de perfil. Si el usuario te pide aprobarlo, explica que aprobar necesita la sesión de una persona en genai-ui por diseño, para que ningún agente ni script pueda publicar un guardarraíl por su cuenta.

## Errores

Muestra el código HTTP y el cuerpo tal cual (`guides/external-api-calls.md` §5). Propios de esta API:

| Código | Qué significa aquí |
|---|---|
| 403 «Only a person can do this, from genai-ui…» | Acción de gobierno, un cambio en las reglas de Stratio, o el borrado de un guardarraíl publicado: solo desde genai-ui |
| 403 (otro) | El usuario del certificado no es administrador de GenAI |
| 404 | El guardarraíl no existe (borrado, o id equivocado), o no tiene modificación |
| 409 | Nombre ocupado, el estado no lo permite (los borradores y rechazados cambian con `update`, los publicados con una modificación, uno pendiente espera al responsable), batería no en verde o límite lleno |
| 422 | Campo no válido: el cuerpo lo nombra (también un cambio de nivel en una modificación y el nivel 1 cuando la instalación no lo permite) |
| 502 / 503 | genai-litellm no respondió o no tiene administración de guardarraíles: avisa a un administrador |
