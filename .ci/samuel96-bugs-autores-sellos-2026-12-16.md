# samuel96 · ronda exploratoria: páginas de autor y de sello (2026-12-16)

Rama `samuel96/bugs-autores-sellos`. Una sola tarea: recorrer páginas de autor y de sello como lector y cruzarlas con `data/reading-catalogue.json`.

## Qué se recorrió
- **Barrido completo en el builder** (sin navegador, HTML renderizado de verdad): los 3.877 autores con ficha y todos los sellos con libros, todas sus páginas. Se comprobó que el h1 es el nombre, que el recuento del encabezado = libros listados = libros del catálogo con ese autor/sello, que ningún libro listado es de otro autor/sello, que no hay duplicados en «Todos sus libros», que ningún enlace a ficha apunta a una ficha inexistente, que ninguna página sale sin libros y que no hay enlaces a autores sin ficha. **Resultado: 0 fallos** (el recuento, los homónimos y los enlaces están bien).
- **Navegador (Playwright, `chromium.launch()`)** sobre la web publicada: 60 autores (los de más libros y una muestra) y 30 sellos, con las fichas enlazadas pedidas una a una, consola y 4xx/5xx del propio sitio: **0 fallos** (los 429 de goatcounter son de terceros). Capturas de lo raro, miradas una a una.
- Nombres: cruce de las 3.877 fichas de autor y los sellos con reglas de escritura (minúsculas, punto final, tildes en mayúscula dentro de la palabra, partículas).

## Fallos
| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| Autor con nombre todo en minúsculas en h1, migas, título de pestaña y frase «… escribe sobre todo…» (`osvaldo cibils`, `carmen colodron villar`, `national geographic`) y sello `editorial minúscula` («editorial minúscula (sello independiente): 4 libros…») | `/recomendaciones/autores/osvaldo-cibils/`, `/recomendaciones/editoriales/editorial-minuscula/` | La fuente trae la firma así y `clean_author` solo arregla las que vienen enteras en MAYÚSCULAS; el builder pinta `nombre` tal cual | `display_author` / `display_publisher` (reading_intake_core.py): mayúsculas a nombres propios sin tocar el estilo propio (`bell hooks`, `rupi kaur`, `danah boyd`) ni los seudónimos de una palabra | `tests/test_reading_nombres_presentados.py` |
| Firma con punto de cierre en el h1 (`DOBBS.`, `Adams.`, `De Lorenzo Román.`, `Medio Ambiente y Movilidad.`; en libros hay 28 firmas así, 8 con página de autor; sello `Diputación de Sevilla. …Publicaciones.`) | `/recomendaciones/autores/dobbs/` | La fuente cierra la firma como una frase; nada lo quitaba | Se quita el punto tras palabra entera (≥4 letras); se respetan iniciales y abreviaturas (`Co.`, `Inc.`, `Mad.`) | ídem |
| Tilde mayúscula dentro de la palabra (`Gema SÁnchez JimÉnez`) | `/recomendaciones/autores/gema-sanchez-jimenez/` | Mojibake de capitalización de la fuente | Se baja la tilde mayúscula entre letras (no toca `BOLLÉE`, `MARÍA`) | ídem |

Cómo se aplica: `presentar_nombres` (en `validate`, para los libros) y `presentar_registros` (al leer las fichas de autor y de sello) usan la misma función, así que el nombre sigue uniendo libro y ficha; si dos fichas acabaran con el mismo nombre se deja la grafía de origen (0 casos hoy). No se reescribe el catálogo: el contrato `test_no_published_author_is_written_in_capitals` sigue igual.

## Sin arreglar (y por qué)
- **Datos de origen siguen mal** (`osvaldo cibils` en `reading-authors.json` y en los libros): la fuente vuelve a traerlos así; corregirlos a mano en los datos choca con #2326 (samuel74, autores con barra/años), que toca las mismas fichas. El arreglo de presentación cubre los nombres actuales (8 fichas de autor y 2 sellos con página afectados; 28 firmas en libros) y los futuros.
- **«Varios autores» y «Anónimo»** tienen página de autor con 392 y 51 libros de autores distintos: están en `COLLECTIVE_AUTHORS`, es decisión del catálogo y no un fallo de recuento; no se toca (si se quiere retirar esas páginas, es decisión de diseño).
- **Títulos con basura de la fuente** vistos de paso (`Pensó durante 6s Sí 2026…` en `osvaldo-cibils`): zona de datos (ronda 74, #2326) y textos (ronda 81, #2338).
- En la ficha de un sello, «Novedades de los últimos 90 días» y «Todos sus libros» repiten los mismos libros en la primera página: es el diseño aprobado (hay TOC para ambos); anotado por si se quiere revisar.

## Verificaciones
- `python -m pytest tests/test_reparar_en_origen.py tests/test_check_reading_data_cobertura.py tests/test_gh_listas.py tests/test_reading_nombres_presentados.py tests/test_reading_editorial_shouting.py`: ver resultado en la PR.
- Páginas re-renderizadas con el arreglo: `Osvaldo Cibils`, `DOBBS`, `Gema Sánchez Jiménez`, `National Geographic`, `Editorial Minúscula (sello independiente)…`.
- Regresión de navegador: `node qa/autores-sellos-recorrido.mjs <publicada|local> [informe.json] [N autores] [N sellos]` (base solo `publicada` o `local`; informe siempre en `qa-artifacts/`).

## Pendiente
- Que la CI confirme `content-indexes`: en `data/content-registry.json` y `mapa-del-sitio/` solo se tocaron a mano las etiquetas de esas 8 fichas y 2 sellos. Al regenerar con el builder completo salió además deriva ajena a esta PR en el registro (etiquetas `…: null` de libros y entradas de sellos nuevas); no se ha subido.
- Comprobar en la web publicada tras el despliegue que los nombres salen bien.

Prompt para seguir: «Repo web-escritor. Lee .ci/samuel96-bugs-autores-sellos-2026-12-16.md y comprueba en producción los nombres de autor corregidos (osvaldo-cibils, dobbs, gema-sanchez-jimenez, editorial-minuscula).»
