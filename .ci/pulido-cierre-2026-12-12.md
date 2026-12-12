# Cierre del pulido del catálogo — 12/12/2026

Continúa el trabajo de codex (informe y capturas completos en la rama `fix/catalogo-pulido`, PR #2144, y en el commit de cada PR bajo `.ci/pulido-capturas/`).

## PR fusionadas (una por clase, en orden, con auto-merge)

| Clase | PR | Notas de la CI |
|---|---|---|
| 1 Tarjetas: pie alineado y filas de formato | #2144 | verde |
| 2 Selector de vistas en la barra | #2148 | Humo del catálogo rojo: con texto al 200 % a 390 px las 4 vistas desbordaban; ahora saltan de línea (CSS 83) |
| 3 Acentos azules solo en interactivo | #2149 | pa11y rojo: texto #0075b8 sobre --dp-sky daba 4,29:1; fondo pálido a #e9f7fc, 4,53:1 (CSS 85) |
| 4 Botones (Ver ficha contorneado, compra azul oscuro, radio 6 px) | #2151 | verde |
| 5 Carrusel de relacionados | #2152 | reflow rojo (cabecera sin salto de línea al 200 %) y presupuesto de rendimiento: runtime del catálogo 139.436 B > 138.240 B; límite a 141.312 B |
| «Más del autor» (autor con una sola ficha → Autores filtrado) | #2154 | rojo por `atlas-literario/index.html` sin regenerar y por el check de tildes; el enlace ya no lleva el nombre |

CSS final `reading-catalogue.css` v89; JS v77. La PR de datos #2143 de la carga nocturna sigue abierta.

## Clase 6 «Cargar más»: no se incorpora

Medición de codex (`.ci/pulido-capturas/06-medicion/resultados.json`): +220 B de HTML y +1.059 B de JS, sin mejora estable de LCP ni CLS. Se conserva la paginación.

## «Más del autor»: interpretación mía

El módulo no existía. Decisión mía, no de David: en la ficha de un libro con un solo autor que tiene una única ficha publicada se añade `<p class="catalogue-more-author">` con el enlace «Más del autor» a `/recomendaciones/autores/#q=<nombre>`. Con varias fichas o varios autores no cambia nada. Si querías otro sitio o formato, ajustar `more_author_link` en `scripts/build-reading-catalogue.py`.

## Carga nocturna (run 48931723577, success)

- Fotos de autores: 505 de 3.656 en los datos de la PR #2143 (en `main`: 501 de 3.513).
- Resúmenes: el campo `descripcion` está en los 3.656 autores. Asumo que «resúmenes» son estas descripciones; no se han contado sinopsis de libros.
- `python scripts/formatos_perdidos.py` (con `PYTHONIOENCODING=utf-8`; ejecutado sobre datos de `main`, anteriores a la carga): 24.135 publicados, Kindle 5.035, audiolibro 423; 21.374 pendientes por método, relleno ≈ 18 días. El script es agregado, no admite ISBN.
- `isbn-9788409905829` («Sigue adelante»): solo tapa blanda a 17,99 €, precios revisados el 11/12; sin Kindle ni audiolibro todavía.

## Pendiente

- El otro ISBN de Kindle/audio no figura en el encargo; hace falta que David lo indique.
- Repetir `formatos_perdidos.py` cuando se fusione la #2143 (datos nuevos).
- Las pruebas de navegador a 1440 y 390 px y las capturas antes/después son las de codex (clases 1–5); en esta sesión solo se repitieron las comprobaciones de la CI. La clase «Más del autor» no tiene capturas.
- Un stash local `ia-pulido-prep-2026` guarda ajustes de preparación de codex (scripts de navegador y builder); no se ha publicado nada de él.
- Procesos temporales: ninguno abierto en esta sesión.
