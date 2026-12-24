# t25 · Narrador y duración del audiolibro (25/12/2026)

## Qué cambió
- `reading_amazon_market.py`: `duracion_minutos` («8 horas y 15 minutos», «8 h y 15 min», «55 minutos», «1 hora»),
  `nombres_narradores` («Narrado por: A, B y C»), `ficha_audiolibro` (filas «Narrado por»/«Narrador» y
  «Duración [de la escucha]» de los detalles, más la firma con papel «Narrador») y `audible_datos`.
  `audit_book` ya abría la ficha del audiolibro por su ASIN (precio de Audible, en caché): ahora de la misma página
  guarda `ficha.narradores` y `ficha.duracion_min`. No hay lectura extra de Amazon.
- `amazon_edge_extraer.js`: lee también la tabla `#audibleProductDetails` hacia `detalles`.
- `reading-amazon-audit.py` (`apply_ficha_completa`): `libro.narradores` y `libro.duracion_audiolibro_min`, solo si
  faltan (mismo camino que traductores, medidas, etc.).
- `campos_ficha_amazon.py`: ambos en `CAMPOS_LIBRO_FICHA` (la ingesta los conserva, el builder los admite) y validados
  en `campos_invalidos`. `CAMPOS_FICHA` documenta el destino.

## ¿Se enseñan en la página del libro?
**No.** `build-reading-catalogue.py` no usa `narradores` ni `duracion_audiolibro_min` (los campos no existían en el
catálogo: solo `amazon_frente_a_ficha.py` los citaba). No se ha cambiado el diseño: pintarlos queda para David.

## Probado
- `tests/test_amazon_audiolibro_narrador.py` (9): formatos de duración, narradores, extractor JS real sobre HTML
  sintético (`tests/fixtures/amazon-ficha-audiolibro.html`, cheerio), `audit_book` → `apply_ficha` → libro, no pisa
  datos, validación. Con los tests de la norma y los de ficha de Amazon: 128 passed; otros 27 cercanos passed;
  `import-reading-sheet.py --check` OK.
- `puerta_previa.py`: 298 contratos afectados (>50), la cubre Actions.

## No probado / pendiente
- **Selector real de Amazon sin confirmar**: no se abrió Amazon ni el Edge 9275. `#audibleProductDetails tr` es
  una suposición; las etiquetas aceptadas (Narrado por, Narrador(es), Duración, Duración de la escucha/audio) también.
  Hace falta ver una ficha real de audiolibro (cobertura esperada: 121 fichas con ASIN de audio) y ajustar.
- Mostrar narrador/duración en la ficha del libro: diseño con David.
