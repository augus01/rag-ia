"""Interfaz web del Asistente de Reglamentos USS (FastAPI).

    .venv\\Scripts\\python.exe -m uvicorn uss_rag.web:app --app-dir src --host 127.0.0.1 --port 8000

Sirve una sola página (static/index.html) y dos endpoints JSON:
    POST /api/preguntar   -> llama a uss_rag.answer.responder
    GET  /api/salud       -> estado de PostgreSQL y Ollama
"""
from __future__ import annotations

import logging
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import ollama
import psycopg
from fastapi import FastAPI, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator

from . import answer, config, llm, pgstore

log = logging.getLogger("uvicorn.error")
PAGINA = Path(__file__).with_name("static") / "index.html"
RE_CITAS = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")

MSG_OLLAMA = (f"No se puede hablar con Ollama en {config.OLLAMA_HOST}. "
              "Abre la aplicación Ollama (o ejecuta 'ollama serve') y vuelve a preguntar.")
MSG_BD = ("No se puede conectar a la base de datos. Comprueba que Docker Desktop esté abierto "
          "y ejecuta: docker start pgvector-uss")
MSG_SIN_INGESTA = ("La base de datos está vacía. Ejecuta: "
                   ".venv\\Scripts\\python.exe scripts\\ingest.py --solo-pg")


class Pregunta(BaseModel):
    pregunta: str = Field(max_length=500)

    @field_validator("pregunta")
    @classmethod
    def no_vacia(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("La pregunta está vacía o es demasiado corta.")
        return v


async def _calentar() -> None:
    """Carga los modelos antes de la primera pregunta. Si falla, la app arranca igual."""
    try:
        await llm.embed(["hola"], num_gpu=config.EMBED_QUERY_NUM_GPU)
        # generate sin prompt solo carga el modelo; mismo num_ctx que en las consultas
        await ollama.AsyncClient(host=config.OLLAMA_HOST, timeout=600).generate(
            model=config.LLM_MODEL, options={"num_ctx": config.LLM_NUM_CTX},
            keep_alive=config.LLM_KEEP_ALIVE)
        log.info("Modelos cargados: %s y %s", config.LLM_MODEL, config.EMBED_MODEL)
    except Exception as e:  # noqa: BLE001 - el error real se muestra al preguntar
        log.warning("No se pudieron precargar los modelos: %s", e)


@asynccontextmanager
async def _vida(_: FastAPI):
    await _calentar()
    yield


app = FastAPI(title="Asistente de Reglamentos USS", lifespan=_vida,
              docs_url=None, redoc_url=None, openapi_url=None)
# Además de escuchar solo en 127.0.0.1, se rechazan otros Host (evita DNS rebinding).
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])


@app.get("/")
def pagina() -> FileResponse:
    return FileResponse(PAGINA, headers={"Cache-Control": "no-store"})


def _fuente(n: int, f: dict, citadas: set[int]) -> dict:
    return {
        "n": n,
        "citada": n in citadas,
        "documento": f["fuente"],
        "articulo": f.get("articulo"),
        "paginas": f.get("paginas") or [],
        "seccion": f.get("seccion"),
        "categoria": f.get("categoria_id"),
        "similitud": round(float(f["similitud"]), 3),
        # sin el encabezado contextual que se antepone al vectorizar
        "fragmento": f["page_content"].split("[Contenido]:\n", 1)[-1],
        "url": (f.get("metadata_json") or {}).get("url") or None,
    }


@app.post("/api/preguntar")
async def preguntar(p: Pregunta) -> dict:
    t0 = time.perf_counter()
    try:
        r = await answer.responder(p.pregunta)
    except psycopg.errors.UndefinedTable as e:
        raise HTTPException(503, MSG_SIN_INGESTA) from e
    except psycopg.OperationalError as e:
        log.warning("Base de datos: %s", e)
        raise HTTPException(503, MSG_BD) from e
    except httpx.TimeoutException as e:
        raise HTTPException(504, "El modelo tardó demasiado en responder. Intenta de nuevo.") from e
    except (ConnectionError, httpx.TransportError) as e:
        log.warning("Ollama: %s", e)
        raise HTTPException(503, MSG_OLLAMA) from e
    except ollama.ResponseError as e:
        log.warning("Ollama: %s", e)
        if e.status_code == 404:
            raise HTTPException(503, f"Falta un modelo en Ollama. Ejecuta: ollama pull {config.LLM_MODEL} "
                                     f"y ollama pull {config.EMBED_MODEL}") from e
        raise HTTPException(502, f"Ollama devolvió un error: {e.error}") from e
    except Exception as e:
        log.exception("Error inesperado al responder")
        raise HTTPException(500, "Error inesperado. Revisa la ventana del servidor.") from e

    citadas = {int(n) for grupo in RE_CITAS.findall(r.texto) for n in grupo.split(",")}
    return {
        "respuesta": r.texto,
        "encontrada": r.texto != answer.NO_ENCONTRADO,
        "fuentes": [_fuente(i, f, citadas) for i, f in enumerate(r.fuentes, 1)],
        "segundos": round(time.perf_counter() - t0, 1),
        "modelo": config.LLM_MODEL,
    }


@app.get("/api/salud")
async def salud() -> dict:
    bd = {"ok": False, "detalle": MSG_BD, "chunks": 0}
    try:
        with pgstore.conectar() as conn:
            n = conn.execute(f"SELECT COUNT(*) FROM {config.PG_TABLE}").fetchone()[0]
        bd = {"ok": n > 0, "detalle": "" if n else MSG_SIN_INGESTA, "chunks": n}
    except psycopg.errors.UndefinedTable:
        bd["detalle"] = MSG_SIN_INGESTA
    except psycopg.Error as e:
        log.warning("Base de datos: %s", e)

    ol = {"ok": False, "detalle": MSG_OLLAMA}
    try:
        lista = await ollama.AsyncClient(host=config.OLLAMA_HOST, timeout=5).list()
        instalados = {m.model for m in lista.models}
        faltan = [m for m in (config.LLM_MODEL, config.EMBED_MODEL)
                  if m not in instalados and f"{m}:latest" not in instalados]
        ol = {"ok": not faltan,
              "detalle": f"Faltan modelos: {', '.join(faltan)} (ollama pull)" if faltan else ""}
    except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as e:
        log.warning("Ollama: %s", e)

    return {"ok": bd["ok"] and ol["ok"], "base_datos": bd, "ollama": ol, "modelo": config.LLM_MODEL}
