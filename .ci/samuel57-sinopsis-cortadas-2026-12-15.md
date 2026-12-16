# samuel57 · sinopsis cortadas, reparadas en origen (15/12/2026)

## Causa (comprobado)
- La FUENTE corta, no nosotros. Planeta sirve un adelanto de ~400 caracteres que acaba en «...» (290 fichas).
  todostuslibros/Penguin sirven el bloque visible cortado a mitad de palabra (Antequera, `isbn-9791388381577`:
  «…sociedades ibér»; comprobado en la página en vivo). Nuestro `recortar` y `editorial_synopsis` cortan en frase o con «…».
- Los «...» de todostuslibros (58) y de otras editoriales son suspense del texto, no corte: no se tocan. Las `sinopsis_breve`
  acaban en «…» a propósito: no se tocan.

## Cambios
- `scripts/reading_sinopsis_corte.py`: detector único (`sinopsis_cortada`) + reparador (recorta a la última frase completa;
  si queda < 100 caracteres, descarta `sinopsis_completa`). CLI: `python scripts/reading_sinopsis_corte.py [--aplicar]`.
- `scripts/reparar_en_origen.py`: regla `sinopsis_cortada` (corre en cada carga antes de la puerta; nunca tumba el lote).
- `scripts/check-reading-data.py` + `tests/test_reading_sinopsis_cortada.py`: contrato con el MISMO detector.
- Datos (commit aparte): 446 fichas en `data/reading-catalogue/libros/*.json` (435 recortadas, 11 descartadas). Sin tocar workflows.

## Cifras (sobre 4.867 → 4.856 con sinopsis_completa; 26.213 fichas)
| | antes | después |
|---|---|---|
| detector afinado (cortadas) | 446 (Planeta «...» 290, frase cortada 144, palabra cortada 12) | 0 |
| sin puntuación final (detector grueso) | 508 | 353 (firmas, listas, series: no son corte) |
| acaban en «...» | 356 | 66 (suspense de otras editoriales) |
La medición previa (892/381) era más gruesa; la mía cuenta como puntuación `.!?…»"”)]:;*`.
Revisados a mano ~45 finales: 5 falsos positivos (firmas «Dr. W. Li, autor de…», «El País», «Resumen», abreviaturas) → corregidos en el detector.

## Comprobado
- `pytest` tests/test_reading_sinopsis_cortada.py, test_reparar_en_origen.py, test_check_reading_data_cobertura.py, test_gh_listas.py: 43 OK.
- Re-ejecutar `--aplicar` da 0 cambios (idempotente). Más: test_reading_editorial_shouting y test_reading_text_encoding OK.
- Casos: Antequera, Planeta (Niños ancestrales), Rentaro (todostuslibros), «Un viaje fas»; 10 textos válidos intactos.

## Pendiente / fallos
- `test_reading_full_synopsis_taxonomy::test_month_only_publication_date…` falla en el worktree por falta de `recomendaciones/libros/eva-esta-dormida-…/index.html` (página generada; no relacionado). Las páginas y pagefind se regeneran por Actions tras fusionar.
- No se ha esperado la CI. Falsos negativos posibles (cortes sin pistas, p. ej. último párrafo corto) sin medir.
- Descartadas 11: quedan con `sinopsis_breve`; 0 fichas se quedan sin ninguna sinopsis.

## Falsos negativos (15/12/2026, segunda pasada)
Medido sobre las 4.856 fichas con `sinopsis_completa` (tras las 446 reparadas); el detector de la primera pasada daba 0.
| patrón (no detectado) | fichas | fuente | veredicto |
|---|---|---|---|
| acaba en minúscula sin punto | 306 | todostuslibros 266, penguin 28, nordica 7 | casi todo firmas, listas de reseñas, índices, títulos; **cortes reales: ~7** |
| acaba en «…» | 35 | todostuslibros 25, planeta 9 | suspense / «Las lectoras opinan…»: legítimo |
| acaba en «...» | 66 | todostuslibros 58, penguin 5, planeta 2 | suspense (ya documentado) |
| acaba en MAYÚSCULAS/otro | 46 | todostuslibros 40 | rótulos («SEINEN»), firmas: legítimo |
| coma final / guion final | 2 / 1 | todostuslibros | 3 casos, no es clase (≤3), conservados |
| comillas o paréntesis sin cerrar | 6 / 3 / 2 | todostuslibros | 11, ruido de maquetación; no es corte demostrable, conservados |
| longitud exacta 250/255/300/500/512/1000 | 24 | todostuslibros 20, planeta 3 | coincidencia de longitud sin otra pista: no marcado |

**Clase con >3 casos reales: palabra final truncada** («…numerosas entrev», «…metodol», «…el Rey de los Monst», «…lo impo»,
«…característi», «…Aquel que prome»): 6 detectadas y reparadas (6 fichas en `libros/03,05,08,15,20,33.json`). Sigue la regla
de la primera pasada (se recorta a la última frase; nunca tumba el lote).
- Detector (el mismo, `reading_sinopsis_corte.sinopsis_cortada`): la última palabra no existe en el vocabulario del catálogo
  (`config/vocabulario-sinopsis.txt`, 11.663 palabras completas con ≥5 apariciones; regenerar con `--vocabulario`) pero es el comienzo de una que sí.
  Sin fichero de vocabulario no marca nada nuevo.
- Salvaguardas (tests `PalabraCortadaSinPistas`): se conservan «Grit», «Mac» (nombres cortos en mayúscula), listas de nombres
  («…José Luis Ara»), firmas y rótulos en mayúsculas.
- **Pendiente / no detectable**: cortes en mayúscula corta o tras otra mayúscula (Mac, Krak, Encu, «Francisco Fer», «Maven Tri»,
  «cadenas.Porq»: ~6 fichas probables, se conservan por dudosos), y cortes justo en frontera de palabra (sin pista alguna).
- Comprobado: 60 tests OK (sinopsis_cortada, reparar_en_origen, cobertura, gh_listas, shouting, encoding); `--aplicar` idempotente (0 tras aplicar).
  CI no esperada.
