# Entrevistas («La voz del libro»)

Un fichero `<slug>.json` por persona; `ejemplo.json` enseña todos los campos. El recorrido: `docs/entrevistas-proceso.md`. Las preguntas: `scripts/entrevista_cuestionario.py`.

Obligatorios: `slug` (igual que el fichero), `nombre`, `oficio` (Escritura, Traducción, Ilustración o Narración), `profesion`, `libro`, `frase` (15 palabras como máximo), `foto`, `fecha` (AAAA-MM-DD).

- `aprobada`: `true` solo con su permiso por escrito para publicar respuestas e imágenes. Sin él no se pinta.
- `ejemplo`: `true` la deja `noindex`, fuera del listado.
- Imágenes (`foto`, `libro_portada`, `compartir`, `imagen` de una pregunta) bajo `/assets/entrevistas/`.
- Enlaces de Amazon (`libro_enlace`, `estanteria[].enlace`): con `tag=davidporto-21`.
- Bloques, todos opcionales: `sobre_el_libro`, `entradilla`, `chispa`, `trozo` (`cita`, `texto`), `preguntas` (`p`, `r`, `imagen`, `alt`, `pie`), `rapidas`, `lectores`, `se_parece`, `empezar`, `propias` (5 como máximo), `estanteria` (`titulo`, `autor`, `motivo`, `enlace`).
- Vínculos, todos opcionales:
  - `autor`: slug de su ficha en `/recomendaciones/autores/`. La ficha enlaza a la entrevista y pasa a indexarse aunque tenga un solo libro.
  - `ficha_oficio`: dirección de su ficha si traduce, ilustra o narra (`/recomendaciones/traductores/nombre/`, `/ilustradores/`, `/narradores/`). Se enlazan en los dos sentidos. Quien tiene ficha de autor y de oficio puede llevar las dos.
  - `isbn`: lista de ISBN de los libros de los que habla. Cada ficha enlaza a la entrevista. Un autopublicado solo tiene página si está aquí.
  - `redes`: lista de `nombre` y `url` (su web, Instagram…). Sale en «Dónde seguir a…» con enlace normal, sin `nofollow`.
  - `actualizada`: AAAA-MM-DD, si se corrige algo después de publicar.
- En los textos largos, una línea en blanco (`\n\n`) separa párrafos. Las respuestas no se reescriben con IA.

## Fotos del listado

`assets/entrevistas/listado-*.webp`: licencia CC0, viradas al azul de la web. `listado-compartir.jpg` (1200×630) sale de la de la invitación.

- Escritura: Aaron Burden, stocksnap.io/photo/pen-ink-V8A98C0U96
- Narración: Candace McDaniel, stocksnap.io/photo/microphones-studio-V0KU6TZHST
- Invitación: rawpixel.com/image/3305216
- Ilustración: rawpixel.com/image/6020335
- Traducción: rawpixel.com/image/5945585
- Índice: rawpixel.com/image/5904901
