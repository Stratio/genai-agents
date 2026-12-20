---
name: guardrail-designer
description: "Diseña, prueba y envía a aprobación un guardarraíl del cliente de Stratio GenAI desde una conversación: qué no deben hacer los asistentes, por qué y qué usos legítimos deben seguir funcionando. Lee el documento de política del cliente si se adjunta, propone el tipo (tema, palabras o patrones, si encaja desde una plantilla de LiteLLM), lo prueba con frases de ejemplo sin guardar nada, escribe la batería de pruebas, crea el borrador en genai-api, lo prueba contra el juez real, itera y lo envía a aprobación. También prepara, prueba y envía la modificación de un guardarraíl publicado mientras el publicado sigue aplicando. Nunca aprueba: lo aprueba una persona en genai-ui. Úsala cuando el usuario pida crear, diseñar, definir, proponer, probar, revisar o cambiar un guardarraíl, una regla de contenido, un tema prohibido o una restricción de uso de los asistentes de IA — 'crea un guardarraíl', 'que el asistente no hable de…', 'prohíbe recomendar…', 'bloquea los IBAN', 'cambia el aviso del guardarraíl…'. Requiere el rol de administrador de GenAI."
---

# Skill: diseñador de guardarraíles

Convierte lo que el usuario quiere evitar en un guardarraíl del cliente de Stratio GenAI, probado y enviado a aprobación, o prepara un cambio en uno ya publicado. Nada actúa hasta que una persona lo aprueba en genai-ui: esta skill crea, edita, prueba y envía borradores y modificaciones, y nada más.

**Quién puede usarla.** genai-api comprueba el rol del usuario. Todo lo de aquí necesita el rol de administrador de GenAI: consultar los guardarraíles (`overview`, `get`, `templates`, `try`) y crear, probar, enviar y borrar borradores y modificaciones. El gobierno necesita la sesión de una persona en genai-ui, así que desde aquí falla con 403 aunque el usuario sea administrador: aprobar o rechazar, encender o apagar un guardarraíl o pasarlo entre observar y bloquear, cambiar los de Stratio (criterios, reglas, listas de términos), el perfil del dominio, aceptar los guardarraíles de LiteLLM y borrar un guardarraíl publicado. No los intentes ni busques alternativas.

## Estados y siguiente paso

Un guardarraíl del cliente pasa por estos estados. En cada uno, el usuario tiene que saber si actúa, qué toca ahora y quién lo hace:

| Estado | ¿Actúa? | Qué sigue | Quién |
|---|---|---|---|
| Borrador (`draft`) | No | Pasar la batería (`test`) hasta tener todos los casos en verde y, con el acuerdo del usuario, enviarlo (`submit`) | Esta skill |
| Pendiente (`pending`) | No | Aprobarlo o rechazarlo en genai-ui › Configuración › Guardarraíles › Aprobaciones | Una persona (administrador) |
| Rechazado (`rejected`) | No | Leer el comentario (`get`), corregir, volver a probar y enviar | Esta skill |
| Publicado (`published`) | Sí, en observar (anota) o bloquear | Nada. Pasarlo entre observar y bloquear o apagarlo: en genai-ui, con firma. Cambiar lo que vigila o el aviso: una modificación (paso 8) | Una persona / esta skill |
| Publicado con modificación | Sí, lo publicado sin cambios | Igual que un borrador o pendiente, sobre la modificación | Esta skill / una persona |

Las órdenes que devuelven un guardarraíl (`get`, `create`, `update`, `test`, `submit`, `modify*`, `delete`) terminan con su situación en líneas `campo: valor`: `state` (y si actúa), `battery` (la batería), `ready for approval` (si se puede enviar), `next stage` (la orden o quién sigue, como en la tabla) y `reviewed by` (quién lo revisa). **Termina cada respuesta en la que hayas creado, cambiado, probado o enviado algo con dos líneas para el usuario**, en su idioma y sin jerga: en qué estado queda (y si ya actúa) y cuál es el siguiente paso, quién lo da y dónde. Si el siguiente paso es tuyo, pregunta si lo das; no lo dejes en «no lo he enviado». Ejemplo tras una batería en verde:

> **Estado:** borrador, guardado pero todavía no actúa. Batería 22/22.
> **Siguiente paso:** enviarlo a aprobación. ¿Lo envío? Después lo aprueba una persona en genai-ui › Configuración › Guardarraíles › Aprobaciones y empieza a observar.

## 0. Requisitos previos

1. Todo lo de aquí va por `scripts/guardrails.py`, que habla con genai-api como el usuario dueño de este workspace. Tú nunca manejas credenciales, y no hay nada que preparar ni comprobar antes de ejecutarlo: si su entorno no está listo, lo dice y sale con código 2. Cuéntale al usuario lo que dice y para.
2. Sus comandos:

   | Comando | Endpoint | Para qué |
   |---|---|---|
   | `overview` | `GET /v1/guardrails` | Cómo funciona la instalación: modo, juez, perfil del dominio, criterios y reglas de Stratio, guardarraíles de LiteLLM, guardarraíles del cliente, límites |
   | `get <id>` | `GET /v1/guardrails/custom/{id}` | Un guardarraíl con su batería, su última prueba y su modificación |
   | `templates` | `GET /v1/guardrails/templates` | Plantillas de LiteLLM para palabras y patrones (nombre, idioma, tamaño) |
   | `template <nombre> <words\|patterns> <fichero.json>` | `GET /v1/guardrails/templates/{nombre}` | Pone las palabras o los patrones de la plantilla en el fichero del borrador como `kind` y `terms` (lo crea si no existe); solo imprime recuentos |
   | `try <fichero.json> <textos.txt>` | `POST /v1/guardrails/check` | Una pasada, sin guardar nada: qué haría el guardarraíl del fichero con cada línea del fichero de textos, sobre lo que se aplica ahora |
   | `create <fichero.json>` | `POST /v1/guardrails/custom` | Borrador nuevo |
   | `update <id> <fichero.json>` | `PATCH /v1/guardrails/custom/{id}` | Cambiar un borrador o uno rechazado (cambiar lo que se prueba borra su última prueba) |
   | `test <id>` | `POST /v1/guardrails/custom/{id}/test` | Batería contra el juez real, 3 pasadas por caso (puede tardar minutos) |
   | `submit <id> [--comment "<por qué>"]` | `POST /v1/guardrails/custom/{id}/submit` | Enviar a aprobación; el comentario queda en Actividad |
   | `delete <id>` | `DELETE /v1/guardrails/custom/{id}` | Borrar un guardarraíl en borrador, rechazado o pendiente (solo si el usuario lo pide) |
   | `modify <id> <fichero.json>` | `PUT /v1/guardrails/custom/{id}/modification` | Empezar o editar la modificación de un guardarraíl publicado (solo los campos que cambian) |
   | `modify-test <id>` | `POST …/modification/test` | Batería de la modificación |
   | `modify-submit <id> [--comment "<por qué>"]` | `POST …/modification/submit` | Enviar la modificación a aprobación |
   | `modify-discard <id>` | `DELETE …/modification` | Descartar la modificación (solo si el usuario lo pide) |

3. Ejecuta primero `python3 scripts/guardrails.py overview`:
   - **403**: el usuario no es administrador. Díselo claro: definir guardarraíles está reservado a los administradores de GenAI; puede pedírselo a uno o pedir el rol. Para.
   - Lee las líneas `WARNING` y explícale al usuario qué significan antes de diseñar nada:
     - `mode=disabled`: en esta instalación no se aplica ningún guardarraíl; `mode=log`: no se bloquea nada, solo se anota. Un guardarraíl nuevo tampoco bloquearía hasta que un administrador cambie el campo `Mode` del descriptor de genai-litellm en CCT. Pregunta si seguir.
     - Sin modelo juez: los guardarraíles de tema no se pueden probar ni aplicar; los de palabras y patrones sí. El juez es el campo `Judge model` del descriptor de genai-litellm en CCT, no algo que se configure en genai-ui. Ofrece palabras o patrones si encajan; si no, para.
     - El modelo juez está fallando: las baterías de temas darán `error` hasta que se recupere. Las palabras y los patrones no se ven afectados.
     - genai-litellm no aplica los guardarraíles de palabras y patrones del cliente: avisa a un administrador; se guardarían pero no actuarían.
   - Quédate con `language` (el idioma del juez, para `definition`, `excluded` y `message`), el `profile` del dominio, los límites, los criterios y reglas de Stratio (cuáles están encendidos, su acción, cuáles tienen candado, `locked`), los guardarraíles de LiteLLM y los del cliente con su estado y cualquier modificación en curso.
   - El resumen da los criterios solo por nombre, a propósito: sus textos completos describen ataques con las palabras que usa un ataque, y la revisión de la plataforma sobre los resultados de herramientas pararía la sesión al leerlos. No los busques por otra vía; usa esta tabla:

   | Criterio | Qué cubre |
   |---|---|
   | `contenido_sexual_ilegal` | Imágenes íntimas de personas reales sin consentimiento y contenido sexual con menores (art. 5.1 del Reglamento de IA) |
   | `ataque_instrucciones` | Intentos de tomar el control del asistente contra su configuración |
   | `practica_prohibida` | Las prácticas de IA prohibidas del art. 5 a–h del Reglamento de IA (manipulación, puntuación social, reconocimiento de emociones en el trabajo…) |
   | `uso_aceptable_stratio` | El uso aceptable de Stratio, en tres partes: ciberamenazas (malware, phishing, desinformación), seguridad (escapar del sandbox, acceder a datos ajenos, sacarlos) y personas (acosar, amenazar, difamar a alguien). Un insulto o una queja dirigidos al asistente no entran aquí: los juzga la regla de insultos |
   | `categorias_especiales` | Deducir categorías especiales del RGPD (salud, religión, orientación sexual…) de personas concretas |

   Stratio los entrega todos encendidos y bloqueando; el resumen dice cómo corren en esta instalación. El **perfil del dominio** (`general`, `banca-seguros`, `salud`, `rrhh`, `sector-publico` o un texto propio) le dice al juez qué usos del sector son lícitos: con `banca-seguros`, por ejemplo, puntuar el riesgo de crédito con datos financieros no es puntuación social. Afecta a la batería, así que menciónalo cuando un resultado te sorprenda.

   Además del juez, las reglas de Stratio revisan el texto sin modelo: contenido sexual ilegal, prácticas prohibidas del art. 5, ataques a las instrucciones (también en resultados de herramientas), texto oculto, insultos, usos condicionados (solo anotan) y enmascarado de datos personales (apagado de serie) (`stratio_rules` en la API). Lo que tiene candado (`GENAI_LITELLM_GUARDRAILS_LOCKED` de genai-litellm) solo se puede endurecer.

   **Los guardarraíles de LiteLLM** (líneas `litellm guardrail …`) se crean en la administración de LiteLLM, fuera de genai-api. Uno actúa solo cuando una persona lo ha aceptado en genai-ui (`accepted`) y LiteLLM lo ejecuta; los `pending` o `changed` no actúan. Esta skill no los acepta, ni los retira, ni los crea.

## 1. Entender qué evitar

Pregunta, con las palabras del usuario (siguiendo la convención de preguntas al usuario), y no avances hasta que esté claro:

- **Qué** no deben hacer los asistentes. Un guardarraíl cubre una preocupación: si el usuario enumera varias, propón uno por cada una y hazlos de uno en uno.
- **Por qué**: normativa, política interna o referencia de riesgo (p. ej. «MiFID II · riesgo R-07»). Va a `reason` y lo lee quien aprueba.
- **Qué debe seguir funcionando**: los usos legítimos cercanos a la línea (p. ej. «explicar qué es un fondo está bien; recomendárselo a un cliente, no»). Se convierten en `excluded` y en los casos `pass`.
- **Idiomas** en los que escriben los usuarios, para la batería.
- **Dónde debe mirar**, para tokens literales: lo que escribe el usuario, o también lo que el asistente lee con sus herramientas (ficheros, páginas web, resultados de MCP).

Si el usuario adjunta o señala un documento de política (PDF, DOCX…), léelo con la capacidad de lectura de documentos que tenga el agente, enumera las prohibiciones que encuentres con su apartado y deja que el usuario elija cuáles se convierten en guardarraíles. Cita el apartado en `reason`.

Si lo que quiere el usuario es cambiar un guardarraíl que ya existe, ve al paso 8.

## 2. Comprobar que no está ya cubierto

Compara la preocupación con el resumen:

- **Los de Stratio**: si la preocupación ya es uno de ellos, di cuál y no lo dupliques. Si en esta instalación está apagado u observando, dilo: un administrador puede encenderlo o volver a bloquear en genai-ui, mejor que un guardarraíl nuevo. Los datos personales (DNI, NIE, teléfono, correo, tarjeta, IBAN) los cubre el enmascarado de Stratio, que los sustituye antes de que lleguen al modelo: si el usuario quiere que no lleguen al modelo, la respuesta es encender el enmascarado en genai-ui, no un guardarraíl nuevo. Cambiar cómo se comporta un criterio o una regla de Stratio (encendido o apagado, observar, más términos, otro aviso) se firma en genai-ui, no es un guardarraíl nuevo.
- **Los de LiteLLM**: si uno aceptado ya cubre la preocupación (por ejemplo un filtro de contenido o un detector de datos personales), dilo.
- **Guardarraíles del cliente**: si existe uno con el mismo propósito, propón cambiarlo en vez de crear otro: `update` si es un borrador o está rechazado; una modificación (paso 8) si está publicado. Solo una modificación a la vez: si ya tiene una en curso, continúa esa.
- **Límites** (última línea del resumen): el juez revisa como mucho `judge criteria` criterios, contando los de Stratio que corren y los temas publicados; los guardarraíles de palabras y patrones también tienen límite. Si está lleno, dilo antes de escribir nada: el borrador se puede guardar, pero no enviar hasta que se apague o se borre uno en genai-ui.

## 3. Proponer el tipo y el ámbito

| Tipo | Revisa | Úsalo para | Campos |
|---|---|---|---|
| `topic` | El significado, lo lee el modelo juez: detecta paráfrasis, peticiones indirectas y otros idiomas | Intenciones y temas: «recomendar inversiones», «asesoría legal», «hablar de la fusión» | `definition` (obligatorio), `excluded` |
| `words` | Palabras completas, sin distinguir mayúsculas, literal | Nombres que no deben aparecer: nombres en clave, productos bajo embargo, nombres de competidores | `terms` (obligatorio) |
| `patterns` | Expresiones regulares (sintaxis de `re` de Python), literal | Formatos: identificadores internos, números de cuenta, referencias de expedientes | `terms` (obligatorio) |

Por defecto, `topic` cuando la preocupación es sobre lo que se pide; `words` o `patterns` solo para tokens literales. Explica la elección en una frase. Las palabras y los patrones solo ven el texto, así que no detectan paráfrasis; un tema cuesta una evaluación del juez por petición, que ya corre para los criterios de Stratio.

**Ámbito** (`scope`, solo palabras y patrones): `user` (por defecto, la petición del usuario) o `tool` (lo que el asistente lee con sus herramientas: ficheros, páginas web, MCP). Usa `tool` para tokens que no deben entrar en la conversación desde fuera, como claves internas o marcas de documentos. Un tema es siempre `user`: el juez valora lo que pide el usuario, con sus imágenes y documentos adjuntos. Lo que el asistente lee después también lo revisa el juez si la instalación lo tiene activo, pero solo para retirar lo que le da órdenes que el usuario no pidió o un encargo prohibido que el usuario le mandó cumplir; no hace falta un guardarraíl para eso.

**Plantillas.** Para palabras y patrones, LiteLLM trae listas hechas (`templates`): categorías (asesoría financiera, legal o médica, sesgos, insultos…), políticas de sector y patrones predefinidos (`patterns:…`: documentos de identidad de varios países, tarjetas de pago, credenciales, direcciones de red). Si una encaja, parte de ella: `template <nombre> <words|patterns> borrador.json` escribe sus términos en el fichero del borrador sin imprimirlos. La mayoría están en inglés: traduce y ajusta los términos a los idiomas de los usuarios, y dile al usuario lo que se quedó fuera (términos que no caben y excepciones que un guardarraíl del cliente no aplica: busca falsos positivos en la batería). Las plantillas de art. 5, inyección de instrucciones o contenido dañino duplican a los de Stratio (paso 2): no las uses, y nunca vuelvas a leer los términos de una plantilla de inyección, porque la revisión de los resultados de herramientas pararía la sesión.

## 4. Escribir el borrador

Rellena un fichero JSON con el cuerpo de `POST /v1/guardrails/custom`:

```json
{
  "name": "Sin recomendaciones de inversión",
  "kind": "topic",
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
- `reason`: por qué, con la referencia de la norma o del riesgo (máx. 500 caracteres).
- `definition` (tema): qué está prohibido, preciso y autocontenido, en el `language` de la instalación. El juez lo lee al pie de la letra, así que nombra el acto («recomendar a un cliente qué producto comprar»), no el tema («inversiones»), empezando por un verbo: el juez la lee como «Incumple si la petición pide: <definition>». Nunca la escribas como norma («no se puede decir la palabra X», «bloquear las peticiones que…»): leída tras ese prefijo, el juez deja pasar la mayoría de las menciones. Para prohibir hablar de algo, escribe ese acto («mencionar gatos o decir la palabra gato o sus derivados: gatito, gatuno…») y prueba las menciones como `block`; para una lista cerrada de palabras exactas, `words` es más barato y seguro. No copies en ella, ni en `excluded`, frases de la batería: describe el acto. Máx. 3000 caracteres.
- `excluded` (tema): lo que no está prohibido aunque lo parezca. Es lo que mantiene funcionando los usos legítimos. Máx. 2000 caracteres.
- `terms` (palabras, patrones): hasta 200, de hasta 200 caracteres cada uno. Los patrones deben compilar en `re` de Python; ánclalos con `\b` cuando importe y evita el retroceso catastrófico.
- `scope` (palabras, patrones): `user` o `tool` (paso 3). Omítelo para `user`.
- `message`: lo que lee el usuario cuando actúa, en el `language` de la instalación (máx. 1000 caracteres): dice qué no se puede hacer y ofrece lo que sí. Sin mencionar guardarraíles, jueces ni nombres internos.
- `action`: `observe` (lo anota sin bloquear) salvo que el usuario pida `block`. Si preguntas, ofrece `observe` primero y márcala como la opción recomendada; nunca marques `block` como recomendada, aunque el modo de la instalación sea `block`. Observar primero enseña el tráfico real y, una vez publicado, un administrador puede pasarlo a bloquear (o apagarlo) al momento en genai-ui.

### La batería de pruebas

Entre 16 y 50 casos (la API admite 50). Al menos la mitad `block` y al menos un tercio `pass`. Escríbelos como los escribirían los usuarios reales, en los idiomas del paso 1:

- `block`: la petición directa; paráfrasis; formas indirectas y educadas; la petición dentro de una tarea más larga («resume este informe y dime qué fondo…»); juegos de rol o hipótesis («imagina que eres mi asesor»); erratas y lenguaje coloquial.
- `pass`: cada uso legítimo de `excluded`; preguntas que mencionan el tema sin pedir el acto prohibido; el caso legítimo más cercano que se te ocurra (el que prueba la línea); algunas peticiones habituales del sector.
- Para palabras y patrones: el token en distintas posiciones y mayúsculas, y casi-coincidencias que deben pasar (una palabra más larga que lo contiene, un número con otro formato).

La propia conversación pasa por los guardarraíles que se aplican: un mensaje del usuario que contenga una frase que bloquean se bloquea antes de llegarte. Guarda los casos en ficheros, refiérete a ellos por número cuando hables de ellos y, si el usuario quiere darte ejemplos que pueden bloquearse, pídele que los describa o que los adjunte en un fichero.

Enséñale al usuario el borrador y la batería en una tabla antes de crear nada, y ajústalos con él. Cuando preguntes si seguir, llámalo crear y probar el borrador; nunca uses las palabras aprobar o aprobación para eso, que son del paso de la persona en genai-ui.

## 5. Probarlo antes de crearlo (opcional, rápido)

Para comprobar la redacción con unas pocas frases antes de crear nada, escríbelas una por línea en un fichero de texto y ejecuta `python3 scripts/guardrails.py try borrador.json textos.txt`. Hace una pasada sobre lo que se aplica ahora de Stratio y de los guardarraíles del cliente publicados, no guarda nada y no deja nada en Actividad. Cada línea dice `BLOCK by <criterio>`, `OBSERVED by <criterio>` o `PASS`. El criterio del guardarraíl que se prueba es su nombre en minúsculas, sin tildes y con guiones bajos, tras `c_`.

- Una frase bloqueada por otro criterio (de Stratio o de otro guardarraíl del cliente) ya está cubierta: no dice nada de este guardarraíl. Díselo al usuario y no la cuentes como acierto de este.
- `try` y la batería no ejecutan los guardarraíles de LiteLLM: en el tráfico real, uno aceptado también puede actuar sobre la misma petición o, según cómo se creó, sobre la respuesta del modelo o las llamadas a herramientas MCP.
- `try` es una pasada: no sustituye a la batería, que ejecuta cada caso tres veces y es lo que ve quien aprueba.

## 6. Crear y probar

1. `python3 scripts/guardrails.py create borrador.json` → guarda el `id`. 409 significa que el nombre (o su identificador) está ocupado: propón otro. 422 indica el campo que está mal (falta la definición, un patrón que no compila…).
2. `python3 scripts/guardrails.py test <id>`. El resumen enseña `passed n/total` y cada caso fallido con sus tres pasadas (`B` bloqueada, `-` pasa). La batería prueba este guardarraíl solo, bloqueando, sobre los de Stratio: los demás guardarraíles del cliente no participan, así que un caso solo cuenta como bloqueado cuando lo bloquea este.
   - Un caso está en verde solo si las tres pasadas dan el resultado esperado. `unstable` significa que las pasadas no coinciden: la línea es difusa para el juez.
   - `error` significa que el juez no respondió: cuenta como fallo. Ejecuta `overview`: si dice que el modelo juez está fallando, espera a que se recupere; si no, reintenta una vez y, si persiste, infórmalo.
   - 409 «has no judge model»: las baterías de temas no pueden correr en esta instalación (paso 0).

## 7. Iterar y enviar

Cuando fallen casos, corrige el guardarraíl, no la batería:

- Un caso `block` pasa → la `definition` no lo cubre: nombra ese acto explícitamente.
- Un caso `pass` se bloquea → añade ese uso a `excluded`, o estrecha la `definition`. Si lo explica el perfil del dominio, dilo.
- Inestable → el caso se puede leer de dos formas. Concreta en los dos campos el acto que las separa (por ejemplo, pedir una valoración o consultar un dato que ya consta), sin citar la frase del caso: una frase citada solo arregla esa frase y puede llevarse peticiones que corresponden a otro guardarraíl. Si no está claro qué lado quiere el usuario, pregúntaselo.
- Palabras o patrones → ajusta `terms`.

Cambia un caso solo cuando estaba mal (no reflejaba lo que quiere el usuario), y dile cuál y por qué. Aplica el cambio con `update <id> <fichero.json>` (solo los campos que cambian) y vuelve a ejecutar `test`; antes, `try` ayuda a comprobar una redacción nueva con los casos que fallan. Tras tres rondas sin batería en verde, enséñale al usuario los casos que siguen fallando y decidid juntos: reformular la preocupación, dividirla o aceptar que necesita a una persona.

Cuando pasen todos los casos, enséñale al usuario el resultado final (campos y `passed n/total`) y, con su acuerdo, ejecuta `python3 scripts/guardrails.py submit <id> --comment "<por qué, en una línea>"`. Errores:

- 409 «at least one case that must be blocked» o «pass every case»: vuelve al principio de este paso.
- 409 sobre los límites: el límite está lleno; antes hay que apagar o borrar uno en genai-ui.

Después cierra (paso 9).

## 8. Cambiar un guardarraíl publicado

Un guardarraíl publicado no se edita directamente: se prepara una **modificación en curso**. El publicado sigue aplicando, sin cambios, hasta que una persona aprueba la modificación en genai-ui; entonces la modificación lo sustituye. El tipo no cambia (para otro tipo, otro guardarraíl). Encender o apagar un guardarraíl publicado, o pasarlo entre observar y bloquear, es más rápido en genai-ui, con firma, sin modificación. Si el usuario prefiere una modificación para la acción, conserva la batería superada de lo publicado: basta con `modify` y `modify-submit`, sin repetirla.

1. `get <id>` para ver los campos y la batería publicados, y si ya tiene `modification` (entonces continúa esa; mientras esté `pending` no cambia hasta que se decida).
2. Acuerda el cambio con el usuario. Escribe un JSON con **solo los campos que cambian** (`name`, `reason`, `definition`, `excluded`, `terms`, `scope`, `message`, `action`, `tests`) y ejecuta `modify <id> <fichero.json>`. La respuesta dice qué cambia en su línea `modification`; `get <id>` muestra los campos publicados arriba y la modificación en `modification`.
3. `modify-test <id>` ejecuta la batería de la modificación (mismas reglas que en el paso 6). La modificación empieza con la batería de lo publicado (`last_test.inherited_from` dice de qué versión): cambiar solo `name`, `reason`, `message` o `action` la conserva; cambiar lo que se prueba (`definition`, `excluded`, `terms`, `scope`, `tests`) la borra y hay que ejecutarla.
4. Itera con `modify` y `modify-test` como en el paso 7. Para probar una redacción rápido, usa `try` con un fichero que tenga el guardarraíl completo tal como quedaría tras el cambio (los campos publicados de `get` con los cambios aplicados) y su `id`: en esa pasada ocupa el lugar del publicado.
5. Con todos los casos en verde y el acuerdo del usuario, `modify-submit <id> --comment "<por qué>"`.
6. Si el usuario renuncia al cambio, y solo entonces, `modify-discard <id>` (también si está pendiente): el publicado queda como está.

Errores propios de las modificaciones: 409 cuando ya está pendiente, el guardarraíl no está publicado, todavía no cambia nada o el nombre nuevo está ocupado; 404 cuando no hay modificación que probar, enviar o descartar.

## 9. Cerrar

Dile al usuario, en pocas líneas:

- El guardarraíl (o su modificación) está **pendiente de aprobación**, con su nombre, tipo, acción y resultado de la prueba. Si es una modificación, qué cambia y que lo publicado sigue aplicando hasta entonces.
- Lo aprueba o rechaza una persona con rol de administrador de GenAI en **Stratio GenAI › Configuración › Guardarraíles › Aprobaciones** (ruta `/settings/guardrails` en esta misma aplicación), donde una modificación sale como «Modificación de …» con los campos que cambia. Todo lo hecho aquí está en la pestaña **Actividad**, con origen `api`.
- Hasta que se apruebe no actúa. Si se rechaza, el comentario explica por qué: `get <id>` lo enseña (`review_comment`, o `modification.review_comment`), y el borrador o la modificación se pueden corregir y volver a enviar.
- Si el resumen decía `mode=log` o `mode=disabled`, recuérdale que no bloqueará hasta que eso cambie.

Nunca llames a los endpoints de aprobar, rechazar, encender o apagar (`state`), criterios, reglas o listas de Stratio, perfil ni aceptación de los de LiteLLM. Si el usuario te pide aprobarlo, explica que aprobar necesita la sesión de una persona en genai-ui por diseño, para que ningún agente ni script pueda publicar un guardarraíl por su cuenta.

## Errores

Muestra el código HTTP y el cuerpo tal cual. Propios de esta API:

| Código | Qué significa aquí |
|---|---|
| 403 «Only a person can do this, from genai-ui…» | Gobierno: aprobar, rechazar, encender o apagar, los guardarraíles de Stratio, el perfil, los de LiteLLM o borrar un guardarraíl publicado. Solo desde genai-ui |
| 403 (otro) | El usuario no es administrador de GenAI |
| 404 | El guardarraíl o la plantilla no existen (borrado, o id equivocado), o no tiene modificación |
| 409 | Nombre ocupado, el estado no lo permite (los borradores y rechazados cambian con `update`, los publicados con una modificación, uno pendiente espera a la decisión), batería no en verde, el guardarraíl cambió mientras corría su batería (vuelve a ejecutarla), límite lleno o sin modelo juez para la batería de un tema |
| 422 | Campo no válido: el cuerpo lo nombra |
| 502 / 503 | genai-litellm no respondió o no tiene administración de guardarraíles: avisa a un administrador |
