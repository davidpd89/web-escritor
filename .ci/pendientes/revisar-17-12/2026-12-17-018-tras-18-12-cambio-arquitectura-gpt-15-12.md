---
estado: "[x]"
prioridad: "normal"
tarea: "(tras 18/12, cambio-arquitectura) GPT 15/12 sobre Actions: P0 quitar el environment esper…"
pr: "#2366"
---
(tras 18/12, cambio-arquitectura) GPT 15/12 sobre Actions: P0 quitar el environment espera-generados (needs + upload/download-artifact del HTML en tar, medir coste frente a regenerar); un orquestador obligatorio sin paths en el disparador y dorny/paths-filter dentro (lo desconocido = validación amplia); pocos shards por PR por el tope de 20 jobs; QA exhaustiva a post-deploy/cron. Contrastar con las cifras de samuel52 y aplicar de uno en uno. Respuesta en C:/tmp/gpt-actions-resp.txt (copiar a .ci si se usa).
  - 23/12: sustituida por ADR 0008 (#2350) y ADR 0009 (#2366, fusionada 17/12): puerta de PR rápida y QA pesada tras fusionar; transicion vacía
