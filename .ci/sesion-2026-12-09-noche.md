# Sesión noche 08→09/12/2026 (autónoma)

Encargo: 13 prioridades de David (PR, pendientes, carga, arreglos de fondo, catálogo/autores/géneros, guía, textos,
diseño, IA, bots, Telegram). Estado por punto en `.ci/PENDIENTES.md`, sección «Encargo de la noche 08→09/12».

## Fusionadas esta noche
#1978, #1980-#1990, #1992 (UX r3: buscador dominante, géneros rápidos con color, «Empieza aquí», «Próximamente» en azul).

## Actualización 05:30 Madrid
- #1993 y #1995 fusionadas. La carga sustituyó #1994 (main avanzó) por #1998, en CI.
- #1994 cayó en reflow F.2: el chip «Narrativa contemporánea» desborda 2 px a 320 px con texto al 200 %.
  Arreglo CSS en `fix/chips-genero-reflow` (.worktrees/genero-chip; css v53).
- #1996: `telegram_fab_click` sin registrar en la taxonomía de analítica (venía del botón de Telegram). Registrado.
- El bucle de Perplexity apartaba lotes por el límite gratuito. Arreglo `fix/perplexity-sin-cupo` (5d73c32):
  detecta el aviso, duerme 3 h y no aparta el lote; cierra el aviso de cookies. Probado en real:
  «SinCupo… espera 180 min».

## Actualización 06:00 Madrid
- #1998 (datos -r2) entró en conflicto con main solo en `mapa-del-sitio/index.html` (una línea generada). La
  versión de la rama ya contenía el único cambio de main (enlace «Libros que salen esta semana»): fusión en árbol
  con `merge-tree -X ours` y commit de bot (25654ca), sin checkout ni regenerar a mano. Auto-merge (squash).
  Si su CI cae, relanzar la carga en vez de parchear.
- `fix/puerta-verificadores-post` (0e685c9, con push, sin PR por el tope): la puerta previa corre en local
  `check-analytics-taxonomy.py --check --solo-versionados` (0,2 s; detecta el `telegram_fab_click` sin registrar
  que arregla #1996) y `check-runtime-scoping.py` (18 s) cuando la rama toca JS público.
- Carga: run 48205084645 con intake en curso desde las 04:58 Madrid; 4 dispatches más en cola.

## Actualización 06:05 Madrid
- Fusionadas: #1996, #1999 (chips a 320 px), #2001 (Perplexity sin cupo: el bucle ya duerme 3 h, verificado en su log).
- #1998 la cerró la carga nueva y la sustituyó por **#2002** (datos, auto-merge, CI en curso).
- **#2000** puerta previa: además de los verificadores de carcasa, un `.py` modificado en `scripts/`/`tests/`
  elige los trinquetes que barren esa carpeta (`test_arbol_publicado` y otros 18). #2000 cayó en CI por un
  `git ls-files` suelto que la puerta no eligió; arreglado con `arbol_publicado.versionados` (87a12ec) y la
  clase cubierta en la puerta (17b57d5, test nuevo). 15 tests locales en verde.
  La puerta local tarda >10 min cuando se toca `arbol_publicado.py` (lo importan los contratos del sitio publicado,
  que materializan en worktree ligero): es por imports, no por el cambio; la CI lo cubre.
- **#2003** «Por dónde empezar» en géneros (rama `empezar`), auto-merge, revisiones pedidas.
- Fotos de autores (ejecución del 08/12, parcial: 255 autores probados, 7 fotos nuevas, almacén portadas-2 ya
  subido en db642b1): el worktree salió de un main antiguo → delta guardado en scratchpad `delta_fotos.json`
  (script `delta_fotos.py aplicar <wt>`). Se aplica sobre main en una PR de datos cuando entre #2002.
- Bucles de textos: Meta reintentando; Perplexity espera 3 h por cupo; Gemini espera ~10 h por 429.

## Actualización 06:45 Madrid
- **#2003**: conflicto de versión de CSS con main → fusión de main y subida a v54 (859db26). Después cayó
  «Verify deterministic performance budgets»: `catalogue-runtime` 104450 > 104448 B por un comentario CSS de
  130 B → quitado y hash v54 corregido (8653ce7, 0fdb605). Local: 104315 B, 0 errores. CI relanzada.
- **#2004** llms.txt por géneros (rama `llms`), auto-merge y revisiones pedidas.
- Worktree `puerta-post` quitado (#2000 fusionada).

## Actualización 06:50 Madrid
- **#2004** fusionada (llms.txt por géneros). **#2003** fusionada.
- **main en rojo desde #1992 (02:00)**: `qa/catalogue-mobile-discovery.mjs`, a 320 px la primera tarjeta caía a
  1112 px (presupuesto 1000) porque los chips de géneros rápidos ocupaban 4 filas (163 px). Arreglo en #2003
  (≤600 px: una fila con scroll; 985 px a 320, 943 a 390; Playwright contra producción con CSS inyectado).
  Lección: #1992 se fusionó con ese QA sin correr en la PR (es workflow_dispatch de la carga) → solo lo vio main.
- #2003 también: `test_committed_picks_*` cruzaba los elegidos con el catálogo vivo = contrato por libro fuera de la
  puerta (cobertura en rojo). Ahora solo valida el fichero; los retirados los salta el builder.
- **#2002** quedó en rojo por ese QA y la carga 48205084645 terminó en fallo. Lanzada la carga real de
  reintento **48246540388** (motivo=reintento): #2002 está en rojo y detrás de main → `carry` (traslada sus datos a
  main y regenera con el código nuevo sin volver a consultar fuentes).
- Worktrees `llms` y `empezar` quitados.

## Abiertas al cierre de este borrador (03:40 Madrid)
- #1993 medir zona de clic hacia Amazon en la tarjeta (8 eventos `comprar-amazon-recomendaciones-{zona}`, script.js
  launch-36). Cayó «Comprobaciones del artefacto»: las pruebas del listener aíslan funciones por comentarios vecinos
  y la función nueva quedaba dentro del recorte; movida al tramo que ejecutan (1cf67e5). Sirve para decidir P0 n.º 2
  (¿el título de la tarjeta va a la ficha?) con datos.
- #1995 saltos rastreables cada 10 páginas en el paginador del catálogo y autores (máx. 25 saltos).
- #1994 PR de datos de la carga del 09/12 (971 ediciones). Cayó `check-copy-tildes` por «novela historica» en
  recomendaciones/pagina/131 (isbn de Emma Pei Yin). Dato corregido en su rama con identidad bot (27ccc11).

## Causa raíz del fallo de #1994 y arreglo de fondo
`restore_accents_as_published` heredaba de `is_technical_use` la excepción «las dos grafías en la misma línea»
(pensada para código con términos de búsqueda). La descripción decía «(NOVELA HISTORICA Y AVENTURAS) … novela
histórica» → no se reparaba; la tarjeta recorta la descripción y publica solo la mitad sin tilde. Arreglo en rama
`fix/titulos-basura-vendedor` (7b1abc7) con su test; va en la misma PR que la limpieza de títulos de vendedor.

## Ramas listas sin PR (tope de 2 PR de producto)
- `feat/genero-por-donde-empezar` (.worktrees/empezar, 9fa1d4f): «Por dónde empezar con X» en cada género
  (35 géneros, 264 libros), css v53. Cuerpo: scratchpad body_empezar.md.
- `fix/titulos-basura-vendedor` (.worktrees/titulos, 7b1abc7): limpieza de títulos de vendedor (29/20.640 cambian)
  + reparación de tildes anterior. Toca la carga → revisar-carga.

## Verificado
- Tests locales de lo tocado en verde (outbound 12/12, genre_picks, week_page, títulos ×5, quarantine: mismos
  fallos de entorno con y sin cambio, el nuevo pasa).
- Pendiente: CI de #1993, #1994, #1995.

## Backlog razonado
llms.txt por géneros (12,8 MB; cambio de arquitectura), CTA móvil, modo sync de exclusiones, bump sin hub del atlas,
Content Signals (decisión de David: ai-input / ai-train).

## Cierre 07:01 Madrid

- #2005 (autorreparación de la ingesta, issue #1371) fusionada con la CI verde; el Minor de CodeRabbit va al backlog.
- La carga de reintento 48246540388 sigue en curso (espera los contratos de main). Pendiente: el carry de #2002, su PR de datos y el delta de fotos.
- Norma de David: el robots.txt de Cloudflare lo decide él; lo demás, Claude y GPT.
