---
name: cambio-arquitectura
description: "Usar antes de un cambio caro de deshacer o que cambia cómo trabajan varias piezas: CI y workflows, despliegue, carga nocturna, modelo de datos, almacenamiento, método. Rondas GPT con búsqueda web, buscar repos públicos, ADR, cuarentena y paridad."
---

# Cambio de arquitectura

ADR: `docs/decisiones/0001-metodo-de-trabajo.md`. Un arreglo corriente no pasa por aquí: lleva test
(skill `causa-raiz`).

1. **Inventario de lo que ya hay.** Antes de proponer nada, buscar en el repo si la pieza existe a medias
   (`grep` de nombres, `docs/`, `docs/decisiones/`, `.ci/`). Más de una vez la infraestructura ya estaba hecha.
2. **Rondas GPT** (High y búsqueda web, con fuentes actuales):
   `GPT_PUERTO=9263 node scripts/gpt-consulta.mjs < pregunta.txt > respuesta.txt`, con su propia pestaña, que se
   cierra al acabar. La pregunta lleva el contexto real (cifras, runs, restricciones: gratis, un solo
   desarrollador, cupo de Actions) y pide alternativas con coste de adaptar, riesgos y quién las usa. Al menos una
   ronda que critique la propuesta elegida. Verificar en el repo o en logs cada afirmación técnica de GPT antes de
   basar nada en ella.
3. **Adoptar antes que desarrollar.** Proyecto público, servicio gratuito o práctica documentada; desarrollo propio
   solo si nada encaja, y entonces con tests a fondo.
4. **ADR** en `docs/decisiones/NNNN-titulo.md` desde `plantilla.md`: contexto con cifras, al menos tres
   alternativas (incluida no hacer nada), decisión, motivo, consecuencias por fases, control automático y fuentes.
   `tests/test_lecciones.py` comprueba las secciones.
5. **Cuarentena y paridad.** Lo nuevo corre al lado de lo viejo sin bloquear (workflow o paso con
   `continue-on-error` o solo informe) hasta demostrar paridad con datos reales varios días. Solo entonces sustituye
   a lo viejo, en una PR aparte y reversible.
6. **Control.** Lo que impide volver atrás sin darse cuenta (test, check, hook) entra con el cambio; si aún no
   existe, lección `revision-manual` en `config/lecciones/<id>.json`.

No: rehacer a mano lo que funciona, cambiar varias piezas a la vez, ni cortar lo viejo sin la paridad.
