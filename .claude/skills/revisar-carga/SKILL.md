---
name: revisar-carga
description: "Usar antes de abrir o fusionar cualquier PR que toque la carga nocturna de libros (scripts/refresh-reading-catalogue.py, reading_*, materializar, git_estado, check-reading-data, workflows reading-*, tests/test_reading_*). Revisión de código, contratos, tests de lo tocado y CI en Actions."
---

# Revisar un cambio de la carga nocturna

La carga es: API → transformar → subir. Cada cambio pasa estas cuatro puertas, en orden. No se abre la PR
si falla una de las tres primeras; no se fusiona sin la CI verde.

1. **Revisión de código.** `/code-review high` sobre la rama (o pedir a Codex `@codex review` en la PR).
   En la PR revisan además, gratis y sin hacer commits, CodeRabbit (`@coderabbitai review`) y Codex.
   (Gemini Code Assist gratuito dejó de revisar el 17/07/2026; Jules está en solo lectura desde el 11/11/2026.) Antes de fusionar, leer sus comentarios
   (`gh pr view <n> --comments` y `gh api repos/{owner}/{repo}/pulls/<n>/comments`) y resolver o descartar
   razonadamente cada P1/P2.
   Aplicar los hallazgos confirmados. Si un hallazgo dice «el enfoque es frágil», cambiar el enfoque,
   no parchear el síntoma.
2. **Contratos de datos.** `python scripts/check-reading-data.py --fallos <ruta.json>` debe salir con código 0
   y dejar en `<ruta.json>` una lista vacía (`[]`). Toda comprobación que corra en la CI de la PR sobre datos de
   libros debe existir también como contrato `tests/test_*_smoke.py` que **nombre los ids** de los libros que
   fallan, para que `assemble` los aparte en vez de tumbar el lote (un `test_market_*.py` no lo sustituye).
3. **Pruebas locales dirigidas.** Solo los tests de lo tocado (`python tests/test_<lo_tocado>.py`). La CI completa
   corre en Actions sobre la PR: esperar a que termine en verde (UNSTABLE no vale). Un run lanzado no es un run
   aprobado.
4. **Prueba real.** La prueba de la carga es la siguiente carga de verdad tras fusionar: revisar su run y su PR de
   datos. No se lanzan ensayos de la carga: bloquean «Espera a la carga» en todas las PR durante ~75 min (05/12;
   lo impide `scripts/agente/guarda.py`).

Al fusionar: no durante una carga (`python scripts/carga_en_curso.py`, código 0 = libre); update-branch de una PR
cada vez.

## Al revisar, buscar sobre todo

- Rutas de git: renombrados, ficheros nuevos sin seguimiento, `git status` en directorios que no son repo.
- Datos nuevos de la API: campos desconocidos, ISBN repetidos, fechas vacías o futuras, textos sin tildes.
- Reintentos: que un fallo conserve el punto de control (`automation/reading-datos-*`) y que el reintento
  no publique dos veces.
- Que la corrección cubra la clase de fallo, no el libro concreto de esta noche.

## Revisión del código existente (diaria)

`revision-existente.yml` abre cada mañana una PR «Revisión del código existente: <grupo>» contra
`revision/base-*`, que **no se fusiona nunca**. Al revisar la carga:
`gh pr list --search "head:revision/" --json number,title` y leer sus comentarios (mismos `gh api` que en la
puerta 1). Cada hallazgo real se arregla en una PR normal contra `main`, con su test, cubriendo la clase de
fallo. Los descartes se responden en el hilo con el motivo. Grupos: `python scripts/revision_existente.py grupos`.
