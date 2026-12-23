# Portada por formato (Kindle / audiolibro) — 23/12/2026

Fila: `.ci/pendientes/formatos-precios/2026-12-21-web-al-filtrar-por-kindle-o-audiolibro-l.md` (decisión de David del 21/12: sin carrusel; al filtrar por Kindle o audiolibro, la portada de ese formato y, si no la hay, la general).

## Cambios
- **Lector de fichas** (`reading_amazon_market.audit_book` + `amazon_edge_extraer.js`): el extractor devuelve `portada`, el id de la imagen principal de la ficha (papel, Kindle o Audible: `#landingImage, #ebooksImgBlkFront, #imgBlkFront, #main-image`). `format_covers()` lee la portada de la ficha del ASIN Kindle y del ASIN de audiolibro: la ficha ya abierta no se repite (caché por lectura: la del audiolibro sirve también para su precio), y una ficha de formato solo se pide si el libro no tiene ya leída la de ese ASIN. Si hay captcha en la ficha de formato, se para sin perder el registro principal. Registro: `portadas_formato: {ebook|audiolibro: {asin, url}}`.
- **Lector de listados** (`amazon_listados_aplicar.registro/unir`): si el ASIN de la tarjeta es el Kindle o el audiolibro del libro, su imagen es la portada de ese formato; al unir, manda la ficha.
- **Carga** (`apply_format_covers`, llamada desde `reading-amazon-audit.apply_records` tras la portada general): descarga por el mismo `fetch_bytes`/`convert` de la carga (`m.media-amazon.com`, sin hosts nuevos) y guarda con `reading_cover_store.put` (almacén activo `READING_COVERS_STORE_DIR/URL`, hoy portadas-2) con nombre `…-ebook-v<huella>.webp` y su `-320`. Catálogo: `libro.portadas_formato[fmt] = {asin, portada_local, ancho, alto, fuente_url, fecha}`; solo `{asin}` si no hay imagen o es la misma que la general. Sin portada real general (provisional) no se pone. Una descarga fallida no apunta nada: se reintenta.
- **Validación** (`build-reading-catalogue.py`): campo permitido; formato `ebook|audiolibro`, ruta webp existente (repo o almacén) y medidas.
- **Web**: la tarjeta lleva en su `<img>` `data-cover-<fmt>`, `-srcset` y `-size`; `modeCards` (vista Kindle/audiolibro) solo cambia `src`, `srcset`, `width` y `height`, y al salir se restaura. Sin elementos, clases ni CSS nuevos.
- `scripts/portadas_formato_medir.py`: medición sin red.
- `scripts/pendientes_indice.py`: lo habitual. `portada_web.py` **no existe** en el repo (ya lo anotó la auditoría del 12/12); el camino real de descarga es el de la carga descrito arriba.

## Medición de hoy (`python scripts/portadas_formato_medir.py`, 28.156 publicados)
| formato | en la web | ya leídas en el registro (ficha abierta = ese ASIN) | distintas de la general | con ASIN del formato |
|---|---|---|---|---|
| Kindle | 0 | 32 | 32 | 1.854 |
| Audiolibro | 0 | 1 | 1 | 451 |

Hoy no hay ninguna en la web: el campo es nuevo y llegarán a medida que el lector (Edge 9275) relea fichas. No se ha ejecutado el lector (solo código, como pedía la tarea).

## Verificaciones (locales)
- `tests/test_portadas_formato.py` (15, fixtures sintéticos): lector de fichas, listados, carga (miniatura, sin repetir descarga, igual a la general, fallo, no borrar), atributos de la tarjeta y que el JS no crea elementos ni clases.
- Ajustados por el comportamiento nuevo: `tests/test_reading_amazon_audit.py` (el lector pide ahora también las fichas Kindle y audiolibro; nueva clave `format_covers_added`).
- Pasan además: test_amazon_listados_aplicar, test_amazon_ficha_completa, test_amazon_edge_ficha, test_amazon_listados, test_amazon_audit_isbn_destination, los 4 de «antes de cada push», test_tarjeta_marca_hidratacion, test_reglas_catalogo_unica, test_toca_catalogo, test_versiones_sin_choque, test_validacion_memoria, test_source_control_bytes, test_salida_qa_js; `node --check` de los dos JS.
- `puerta_previa.py` lista 172 contratos (>50): no se corre en local, la cubre Actions.

## Visual
No hizo falta tocar nada visual: solo cambia la imagen. Nota: una portada de audiolibro es cuadrada; con el CSS actual (`object-fit: contain`, alto máximo de la caja) se ve cuadrada dentro del mismo hueco, sin cambiar el tamaño de la tarjeta. Si David la quiere recortada o con otro marco, eso sí sería un cambio visual (no hecho).

## Pendiente
- Coste: el lector pide hasta 2 fichas más por libro (una vez por ASIN de formato). Vigilar el ritmo del lector y los captchas.
- Verificar en real tras las próximas lecturas: `python scripts/portadas_formato_medir.py` y la vista /kindle o /audiolibro con un libro que la tenga.
- La fila queda `[ ]` con nota hasta verlo en main.
