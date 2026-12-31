# Avisos lote 20261231-0649: main rojo (31/12/2026)

## Causas
1. **Contratos en main tras fusionar en rojo** (3 runs seguidos; el último completado, 52881138430, sobre e0fb6c7). Los fallos de los runs 52805766726 y 52856151535 no se repiten en el último; en la cabeza 7a2653d siguen dos:
   - `test_t30_alto_estimado_tarjeta`: #3540 bajó el alto estimado de la tarjeta de libro en pantalla ancha de 1000 a 860 px (el contrato pide >= 950; las tarjetas reales miden 815-1050). Se vuelve a poner en 1000 px.
   - `test_acento_audiolibro.test_los_castellanos_guardados_estan_completos`: la carga #3541 clasificó como «latino» B0CL5CQZB4, que en `data/reading-audiolibros-castellanos.json` aparecía como la grabación castellana de B0BVGWBHQT. Quito esa entrada; el builder (`audiolibro_castellano`) ya no ofrece una «castellana» que el fichero de acentos marque con otro acento; el test del fichero solo comprueba la forma (los acentos los reescribe la carga cada noche y no deben poner main en rojo). Test nuevo: `test_la_castellana_reclasificada_no_se_ofrece`.
2. **PR DIRTY con regenerar-pr fallido** (#3136, #3340, #3384, #3545; 5 veces en una semana): la siguiente publicación sustituye y cierra todas esas PR («Sustituida por...»), así que el aviso nunca pedía nada. Arreglo en el guion local `C:\Users\pblac\ia\vigilante-github.ps1` (con .bak): las ramas `automation/reading-catalogue-textos-*` y `automation/radar-clock-*` se tratan como las de carga (solo log). Se prueba con `prueba-dirty-regenerar.ps1`, que incluye casos nuevos.

## Verificado
- En local: los 11 tests de los dos ficheros pasan; el «antes de cada push» pasa (62 passed); `import-reading-sheet.py --check` termina sin salida.
- `puerta_previa`: 459 contratos afectados → los cubre Actions.

## Pendiente
- Ver «Contratos en main» en verde después de fusionar esta PR (lo sigue el jefe).
