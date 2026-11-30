# Intención — Asistente de Reglamentos USS

Documentos relacionados: [spec.md](spec.md) (qué debe hacer), [idsd.md](idsd.md) (trazabilidad),
[demo.md](demo.md) (cómo mostrarlo).

## Problema

La normativa que regula la vida académica está repartida en varios PDF extensos y en lenguaje
jurídico. Quien pregunta "¿cuántas veces puedo reprobar un ramo?" tiene que saber que el
reglamento dice "reprobado un mismo curso tres veces", encontrar el artículo de eliminación
académica y además enterarse del derecho a pedir permanencia. Ctrl+F exige coincidencia de
palabras y devuelve ubicaciones, no respuestas.

Un LLM sin contexto no conoce los reglamentos vigentes de la USS y puede inventar plazos o
artículos, con consecuencias reales para el estudiante.

## Usuario

Estudiante de pregrado de la Universidad San Sebastián, en particular de las carreras de
Ingeniería cuyas mallas están cargadas (Civil, Civil Industrial y Civil Informática).

## Objetivo

Responder en español, de forma breve, preguntas sobre la normativa cargada, mostrando de dónde
sale cada respuesta (documento, artículo, página y fragmento) para que se pueda verificar, y
decir claramente cuando la información no está.

## Alcance

- Documentos con capa de texto: Reglamento de Docencia de Pregrado (DR 105 bis/2024), calendario
  académico 2026, calendario de inscripción de asignaturas 2026 y tres mallas de Ingeniería.
- Interfaz web local de una sola página y consulta por línea de comandos.
- Ejecución local, sin API key ni envío de las preguntas a terceros.
- Equipo de referencia: Windows 11, i7-1255U, 16 GB RAM, RTX 2050 de 4 GB.

## Fuera de alcance (trabajo futuro)

- OCR de los PDF escaneados (becas DR 106/2026 y convivencia DR 61/2024).
- Re-ranking.
- Evaluación con Ragas y calibración del umbral de similitud.
- Motor de grafo (RAG-Anything): el código existe, pero no se ejecuta ni se muestra.
- Lectura estructurada de tablas (grillas de mallas, calendario).
- Historial de conversación, usuarios, autenticación y despliegue en servidor.
- Reglamentos de Facultad o de carrera que no están publicados en uss.cl.

## Criterios de éxito

1. Un solo comando deja la web disponible en `http://127.0.0.1:8000`.
2. Cada respuesta con información trae citas desplegables con documento, artículo (cuando
   existe), página y fragmento, y la cita corresponde al PDF.
3. Ante una pregunta que los documentos no responden, dice que no encontró la información.
4. Con Ollama o la base de datos apagados, la web explica qué encender.
5. Las respuestas llegan en un tiempo que se puede sostener en una demo en el equipo de referencia
   (medidas en [spec.md](spec.md)).

Esto es un apoyo para encontrar la norma. No reemplaza el reglamento ni a Dirección de Carrera o
Registro Académico: el modelo puede resumir mal, por eso la cita se muestra siempre.
