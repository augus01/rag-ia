# Asistente de Reglamentos USS — RAG con RAG-Anything + pgvector

Asistente que responde preguntas de estudiantes de la Universidad San Sebastián sobre el
**reglamento académico, titulación, calendario académico y mallas**, citando documento,
artículo y página. Ejemplo:

```
> ¿Cuántas veces puedo pedir permanencia si estoy en causal de eliminación?
[1] Los estudiantes en causal de eliminación tendrán derecho a solicitar al Consejo de Carrera y/o
Consejo de Facultad, su permanencia en la Universidad, hasta en dos oportunidades, [...]
  [1] reglamento_docencia_pregrado_DR105bis_2024.pdf | Artículo 41 | pág. 13
```

Todo corre **local y sin API key**: LLM `qwen2.5:3b` y embeddings `bge-m3` vía Ollama.

## Inicio rápido (Windows)

Requisitos: Docker Desktop, [Ollama](https://ollama.com) y [uv](https://docs.astral.sh/uv/).
Si falta alguno:

```powershell
winget install --id Docker.DockerDesktop -e
winget install --id Ollama.Ollama -e
winget install --id astral-sh.uv -e
```

Luego, desde la carpeta del repo:

```powershell
powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
```

El script crea o arranca el contenedor pgvector, descarga los modelos que falten, crea `.venv` y
`.env` si no existen, ingesta (incremental) y abre la web en <http://127.0.0.1:8000>. `Ctrl+C` la
detiene. Opciones: `-Puerto 8001`, `-SinNavegador`. La primera vez descarga varios GB.

La web tiene preguntas de ejemplo, indicador de carga y citas desplegables
(documento | artículo | página) con el fragmento. Escucha solo en `127.0.0.1`.

Documentos: [intent.md](intent.md) · [spec.md](spec.md) · [idsd.md](idsd.md) · [demo.md](demo.md).

**Antes de confiar en una respuesta, abre la cita.** El modelo es pequeño: puede omitir detalles,
citar el fragmento equivocado o no encontrar algo que sí está. Fallos medidos en [spec.md](spec.md) §8.

## Modelo

| Modelo | En una GPU de 4 GB | Promedio por pregunta (9 preguntas) |
|--------|--------------------|-------------------------------------|
| `qwen2.5:3b` (elegido) | 100 % en GPU | 3,3 s |
| `qwen2.5:7b` | 42 % en GPU | 21,8 s, responde mejor |

Se cambia con `LLM_MODEL` en `.env`. Si ya tenías un `.env`, el script no lo modifica: añade
`LLM_KEEP_ALIVE=30m` y `EMBED_QUERY_NUM_GPU=0` desde `.env.example`.

## Arquitectura

```
PDFs oficiales uss.cl (data/raw, fuentes.json con URL)
        │  PyMuPDF  →  limpieza NLP (regex)  →  chunk por ARTÍCULO / página  →  taxonomía CAT-01..05
        ├──────────────► (A) bge-m3 → PostgreSQL + pgvector (HNSW + tsvector español + JSONB)
        └──────────────► (B) opcional: RAG-Anything / LightRAG, grafo de conocimiento
Pregunta ─► embedding ─► búsqueda híbrida (coseno + full-text, RRF) + ruteo por categoría
        ─► umbral de similitud (si no hay evidencia → "no encontrado", sin LLM)
        ─► prompt acotado + contexto numerado → qwen2.5:3b (temp 0) → respuesta con citas [n]
```

| Categoría | Contenido |
|---|---|
| CAT-01 | Reglamento académico (docencia de pregrado: inscripción, evaluación, eliminación) |
| CAT-02 | Egreso, graduación y titulación |
| CAT-03 | Calendario académico 2026 |
| CAT-04 | Mallas curriculares y planes de estudio |
| CAT-05 | Convivencia, becas y bienestar estudiantil |

Dos motores de consulta:
- `--motor pg` (por defecto): pgvector + búsqueda híbrida + filtros por categoría (pauta Solemne II).
- `--motor grafo`: RAG-Anything en modo `mix` (grafo de conocimiento + vectores), útil para preguntas
  que relacionan varios artículos. **Opcional, no se usa en la web y no se verificó en este equipo.**

## Puesta en marcha manual

Lo mismo que hace `iniciar.ps1`, paso a paso:

```powershell
# 1. Modelos locales
ollama pull qwen2.5:3b
ollama pull bge-m3

# 2. PostgreSQL + pgvector (puerto 15432; el 5433 lo ocupa otro Postgres en WSL)
docker run -d --name pgvector-uss -e POSTGRES_USER=uss -e POSTGRES_PASSWORD=uss_rag `
  -e POSTGRES_DB=rag_uss -p 127.0.0.1:15432:5432 -v pgvector_uss:/var/lib/postgresql/data `
  pgvector/pgvector:pg17

# 3. Entorno Python 3.12 (MinerU no soporta 3.14)
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
copy .env.example .env

# 4. Ingesta, web y consultas
.venv\Scripts\python.exe scripts\ingest.py --solo-pg
.venv\Scripts\python.exe -m uvicorn uss_rag.web:app --app-dir src --host 127.0.0.1 --port 8000
.venv\Scripts\python.exe scripts\ask.py "¿cuándo empiezan las clases del segundo semestre?"
.venv\Scripts\python.exe scripts\ask.py --categoria CAT-02 "¿qué necesito para titularme?"

# Motor de grafo (opcional, lento; no verificado)
.venv\Scripts\python.exe scripts\ingest.py --solo-grafo
.venv\Scripts\python.exe scripts\ask.py --motor grafo "¿qué pasa si repruebo un ramo 3 veces?"
```

La re-ingesta es **incremental**: compara el hash de cada chunk; si un documento cambió, borra e
inserta sus vectores en una sola transacción (invalidación por documento).

## Desarrollo

```powershell
uv pip install --python .venv\Scripts\python.exe -r requirements-dev.txt
.venv\Scripts\ruff.exe check .
.venv\Scripts\python.exe -m pytest
```

## Estructura

```
data/raw/            PDFs oficiales descargados de uss.cl
data/fuentes.json    URL de origen y fecha de descarga de cada PDF
data/processed/      chunks generados (JSON, para inspección/auditoría)
src/uss_rag/
  config.py          configuración (.env)
  chunking.py        extracción PyMuPDF, limpieza NLP, chunking por artículo/página
  taxonomy.py        taxonomía CAT-01..05 (por chunk y ruteo de preguntas)
  pgstore.py         esquema pgvector (HNSW, GIN tsvector, JSONB) y búsqueda híbrida RRF
  llm.py             LLM y embeddings Ollama (firmas compatibles con LightRAG)
  answer.py          recuperación + prompt acotado + generación con citas
  web.py             FastAPI: página, /api/preguntar y /api/salud
  static/index.html  interfaz web (una sola página)
  rag_anything_engine.py   integración RAG-Anything (insert_content_list + aquery mix)
scripts/ingest.py, scripts/ask.py
iniciar.ps1          levanta todo con un comando
tests/               pruebas mínimas (no requieren Ollama ni base de datos)
sql/schema.sql       DDL equivalente para revisión
```

Pendientes: ver [TAREAS.md](TAREAS.md).
