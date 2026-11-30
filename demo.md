# Guion de demo (3 a 5 minutos)

Las preguntas son los botones de ejemplo de la web: **úsalos, no las reescribas**. Con `qwen2.5:3b`
una reformulación puede dar otra respuesta, incluso una errada (ver [spec.md](spec.md) §8).

## Antes de empezar (10 minutos antes)

1. Abrir Docker Desktop y esperar a que diga que está corriendo. Cerrar juegos, editores de video
   y todo lo que use la GPU.
2. En la carpeta del repo:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\iniciar.ps1
   ```
3. Cuando se abra `http://127.0.0.1:8000`, pulsar dos o tres ejemplos para confirmar que responde.
4. Dejar abierto `data\raw\reglamento_docencia_pregrado_DR105bis_2024.pdf` en la **página 12 del
   visor** (al pie dice 11).
5. Recargar la página para partir en limpio. Notebook enchufado.

El enlace "PDF oficial" de cada cita necesita internet; todo lo demás funciona sin conexión.

## Guion

| Tiempo | Qué hacer | Qué decir |
|--------|-----------|-----------|
| 0:00–0:30 | Mostrar la página | La normativa está en varios PDF con lenguaje jurídico. El asistente responde citando la fuente y todo corre en este notebook. |
| 0:30–1:30 | Ejemplo 1 (reprobar un mismo curso). Desplegar la cita e ir al PDF | "Artículo 40, página 12 del PDF: es el mismo texto." |
| 1:30–2:00 | Ejemplo 2 (permanencia) | Complementa la anterior: Art. 41. |
| 2:00–2:40 | Ejemplo 5 (segundo semestre) y 6 (duración de Informática) | Otros documentos: calendario y malla. |
| 2:40–3:20 | Ejemplo 7 (horario del casino) | No está en los documentos y lo dice, en vez de inventar. |
| 3:20–4:00 | Explicar el flujo | PDF → chunks por artículo → bge-m3 → pgvector; búsqueda híbrida; prompt acotado; LLM local. |
| 4:00–4:30 | Límites y siguientes pasos | Modelo pequeño por la GPU de 4 GB: puede omitir detalles, por eso la cita siempre se muestra. Faltan OCR, re-ranking y evaluación con Ragas. |

Si sobra tiempo: ejemplo 3 (nota de aprobación) o 4 (plazo para entregar notas).

## Respuestas esperadas (probadas desde la web)

Tres pasadas en distinto orden, 21 consultas: mismo contenido y mismas citas. La redacción de la 1
varía levemente. Tiempos observados: 0,8 a 7 s (la primera consulta es la más lenta).

| # | Pregunta | Respuesta (resumen) | Cita |
|---|----------|---------------------|------|
| 1 | ¿Cuántas veces tengo que reprobar un mismo curso para caer en causal de eliminación? | Tres veces | Reglamento, Art. 40, pág. 12 |
| 2 | ¿Cuántas veces puedo pedir permanencia si estoy en causal de eliminación? | Hasta en dos oportunidades, ante Consejo de Carrera y/o Facultad | Art. 41, pág. 13 |
| 3 | ¿Con qué nota se aprueba un ramo? | 4.0 | Art. 32, pág. 11 |
| 4 | ¿En qué plazo deben entregarme la nota de una evaluación? | 10 días hábiles; última evaluación, 5 | Art. 24, pág. 9 |
| 5 | ¿Cuándo empiezan las clases del segundo semestre? | Lunes 3 de agosto de 2026 | Calendario académico, pág. 11 |
| 6 | ¿Cuántos semestres dura Ingeniería Civil Informática? | 10 semestres | Malla Informática, pág. 1 |
| 7 | ¿Cuál es el horario de atención del casino? | **No encontrada** | sin citas |

Detalles por si preguntan: la 1 no menciona la otra causal del Art. 40 (reprobar más del 80 % de
los cursos de un año); la 4 omite el plazo de dos días de la Solemne Recuperativa. La 5 se refiere
al régimen semestral.

## Si el público propone una pregunta

Se puede, avisando que el modelo es pequeño: "veamos qué recupera", y **abrir la cita** antes de
dar la respuesta por buena. Evitar:

- "¿Qué pasa si repruebo un ramo tres veces?" → responde sobre el examen de título (incorrecto).
- "¿Cuántas veces puedo reprobar un ramo antes de la eliminación?" → a veces "No encontré".
- "¿Cuál es la nota mínima para aprobar un curso?" → omite la nota.
- Preguntas de becas o convivencia (esos PDF están escaneados) y "qué ramos hay en tal semestre".

## Plan B

| Problema | Qué hacer |
|----------|-----------|
| La página muestra un error de base de datos | Abrir Docker Desktop y `docker start pgvector-uss`; volver a preguntar |
| Error de Ollama | Abrir la aplicación Ollama y volver a preguntar |
| La web no carga | Volver a ejecutar `iniciar.ps1` (o con `-Puerto 8001` si el 8000 está ocupado) |
| Un ejemplo responde "No encontré" o raro | Mostrar la cita recuperada (ahí está el artículo), decir que es el límite del modelo pequeño y seguir |
| Respuestas muy lentas | Cerrar lo que use la GPU; `ollama ps` debe decir `100% GPU` para el 3b |
| El 3b falla mucho | En `.env`, `LLM_MODEL=qwen2.5:7b` y reiniciar: mejor calidad, pero 5 a 50 s por pregunta |
| La web no se recupera | Consola: `.venv\Scripts\python.exe scripts\ask.py "¿Con qué nota se aprueba un ramo?"` |
| Nada funciona | Mostrar la tabla de respuestas esperadas y el artículo en el PDF abierto |

Conviene grabar la pantalla en un ensayo y llevar el video como último respaldo.
