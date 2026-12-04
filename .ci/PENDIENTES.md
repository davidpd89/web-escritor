# Pendientes vivos (web-escritor)

Lista única que sobrevive a los compact: se lee al retomar y se marca al cerrar cada tarea, con su PR o su prueba.
Solo lo abierto; lo hecho queda en los informes `.ci/estado-*.md` y en git. `[ ]` pendiente · `[~]` en curso/CI.

## 04/12: main y cola (orden de David: main → tiempos de Actions → todas las PR con GPT)

- [~] #1799 arreglo de main (concurrency duplicada + fallback de `bypass_usado`): puerta en cola. Fusionar primero.
- [~] Serie después: #1794 (lote CI herramientas, 34 hilos cerrados) → #1798 (puerta en 2 jobs paralelos, ~115 → ~55 min,
  pip con lock y hashes) → rebase de #1797 → #1702 (trocear catálogo) → #1778 (pagefind fuera de git, rebase subido 035bba90).
- [~] #1793 (UX fichas): `regenerar-pr` cae con «Catálogo desactualizado: data/content-registry.json» = builder del
  catálogo no idempotente con el registro. Reproducción local en curso; arreglar la clase y relanzar `regenerar-pr -f pr=1793`.
- [~] La puerta se relanzaba entera con `edited`: resuelto en #1798 (`pr-marcadores.yml` de segundos + agregador con
  `always()`). Tras fusionar: añadir «Marcadores de salto de CI» al ruleset 21661257 y despacharlo en las PR abiertas.
- [ ] #1714 (este informe) y #1733 (tope 850 MB, borrador hasta el corte a Workers).
- [ ] Prohibidas: no tocar #1563; no fusionar #1744, #1701, #1784.

## Actions: tiempos y consumo

- [ ] Build único compartido entre jobs (artifact); consolidar las PR nocturnas de datos; CI por tipo de cambio
  (datos / código / docs) con el check obligatorio siempre presente.
- [ ] Sacar el HTML generado de git (3,5 GB): `git filter-repo --analyze` en clon aparte y plan en `.ci/` antes de tocar main.
- [ ] Consulta de runs >1000/día: partir por franjas o GraphQL; desglose de consumo por job (`scripts/consumo_actions.py`).
- [ ] Contratos lentos restantes: test_reading_texts (25 min local), quarantine 856 s, category_invariants 551 s.
- [ ] Patrón cuadrático por revisar: `catalogo_amazon.py:1698`, `reading_quarantine.py:200/263/267`, `reading_intake_pipeline.py:817`.
- [ ] Merge Queue solo en organización pública: no antes de bajar los jobs por PR (decidido: no trasladar).

## Carga y robustez

- [ ] Umbrales: conservar el último estado válido en vez de tumbar el lote (r1-r3 en scratchpad/rondas/umbrales-*.out).
- [ ] Testeo de un mes estable sin intervención: inyección de fallos y contrato de estabilidad diario.
- [ ] Backlog r25: borrados de rutas enteras fuera del checkpoint; `_git` sin `check` en materializar_generados.
- [ ] Watchdog de Edge colgado en bucle.py; sesión viva por `/api/auth/session`.
- [ ] 100 ramas `automation/*` sin caducidad.
- [ ] Fallo de código (TypeError…) fuera de reglas se reintenta a ciegas hasta MAX_FALLIDOS.

## Contenido

- [ ] 100 % automatizado: alta → texto → foto → clasificación. Enlazar los bucles de textos a la carga nocturna.
- [ ] Libros mal clasificados: confirmar `aceptados > 0` en `metricas.jsonl`.
- [ ] Fotos de autor (#1753) y pie «foto/cc» fuera (#1752/#1756): comprobar en producción tras fusionar.
- [ ] UX de fichas y autor: P1 orden en móvil pendiente (#1769).
- [ ] Editoriales: aparcado hasta que libros y autores estén al 100 % (#1721 se fusiona al final).

## SEO, IA y monetización

- [ ] Hubs y enlazado (r13/r27), puerta de indexación por puntos, «libros parecidos», órdenes de sagas.
- [ ] Search Console: API de inspección por cohortes (cuenta de servicio → David); AI Performance de Bing.
- [ ] Clics de afiliado medidos en un Worker; módulo de tiendas por ISBN cuando David tenga altas (Awin, Kobo, IberLibro).

## Esperando a David

- [ ] Registros (`.ci/registros-david-2026-12-03.md`), estrellas (`.ci/estrellas-2026-12-03.md`), `HEALTHCHECKS_PULSO_URL`,
  clave Groq, DNS antes del corte a Workers, decisión título de tarjeta → ficha propia o Amazon.

## Revisores y calidad

- [ ] DeepSource en lote aparte: `priority` muerto (build-reading-catalogue.py:504), B310 en almacen_portadas.py,
  TYP-060 en `_HUELLAS`, `libros_ahora` sin usar (#1709). Complejidad al backlog.
- [ ] Pedir `@coderabbitai review` automáticamente al abrir la PR.
