---
estado: "[ ]"
prioridad: "normal"
tarea: "(tras 18/12, cambio-arquitectura) GPT 15/12 sobre Actions: P0 quitar el environment esper…"
pr: "#2366"
---
(tras 18/12, cambio-arquitectura) GPT 15/12 sobre Actions: P0 quitar el environment espera-generados (needs + upload/download-artifact del HTML en tar, medir coste frente a regenerar); un orquestador obligatorio sin paths en el disparador y dorny/paths-filter dentro (lo desconocido = validación amplia); pocos shards por PR por el tope de 20 jobs; QA exhaustiva a post-deploy/cron. Contrastar con las cifras de samuel52 y aplicar de uno en uno. Respuesta en C:/tmp/gpt-actions-resp.txt (copiar a .ci si se usa). → 16/12 P0 environment: NO por ahora. Medido: espera fija de 5 min sin runner en «Contratos en main» y Materializar p50 0,1 min; no está en el camino de la PR. Pasarlo a needs+artefacto es el F4/F5 del ADR 0008 (solo con cuello medido) y chocaría con #2366. Ver .ci/actions-cuello-2026-12-16.md.
