# Especificación — Asistente de Reglamentos USS

Describe lo que el código hace hoy. Origen: [intent.md](intent.md). Trazabilidad: [idsd.md](idsd.md).

## 1. Requisitos funcionales

| ID | Requisito |
|----|-----------|
| RF-01 | Ingerir los PDF con texto de `data/raw`: extracción (PyMuPDF), limpieza, chunking por artículo (reglamentos) o por página (calendario, mallas). |
| RF-02 | Detectar PDF escaneados (menos de 50 caracteres por página en promedio), advertir y no indexarlos. |
| RF-03 | Asignar categoría CAT-01..CAT-05 a cada chunk y calcular un hash de su texto. |
| RF-04 | Re-ingesta incremental: omitir documentos sin cambios; reemplazar en una transacción los que cambiaron. |
| RF-05 | Recuperar con búsqueda híbrida (coseno + full-text en español, fusión RRF) y ruteo por categoría; hasta 6 fragmentos. |
| RF-06 | Responder "No encontré esa información…" sin llamar al LLM si ningún fragmento alcanza `MIN_SIMILITUD`, y normalizar a ese mismo mensaje cuando el LLM contesta que no encontró. |
| RF-07 | Generar la respuesta con el LLM local, solo a partir de los fragmentos, pidiendo citas `[n]`. |
| RF-08 | Web de una página: caja de pregunta, preguntas de ejemplo, indicador de carga y respuesta. |
| RF-09 | Citas desplegables `documento \| artículo \| página` con el fragmento; las marcadas `[n]` en la respuesta se separan de las recuperadas y no citadas. |
| RF-10 | Mensajes de error claros si Ollama, un modelo, la base de datos o la ingesta faltan. |
| RF-11 | Consulta por línea de comandos (`scripts/ask.py`). |
| RF-12 | `iniciar.ps1` levanta contenedor, modelos, entorno, ingesta y web con un comando; se puede repetir. |

## 2. Requisitos no funcionales

| ID | Requisito |
|----|-----------|
| RNF-01 | Todo local, sin API key. La web escucha solo en `127.0.0.1` y rechaza otros valores de `Host`. PostgreSQL publica en `127.0.0.1:15432`. |
| RNF-02 | Funciona en Windows 11 con 16 GB de RAM y 4 GB de VRAM. |
| RNF-03 | El modelo se cambia en `.env`, sin tocar código. |
| RNF-04 | El texto del modelo y de los PDF se muestra como texto, nunca como HTML. |
| RNF-05 | La pregunta admite entre 3 y 500 caracteres. |
| RNF-06 | `ruff check .` y `pytest` pasan; las pruebas no necesitan Ollama ni base de datos. |

## 3. Arquitectura

```
Ingesta (scripts/ingest.py --solo-pg)
  data/raw/*.pdf -> chunking.py (+ taxonomy.py) -> llm.embed (bge-m3) -> pgstore.py -> PostgreSQL + pgvector

Consulta
  static/index.html -> web.py (FastAPI) -> answer.responder
                                             |-- llm.embed (bge-m3, en CPU)
  scripts/ask.py ---------------------------> |-- pgstore.busqueda_hibrida (+ ruteo por categoría)
                                             |-- umbral MIN_SIMILITUD
                                             '-- llm.chat (Ollama, temperatura 0)
```

| Componente | Valor |
|------------|-------|
| LLM | `qwen2.5:3b` (`.env`), `num_ctx` 8192, temperatura 0 en las respuestas |
| Embeddings | `bge-m3`, 1024 dimensiones; en la consulta en CPU (`EMBED_QUERY_NUM_GPU=0`) |
| Modelos en memoria | `LLM_KEEP_ALIVE=30m`; la web los precarga al arrancar |
| Base de datos | `pgvector/pgvector:pg17` en el contenedor `pgvector-uss`, volumen `pgvector_uss` |
| Web | FastAPI + Uvicorn en `127.0.0.1:8000` |
| Motor de grafo | `rag_anything_engine.py`: existe, **no se ejecuta ni se verificó** |

## 4. Modelo de datos

Tabla `vectores_rag_uss` (DDL en `src/uss_rag/pgstore.py`, copia en `sql/schema.sql`):

| Columna | Tipo | Contenido |
|---------|------|-----------|
| `id` | SERIAL PK | |
| `chunk_id` | VARCHAR(120) único | documento + artículo o página + parte |
| `categoria_id` | VARCHAR(10) | CAT-01..CAT-05 |
| `seccion` | VARCHAR(255) | título del reglamento, mes o malla |
| `fuente` | VARCHAR(255) | nombre del PDF |
| `articulo` | VARCHAR(40) | "Artículo N" o nulo |
| `paginas` | INT[] | primera y última página **del archivo PDF** |
| `page_content` | TEXT | encabezado contextual + texto |
| `metadata_json` | JSONB | documento, tipo, URL, páginas, artículo, hash, categoría, sección |
| `content_hash` | VARCHAR(40) | hash del texto del chunk |
| `ingestado_en` | TIMESTAMPTZ | |
| `embedding` | VECTOR(1024) | índice HNSW coseno |
| `tsv` | TSVECTOR generado | índice GIN, configuración `spanish` |

Contenido medido tras la ingesta: **118 chunks de 6 documentos** (reglamento 64, calendario 40,
inscripción 2, tres mallas 4 cada una). Por categoría: CAT-01 43, CAT-02 20, CAT-03 42,
CAT-04 12, CAT-05 1.

## 5. Endpoints

### `GET /`
La página (`src/uss_rag/static/index.html`).

### `POST /api/preguntar`
Cuerpo: `{"pregunta": "..."}`.

```json
{
  "respuesta": "texto con [n]",
  "encontrada": true,
  "fuentes": [{"n": 1, "citada": true, "documento": "x.pdf", "articulo": "Artículo 41",
               "paginas": [13], "seccion": "...", "categoria": "CAT-01",
               "similitud": 0.68, "fragmento": "...", "url": "https://..."}],
  "segundos": 1.8,
  "modelo": "qwen2.5:3b"
}
```

| Código | Cuándo |
|--------|--------|
| 400 | `Host` distinto de `127.0.0.1`/`localhost` |
| 422 | pregunta vacía, de menos de 3 o más de 500 caracteres |
| 503 | Ollama inalcanzable, falta un modelo, base de datos apagada o sin ingesta (`detail` dice qué hacer) |
| 502 / 504 | error de Ollama / tiempo agotado (600 s) |
| 500 | error inesperado (detalle en la consola del servidor) |

### `GET /api/salud`
`{"ok", "base_datos": {"ok", "detalle", "chunks"}, "ollama": {"ok", "detalle"}, "modelo"}`.

## 6. Criterios de aceptación

Verificados en el equipo de referencia con `qwen2.5:3b`.

| ID | Criterio | Cómo verificar | Resultado |
|----|----------|----------------|-----------|
| CA-01 | Arranque desde cero con un comando | Sin contenedor, volumen, `.venv` ni `.env`: `iniciar.ps1` y luego `/api/salud` | Cumple (modelos de Ollama e imagen Docker ya descargados) |
| CA-02 | Segunda ejecución no re-ingesta | Repetir `iniciar.ps1`: "sin cambios, se omite" | Cumple |
| CA-03 | La ingesta produce 118 chunks | `/api/salud` → `chunks` | Cumple |
| CA-04 | Al menos 5 preguntas reales desde la web con citas que calzan con el PDF | Preguntas de [demo.md](demo.md), abrir el PDF en la página citada | Cumple para las preguntas de demo.md. **No cumple en general** (ver §8) |
| CA-05 | Pregunta sin respuesta → "No encontré…" sin citas | Casino, beca | Cumple |
| CA-06 | Bajo el umbral no se llama al LLM | `tests/test_respuesta.py` | Cumple |
| CA-07 | Base de datos apagada → mensaje claro | `docker stop pgvector-uss` y preguntar | Cumple |
| CA-08 | Ollama inalcanzable → mensaje claro | Servidor con `OLLAMA_HOST` a un puerto cerrado | Cumple (no se detuvo el Ollama real) |
| CA-09 | Solo escucha en 127.0.0.1 | `netstat -ano \| findstr :8000` | Cumple |
| CA-10 | Lint y pruebas | `ruff check .` ; `pytest` | Cumple (10 pruebas) |
| CA-11 | Sin desplazamiento horizontal en 390 px de ancho | Página en ventana angosta | Cumple |

La prueba en navegador se hizo automatizando Microsoft Edge, no a mano.

## 7. Mediciones: `qwen2.5:7b` contra `qwen2.5:3b`

Mismas 9 preguntas, mismo contexto recuperado, temperatura 0, RTX 2050 de 4 GB.

| | 7b | 3b |
|---|---|---|
| Tamaño cargado / parte en GPU | 5,4 GB / 42 % | 2,3 GB / 100 % |
| Promedio por pregunta, embedding en GPU (código original) | 41,6 s (25–64) | 11,4 s (10–14) |
| Promedio por pregunta, embedding en CPU (actual) | 21,8 s (5–51) | 3,3 s (1–6) |

Con el embedding en GPU, `bge-m3` y el LLM no caben juntos y Ollama recargaba modelos en cada
consulta. Es una sola pasada por modelo: sirve para elegir, no como benchmark.

| Pregunta | 7b | 3b |
|----------|----|----|
| Reprobar un ramo | Cita Art. 40; "puedes reprobar… tres veces antes de" confunde el sentido | Fiel al texto, pero **inestable** (§8) |
| Nota mínima ("¿Cuál es la nota mínima…?") | Correcta, 4.0 | **Falla: "es de [3]", sin la nota** |
| Suspensión de estudios | 45 y 30 días; añade fecha del calendario; omite asignaturas anuales | Solo 45 días; omite trimestral y anual |
| Segundo semestre | Correcta (3 de agosto de 2026) | Correcta |
| Reprobar examen de título | Completa | Omite la aprobación de la Vicerrectoría y atribuye texto del Art. 59 al Art. 60 |
| Duración Informática | Correcta, mal redactada | Correcta |
| Plazo de notas | Completa | Omite el caso de la Solemne Recuperativa |
| Beca de excelencia / casino | "No encontré" | "No encontré" |

**Decisión:** `qwen2.5:3b` para la demo, porque 22 s de promedio (hasta 51 s) no se sostiene en 3 a
5 minutos. **El 7b responde mejor.** Si importa más la calidad que la espera, cambiar
`LLM_MODEL=qwen2.5:7b` en `.env`.

## 8. Fallos conocidos

1. **Respuestas inestables con el 3b.** "¿Cuántas veces puedo reprobar un ramo antes de la
   eliminación?" (el ejemplo del informe) respondió "No encontré" en 2 de 6 intentos de una
   tanda y en 9 de 9 de otra, con el prompt idéntico. En esas repeticiones, la primera llamada tras
   cargar el modelo acertaba y las siguientes no; la causa probable es la reutilización de la caché
   de prompt de Ollama (inferencia, no comprobada en sus registros).
2. **"¿Qué pasa si repruebo un ramo tres veces?"** responde con las reglas del examen de título
   (Art. 59) en vez de la causal de eliminación (Art. 40). Es una respuesta **incorrecta**.
3. "¿Cuál es la nota mínima para aprobar un curso?" omite la nota. "¿Con qué nota se aprueba un
   ramo?" sí la da.
4. Las citas `[n]` las escribe el modelo y pueden estar mal asignadas (examen de título; causales
   de eliminación). El fragmento mostrado sí es el del documento indicado.
5. El 3b suele no mencionar excepciones ni derechos asociados (p. ej. la permanencia del Art. 41
   al hablar de reprobación), aunque el prompt lo pide.
6. Se probó añadir una regla al prompt para el fallo 3: lo corregía, pero hacía responder "No
   encontré" a reprobación y suspensión. Se descartó; el prompt no cambió.
7. La página citada es la del archivo PDF. En el reglamento, el número impreso al pie es uno menos
   (la portada no se numera).
8. Becas y convivencia (escaneados) no se pueden consultar.
9. El hash de re-ingesta cubre solo el texto: un cambio de taxonomía o de metadatos requiere
   `ingest.py --solo-pg --forzar`.
10. La web atiende bien a un usuario; no se probó con varios a la vez.

## 9. Diferencias con el informe (`informe_RAG.pdf`)

| Informe | Código / medición |
|---------|-------------------|
| LLM `qwen2.5:7b`, cabe en 8 GB de VRAM | Este equipo tiene 4 GB: se usa `qwen2.5:3b` |
| No menciona dónde corren los embeddings | La pregunta se vectoriza en CPU y los modelos quedan cargados 30 min (nuevo) |
| 8 PDF, "~150 páginas" | Los 8 PDF suman 113 páginas |
| CAT-05 queda vacía | Tiene 1 chunk: Art. 10 del reglamento de docencia |
| El umbral evita responder sin evidencia | Casino (similitud 0,43) y beca (0,52) superan el umbral 0,35; las frena el prompt. El umbral solo actuó con preguntas muy ajenas |
| Ingesta en ~1 minuto con GPU de 8 GB | 70 s en la primera ejecución en este equipo |
| El diagrama menciona consulta "CLI / web" | La web no existía; se agregó ahora |
| Motor de grafo como alternativa opcional | No se ejecutó |
| Ragas, re-ranking, OCR | No implementados (trabajo futuro) |

## 10. Trabajo futuro

OCR, re-ranking, evaluación con Ragas, calibración de `MIN_SIMILITUD`, motor de grafo, tablas de
mallas y calendario, y un modelo mayor o por API.
