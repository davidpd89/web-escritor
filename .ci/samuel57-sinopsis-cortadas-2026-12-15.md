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
