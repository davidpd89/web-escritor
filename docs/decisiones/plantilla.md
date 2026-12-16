# NNNN — Título corto de la decisión

Estado: Propuesta | Aceptada | Sustituida por NNNN | Rechazada
Fecha: AAAA-MM-DD

Un ADR solo para cambios de arquitectura: algo caro de deshacer o que cambia cómo trabajan varias piezas
(CI, despliegue, carga, datos, método). Un arreglo corriente no lleva ADR: lleva test.

## Contexto

Qué problema real hay, con cifras o enlaces a runs/PR. Qué restricciones (gratis, un solo dev, cupo de Actions…).

## Alternativas

Al menos tres, incluida «no hacer nada». Para cada una: coste de adaptar, riesgo, beneficio, quién la usa.
Primero lo que ya existe en público (repo, servicio, práctica documentada); desarrollo propio solo si nada encaja.

## Decisión

Qué se hace, en una o dos frases.

## Motivo

Por qué esta y no las otras.

## Consecuencias

Qué cambia, qué se rompe o se pierde, qué hay que vigilar. Fases si es incremental.

## Control automático

Qué test, check o hook impide volver atrás sin darse cuenta. Si aún no existe, decirlo y abrir la lección en
config/lecciones/<id>.json como revision-manual.

## Fuentes

Enlaces consultados (documentación oficial, repos, respuesta GPT con fecha).
