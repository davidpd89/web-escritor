# Revisión lectora: libros del 15/01 al 28/02/2027 (25/12/2026)

Rama `revision-lector-ene-feb-2027`, worktree `C:/GIT/we-revlector-0115` (desde origin/main 5488942a531).

## Muestra
De 1.261 libros en el rango, 120 repartidos por quincena y categoría (semilla 115). Por libro: título, autor, editorial,
fecha, precio, portada, categoría, edad, saga, ficha y sinopsis. Comparados con la ficha pública
(`/recomendaciones/libros/<slug>/`) en 11 libros. No ha hecho falta mirar Amazon, editoriales ni todostuslibros: las
clases se ven en el propio dato y en la ficha pública.

## Clases (n.º de libros en el catálogo entero, 29.924)
Arregladas en origen (esta PR):
| Clase | Libros | Ejemplo | Dónde |
|---|---|---|---|
| Número de colección suelto al final del título mostrado | 268 (3-4 cifras) | H1 «En alas de la canción: 136», «Cimbra: 1318» | `reading_titles.display_title` |
| Razón social en el sello | ~250 | «Editorial Planeta Mexicana S.a. de C.v.», «Ediciones Universidad de Navarra, S.a.», «Rapitbook SL» | `reading_normalizar.normalizar_editorial` (+ edición y ficha) |
| «Espanol» sin eñe en el sello | 45 | «Vintage Espanol» | ídem |
| «s/cub.» en la edición y en la ficha | 98 | «Tapa dura sin s/cub. (cartoné)», «con s/cub.. Consta» | `normalizar_textos_de_ficha` |
| Punto doble en la plantilla de la ficha | ~150 | «de Ana María Hoyos V.. Edición de» | ídem |
| Sinopsis breve «.…» | 278 | «Cinco facciones. Cinco futuros.…» | ídem |
| « Y » en nombres de autor | 52 | «Cayetano Vidal Y Valenciano» | ídem |

Medido sobre el catálogo actual: 1.045 campos cambian y una segunda pasada no cambia nada (idempotente). Años
(«Berlín. La caída: 1945»), tomos de saga (< 100) e «ISO 9001:2015» no se tocan.

Pendientes (no son claras o piden otra fuente):
- Título en estilo inglés (mayúscula en cada palabra) de los feeds mexicanos 607x: ~2.300 con 2 o más palabras
  funcionales en mayúscula («Los Cómplices del Presidente», «Inteligencia Natural Y La Lógica…»). Hay `title_case` en
  reading_titles; hace falta una regla con nombres propios: no es automática.
- Sinopsis breve sacada de un párrafo intermedio, sin contexto: «En Lo opuesto a la felicidad, aúna…», «Hasta que las
  cosas empiezan a torcerse…», «»El primero en desgracia…». En la muestra, ~10 de 120. Hay que revisar
  reading_sinopsis_corte (cómo elige el párrafo).
- Categoría que no encaja con el libro: «Bodas de sangre» en narrativa contemporánea, poesía de OBERIU en relatos,
  fábula infantil en autoayuda, «Planeta forajido» (ciencia ficción) en ensayo/relatos. ~8 de 120 → taxonomía.
- «La editorial la incluye en para padres»: 5 libros (frase de plantilla con la materia «para padres»).
- `alternateName` y el aria-label de «Comprar en Amazon» repiten el título de Amazon con la colección («Gana a este
  libro (ÁLBUMES ILUSTRADOS)»). Es un detalle menor.
- Título repetido «Gruñón - Gruñón: Libro de cartón» (4) y el autor colectivo «Mikecrack El Trollino Y Timba Vk», que
  son tres firmas en una.
- 22.712 libros sin `sinopsis_breve`: la ficha usa entonces `descripcion_breve` (dato de plantilla). Es una clase de
  cobertura, no de formato.

## Verificaciones
- `tests/test_reading_normalizar.py` y `test_reading_display_title.py`: nuevas pruebas en verde.
- Puerta: test_reparar_en_origen, cobertura, gh_listas, git_rutas_nul y los 27 contratos de `puerta_previa --lista`.
  Los únicos fallos son test_book_title_schema_consistency y jsonld_identity_parity, con 25.275 fallos que salen igual
  SIN el cambio (páginas generadas viejas en el checkout local). static-pagination necesita la web construida: lo
  cubre Actions.
- Ajustes en pruebas existentes: «Cimbra: 1318» / «Madrid, línea 6: 549» ahora se muestran sin el número (antes se
  dejaban porque no había grupo detrás). El fixture de test_reparar_en_origen ya no fabrica «Novela breve.…».

## Fallo esperado hasta la próxima carga
`test_reading_normalizar::test_el_catalogo_real_apenas_cambia` exige que el normalizador cambie ≤ 2 % del catálogo
publicado. Con estas reglas cambia ~3,5 % hasta que la carga (REPAIRS → repair_normalizar recorre el catálogo entero)
limpie los datos. Como hay una carga en marcha, no se ha tocado data/: **la PR queda abierta SIN auto-merge**.
No fusionarla tal cual: main quedaría en rojo en ese contrato y un rojo en main para la carga.
Orden seguro: cuando acabe la carga, en esta misma rama, rebase sobre origin/main, aplicar
`reading_normalizar.normalizar` a `data/reading-catalogue/libros/*.json` (un commit de datos, ~650 fichas) y fusionar.
Así la carga siguiente no reescribe en bloque fichas publicadas ni salta el tope de «cambios publicados».
