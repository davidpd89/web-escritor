# Sesión noche 09→10/12/2026 (David duerme; autónomo)

Encargo: todo lo pendiente (N1–N10 en PENDIENTES.md), 2 rondas GPT por tarea, no parar.

## Fusionado (comprobado en GitHub)

- #2035 géneros (ficción fuera de Ensayo; teatro con poesía), #2036 portada con selector «¿Qué buscas?» (N1),
  #2037 guía v6, #2040 Atlas en español + lugares en fichas de autor + radar de convocatorias nuevas (Convoca y BDNS).

## Abierto / en CI

- #2042 editoriales homogéneas (N6). pa11y había fallado por un id repetido en el filtro de grupo editorial
  (/recomendaciones/autores/). Arreglado por clase: facet_group descarta valores repetidos en el catálogo y en el
  Atlas, con test `test_valor_repetido_una_sola_casilla`. Conflicto con main en atlas-literario/index.html
  resuelto regenerando con build-atlas-pages.py (--check PASS). Vigilante: esperar_requeridos --fusionar.
- #2043 lote (comunidad-radar-menus): menús por territorios (N2/N9), canal de Telegram por género (N10), radar
  de concursos con niveles y BOE, reverificación con lectura de PDF (pypdf con hashes), autores en lugares del Atlas
  (N7). En `scripts/radar_discovery.py` se quedó la versión del lote, que amplía la de #2040. Fichas del Atlas
  regeneradas. Local: 53 pytest + test-reverify-radar ok. test-atlas-pages solo falla por el sitemap ausente en el
  worktree ligero (lo comprueba la CI). Ninguna rama original tenía PR (nada que cerrar).

## Listo en local, sin PR (tope de 2 PR de producto)

- Guía por zonas v7 (N3), `.worktrees/guias2`, rama feat/guia-zonas-v7, c942e99:
  - arreglos de la revisión GPT r2: visibilidad real, carga de CSS y Driver.js antes de tomar pasos, foco previo,
    no se da por vista si el corte la cierra, observador desconectado;
  - QA nueva `probarCarga`: descarga de Driver.js fallida con reintento, paso a móvil durante la descarga y corte en
    el último paso;
  - `GUIA_JS_LOCAL` integrado en la QA (prueba un JS local contra producción).
  - Resultado: 42 ok y 0 fallos contra https://davidportodiaz.com. Nota: los casos de carga también pasan con el
    JS de producción; protegen frente a regresiones, no demuestran un fallo previo.
  - Falta: tras #2042, rebase con guia-web.js v7 / v1-shell v46 + check-asset-versions --update-hashes, y PR.
- Novedades · 7 días (N4), `.worktrees/novedades7`, 66a93ef: code review GPT en curso; PR tras #2042 con CSS v=66.

## Valorado

- Discord por género: ver PENDIENTES (N10). Hacen falta invitaciones por canal creadas en Discord.

## Pendiente

- Ver PENDIENTES.md, sección «Encargo nocturno 09→10/12».

## Alarmas de la carga nocturna (sesión de vigilancia)

- 03:03 Madrid:
  - main en rojo por el QA de Editoriales tras #2042: el test esperaba el href viejo del menú. Arreglo en #2049 (auto-merge).
  - #2046 (reloj del radar) en rojo: `test-radar-drive-coverage` medía el ICS con el verified_at vivo y la reverificación sacaba a Elcano. Arreglado por clase en #2050: el ICS se mide con las fichas normalizadas al reloj de la revisión; lección `cobertura-radar-reloj-fijo`. Probado en local con los datos de main y de #2046.
  - Carga 48438918770: en «publish» desde las 00:28 UTC, sin PR todavía; límite del job hacia las 05:23 Madrid. Hay 3 dispatches en cola detrás (no se repiten si esta queda verde).
  - Sin investigar: «Post-deploy deep audit» y «Navigation round trips (advisory)» en rojo en main.
