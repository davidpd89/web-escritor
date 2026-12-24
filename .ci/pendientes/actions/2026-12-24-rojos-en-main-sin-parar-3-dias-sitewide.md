---
estado: "nota"
prioridad: "alta"
tarea: "Rojos en main sin parar 3 días: Sitewide Reflow QA (shard 0/4 42 de 44 rojo; target-size 5 fallos y F.2) y Recommendations QA (0 verdes en 64; catalogue-facet-count-dependent.mjs sin terminar en 1200 s)"
pr: ""
---
Rojos en main 21-23/12 que se repiten en cada push: Sitewide Reflow QA (62 runs push, 44 rojos, 3.970 min de job; firma «Run sitewide reflow gate…» target-size failures (5), job 158496325552, y «Enforce F.2 text-resilience findings» 9-20× por shard) y Recommendations browser QA (64 jobs: 37 failure, 27 cancelled, 0 success; job 158971321433: qa/catalogue-facet-count-dependent.mjs rc=124 a los 1200 s).
  - Coste: ~5.200 min de runner en 3 días quemados en rojos conocidos, compitiendo con la cola de las PR (p90 de cola 45-52 min).
  - Arreglo permanente propuesto: (1) facet-count-dependent con presupuesto de pasos y tiempo por perfil, no recorrido completo de 26.000 libros; (2) target-size/F.2: decidir con los datos qué páginas (fallo web o umbral viejo); (3) método: un QA de main rojo más de 24 h pasa a schedule hasta su arreglo, en vez de correr en cada push (cambio de workflow: lo decide el jefe, ADR 0008).
  - Relacionada: 2026-12-23-qa-catalogo-7-rojos-de-recommendations-b.md.
  - 24/12: Recommendations QA sigue roja (51469231375); Sitewide Reflow sin run completado desde 51305839496 (23/12, rojo), solo cancelados. Workflow: jefe.
  - 24/12 Sitewide (run 51507069879, rojo 4/4): 156 target-size en 3 familias reales (miga 17 px en 390, nombres de edición 19 px, enlaces de details 22 px) arregladas con padding-block sin mover la maquetación; 111 reflow + 2.635 F.2 overflow eran falsos positivos (hijos recortados por overflow:hidden de la línea de autor); F.2 clips: etiqueta oculta de Telegram y avances truncados de tarjeta (#2779) ahora clasificados aparte; flecha del portal en / arreglada en CSS. Falta: run sobre main tras fusionar. Informe .ci/sitewide-reflow-2026-12-24.md
