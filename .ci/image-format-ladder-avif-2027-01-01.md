# Image format ladder QA en rojo en main: portadas sin AVIF (01/01/2027)

## Problema
`image-format-ladder-qa.yml` falló dos veces seguidas en main:
- runs 53083310219 (f7b26b274, #3610) y 53089203776 (4f83429db, #3611). Último verde: 590240e0e.
- `scripts/check-image-format-ladder.py --check`: 4 incumplimientos.
  - `autor.html`: tres portadas WebP (`portada-las-manecillas-del-recuerdo-320`, `al-otro-lado-antologia-letras-como-espada-portada`, `aullidos-en-papel-antologia-diversidad-literaria-portada`) en `<img>` suelto, sin `<source type="image/avif">` delante (vienen de #3611).
  - `empieza-aqui/index.html`: la portada de Las manecillas, igual (viene de #3610).

## Arreglo en origen
- Cada portada va ahora dentro de `<picture><source type="image/avif" srcset="…avif"><img …webp></picture>`; los AVIF hermanos ya existían en el manifiesto.
- CSS: `picture{display:contents}` en `#libros .id-card` (`v1-identity.css`) y en `.findability-entry__body` (`v1-findability.css`), para que el `<img>` siga siendo el elemento de la rejilla o el flotante: la maqueta no cambia.
- De paso: la sombra de la portada de #3611 (`rgba(20,30,50,.22)`) rompía `tests/test_un_solo_azul.py` (también en main). Ahora es neutra: `rgba(0,0,0,.22)`.

## Verificado en local
- La lógica de la escalera sobre `autor.html` y `empieza-aqui/index.html`: 0 incumplimientos de HTML. El único error que queda es de entorno (Pillow local 12.3 frente a 13.0 fijado); el check completo necesita las páginas generadas, así que lo cubre Actions.
- Pasan los tests de antes del push (62 passed), además de test_css_has_raiz, test_404_folio_no_solapa, test_movil_tactil_css, test_un_solo_azul, test_salida_qa_js y test_gpt_modo.
- test_titulos_un_solo_h1: no se puede correr en local (necesita las páginas generadas).
- puerta_previa: 137 contratos (>50), así que la cubre Actions.

## Pendiente
- Veredicto del workflow despachado sobre la rama y de la PR (lo sigue el jefe).
- El último run completado de «Contratos en main» (53072456316, 01:57, antes de #3611) estaba en failure y su log ya no está disponible.
