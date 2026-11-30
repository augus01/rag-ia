# IDSD — Intent-Driven Software Development

Cada pieza del sistema debe poder seguirse en una cadena:

**intención** ([intent.md](intent.md)) → **especificación** ([spec.md](spec.md)) →
**implementación** (código) → **verificación** (prueba o comprobación).

Una intención sin verificación no está terminada; código que no sale de ninguna intención sobra.

Nota sobre el orden real: el pipeline de ingesta y consulta ya existía cuando se escribió este
documento, así que su trazabilidad se reconstruyó a partir del código. La web, el script y las
pruebas se escribieron en la misma iteración que la especificación.

## Intenciones

| ID | Intención |
|----|-----------|
| I-1 | Encontrar la norma aunque se pregunte en lenguaje coloquial |
| I-2 | Que cada respuesta se pueda verificar en el documento oficial |
| I-3 | No inventar: decir cuándo la información no está |
| I-4 | Que cualquiera lo pueda usar sin la terminal |
| I-5 | Que corra local en el equipo de referencia, sin API key |
| I-6 | Que levantarlo y diagnosticarlo sea simple |

## Matriz de trazabilidad

| Intención | Especificación | Implementación | Verificación | Estado |
|-----------|----------------|----------------|--------------|--------|
| I-1 | RF-01, RF-03 | `chunking.py`, `taxonomy.py`, `scripts/ingest.py` | `tests/test_chunking.py`; 118 chunks (CA-03) | Cumple |
| I-1 | RF-05 | `pgstore.busqueda_hibrida`, `answer.responder` | Preguntas de demo.md traen el artículo correcto | Parcial: sin set de evaluación |
| I-1 | RF-07 | `answer.INSTRUCCIONES`, `llm.chat` | Comparación 7b/3b (spec §7) | **Parcial**: fallos 1, 2, 3 y 5 |
| I-2 | RF-07, RF-09 | `answer._cita`, `web._fuente`, `index.html` | CA-04; `test_web_devuelve_respuesta_y_cita` | **Parcial**: el modelo puede asignar mal `[n]` |
| I-3 | RF-06 | `answer.responder` | `tests/test_respuesta.py`, CA-05, CA-06 | Cumple en lo probado |
| I-3 | RF-02 | `chunking.es_escaneado` | `test_pdf_sin_texto_se_advierte_y_no_se_indexa` | Cumple |
| I-4 | RF-08, RF-09 | `web.py`, `static/index.html` | CA-04, CA-11; `test_web_sirve_la_pagina_y_valida_la_pregunta` | Cumple |
| I-4 | RF-11 | `scripts/ask.py` | Sin prueba propia: usa el mismo `responder` | Parcial |
| I-5 | RNF-01, RNF-04 | `web.py` (TrustedHost), `iniciar.ps1`, `textContent` | CA-09; prueba de `Host` ajeno | Cumple |
| I-5 | RNF-02, RNF-03 | `config.py`, `llm.py`, `.env.example` | Mediciones spec §7 | Cumple |
| I-6 | RF-04, RF-12 | `iniciar.ps1`, `pgstore.reemplazar_documento` | CA-01, CA-02 (manual) | Cumple; sin prueba del reemplazo al cambiar un documento |
| I-6 | RF-10 | `web.py` | `test_web_explica_los_servicios_apagados`, CA-07, CA-08 | Cumple |

## Cómo usarlo en el próximo cambio

1. Escribir o ajustar la intención y el criterio de éxito en `intent.md`.
2. Traducirlo a un requisito y a un criterio de aceptación comprobable en `spec.md`.
3. Implementar.
4. Verificar, y anotar el resultado en esta matriz, también cuando es "no cumple".

Siguiente paso natural: el set de 20 a 30 preguntas con artículo esperado. Convertiría los estados
"Parcial" de I-1 e I-2 en cifras y permitiría comparar modelos y prompts sin juzgar a ojo.
