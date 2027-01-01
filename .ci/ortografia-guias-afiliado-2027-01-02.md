# Ortografía (cspell) roja en main por las guías de afiliado — 02/01/2027

## Causa
- Último verde 19a8fb9cd (run 53204839748); primer rojo 3f382f6f1 (run 53209732069), commit #3670 «Cinco guías para lectores con enlaces de afiliado». #3674 (7efe0b578, run 53214743381) siguió rojo.
- cspell marcó 34 palabras en 6 ficheros (`aviso-legal.html` y 5 guías de `recursos/`). Ninguna era errata: marcas (Saily, Lingzio, fanmuebles, Sinmaletas, Kawa), exámenes (DELF, CELI), topónimos (Edimburgo, Rivendel, Lothlórien, Nazgûl), latín de la cita «Draco dormiens» y palabras válidas que el diccionario es-ES no conoce (Instálala, actívala, itinerancia, sujetalibros, antivuelco, marcapáginas).

## Cambio
- `qa/cspell-propios.txt`: +18 palabras insertadas en su sitio (sin reordenar el resto). Es el arreglo que pide el propio resumen del workflow para palabras correctas; el check no se ha tocado.
- Fila en `.ci/pendientes/actions/2027-01-02-ortografia-yml-rojo-en-main-desde-3670-r.md` (arreglo permanente pendiente: que las PR que crean páginas pasen cspell antes de fusionar).

## Verificaciones
- cspell 8 + dict-es-es 3 en local, mismo comando que CI (`--config qa/cspell.json "**/*.html"`): antes 34 incidencias en 6 ficheros; después 0 en 55 ficheros.
- Tests previos al push (4 ficheros): 62 ok. `puerta_previa.py`: todo en verde.
- Main rojo en «Contratos en main» (run 53179510107): sus tests caídos (test_reading_format_pages, test_re_sub_reemplazo_literal) pasan en la cabeza de main (16 ok), así que se empujó igual.

## Pendiente
- Veredicto de la PR y del run de ortografia.yml despachado sobre la rama: lo sigue el jefe (no se ha esperado).
