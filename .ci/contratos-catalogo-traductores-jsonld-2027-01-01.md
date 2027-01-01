# Contratos del catálogo en rojo: traductores del JSON-LD «sin fuente guardada» (01/01/2027)

## Problema
- `contratos-catalogo.yml` rojo en main desde f1eaa1680 (#3619, run 53095126441); último rojo 2151d32dd (run 53101384760).
- Único contrato caído: `tests/test-published-jsonld-integrity.py`, 117 fallos `translator sin fuente guardada: <nombre>`.

## Causa
- #3619 presenta traductores/ilustradores/narradores en el build (`presentar_nombres` → `display_credits`):
  «JAVIER; CALVO PERALES» se publica como «Javier Calvo Perales» (y recupera tildes: «Daniel Casado Rodríguez»).
- El contrato (`libro_de`) cargaba el libro crudo de `data/reading-catalogue` y comparaba por casefold: el nombre
  publicado ya no coincidía con el guardado → falso «sin fuente». La fuente sí existe (el build solo borra
  `<campo>_fuente` cuando no queda ningún nombre).

## Arreglo (en origen, sin silenciar)
- `libro_de` lee los libros en la web con `builder.presentar_nombres`, igual que otros contratos
  (`test-release-calendar-cross-parity.py`, `test_reading_llms_index.py`). La regla «sin fuente = fallo» sigue igual.

## Comprobado (local, sin construir el sitio)
- Con el dato crudo: 117 libros incumplen (el mismo número del run). Con el libro presentado: 0 de 15.769 con
  translator/illustrator.
- Unitarios `PersonasConFuente` del contrato: 4 ok. Puerta rápida (4 ficheros): 62 ok. `puerta_previa.py`: 10 de 11
  ok; el contrato JSON-LD no corre en local (necesita `sitemap.xml` del sitio construido).

## Pendiente
- Veredicto del run despachado sobre la rama y de la PR (lo sigue el jefe).
- Aparte (no es de esta tarea): `main-contratos.yml` rojo en main (run 53072456316) por
  `tests/test_textos_carril_unico.py::test_intercala_autor_y_editorial_con_el_catalogo_ya_cargado`; también falla en
  local sobre origin/main 186132df7. Nadie lo lleva en PR abierta.

## Enlaces
- Primer rojo: https://github.com/davidpd89/web-escritor/actions/runs/53095126441
- Último rojo: https://github.com/davidpd89/web-escritor/actions/runs/53101384760
