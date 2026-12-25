# Revisión como lector de las fichas de autor (25/12/2026)

Guion: `python scripts/auditar_lector_autor.py --render <dir>` pinta las 4.057 fichas de autor (solo autores, ~5 min, sin
libros ni hubs) y las audita; `--html <dir>` reaudita fichas ya pintadas. Complementa a `auditar_fichas_autor.py`
(estructura). Descarga cada foto una vez del almacén público para medir su proporción real.

## Muestra (80 fichas, 4 grupos de 20: más libros, un libro, extranjeros, con próximos)
Leída ficha a ficha (foto, bio, libros, enlaces, JSON-LD) + 41 fotos en una hoja de contacto + 10 fichas en navegador
a 390 px y 1280 px (neil-gaiman, jordi-wild, hannah-grace, karl-elze, david-munoz, varios-autores, a-makarenko,
jose-maria-zavala, jo-nesbo, freida-mcfadden): sin desborde horizontal, fotos redondas recortadas (`object-fit:cover`,
no deformadas), ninguna foto de otra persona entre las 41 vistas. Fallos vistos en la muestra: crédito pegado
(Lorca, Karl Elze), 5 fichas solo con frase de géneros, foto no retrato (DK: logotipo; Hannah Grace: dibujo), «Varios autores».

## Cifras en TODO el catálogo (4.057 fichas con libros; 831 con foto)
| Clase | Fichas | Qué es |
|---|---|---|
| foto-credito-roto | 40 | Autoría «Unknown authorUnknown author» / «AnonymousUnknown author» (código, **arreglado**) |
| bio-solo-plantilla | 1.486 (36,6 %) | Sin biografía: solo «X escribe sobre todo… Aquí están sus ediciones…» (datos) |
| bio-solo-entradilla-wikidata | 9 | Solo la entradilla de Wikidata (datos) |
| foto-de-pagina-de-autor-de-amazon | 85 | Foto de su página de Amazon, crédito «Amazon · Página de autor en Amazon», sin licencia libre (decisión de David) |
| bio-fecha-nacimiento-distinta | 3 | carolina-corvillo (1978 vs bio 1988), dan-gutman (1954 vs 1955), lucinda-riley (1968 vs 1965) (datos) |
| aviso-mismo-titulo-varias-ediciones | 9 | Varias ediciones del mismo título (normal; solo aviso) |
| bio-espaciado-o-puntuacion | 2 | abu-youssef-ibrahim-al-s-al-hamidani (nombre con «. . .» en los datos), osamu-dazai |
| bio-frase-cortada | 1 | e-r-bucket (termina en «jugado», sin punto) (datos) |
| libro-repetido-misma-edicion | 1 | fernando-de-alva-ixtlilxochitl: dos ISBN de Legare Street Press, mismo título/sello/formato (datos) |
| bio-muy-corta / bio-ausente | 1 | varios-autores-c29b9f46: ficha «Varios autores» de 354 libros sin bio |
| 0 fichas | — | foto ausente o deformada, foto repetida entre autores, bio repetida entre autores, bio en inglés, resto de plantilla, enlace de libro roto, JSON-LD inválido o con nombre distinto del h1, orden de libros/obras mal, conteo distinto de tarjetas, Amazon sin etiqueta |

## Arreglado en código (con prueba)
- `scripts/author_names.py::photo_credit_name`: colapsa la autoría pegada/repetida y traduce «Unknown author»/«Anonymous».
  Se aplica en `build-reading-catalogue.py` (`photo_object` → JSON-LD `creditText`/`creator`, y `photo_credit` → página
  de créditos) y en `enrich-reading-authors.py` (separa los nodos de Commons con un espacio antes de quitar etiquetas; la causa).
  Prueba: `tests/test_foto_autor_credito.py`. Auditor: `tests/test_auditar_lector_autor.py`.
- Efecto: las 40 fichas pasan a «Autor desconocido» / «Anónimo» sin tocar `data/` (el dato crudo queda; el render lo limpia).

## Para David (diseño/datos; no tocado)
- 1.486 fichas (36,6 %) sin biografía propia: es cobertura de la pasada de biografías, no código.
- 85 fotos de Amazon sin licencia libre y alguna que no es retrato (DK: logotipo; Hannah Grace: ilustración). Decidir si se retiran.
- «Varios autores» (354 libros) tiene ficha propia con slug `varios-autores-c29b9f46` y sin bio: ¿ficha o solo texto?
- Datos a corregir en la próxima carga (no subo `data/`): los 3 años de nacimiento de arriba; el nombre «Abu Youssef Ibrahim Al-S. . . Al-Hamidani»;
  la bio cortada de e-r-bucket; el ISBN duplicado de Alva Ixtlilxóchitl; la foto de jose-maria-zavala se acredita a «Iglesia en Valladolid» (usuario de Commons; la foto es plausible).
- Las fotos se muestran circulares con recorte al 25 % superior: las apaisadas pueden cortar la cara (no observado en la muestra).

## No comprobado
- Si cada bio habla del autor correcto (homónimos) solo está probado por nombre y año de nacimiento, no contra fuentes externas.
- El CI no se ha esperado (norma: lo lleva el jefe). Las pruebas del builder completo las cubre Actions.
