"""Pruebas mínimas del chunking, con PDFs sintéticos (texto ficticio, no son normas reales)."""
import pymupdf

from uss_rag import chunking


def _pdf(ruta, paginas):
    doc = pymupdf.open()
    for texto in paginas:
        pagina = doc.new_page()
        if texto:
            pagina.insert_textbox(pymupdf.Rect(40, 40, 560, 800), texto, fontsize=9)
    doc.save(ruta)
    doc.close()
    return ruta


def test_un_chunk_por_articulo_con_titulo_y_pagina(tmp_path):
    primera = ("TÍTULO I\nREGLAS FICTICIAS\n"
               "Artículo 1.- Este es un texto ficticio de prueba para el primer artículo.\n")
    segunda = "Artículo 2.- Este es otro texto ficticio de prueba para el segundo artículo.\n"
    pdf = _pdf(tmp_path / "reglamento_prueba.pdf", [primera, segunda])
    chunks, adv = chunking.chunkear_pdf(pdf)

    assert adv is None
    arts = {c.articulo: c for c in chunks if c.articulo}
    assert set(arts) == {"Artículo 1", "Artículo 2"}
    assert arts["Artículo 2"].paginas == [2]
    assert arts["Artículo 1"].seccion == "Título I - Reglas Ficticias"
    assert "segundo artículo" not in arts["Artículo 1"].texto
    assert "[Artículo]: Artículo 1" in arts["Artículo 1"].page_content


def test_articulo_largo_se_subdivide(tmp_path):
    cuerpo = " ".join(f"Oración ficticia número {i} del artículo largo." for i in range(90))
    pdf = _pdf(tmp_path / "reglamento_largo.pdf", ["Artículo 1.- " + cuerpo])

    chunks, _ = chunking.chunkear_pdf(pdf)

    assert len(chunks) > 1
    assert {c.articulo for c in chunks} == {"Artículo 1"}
    assert all(len(c.texto) <= chunking.MAX_CHARS + chunking.OVERLAP for c in chunks)
    assert len({c.chunk_id for c in chunks}) == len(chunks)


def test_pdf_sin_texto_se_advierte_y_no_se_indexa(tmp_path):
    chunks, adv = chunking.chunkear_pdf(_pdf(tmp_path / "escaneado.pdf", ["", ""]))

    assert chunks == []
    assert "OCR" in adv
