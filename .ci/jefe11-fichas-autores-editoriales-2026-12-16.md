# jefe11 · fichas de autores y editoriales — 16/12/2026

## Respuesta a David
- **Autores: sí está en marcha, pero con una regla que deja fuera a 19.387 autores.** Cada noche la carga (`autores_refresh` → `alta_autores`) da de alta a todo autor con **≥2 obras distintas** y mantiene su ficha. Hoy no queda ningún autor con ≥2 obras y sin ficha salvo 31 firmas que no son personas (Iberley, RBA Coleccionables, Lefebvre, «Anónimo»…; por regla sin ficha). Los libros sin enlace son los de **autores de 1 libro** (14.062 libros, 54 %): no es un fallo de casado, es la regla `MIN_BOOKS_NEW_AUTHOR = 2`. Bajarla a 1 serían ~19.000 fichas nuevas (decisión de producto y de peso del sitio; no la he tocado).
- **Editoriales: NO lo estaba y ahora sí.** `pendientes-creacion.json` (rama `catalogo-estado`) lo escribe la carga, pero **nadie lo consumía**: el lote `editoriales_desde_libros.py` (#2299) se lanzaba a mano. Ahora la carga nocturna lo ejecuta sola (`sellos_refresh`), por orden de nº de libros, 30 sellos por noche, y recuerda lo que no confirma para avanzar por la cola.
- **Libros nuevos:** sí entran en la cola, y si su sello ya tiene ficha la carga lo enlaza sola (`publisher_for`). Un sello nuevo sin ficha entra en la cola de la siguiente noche (ya sin depender de nadie, mínimo 3 libros).
- **Falta:** que cada noche lo confirme todostuslibros (CEGAL). Los 40 primeros sellos de la cola (los que más libros tienen) no se confirmaron: son autoedición/plataformas (Lulu, Legare Street, Independently Published) y nombres de grupo; es la regla buena de #2299, no un fallo. Los sellos reales con pocos libros irán saliendo.

## Cifras (datos de main 16/12, 26.125 libros publicados)
| Medida | Antes | Después de esta PR |
|---|---|---|
| Fichas de autor | 3.899 | igual (la regla no cambia) |
| Libros con todos sus autores enlazados / algunos / ninguno | 11.247 / 816 / 14.062 | igual |
| Autores con ficha existente pero sin enlace (tildes, mayúsculas, «Apellido, Nombre», coautores) | 0 libros | 0 |
| Autores sin ficha: 1 libro / ≥2 libros | 19.387 / 31 (todas firmas colectivas) | igual |
| Libros con sello enlazado | 19.202 (73,5 %) | +los que confirme la carga cada noche |
| Libros con sello sin enlazar aunque su ficha existe | 102 (Amarante 49, Épeiron 42, Letra R 8, Vanadis 3) | 102 (ver pendiente) |
| Libros con sello sin ficha | 6.821 (2.417 nombres, 283 claves con ≥3 libros) | baja según confirme la fuente |
| Consumidor automático de la cola de sellos | ninguno | `sellos_refresh`, 30 claves/noche |

Top 30 sellos sin ficha (libros): Lulu.com 612, Legare Street Press 517, Penguin Random House Grupo Editorial 276, Lulu Press 213, Independently Published 104, Lulu Press Inc. 86, Devir 76, Great Minds 65, Edebé 52, Ediciones Universidad de Navarra 51, «Editorial» 51, Editorial Planeta Mexicana 50, Editorial Académica Española 43, Vintage Español 41, Ediciones Olejnik 37, Ediciones Usborne 35, Letrame Grupo Editorial 34, Gribaudo Kids 34, Teacher Created Materials 34+21, Pika Ediciones 33, Palibrio 30, Babidi-bu Libros 24, PRH Grupo Editorial 24, Editorial Musa 22, Panini DC 21, Fuera de Borda 20, El Viejo Topo 20, Ediquid 19, Elsevier 19.
Top 30 autores sin ficha: son todos firmas colectivas o de empresa (Iberley 66, Anónimo 51, RBA Coleccionables 48, Lefebvre-El Derecho 30, Lefebvre 21, Equipo Todolibro 20, S.L. Editorial Colex 16, Equipo Editorial 11, Aranzadi LA LEY 9, Euroinnova 7, …): ninguna persona con ≥2 obras.

## Causa raíz (skill causa-raiz)
- **Clase:** una cola que la carga alimenta y nadie consume. Para sellos, el lote manual además repetía siempre los mismos nombres de arriba (Lulu, Legare…) que nunca se confirman, así que un cupo por noche no habría avanzado.
- **Arreglo:** `scripts/editoriales_desde_libros.py`: `procesar()` compartido por la CLI y la carga; `asignar` con memoria de intentos (`pendiente_de_probar`, 30 días), plazo (`stop`) y cupo por nº de libros. `refresh-reading-catalogue.py`: fase `sellos_refresh` tras `autores_refresh`, con la misma regla de fallo (se deshace y degrada sin tumbar la carga). `catalogo_estado.py`: `intentos-sellos.json` viaja en la rama `catalogo-estado`.
- **Test por clase:** `tests/test_editoriales_desde_libros.py::ColaAutomaticaTest` (avanza sin repetir, reintento a los 30 días, plazo, `procesar` sobre un repo temporal, y guarda de que la carga llama a la fase y el estado guarda los intentos). **Lección:** `cola-de-sellos-sin-consumidor` en `config/lecciones.json`.
- **Casado de autores:** medido, sin fallo (0 libros con ficha existente sin enlace); no hay nada que arreglar en origen.

## Comprobado
- `tests/test_editoriales_desde_libros.py`, `test_lecciones.py`, `test_catalogo_estado.py`, `test_reparar_en_origen.py`, `test_check_reading_data_cobertura.py`, `test_gh_listas.py`: verdes en local.
- Pasada real de lectura (sin escribir) sobre los 40 sellos de más libros: 0 confirmados, 2 rechazados (Amarante y Épeiron, ya en el directorio), 38 sin confirmar; el tope de peticiones (≈1/s) sale en ~2 min.
- Última carga nocturna `reading-catalogue-sync`: success (cron 15/12 23:23 UTC y tres relanzamientos hasta 16/12 01:50).

## No comprobado / pendiente
- La fase `sellos_refresh` no ha corrido aún en la carga real: se verá en la primera noche tras fusionar (`.ci/reading-intake/sellos-report.json` y línea «Sellos:» del log). Solo hay test de integración por contrato, no un ensayo de carga completo.
- **Decisión de David:** ¿bajar el mínimo de autores a 1 libro (~19.000 fichas)? Sin esa decisión, 14.062 libros seguirán sin autor enlazado por regla.
- **102 libros** con ficha de sello existente (Amarante, Épeiron, Letra R, Vanadis) sin enlazar: el directorio las excluye de la carga por `relevant_publisher` (modelo «por verificar»/«coedición»/«mixto»). Decidir si se enlazan a su ficha existente; no lo he tocado.
- Los sellos del directorio rechazados («ya existe en el directorio») se reintentan cada 30 días sin efecto; no es ruido ni fallo.
- Workflows: no se ha tocado ninguno (el cambio vive en Python de la carga existente). No hace falta nada de jefe07.

## Continuar en un chat nuevo
«Lee .ci/jefe11-fichas-autores-editoriales-2026-12-16.md; comprueba tras la primera carga nocturna posterior a la fusión que sellos-report.json trae sellos creados o claves probadas, y pregunta a David lo del mínimo de autores a 1 libro.»
