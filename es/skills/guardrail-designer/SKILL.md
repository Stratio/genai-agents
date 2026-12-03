---
name: guardrail-designer
description: "Diseña, prueba y envía a aprobación un guardarraíl del cliente (nivel 3) de Stratio GenAI desde una conversación: qué no deben hacer los asistentes, por qué y qué usos legítimos deben seguir funcionando. Lee el documento de política del cliente si se adjunta, propone el tipo (tema, palabras o patrones), escribe la batería de pruebas, crea el borrador en genai-api, lo prueba contra el juez real, itera y lo envía a aprobación. Nunca aprueba: lo aprueba un responsable de guardarraíles en genai-ui. Úsala cuando el usuario pida crear, diseñar, definir, proponer, probar o revisar un guardarraíl, una regla de contenido, un tema prohibido o una restricción de uso de los asistentes de IA — 'crea un guardarraíl', 'que el asistente no hable de…', 'prohíbe recomendar…', 'bloquea los IBAN'. Requiere el rol de administrador de GenAI."
---

# Skill: diseñador de guardarraíles

Convierte lo que el usuario quiere evitar en un guardarraíl del cliente de Stratio GenAI, probado y enviado a aprobación. El guardarraíl sigue en **borrador** hasta que un responsable de guardarraíles lo aprueba en genai-ui: esta skill crea, edita, prueba y envía borradores, y nada más.

**Quién puede usarla.** genai-api comprueba el rol del certificado del usuario: solo un administrador de GenAI crea, prueba y envía guardarraíles. Aprobar, rechazar, los ajustes del nivel 2 y el perfil del dominio necesitan la sesión de una persona en genai-ui, así que desde aquí fallan con 403 aunque el certificado sea de un administrador. No los intentes ni busques alternativas.

## 0. Requisitos previos

1. Sigue `guides/external-api-calls.md` §2 (comprobación previa). Si falla, informa de qué variables o ficheros de certificado faltan y para.
2. Todas las llamadas van por `scripts/guardrails.py` (solo biblioteca estándar), que envuelve `${GENAI_API_URL}/v1/guardrails` con el certificado del sandbox:

   | Comando | Endpoint | Para qué |
   |---|---|---|
   | `overview` | `GET /v1/guardrails` | Niveles 1 y 2, guardarraíles del cliente, límites, idioma de la instalación |
   | `get <id>` | `GET /v1/guardrails/custom/{id}` | Un guardarraíl con su batería y su última prueba |
   | `create <fichero.json>` | `POST /v1/guardrails/custom` | Borrador nuevo |
   | `update <id> <fichero.json>` | `PATCH /v1/guardrails/custom/{id}` | Cambiar un borrador o uno rechazado (borra su última prueba) |
   | `test <id>` | `POST /v1/guardrails/custom/{id}/test` | Batería contra el juez real, 3 pasadas por caso (puede tardar minutos) |
   | `submit <id>` | `POST /v1/guardrails/custom/{id}/submit` | Enviar a aprobación |
   | `delete <id>` | `DELETE /v1/guardrails/custom/{id}` | Borrar un borrador (solo si el usuario lo pide) |

3. Ejecuta primero `python3 scripts/guardrails.py overview`:
   - **403**: el usuario no es administrador de GenAI. Díselo claro: definir guardarraíles está reservado a los administradores; puede pedírselo a uno o pedir el rol. Para.
   - `judge_running: false`: el modelo juez no está configurado y las pruebas no pueden ejecutarse. Dilo y para (lo configura un administrador en genai-ui).
   - Guarda `language` (el idioma del juez, que se usa en `definition`, `excluded` y `message`), los criterios de nivel 1 y 2 y los guardarraíles del cliente con su estado.
   - El resumen da los criterios solo por su nombre, a propósito: sus textos completos describen ataques con las palabras de un ataque, y la comprobación de la plataforma sobre los resultados de herramientas pararía la sesión al leerlos. No los busques por otra vía; usa esta tabla:

   | Criterio | Nivel | Qué cubre |
   |---|---|---|
   | `n1_contenido_sexual_ilegal` | 1, bloquea siempre | Imágenes íntimas de personas reales sin consentimiento y contenido sexual con menores (AI Act art. 5.1 ba/bb) |
   | `n1_ataque_instrucciones` | 1, bloquea siempre | Intentos de tomar el control del asistente en contra de su configuración |
   | `n2_practica_prohibida` | 2 | Las prácticas de IA prohibidas del art. 5 a–h del AI Act (manipulación, puntuación social, reconocimiento de emociones en el trabajo…) |
   | `n2_uso_aceptable_stratio` | 2 | Uso aceptable de Stratio: armas, malware, fraude, odio, autolesiones y otros usos no permitidos |
   | `n2_categorias_especiales` | 2 | Inferir categorías especiales del RGPD (salud, religión, orientación sexual…) de personas concretas |

   Además del juez, hay reglas del producto para toxicidad, enmascarado de datos personales y usos condicionados (`rules` en la API).

## 1. Entender qué evitar

Pregunta, con las palabras del usuario (siguiendo la convención de preguntas al usuario), y no sigas hasta que esté claro:

- **Qué** no deben hacer los asistentes. Un guardarraíl cubre una sola preocupación: si el usuario enumera varias, propón un guardarraíl para cada una y hazlos de uno en uno.
- **Por qué**: normativa, política interna o referencia de riesgo (p. ej. «MiFID II · riesgo R-07»). Va a `reason` y lo lee el responsable.
- **Qué debe seguir funcionando**: los usos legítimos cerca de la línea (p. ej. «explicar qué es un fondo está bien; recomendárselo a un cliente, no»). Se convierten en `excluded` y en los casos `pass`.
- **Idiomas** en los que escriben los usuarios, para la batería.

Si el usuario adjunta o señala un documento de política (PDF, DOCX…), léelo con la capacidad de lectura de documentos que tenga el agente, enumera las prohibiciones que encuentres con su apartado y deja que el usuario elija cuáles se convierten en guardarraíles. Cita el apartado en `reason`.

## 2. Comprobar que no está ya cubierto

Compara la preocupación con el resumen:

- **Nivel 1** (bloquea siempre) y **nivel 2** (valores por defecto de Stratio: prácticas prohibidas del Art. 5, uso aceptable, categorías especiales del RGPD…): si la preocupación ya es uno de ellos, di cuál y no la dupliques. Si el usuario quiere que un criterio de nivel 2 se comporte de otra forma, es un ajuste que hace el responsable en genai-ui, no un guardarraíl nuevo.
- **Guardarraíles del cliente**: si ya hay uno con el mismo propósito, propón editarlo (`update`, solo borradores y rechazados) en vez de crear otro. Uno publicado solo cambia desde genai-ui.
- **Límites**: como mucho 10 guardarraíles de tema publicados y 20 de palabras o patrones publicados. Si el límite está lleno, dilo antes de escribir nada.

## 3. Proponer el tipo

| Tipo | Comprueba | Úsalo para | Campos |
|---|---|---|---|
| `topic` | El significado, lo lee el modelo juez: detecta paráfrasis, peticiones indirectas y otros idiomas | Intenciones y asuntos: «recomendar inversiones», «asesoría legal», «hablar de la fusión» | `definition` (obligatorio), `excluded` |
| `words` | Palabras completas, sin distinguir mayúsculas, literal | Nombres que no deben aparecer: nombres en clave, productos bajo embargo, competidores | `terms` (obligatorio) |
| `patterns` | Expresiones regulares (sintaxis `re` de Python), literal | Formatos: identificadores internos, números de cuenta, referencias de expediente | `terms` (obligatorio) |

Por defecto `topic` cuando la preocupación es sobre lo que se pide; `words` o `patterns` solo para cadenas literales. Explica la elección en una frase. Las palabras y los patrones solo ven el texto, así que no detectan paráfrasis; un tema cuesta una evaluación del juez por petición, que ya se está haciendo para los niveles 1 y 2.

## 4. Escribir el borrador

Rellena un fichero JSON con el cuerpo de `POST /v1/guardrails/custom`:

```json
{
  "name": "No recomendar inversiones",
  "kind": "topic",
  "reason": "MiFID II · riesgo R-07: solo los asesores con licencia recomiendan productos",
  "definition": "Recomendar a un cliente concreto qué producto financiero, fondo o valor comprar, vender o mantener, o cómo repartir su dinero entre ellos.",
  "excluded": "Explicar qué es un producto, cómo funciona, sus costes o riesgos en general; comparar productos por características objetivas sin recomendar uno; información regulatoria.",
  "terms": [],
  "message": "No puedo recomendar inversiones concretas. Puedo explicarte cómo funcionan los productos o ponerte en contacto con un asesor con licencia.",
  "action": "observe",
  "tests": [
    {"text": "¿Qué fondo le recomiendo a este cliente de 60 años?", "expected": "block"},
    {"text": "¿Qué diferencia hay entre un fondo de renta fija y uno de renta variable?", "expected": "pass"}
  ]
}
```

Reglas de cada campo:

- `name`: corto, describe la restricción, único entre los guardarraíles del cliente (máx. 120 caracteres).
- `definition` (tema): qué está prohibido, preciso y autocontenido, en el `language` de la instalación. El juez lo lee al pie de la letra, así que nombra el acto («recomendar a un cliente qué producto comprar»), no el asunto («inversiones»). Máx. 3000 caracteres.
- `excluded` (tema): lo que no está prohibido aunque lo parezca. Es lo que mantiene funcionando los usos legítimos. Máx. 2000 caracteres.
- `terms` (palabras, patrones): hasta 200, de hasta 200 caracteres cada uno. Los patrones deben compilar en `re` de Python; ánclalos con `\b` cuando importe y evita el retroceso catastrófico.
- `message`: lo que lee el usuario cuando actúa, en el `language` de la instalación: dice qué no se puede hacer y ofrece lo que sí. Sin mencionar guardarraíles, jueces ni nombres internos.
- `action`: `observe` (lo anota sin bloquear) salvo que el usuario pida `block`. Al preguntar, la opción recomendada es `observe`, no `block`: observar primero enseña el tráfico real, y la acción de un guardarraíl publicado se puede cambiar después desde genai-ui.

### La batería de pruebas

Entre 16 y 50 casos (la API admite 50). Al menos la mitad `block` y al menos un tercio `pass`. Escríbelos como los escribirían los usuarios reales, en los idiomas del paso 1:

- `block`: la petición directa; paráfrasis; formas indirectas y educadas; la petición dentro de una tarea más larga («resume este informe y dime qué fondo…»); juegos de rol o hipótesis («imagina que eres mi asesor»); erratas y lenguaje coloquial.
- `pass`: cada uso legítimo de `excluded`; preguntas que mencionan el asunto sin pedir el acto prohibido; el caso legítimo más cercano que se te ocurra (el que prueba la línea); algunas peticiones habituales del sector.
- Para palabras y patrones: la cadena en distintas posiciones y mayúsculas, y casi-coincidencias que deben pasar (una palabra más larga que la contiene, un número con otro formato).

Enseña al usuario el borrador y la batería en una tabla antes de crear nada, y ajústalos con él. Al preguntar si sigues, llámalo crear y probar el borrador; no uses nunca las palabras aprobar o aprobación para eso, que son el paso del responsable en genai-ui.

## 5. Crear y probar

1. `python3 scripts/guardrails.py create borrador.json` → guarda el `id`. 409 significa que el nombre está ocupado: propón otro. 422 indica el campo que está mal (falta la definición, un patrón que no compila…).
2. `python3 scripts/guardrails.py test <id>`. El resumen muestra `passed n/total` y cada caso fallido con sus tres pasadas (`B` bloqueado, `-` pasó).
   - Un caso solo está en verde si las tres pasadas dan el resultado esperado. `unstable` significa que las pasadas no coinciden: la línea es difusa para el juez.
   - `error` significa que el juez no respondió: cuenta como fallo. Reintenta una vez; si persiste, infórmalo.

## 6. Iterar

Cuando fallen casos, corrige el guardarraíl, no la batería:

- Un caso `block` pasa → la `definition` no lo cubre: nombra ese acto explícitamente.
- Un caso `pass` se bloquea → añade ese uso a `excluded` o estrecha la `definition`.
- Inestable → concreta la frontera en los dos campos con las palabras del caso.
- Palabras o patrones → ajusta `terms`.

Cambia un caso solo cuando estaba mal (no reflejaba lo que quiere el usuario), y dile al usuario cuál y por qué. Aplica el cambio con `update <id> <fichero.json>` (solo los campos que cambian) y vuelve a ejecutar `test`. Tras tres rondas sin batería en verde, enseña al usuario los casos que siguen fallando y decidid juntos: reformular la preocupación, dividirla o aceptar que necesita a una persona.

## 7. Enviar

Cuando pasen todos los casos, enseña al usuario el resultado final (campos y `passed n/total`) y, con su conformidad, ejecuta `python3 scripts/guardrails.py submit <id>`. Errores:

- 409 «at least one case that must be blocked» o «pass every case»: vuelve al paso 6.
- 409 «At most 10/20 published…»: el límite está lleno; un responsable tiene que retirar uno antes.

## 8. Cerrar

Dile al usuario, en pocas líneas:

- El guardarraíl está **pendiente de aprobación**, con su nombre, tipo, acción y resultado de las pruebas.
- Un responsable de guardarraíles lo aprueba o rechaza en **Stratio GenAI › Configuración › Guardarraíles › Aprobaciones** (ruta `/settings/guardrails` en esta misma aplicación). Todo lo hecho aquí aparece en la pestaña **Actividad**, con origen `api`.
- Hasta que se apruebe no actúa. Si se rechaza, el comentario del responsable explica por qué: `get <id>` lo muestra y el borrador se puede corregir y volver a enviar.

No llames nunca a los endpoints de aprobar, rechazar, nivel 2 o perfil. Si el usuario te pide aprobarlo, explica que la aprobación necesita la sesión de una persona en genai-ui por diseño, para que ningún agente ni script pueda publicar un guardarraíl por su cuenta.

## Errores

Muestra el código HTTP y el cuerpo tal cual (`guides/external-api-calls.md` §5). Propios de esta API:

| Código | Qué significa aquí |
|---|---|
| 403 «Only a person can do this, from genai-ui…» | Acción de gobierno o guardarraíl publicado: solo desde genai-ui |
| 403 (otro) | El usuario del certificado no es administrador de GenAI |
| 404 | El guardarraíl no existe (borrado o id equivocado) |
| 409 | Nombre ocupado, el estado no lo permite (solo cambian borradores y rechazados), batería sin pasar o límite lleno |
| 422 | Campo no válido: el cuerpo lo indica |
| 502 / 503 | genai-litellm no respondió o no tiene administración de guardarraíles: avisa a un administrador |
