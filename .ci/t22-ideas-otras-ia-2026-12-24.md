# t22: segunda opinión de otra IA sobre davidportodiaz.com (24-25/12/2026)

## Qué se hizo
- El Edge 9263 estaba cerrado y el carril de reseñas no corría: se abrió con `resenas_lectores.edge_gpt` (perfil `.edge-gpt-9263`) y se cerró al acabar (comprobado: el puerto quedó cerrado).
- Consulta única a ChatGPT Instant con el texto público de 6 páginas (portada, `/recomendaciones/`, ficha «La danza de la oscuridad» con sinopsis, ficha «La guerra de los mundos (Pocket)» sin sinopsis, autor Antonio Scurati, editorial Alma). Sin datos personales. Chat: https://chatgpt.com/c/6b2d9f77-b538-83eb-a82b-c57a661ee549
- Preguntas: qué confunde a quien llega de Google, qué falta para comprar, qué sobra, qué datos parecen erróneos y qué se repite.

## Comprobación de cada respuesta (en la web y en el código)
| Afirmación de GPT | Veredicto |
|---|---|
| «Novedad» junto a ediciones de 2009/2020 (autor) | FALSO: la etiqueta va `hidden` en el HTML y `reading-catalogue.js` (renderNovelty) solo la enseña si tiene menos de 30 días. Salía porque el texto se extrajo del HTML sin ejecutar el JS. |
| «Sinopsis de la editorial» sobre una descripción bibliográfica (La guerra de los mundos) | CIERTO, fallo claro -> PR 2. |
| «Una historia romántica: 694»: número de colección en el título (autor) | CIERTO, fallo claro y general (hay más textos de autor con «: N» de Amazon: «La gata no acude a funerales: 292», «Platón: 33», «Yuru Camp nº 01: 1») -> PR 1. |
| Recuentos «Novela 6.290» frente a «Novela (5.121)» | Sin confirmar: son listas distintas (índice de categorías de todos los grupos frente al filtro de tipo); no se ve error claro. |
| «Bodas de sangre» (Alma) como «Contemporánea y literaria» y fecha 19 frente a 20/01/2027 | Clasificación discutible de un libro concreto (es teatro); la fecha de Alma no se ha comprobado. Queda como dato a revisar, no se toca. |
| «La editorial la incluye en ensayo, relatos, ciencia ficción» | Es la materia que da la fuente; parece mal, pero viene del origen: no es un fallo de la web. |
| «Para quién es» de La danza de la oscuridad cuenta la anécdota y no el público | Cierto pero es texto generado: lo revisa el carril de textos, no se arregla a mano. |

## PR
- PR 1 (`arreglo/t22-ideas`): `author_work_title` en `build-reading-catalogue.py`: las obras del catálogo en «Por dónde empezar» y «Libros en orden» pierden el «: N» final si la tarjeta de su ficha tampoco lo lleva. Prueba en `tests/test_reading_author_texts.py`.
- PR 2 (`arreglo/t22-sinopsis`): `own_text_section` rotula «Descripción de la edición» cuando `has_real_synopsis` es falso. Contrato ajustado en `tests/test_modulos_con_evidencia.py`.

## Verificado en local
- `test_reading_author_texts.py` 32/32, `test_modulos_con_evidencia.py` 8/8, pruebas «antes de cada push» 58/58, `import-reading-sheet.py --check` OK, contratos ligeros (enlace de autor, etiquetas, ISBN, contratos tras fusión) OK.
- No se pasan en local (necesitan el catálogo generado, prohibido construirlo aquí): `test_reading_llms_index.py`, `test-reading-card-title-integrity.py`, 3 de `test_reading_catalogue_navigation_ux.py`, `test-reading-catalogue.py`. Los cubre Actions.
- La puerta previa elegía `test-reading-catalogue.py` (catálogo entero): se paró y se pasaron a mano los contratos ligeros.

## Para David (diseño o gusto, por valor para el lector)
1. Las fichas sin sinopsis (79 % del catálogo) no cuentan de qué va el libro: el comprador que llega de Google no tiene argumento.
2. Kindle Unlimited y Audible «Prueba gratis» se repiten en cada tarjeta (7 veces en la página de Alma): restan protagonismo al precio del libro.
3. La portada mezcla dos identidades: web del escritor (título) y catálogo general («Miles de libros en español…»).
4. Filtros del catálogo con «Tipo de libro / Género / Subgénero / Sub-subgénero» sin explicar la diferencia.
5. Comparador de ediciones: solo distingue por páginas y formato; falta traducción, prólogo, ilustraciones o precio.
6. Textos «Para quién es» con exclusiones obvias («no encaja con quien busca un libro de viajes»): ocupan sitio sin ayudar.
7. «rel="sponsored"» aparece escrito en el aviso de afiliación de la ficha: es jerga técnica.
8. Página de autor: «10 ediciones · 7 obras» frente a 18 títulos en la bibliografía; no se distingue qué está en el catálogo.

## Pendiente
- Fusión de las dos PR (auto-merge) y comprobar en la web tras el despliegue: página de Scurati y ficha de «La guerra de los mundos (Pocket)».
