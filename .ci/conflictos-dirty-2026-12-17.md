# Conflictos DIRTY (17/12/2026)

Contratos en main tras fusionar: success (e2d87156) antes de empujar.

| PR | Conflicto | Resolución | Local |
|---|---|---|---|
| #2401 | .ci/PENDIENTES.md | main + el «→ 16/12 ADR 0008» propio; añadidos los 2 informes y ticks de #2393 (en choques manda main) | 3 pre-push: 45 ok |
| #2393 | contenido ausente de #2401 | pasado a #2401; PR cerrada con comentario y rama borrada | — |
| #2381 | PENDIENTES; lecciones.json borrado en main (#2394) | lección movida a config/lecciones/qa-filtros-escritorio-solo-por-url.json | 48 + lecciones 7 ok |
| #2368 | idem | config/lecciones/cola-de-sellos-sin-consumidor.json; ambos lados de PENDIENTES | 81 ok |
| #2365 | pulso.json/pulso.py/test_pulso.py | se conservan «cola bug-web» y «disco C libre» | 95 ok |
| #2383 | reading-catalogue.js, check-asset-versions.py, plantilla | hashchange de main + indexCards(fullCards); CSS v=108 (main); JS v=98 (ambos estaban en 97 con código distinto) | busqueda-iniciales 14 ok, node --check ok |

Sin comprobar: `check-asset-versions.py` local no corre (materializar_generados falla en local); lo verifica la CI de cada PR. Ninguna fusionada: todas empujadas, a la espera de CI (no es prueba aprobada). Sin datos generados en conflicto.
