# samuel29 — reparar en origen (14/12/2026)

## Hecho
- `scripts/reparar_en_origen.py`: módulo único de reparación de entrada. Cada regla = `detecta` + `repara`; el contrato
  importa el mismo detector. Se enchufa en `reading_quarantine.REPAIRS` (cada carga, antes de aislar) y las altas
  (`catalogo_amazon`, `reading_intake_pipeline`) ya pasan por `tidy_title` / `titulo_legible`.
- Hueco real cerrado: `FEMINISMOS ENEMIGOS: TERFs, policías…` gritaba al inicio (contrato: 3 palabras con racha de
  mayúsculas) pero `is_shouting` pedía el 70 % del título. Ahora hay UNA regla, `reading_titles.SHOUT_INICIO` /
  `grita_al_inicio`: la importa el contrato (`test_reading_editorial_shouting`) y `tidy_title` la repara (baja solo la
  racha inicial; «TERFs» se respeta) y reescribe la descripción que repite el título.
- Título vacío (`isbn-9781329655430`: «A», de «a»): `titulo_legible` (≥2 letras o cifras: «76» y «6:01» valen) la
  comparten contrato y entrada. Altas: se rechazan (`Rejected`/`SourceError`). Publicados: se recupera de la ficha previa
  por ISBN o de recuperadores (`recuperador_ttl`: todostuslibros por ISBN, no activo por defecto: sin red en la carga).
  Sin fuente → cuarentena, el lote publica igual.
- Aprendizaje: `registrar_reglas_nuevas` escribe `data/reading-reglas-por-reparar.json` (regla, ejemplo, desde, veces) con
  lo apartado que ninguna regla explica; `reading_quarantine.py --report` lo lista como «regla nueva por reparar».
  Con la cuarentena actual saldrían: `test_price_dates` ×10 y `título único` ×5 (reglas sin reparador: la siguiente PR).
- Control de clase `tests/test_reparar_en_origen.py` (13 pruebas): todo contrato de `DATA_CONTRACTS` y familia
  `DATA_FAMILIES` clasificado (reparable → regla con reparador; irreparable → None); casos reales (2 ISBN + lección
  `gritos-titulos`); idempotencia; permutaciones sin título gritando; registro. Lección nueva `reparar-en-origen` en
  `config/lecciones.json`.

## Inventario (resumen)
Reparables al entrar: gritos (título/descripción), título vacío, mojibake, título largo, autores en mayúsculas/partidos,
ISBN con guiones/ISBN-10, fechas d/m/a y URL http. No reparables (se regeneran o son decisión editorial): paridad de
páginas/JSON-LD/índices, relaciones, taxonomía, formatos, PVP, módulos de lectura, humo de mercado; títulos repetidos y
fechas de precio caducadas siguen a cuarentena y quedan registrados.

## Comprobado
- 13 nuevas + test_lecciones, editorial_shouting (25.000 subtests), normalizar, prose_tidy, quarantine*, ensayo_carga,
  cobertura, catalogo_amazon, intake_pipeline, amazon_published_copy_smoke: todo en verde en el worktree (checkout
  parcial; los fallos iniciales eran por ficheros no descargados: portadas, audio, fuentes).
- Punto 5: #2259 (fusionada 14/12 08:51Z) ya hace `update-branch` en vez de rehacer la PR de datos; rojo + por detrás de main →
  `carry` (reconstruye con el código nuevo sin volver a consultar fuentes). No se ha duplicado.

## Pendiente
- Una PR de datos en rojo y YA al día con main se cierra y se regenera (consulta fuentes otra vez); no distingue QA de
  código rojo en main de fallo de datos. No se tocó (workflows congelados, y es otra tarea).
- Convertir en reparadores `test_price_dates` y `título único` cuando salgan en el registro tras la próxima carga.
- Activar `recuperador_ttl` en la carga si David quiere red en esa fase.
- CI/fusión de la PR: ver el resultado en la PR (no comprobado al escribir este informe).

## Prompt para seguir
«Lee .ci/samuel29-reparar-en-origen-2026-12-14.md. Mira data/reading-reglas-por-reparar.json tras la última carga y
convierte la primera regla nueva en `Regla` de scripts/reparar_en_origen.py con su caso real en
tests/test_reparar_en_origen.py. Una PR, worktree propio.»
