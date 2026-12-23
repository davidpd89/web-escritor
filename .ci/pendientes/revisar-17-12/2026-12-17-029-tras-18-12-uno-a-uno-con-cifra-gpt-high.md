---
estado: "[x]"
prioridad: "normal"
tarea: "TRAS 18/12, uno a uno con cifra (GPT High, .ci/gpt-actions-2-2026-12-15.txt): 1) cancelac…"
pr: ""
---
TRAS 18/12, uno a uno con cifra (GPT High, .ci/gpt-actions-2-2026-12-15.txt): 1) cancelaciones redundantes (concurrency por PR, push+pull_request duplicados; meta <4.500 min cancelados); 2) paralelizar contratos Python y generación (gate mediana <=25, p90 <=60); 3) equilibrar los 3 shards de contratos (<=9 min mediana); 4) generar una vez y compartir artefacto entre gate/Reflow/content-indexes/Pa11y (64,5 % del consumo; -20 %); 5) selección por impacto dentro de los QA pesados. Merge queue NO justificada aún; paths rebajado.
  - 23/12: sustituida por ADR 0008/0009 (#2350, #2366): QA pesada tras fusionar y 4 workflows en la PR
