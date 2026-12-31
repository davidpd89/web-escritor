# La voz del libro: entrevistas

Sección de entrevistas por correo. Listado en `/recomendaciones/entrevistas/`, cada una en `/recomendaciones/entrevistas/<slug>/`.
Formato de datos: `data/entrevistas/README.md`. Ejemplo (inventado, `noindex`): `/recomendaciones/entrevistas/ejemplo/`.

## Recorrido

Los datos de cada persona viven en `~/Entrevistas/<slug>/`, fuera del repositorio. Todo se deja **en borradores**: envía David.

1. Llega un correo con el asunto «Entrevista» (nombre, profesión, libros o trabajos).
2. `python scripts/entrevista_correo.py nueva <slug>` crea `persona.json`. Se busca a la persona y su libro, y se rellenan `apertura`,
   `presentacion` (60-90 palabras), `asunto`, dos o tres preguntas `propias` y `en_la_web` (las fichas que ya existan).
3. `entrevista_correo.py preguntas <persona.json>`: primer correo.
4. Contesta. Su texto (o el `mis-respuestas.txt` del cuestionario) se guarda como `respuestas.txt` en la misma carpeta.
5. Se rellenan `apertura_segundo`, `repregunta` y `faltan`, y `entrevista_correo.py segundo <persona.json>` escribe el segundo correo.
   Solo lleva lo que toca según diga que tiene web, que la quiere o que no, y según las colaboraciones que elija.
6. `python scripts/entrevista_alta.py <slug> --nombre … --oficio … --profesion … --libro … --foto … --portada … --respuestas … --persona …`
   prepara las imágenes (medida, WebP y sin datos de ubicación) y coloca cada respuesta en su sitio, tal cual. Avisa de lo que no
   sabe colocar y de si falta el permiso.
7. Se une con el catálogo: `autor` (su ficha) e `isbn` (sus libros). Ver «Quién es y qué enlazamos».
8. `python scripts/tarjeta_entrevista.py <slug>` crea la imagen para compartir y `aprobada` pasa a `true`.
9. PR, fusión, revisar la página y `entrevista_correo.py publicada <persona.json>` (con `compartir`: su texto para redes), adjuntando la imagen.

El repositorio es público: el fichero no se sube hasta tener el permiso, y su correo o teléfono no se suben nunca.

## Quién es y qué enlazamos

| Caso | Qué se hace |
| --- | --- |
| Su libro ya está en el catálogo | `autor` + `isbn`. Nada más: las fichas enlazan solas a la entrevista y al revés. |
| Autopublicado | Se dan de alta a mano el autor (`data/reading-authors.json`) y el libro (`data/reading-catalogue/`), con portada real. Con el ISBN en la entrevista ya tiene página, aunque la carga lo vuelva a marcar `autopublicado`. |
| Traduce, ilustra o narra | `isbn` de los libros en los que ha trabajado. `autor` solo si también firma libros. |
| Sin libro publicado o sin ISBN | Solo la entrevista, con `redes` y, si lo hay, `libro_enlace`. |

## Los correos

El texto está en `scripts/entrevista_correo.py`. Para el borrador, se abre el `.html` en el navegador, se copia entero y se pega en Gmail.
Gmail no admite desplegables: lo breve va en el correo y lo largo, en la guía.

| Correo | Qué lleva | Asunto, si no va en su hilo |
| --- | --- | --- |
| `preguntas` | Gracias, su presentación para que la corrija, preguntas, redes, colaboraciones, permiso y qué haremos | `asunto` de `persona.json`, con algo suyo |
| `segundo` | Repregunta, lo que falta, ficha del libro, web, colaboraciones y editorial | «Clara, ya tengo algunas cosas para tu página» |
| `publicada` | Enlaces, texto e imagen para compartir y código para su web | «Clara, tu entrevista ya está publicada» |

- **Preguntas:** `scripts/entrevista_cuestionario.py`, en un solo sitio para el correo, la página y la lectura de respuestas.
- **Cuestionario** (`/recomendaciones/entrevistas/cuestionario/`, `noindex`): las mismas preguntas y alguna más. No envía nada: se guarda en
  su navegador y lo pega en el correo.
- **Guía** (`/recomendaciones/entrevistas/guia/`): qué hacemos, contenido nuevo, con web, sin web, compartir y colaborar.
- Una colaboración nueva se añade en `colaborar`, `COLABORA`, `ENCARGOS` y la guía; una prueba avisa si falta en los correos.

## Reglas

- Sus enlaces no se dan a cambio de nada: no se pide enlace de vuelta como condición ni se cobra.
- Las preguntas fijas son iguales para todos; las de «De cosecha propia» se piensan para cada persona.
- Las respuestas no se reescriben con IA.
- Sin permiso por escrito, `aprobada` no va a `true`.
- Autopublicados: su libro y su ficha se crean a mano, sin tocar la carga. Es la única excepción a «solo libros con editorial».
