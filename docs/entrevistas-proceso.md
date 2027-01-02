# La voz del libro: entrevistas

Sección de entrevistas por correo. Listado en `/recomendaciones/entrevistas/`, cada una en `/recomendaciones/entrevistas/<slug>/`.
Formato de datos: `data/entrevistas/README.md`. Ejemplo (inventado, `noindex`): `/recomendaciones/entrevistas/ejemplo/`.

## Lo que ya va solo (empezar siempre por aquí)

| Qué | Orden |
| --- | --- |
| Qué ha entrado | `entrevista_gmail.py bandeja` |
| Enviar preguntas, segundo correo o «publicada» | `entrevista_gmail.py enviar <slug> <paso>` (deja el borrador) |
| Invitar a quien nos escribió | `entrevista_gmail.py invitar <correo> <Nombre> "en noviembre sobre «Título»"` |
| Bajar sus respuestas y ficheros | `entrevista_bajar.py <slug> --de <correo>` |
| ¿Publicado ya en otro sitio? | `entrevista_duplicados.py <slug>` |
| Portadas de la estantería | `entrevista_estante.py <slug>` (la de nuestra ficha o Apple Books; una prueba no deja publicar sin ellas) |
| Imágenes para compartir y vista previa | `tarjeta_entrevista.py <slug>`, `entrevista_previa.py <slug>` (en ~/Entrevistas, nunca en el escritorio) |

A mano queda solo el criterio: investigar a la persona, escribir su presentación y preguntas, y colocar sus respuestas.

## Recorrido

Los datos de cada persona viven en `~/Entrevistas/<slug>/`, fuera del repositorio. Todo queda **en borradores**: envía David (02/01). El agente no envía nada ni escribe correos fuera de los pasos (sin acuses).

1. Llega un correo con el asunto «Entrevista» (nombre, profesión, libros o trabajos).
2. `python scripts/entrevista_correo.py nueva <slug>` crea `persona.json`. Se investiga a la persona (ver «La investigación») y se
   rellenan `apertura`, `presentacion` (60-90 palabras), `asunto`, dos o tres preguntas `propias`, `web` (si nos la dio al escribir, para no preguntarle si tiene), `enlaces` (redes y web encontradas),
   `portada`, `en_la_web` (las fichas que ya existan), y `a_elegir` (tres preguntas opcionales).
3. `entrevista_correo.py preguntas <persona.json>`: primer correo. Guarda también `enviado.json`, las preguntas tal como van, para
   entender la respuesta aunque luego cambie el cuestionario: una vez enviado el correo, no se vuelve a ejecutar este paso.
4. Contesta en el propio correo. Su texto se guarda como `respuestas.txt` en la misma carpeta: vale con el correo citado o solo con números.
5. Se rellenan `apertura_segundo`, `repregunta`, `faltan`, `frase` (la suya que irá en grande) y `contesto` (respuesta a lo que pedía en
   «¿Te echo un cable?»), y `entrevista_correo.py segundo <persona.json>` escribe el segundo correo.
   Solo lleva lo que toca según diga que tiene web, que la quiere o que no, y según las colaboraciones que elija.
6. `python scripts/entrevista_alta.py <slug> --nombre … --oficio … --profesion … --libro … --frase … --foto … --portada … --respuestas … --persona …`
   prepara las imágenes (medida, WebP y sin datos de ubicación) y coloca cada respuesta en su sitio, tal cual. Avisa de lo que no
   sabe colocar y de si falta el permiso.
7. Se une con el catálogo: `autor` (su ficha) e `isbn` (sus libros). Ver «Quién es y qué enlazamos».
8. `python scripts/tarjeta_entrevista.py <slug>` crea la imagen para compartir y `aprobada` pasa a `true`.
9. PR, fusión, revisar la página y `entrevista_correo.py publicada <persona.json>` (con `compartir`: su texto para redes), adjuntando la imagen.

El repositorio es público: el fichero no se sube hasta tener el permiso, y su correo o teléfono no se suben nunca.

## Lista de control (no fiarse de la memoria)

python scripts/entrevista_estado.py <slug> dice qué está hecho, qué falta, qué apartados quedan vacíos y qué contestó que no se
publica. Se ejecuta al empezar y antes de subir. El orden completo al recibir respuestas:

1. entrevista_bajar.py <slug> --de <su dirección>: su texto en respuestas.txt y sus ficheros en adjuntos/.
2. entrevista_duplicados.py <slug>: sus propias webs y Google, con frases entrecomilladas.
3. Autopublicado: entrevista_libro.py <asin> … (libro, portada y ficha de autor). Con editorial entra por el catálogo: comprobar
   autor, libro y ficha de la editorial.
4. entrevista_alta.py <slug> … y completar a mano: autor, isbn, entradilla (la presentación que aprobó), descripcion_seo
   (150 caracteres, sin prometer apartados que no haya), libro_enlace con la etiqueta, imagen en alguna pregunta si mandó más fotos.
5. Leer lo que no se publica: en el cajón desastre suele haber una noticia para lectores (se publica tal cual, sin la despedida);
   lo demás puede traer una condición, una colaboración o una idea de herramienta.
6. Libros o autores que nombra: estanteria con estanteria_titulo «Autores de los que habla», enlazando sus fichas. No se le atribuyen
   títulos que no haya dicho.
7. tarjeta_entrevista.py <slug> --carpeta …: la del enlace, la de publicación y la de historia.
8. entrevista_previa.py <slug> --guardar: capturas de cómo queda, sin publicar, y la ficha fuera del repo. Borrador del
   correo con esa imagen y lo que falte.
9. Con el visto bueno: aprobada: true, PR, fusión, revisar la página y dejar en borrador el correo publicada.

Sus textos no se editan: solo erratas.

Al dar de alta (`entrevista_libro.py`): una orden por cada edición con ISBN propio (otro idioma es otro libro), con `--kindle`, `--foto`, `--web` y `--amazon-autor`. Sus imágenes pasan por `entrevista_imagen.py` (el fondo transparente va sobre el azul). Lo que pida ver en la página de su libro (pregunta de «qué añadir») va en `redes` con `"en_libro": true`. Antes de aprobar, comprobar que cada título que nombra como suyo favorito es el de la portada que se enseña.

## Quién es y qué enlazamos

| Caso | Qué se hace |
| --- | --- |
| Su libro ya está en el catálogo | `autor` + `isbn`. Nada más: las fichas enlazan solas a la entrevista y al revés. |
| Traduce, ilustra o narra y no tiene libro propio | `sin_libro: true` en `persona.json`: las preguntas y los textos hablan de su trabajo, y `libro` puede quedar vacío. |
| Autopublicado | Se dan de alta a mano el autor (`data/reading-authors.json`) y el libro (`data/reading-catalogue/`), con portada real. Con el ISBN en la entrevista ya tiene página, aunque la carga lo vuelva a marcar `autopublicado`. |
| Traduce, ilustra o narra | `isbn` de los libros en los que ha trabajado. `autor` solo si también firma libros. |
| Sin libro publicado o sin ISBN | Solo la entrevista, con `redes` y, si lo hay, `libro_enlace`. |

## La investigación

1. `entrevista_correo.py investigar <persona.json>` escribe `investigar.txt`, la consulta lista para pegar. Solo lleva su nombre público y
   su libro: nunca el correo, el teléfono ni lo que haya contado en privado.
2. Se pasa a ChatGPT con búsqueda web. Si faltan redes, premios o ediciones, la misma consulta va a Copilot.
3. Se abre cada dirección antes de usar el dato. Lo que no se pueda abrir, o pueda ser de otra persona con el mismo nombre, no se usa.
4. Lo dudoso no se afirma en la presentación: se le pregunta.

| Igual para todos | Se adapta a cada persona |
| --- | --- |
| Cómo funciona, preguntas fijas de su oficio, fotos y permiso, qué páginas hacemos, guía | Apertura, presentación, preguntas propias, enlaces encontrados, portada, editorial, tres preguntas a elegir |

## Los correos

El texto está en `scripts/entrevista_correo.py`. `python scripts/entrevista_borrador.py <correo>.html --hilo <dirección del hilo>`
lo deja como respuesta a su correo, en borrador. Con `--rehacer` cambia el borrador que ya hubiera. A mano no se copia de la página: el ancho queda fijo en 600 px y en el móvil se sale.
Gmail no admite desplegables: lo necesario va sobre blanco, lo opcional en bloques de color que se pueden saltar y lo largo, en la guía.

| Correo | Qué lleva | Asunto, si no va en su hilo |
| --- | --- | --- |
| `preguntas` | Gracias, cómo funciona, aviso en rojo de contenido inédito, su presentación, entrevista, redes, fotos y permiso. Opcional: más preguntas, sus páginas, que le encuentren, colaborar (abierto, con enlace a las ideas de la guía), herramientas y cajón desastre. Al final, resumen | `asunto` de `persona.json`, con algo suyo |
| `segundo` | Lo que me comentaba, repregunta, lo que falta, su frase, ficha del libro, web, colaboraciones y editorial | «Clara, ya tengo algunas cosas para tu página» |
| `publicada` | Enlaces, texto e imagen para compartir y código para su web | «Clara, tu entrevista ya está publicada» |

- **Preguntas:** `scripts/entrevista_cuestionario.py`, en un solo sitio para el correo y la lectura de respuestas.
- **Pregunta heredada:** la que deja cada persona para la siguiente va en `propias`: «Laura Gil te pregunta: ¿…?».
- **Guía** (`/recomendaciones/entrevistas/guia/`): qué hacemos, contenido nuevo, con web, sin web, compartir y colaborar.
- Una colaboración nueva se añade en `COLABORA` y `ENCARGOS`; la guía la recoge sola y una prueba avisa si falta en los correos.

## Reglas

- Sus enlaces no se dan a cambio de nada: no se pide enlace de vuelta como condición ni se cobra.
- Las preguntas fijas son iguales para todos; las de «De cosecha propia» se piensan para cada persona.
- Las respuestas no se reescriben con IA. Ni en los correos ni en la guía se habla de IA.
- Sin permiso por escrito, `aprobada` no va a `true`.
- Autopublicados: su libro y su ficha se crean a mano, sin tocar la carga. Es la única excepción a «solo libros con editorial».
