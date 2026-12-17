# Foco al quitar el último chip del catálogo (16/12/2026)

Rescate del cambio sin commit de samuel70 (assets/reading-catalogue.js, +5/-2): al quitar el último chip con el teclado se destruía el botón enfocado y el foco caía al body; ahora vuelve al primer chip restante o al encabezado de resultados.

## Comprobado
- node --check assets/reading-catalogue.js: ok.
- pytest test_reparar_en_origen, test_check_reading_data_cobertura, test_gh_listas, test_catalogo_filtros_foco_rango: 43 passed.
- tests/test-reading-catalogue.py no se pudo recoger localmente (FileNotFoundError en la colección); lo cubre CI.

## Pendiente
- Sin prueba en navegador real del foco (no ejecutada).

## Revisión de worktrees (tarea jefe 16/12)
- samuel70: rescatado en esta PR; quedan sin versionar `qa/catalogue-exploratory-reader.py` y `tmp/` (no rescatados).
- router-seguro-1212: obsoleto. Su ADR 0007 y texto_proveedores.py ya están en main (#2175, con otro nombre); base 156 commits atrás. No se rescata.

## Estado de #2388 y worktrees retirados
- #2388: abierta, auto-merge squash activo, checks obligatorios en cola (QUEUED), ninguno rojo; no hay nada que arreglar.
- Retirados con `git worktree remove` (sin --force; limpios y con PR fusionada): we-jefe19-buscador, .worktrees/jefe10. samuel61 no (tarea en curso).
- El resto de ramas no se evaluó (criterio: limpio + fusionada por PR; locked/detached/autorepair no tocados).
- Disco libre C: antes 3.7G, después 3.6G (sin ganancia medible; los dos worktrees pesan poco o hay otros procesos escribiendo).
- Pendiente: retirar we-s70-foco y samuel70 (con sus ficheros sin versionar) cuando se fusione #2392.
