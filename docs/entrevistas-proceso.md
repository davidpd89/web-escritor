# La voz del libro: entrevistas

Sección de entrevistas por correo. Listado en `/recomendaciones/entrevistas/`, cada una en `/recomendaciones/entrevistas/<slug>/`.
Formato de datos: `data/entrevistas/README.md`. Ejemplo (inventado, `noindex`): `/recomendaciones/entrevistas/ejemplo/`.

## Recorrido

1. Llega un correo con el asunto «Entrevista» (nombre, profesión, libros o trabajos).
2. Se prepara la respuesta con las preguntas y se deja **en borradores**. La envía David.
3. La persona contesta con foto, portada y permiso.
4. Se vuelca a `data/entrevistas/<slug>.json` y las imágenes a `assets/entrevistas/`.
5. `python scripts/tarjeta_entrevista.py <slug>` crea la imagen para compartir.
6. PR, fusión, revisar la página y mandarle el enlace.

## Correo con las preguntas

Asunto: Re: Entrevista

> ¡Hola, [nombre]! Qué alegría que te animes. Mi sección se llama «La voz del libro»: conversaciones con quienes escriben, traducen, ilustran y narran.
> Contesta con tus palabras y sáltate lo que no encaje contigo. Así quedará: https://davidportodiaz.com/recomendaciones/entrevistas/ejemplo/
>
> **Una frase que te defina** (15 palabras como máximo).
>
> **La chispa.** ¿De dónde salió [libro]? Cuéntalo de corrido, en un par de párrafos.
>
> **Mi trozo favorito.** Una frase, escena o detalle que te guste especialmente, y por qué.
>
> **La conversación**
> 1. ¿Cómo acabaste haciendo esto?
> 2. ¿Qué libro te hizo lector o lectora?
> 3. ¿Tienes alguna manía al trabajar?
> 4. ¿Qué fue lo más difícil de este libro?
> 5. ¿Cómo es tu mesa mientras trabajas? (Si quieres, manda una foto.)
> 6. ¿Qué te ha dicho un lector que no se te olvida?
>
> **En una línea:** papel o pantalla · mañana o noche · música o silencio · final cerrado o abierto · una palabra que te guste · un sitio para leer · con qué personaje cenarías · qué libro regalas.
>
> **Para quién es:** ¿a quién se lo darías? ¿A qué se parece? ¿Por dónde se empieza a leerte?
>
> **De cosecha propia** (preguntas para ti): [hasta 5]
>
> **Tu estantería:** tres libros de otras personas que recomiendes, con una línea de por qué.
>
> Mándame también una foto tuya y la portada. Al enviarlo, confirma que puedo publicar tus respuestas e imágenes en davidportodiaz.com y en mis redes; si algún día quieres retirarlas, me lo dices. Me ayudo de una IA para preparar las preguntas y maquetar, pero tus respuestas se publican tal como las escribas.

## Reglas

- Las preguntas fijas son iguales para todos; las de «De cosecha propia» se piensan para cada persona.
- Las respuestas no se reescriben con IA.
- Sin permiso por escrito, `aprobada` no va a `true`.
- Autopublicados: su libro y su ficha se crean a mano, sin tocar la carga.
