# samuel74 · bugs de datos a escala (15/12/2026)

Recorrido: `qa/recorrido_calidad_datos.py` (26.213 libros, 26.125 publicados, 3.880 fichas de autor; sitemap publicado,
31.513 URLs). Reproducir: `python -I -X utf8 qa/recorrido_calidad_datos.py --ejemplos 5 [--web 3000]`.

## Recuento por clase (antes de arreglar)
| Clase | Casos | Veredicto |
|---|---|---|
| Portadas rotas / placeholder | 0 (1.283 «fuera del almacén» sirven desde el repo; 150+120 muestreadas OK) | sin bug |
| Enlaces del sitemap | 0 de 3.000 (HEAD, sin 429) | sin bug |
| ISBN-13 inválido | 0 | sin bug |
| Sagas con número repetido (misma editorial/autor) | 0 | sin bug |
| Fechas > 1 año por delante | 0 (preventas ≤ 12 meses: «Próximamente», por diseño) | sin bug |
| Título/autor con basura de la fuente (`: null`, `#¡REF!`, `NULL`) | 6 libros | **arreglado** |
| Autor con barra sin espacios o años de vida | 21 libros (7 + 16) | **arreglado** |
| Precio de vendedor externo (531 €, 1000 € en tapa blanda) | 2 | **arreglado** |
| Misma persona con otra grafía (orden apellido-nombre) | 14 grupos, 5 con ficha | sin arreglar |
| Misma sinopsis en libros distintos | 16 grupos (la mayoría ediciones del mismo libro) | sin arreglar |
| Nombre de pila repetido («Hossein Hossein Mohand») | 14 libros / 12 firmas | sin arreglar |
| Editorial en el título | 2.429 | sin bug visible: el builder la quita (h1 y `<title>` limpios) |

## Arreglos
| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| h1/`<title>` «Sin Prestar Atención: null», «…Civil: #¡REF! (Estudios…)», autoras «Bach NULL» (5 casos confirmados con Playwright en la web real) | abrir `/recomendaciones/libros/sin-prestar-atencion-null-9789564144450/` | la fuente vuelca valores vacíos y errores de hoja como texto; ninguna regla los veía | detector único `reading_titles.basura_de_fuente` → regla `basura_fuente` de `reparar_en_origen` (título, autores y descripción que los repite) + contrato `tests/test_basura_fuente_smoke.py`; 6 libros reparados en data | `tests/test_reparar_en_origen.py::BasuraDeLaFuente`, `test_basura_fuente_smoke` |
| Autor «Cyril Lieron/Benoît Dahan» (dos personas en una firma) y «José María 1860-1933 Vargas Vila» (ficha distinta a la buena) | `/recomendaciones/libros/en-la-cabeza-de-sherlock-holmes-…`, `ars-verba-…` | `split_authors` solo separaba « / » con espacios y no quitaba años de vida | `_AUTHOR_SEPARATOR` y `_LIFE_YEARS` en `reading_intake_core`; `normalize-reading-authors.py` aplicado (21 libros, 3 fichas retiradas con herederas anotadas) | `tests/test_reading_author_split.py::test_barra_sin_espacios…`, `test_published_catalogue_has_one_person_per_author` |
| «Culpa la tienes tú» a 531,00 € y «Magritte» a 1000,00 € | abrir ambas fichas | no había tope de precio; el barrido toma ofertas de vendedores externos | `PRECIO_MAXIMO_CENTIMOS` por formato en `precio_incumple` (mismo detector que el contrato `test_market_published_offer_chronology`); el precio se retira, la oferta sigue «sin precio comprobado» | `tests/test_reparar_en_origen.py::test_precio_de_vendedor_externo…` |

## Sin arreglar (motivo)
- **Grafías por orden (Doyle Arthur Conan / Arthur Conan Doyle, Lim Lina, Natsume Soseki, Banfi Cristina…)**: 14 grupos, ~10 personas. Unificar exige elegir la grafía canónica (en Banfi la ficha existente es la apellido-primero) y rotar nombres es ambiguo (García Martín ≠ Martín García). Decisión editorial; el detector está en el script.
- **Sinopsis idénticas** (Clamp color shiro/kuro, La nobleza de las flores 21 / Hirayasumi 10, Old knight / Persona 5…): sin otra fuente por ISBN no hay texto que poner; las ediciones del mismo libro son legítimas.
- **Nombre de pila repetido**: hay seudónimos reales («Asato Asato»); necesita revisión por firma.
- Precios altos legítimos (tapa dura 543–700 €) se respetan; el tope solo corta tapa blanda/ebook/audiolibro > 500 € y tapa dura > 1000 €.
- Sin duplicar PR abiertas (#2311 sinopsis cortadas, #2314 pie anterior/siguiente, #2306 sellos, #2302 filtros): ninguna toca estas clases.

## Verificación
- `pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_basura_fuente_smoke.py tests/test_market_published_offer_chronology.py tests/test_reading_pvp_coherence.py tests/test_fecha_publicacion_smoke.py tests/test_author_names.py` → 68 passed.
- `tests/test_reading_author_split.py`: pasa salvo `test_retired_profiles_point_to_existing_heirs`, que exige páginas generadas (`recomendaciones/`, excluida del worktree ligero; falla igual en `armando-bastida`, ajena a este cambio). Lo comprobará CI.
- `tests/test_published_book_author_parity.py` (páginas generadas) no se puede ejecutar en el worktree ligero: pendiente de CI.
- Playwright (`chromium.launch()`, cerrado al terminar): 5 casos por clase en la web real.
- Pendiente: CI de la PR; tras fusionar, regenerar páginas de las 21 fichas y comprobar que las 3 fichas retiradas redirigen.
