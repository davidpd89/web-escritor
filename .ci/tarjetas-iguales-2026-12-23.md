# Tarjetas iguales en el catálogo · 2026-12-23

Diseño aprobado por David (23/12, 12:45): maqueta «Tarjetas iguales», todo alineado a la izquierda. Rama
`feat/tarjetas-iguales` (PR: la que abre esta rama; URL en la salida del trabajador).

## Cambios
- `assets/reading-catalogue.css` (bloque «Tarjetas iguales» al final; `?v=` no se sube, ADR 0006):
  - Título: hueco fijo de 2 líneas (`line-clamp:2`); con 1 línea, centrado en vertical (`flex` + `min-height:2.2em`).
  - Autores: 1 línea con «…» (enlaces sin cambios).
  - Editorial: 1 línea con «…» (antes se cortaba a media letra en móvil); con ficha, subrayada, sin negrita, azul del
    autor al pasar el ratón. Sin ficha, texto normal.
  - Estrellas (opcionales desde #2753) y etiquetas: 1 línea; etiquetas, las que quepan.
  - Sinopsis: llena el hueco hasta los precios y corta con «…» en la última línea entera. Caja de líneas exactas
    (no asoma la siguiente) y el sobrante (≤ 8 px) va a su margen. Líneas: 4 (4 formatos), 5 (4 sin estrellas),
    6 (3 formatos), 7 (3 sin estrellas); vista Kindle/Audiolibros 9-10 (escritorio) y 10-11 (móvil).
  - Formatos, precios y botones: sin tocar.
- `scripts/build-reading-catalogue.py`: `CARD_SYNOPSIS` 200/150 → 320 (el texto tiene que sobrar para que el CSS
  corte; con 200/150 quedaba una línea en blanco); línea de editorial vacía (`CARD_EMPTY_BYLINE`) si no hay datos.
- Tests: `test_reading_card_contract.py` (misma sinopsis con o sin distintivo) y
  `test_reading_full_synopsis_taxonomy.py` (límite = `CARD_SYNOPSIS`).

## Comprobado (local, Playwright headless, perfil temporal)
Medido sobre las páginas publicadas en producción con `reading-catalogue.css` sustituido por el nuevo (el build
completo local pasaba de 20 min con la máquina cargada; se cortó dos veces). Sinopsis de 320 simulada con la de la ficha.
- /recomendaciones/ (24-48 tarjetas): escritorio 1440 → 1 sola altura (913 px); móvil 390 → 1 sola (840 px).
  Antes: 9 alturas distintas en escritorio y 18 en móvil.
- Casos cubiertos: título de 1 y de 2 líneas, 3 y 4 formatos, con y sin estrellas; todas las sinopsis llenan su caja.
- Vista Kindle: 1 altura (900 px / 827 px). Editorial Harlequin Ibérica: 1 altura (917 px / 840 px).
- Tests: tarjeta y sinopsis 25 OK; `test_reading_affiliate_card_ux` 6 OK; accesibilidad/hover de tarjetas 8 OK.
  Fallos solo por no tener HTML generado en local (FileNotFoundError de `recomendaciones/index.html`): los cubre la CI.
- Peso: /recomendaciones/ 451 KB frente al límite de 1,99 MB (+~6 KB por la sinopsis más larga).
- `puerta_previa.py`: 304 contratos → no se corre en local (norma: > 50), la cubre Actions.
- Regresión visual: /recomendaciones/ es ruta `soft` y las líneas base solo se capturan en CI; no se tocan.

## Capturas (`.ci/tarjetas-iguales-capturas-2026-12-23/`)
- `antes-escritorio-1440.jpg`, `despues-escritorio-1440.jpg`, `antes-movil-390.jpg`, `despues-movil-390.jpg`
- `despues-vista-kindle-escritorio-1440.jpg`, `despues-editorial-harlequin-{escritorio-1440,movil-390}.jpg`
- `medidas-despues.json` (alturas por bloque y líneas de cada tarjeta) y `medir.mjs` (script de medida).

## Pendiente
- CI de la PR y fusión (auto-merge). No verificado en producción tras desplegar.
- Al empujar, el último run completado de «Contratos en main tras fusionar» era rojo (2a6d2a69: paridad-isbn y
  `test_un_solo_azul`), con el arreglo #2777 (1da2cf87) en curso. La rama está rebasada sobre 33a48fe, que ya lo
  incluye; si la CI de la PR cae por esos mismos contratos, es main, no este cambio (relanzar tras main verde).
  Tras el rebase: `test_un_solo_azul` 5 OK y medidas repetidas (913 px / 840 px, una sola altura).
- La maqueta (artefacto de claude.ai) no se pudo abrir desde aquí (acceso denegado): hecho según el encargo escrito.
- Fila `formatos-precios/2026-12-22-tarjetas-iguales-capturas`: nota añadida; pasar a [x] al verlo en producción.

## Prompt para sesión nueva
«Repo C:\GIT\web-escritor. Lee .ci/tarjetas-iguales-2026-12-23.md. Si la PR de feat/tarjetas-iguales está
fusionada y desplegada, mide /recomendaciones/ a 1440 y 390 (una sola altura de tarjeta) y marca [x] la fila
2026-12-22-tarjetas-iguales-capturas con pendientes_indice.py.»
