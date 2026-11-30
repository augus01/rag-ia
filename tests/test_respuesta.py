"""'No encontrado' y errores de la web. No requieren Ollama ni PostgreSQL (se sustituyen)."""
import asyncio
import contextlib

import numpy as np
import psycopg
import pytest
from fastapi.testclient import TestClient

from uss_rag import answer, config, llm, pgstore, web


def _fragmento(similitud):
    return {"chunk_id": "x", "categoria_id": "CAT-01", "seccion": "Sección ficticia", "fuente": "doc.pdf",
            "articulo": "Artículo 1", "paginas": [3], "similitud": similitud, "metadata_json": {},
            "page_content": "[Documento]: doc.pdf\n[Contenido]:\nTexto ficticio."}


@pytest.fixture
def falso(monkeypatch):
    """Sustituye embeddings, base de datos y LLM. Devuelve los controles."""
    estado = {"similitud": 0.9, "llm": "Respuesta ficticia [1].", "llamadas_llm": 0}

    async def embed(textos, **_):
        return np.zeros((len(textos), config.EMBED_DIM), dtype=np.float32)

    async def chat(prompt, **_):
        estado["llamadas_llm"] += 1
        return estado["llm"]

    monkeypatch.setattr(llm, "embed", embed)
    monkeypatch.setattr(llm, "chat", chat)
    monkeypatch.setattr(pgstore, "conectar", lambda: contextlib.nullcontext())
    monkeypatch.setattr(pgstore, "busqueda_hibrida", lambda *a, **k: [_fragmento(estado["similitud"])])
    return estado


def test_bajo_el_umbral_responde_no_encontrado_sin_llamar_al_llm(falso):
    falso["similitud"] = config.MIN_SIMILITUD - 0.01

    r = asyncio.run(answer.responder("pregunta sin respuesta"))

    assert r.texto == answer.NO_ENCONTRADO
    assert r.fuentes == []
    assert falso["llamadas_llm"] == 0


def test_si_el_llm_no_encuentra_se_normaliza_y_no_hay_citas(falso):
    falso["llm"] = "No encontré nada sobre eso en el contexto."

    r = asyncio.run(answer.responder("pregunta sin respuesta"))

    assert r.texto == answer.NO_ENCONTRADO
    assert r.fuentes == []


def test_web_devuelve_respuesta_y_cita(falso):
    d = TestClient(web.app).post("/api/preguntar", json={"pregunta": "hola mundo"}).json()

    assert d["encontrada"] is True
    f = d["fuentes"][0]
    assert (f["documento"], f["articulo"], f["paginas"], f["citada"]) == ("doc.pdf", "Artículo 1", [3], True)
    assert f["fragmento"] == "Texto ficticio."


def test_web_sirve_la_pagina_y_valida_la_pregunta():
    cliente = TestClient(web.app)

    assert "Asistente de Reglamentos USS" in cliente.get("/").text
    assert cliente.post("/api/preguntar", json={"pregunta": "   "}).status_code == 422
    assert cliente.post("/api/preguntar", json={"pregunta": "a" * 501}).status_code == 422
    assert cliente.get("/", headers={"Host": "otro.example"}).status_code == 400


@pytest.mark.parametrize("error, mensaje", [
    (ConnectionError("sin ollama"), web.MSG_OLLAMA),
    (psycopg.OperationalError("sin base"), web.MSG_BD),
    (psycopg.errors.UndefinedTable("sin tabla"), web.MSG_SIN_INGESTA),
])
def test_web_explica_los_servicios_apagados(monkeypatch, error, mensaje):
    async def falla(*_, **__):
        raise error

    monkeypatch.setattr(answer, "responder", falla)

    resp = TestClient(web.app).post("/api/preguntar", json={"pregunta": "hola mundo"})

    assert resp.status_code == 503
    assert resp.json()["detail"] == mensaje
