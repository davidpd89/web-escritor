# Carga sin publicar: que se corrija sola (24/12/2026)

Rama `fix/aviso-carga-sin-publicar`, parte de main con la #2886 ya fusionada (y la #2884).

## Qué pasó (medido)
- La última carga fusionada en main fue la #2591 (21/12 09:24 UTC). Las del 22, 23 y 24 guardaron datos en
  `automation/reading-datos-*` sin abrir PR.
- El run 51485895680 acabó en «success» con `aplazado` en noche.json: sin anotación ni aviso.
- El run 51543633601 (manual, 24/12 09:15 Madrid) paró en «Main must pass its contracts» (firma
  `main rojo: tests/test-ci-pr-concurrency.py`) ANTES de abrir su PR de datos. `reintento_main_verde.py` solo
  reanudaba con una PR de datos roja (`pr_roja`): sin PR devolvía `sin_pr` y la carga esperaba a la noche.
- altas-por-dia.json suma lo GUARDADO (353 el 22 y 978 el 23), no lo que llegó a main.

## Cambios
1. `scripts/pulso.py`, comprobación `carga_publicada` (config/pulso.json, «carga publicada»): horas desde la
   última PR `automation/reading-catalogue-AAAA-MM-DD-*` fusionada. Con más de 30 h actúa: relanza
   reading-catalogue-sync.yml con `motivo=manual` si no hay carga en curso, ni PR de carga abierta, ni
   main-contratos en rojo, ni una última carga fallida con la misma firma y la misma huella de código (la huella
   se calcula como `noche._codigo` desde la API del árbol de main). Como mucho una cada 6 h, salvo la carga que
   paró por main rojo: esa se relanza en cuanto main vuelve a verde, también de día, una vez por carga parada.
   Fallo repetido con la misma firma: encargo `cualquiera__a1-carga-<firma>.txt` en `~/ia/cola/pendientes`,
   uno por firma (no lo repite si ya está en pendientes, en-curso, espera o retenidas). Respeta `--sin-avisos`.
   El texto lleva «altas guardadas/publicadas» de los tres últimos días.
2. Avisos: relanzamientos y encargos van a la bandeja (`ntfy`). A `ntfy_david` solo con 48 h sin publicar y una
   corrección automática ya fallada, un mensaje al día: «Llevamos N días sin publicar libros nuevos. Estoy en
   ello; no tienes que hacer nada.»
3. `hueco_novedades`: libros de la web de los próximos 14 días frente a los españoles de amazon-listados.json
   (idioma de la fila o, en la copia de la rama, prefijo 978-84). Umbral = mitad de la cobertura mediana de la
   ventana (días con 5 o más en Amazon). Medido el 24/12 con catalogo-estado y main: 31/12 = 27 en Amazon y 2 en la
   web (cae); 28/12 9/9, 07/01 16/25 y 08/01 47/58 no caen. Un día con 0 en Amazon no es un fallo. Lista los ISBN que
   faltan con su motivo (cuarentena, vetado, en el catálogo como borrador, sin alta todavía).
4. `scripts/noche.py cerrar`: con resultado `aplazado` o `degradado`, `::error title=CARGA SIN PUBLICAR::` y una
   línea en el resumen del job. No cambia el código de salida: la cadena nocturna sigue. No hizo falta tocar el
   workflow.
   Además `noche.py main-verde --cabeza sin-pr` y `reintento_main_verde.py`: sin PR roja, si lo último de la noche es
   una carga parada por main rojo, se anota el pendiente `reintento` con su marca y se despacha (también de día).
5. `presupuesto_sitio.py`: el registro sigue contando las GUARDADAS por día (el cupo), y aparte `_publicadas`
   ({día: altas en main}, de las PR de carga fusionadas, «Incorpora N ediciones»). `_ledger` lo ignora.
6. Tests: `tests/test_carga_sin_publicar.py` (caso sintético del 22 al 24/12). Ajustados
   `test_huecos_pr_datos_bloqueada.py`, `test_presupuesto_sitio.py` y `test_pulso.py`.
   Fila: `.ci/pendientes/actions/2026-12-24-carga-sin-publicar-22-24-12-pulso-relanz.md`.

## Verificado
- pytest de los tests nuevos y de los afectados (pulso, noche, main_verde, presupuesto, huecos_pr_datos): en verde
  en local.
- Umbral del hueco con datos reales (catalogo-estado/amazon-listados.json y data/reading-catalogue de main).

## Pendiente
- Ver en real: la próxima carga aplazada o degradada muestra la anotación; el pulso de Windows relanza con más de 30 h.
- `carga_publicada` y `hueco_novedades` no van en `--actions` (estado local, cola y .local/ del PC).
- `hueco_novedades` lee `.local/amazon-listados/amazon-listados.json` del checkout del pulso (AUTOREPAIR_REPO).
