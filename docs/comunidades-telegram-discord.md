# Comunidades: Telegram, Discord y otras plataformas

Estado a 10 de noviembre de 2026. La página pública es `/comunidad/`. La genera `scripts/build-community-page.py` a partir de `data/communities.json`.

## Qué hay publicado

- **Página `/comunidad/`**
  - Una sección `#telegram` con dos bloques: «Para estar al día» y «Por género y temática».
  - Una sección `#discord`.
  - Además: cómo funciona, preguntas frecuentes y enlaces internos.
- **Enlaces a la página**
  - Pie de todas las páginas: iconos de Telegram y Discord que llevan a `/comunidad/#telegram` y `/comunidad/#discord`. Son enlaces internos, sin `target` ni `rel=me`.
  - `/redes-sociales/`: tarjetas «Comunidad de Telegram» y «Comunidad de Discord».
  - `/recomendaciones/`: tercera línea en la cabecera y el enlace inferior (antes llevaba a las guías del Cuaderno).
  - Mapa del sitio, `sitemap.xml`, registro (`community`) y la columna «Información» del pie.
- **Botones honestos.** Un grupo solo muestra el botón «Unirme» si tiene un enlace público en `invite`. Si no lo tiene:
  - si está activo, aparece «Enlace muy pronto»;
  - si está previsto, aparece «Próximamente».

  El validador rechaza:
  - enlaces que no sean `https://t.me`, `telegram.me`, `discord.gg` o `discord.com`;
  - un grupo previsto que tenga enlace.

## Canales y ritmo (25 de diciembre de 2026)

Todo sale de los libros del día de la web (`/recomendaciones/`), a las 11:30 hora de Madrid. Si un día no hay libros nuevos, ese canal no publica nada.

| Qué | Telegram | Discord | Modo |
| --- | --- | --- | --- |
| Resumen del día: un mensaje con la lista y un enlace de Amazon con todos los ISBN | `todos_libros_dp` | `#resumen-del-dia` | `digest`, diario |
| Novedades libro a libro: portada, autor, editorial, género y descripción | `novedades_libros_dp` | `#novedades-del-dia` | `books`, diario |
| Próximos lanzamientos: los 7 días siguientes, cada lunes, sin repetir | «Próximos lanzamientos» (por invitación) | `#proximos-lanzamientos` | `digest`, semanal (lunes) |
| Un canal por género (23), libro a libro | un canal por grupo `temas` | categoría «POR GÉNERO» | `books`, diario |
| Resumen por género (23), un mensaje | — | categoría «RESUMEN POR GÉNERO», `#<genero>-resumen` | `digest`, diario |
| Libros Kindle: 3 gratis y 2 ofertas, por la tarde | `ebooks_gratis_ofertas` | `#ebooks-gratis` | formato `kindle` |
| Audiolibros nuevos en Audible, hasta 5 al día | `audiolibros_gratis_es` | `#audiolibros` | formato `audiolibros`, diario |

- **Reparto por la categoría de la web.** `scripts/canales_comunidad.py` (`canal_de`) lleva cada libro al canal de su primera ruta de `data/reading-amazon-rutas.json` (subgénero, género o tipo), según `rutas` de cada grupo en `data/communities.json`. Las `categories` antiguas quedan de respaldo. El botón de la ficha usa la misma función, así que lleva al canal donde sale el libro.
- **Kindle.** `scripts/telegram_kindle.py` corre en el PC (Amazon no responde a Actions), comprueba precio, idioma y nota de cada ficha y lanza el workflow con la entrada `kindle`. El worker solo publica una selección con fecha de hoy.
- **Audiolibros.** Desde el 27/12/2026 van en la misma pasada de las 17:30: el selector abre la ficha de cada candidato del catálogo y solo pasa si existe, es de audio, está en español, ya ha salido y es el mismo título. El envío de las 11:30 no los publica.
- **Manda Amazon.** El canal de cada libro es el de su categoría principal en la web. El bot solo la corrige si es evidente (infantil, cómic, teatro, poesía, cursos, una novela puesta como ensayo o al revés) o si Amazon no concreta, con los géneros que el libro ya trae y sin consultar a ninguna IA. Lo corregido se anota en el resumen del envío (David, 27/12/2026).
- **Sin coletilla.** Los mensajes de Kindle y audiolibros acaban en los dos enlaces: ni «precio comprobado hoy» ni aviso de renovación (David, 27/12/2026).
- **Cambiar un libro de canal no lo repite.** Si una regla nueva lo mueve, lo ya publicado en otro canal temático no sale otra vez.
- **Avisos entre canales.** `anuncios` en `data/communities.json` publica un aviso una sola vez por canal entre dos fechas.
- «Ofertas de hoy» y «Los más votados» se retiraron (canales borrados en Telegram y Discord).
- Descripción del libro: la sinopsis si la hay; si no, la ficha de la edición (`edition_note`: formato, páginas y cómo la clasifica la editorial).
- Discord: onboarding con dos preguntas de géneros (ficción y no ficción; desde diciembre de 2026 admite 50 respuestas por pregunta). `#ebooks-gratis` y `#audiolibros` son canales predeterminados. Ningún envío menciona a nadie: no prometer menciones en los textos. Cada género abre su canal libro a libro y su resumen, y cada canal se puede silenciar por separado.

### Configuración privada

- El secreto `READING_TELEGRAM_CHANNELS_JSON` guarda la lista de destinos: `group` (un `id` de `data/communities.json`, del que salen las categorías), `platform`, `mode`, `period`, y `chat_id` + `token_env` (Telegram) o `webhook` (Discord).
- `READING_TELEGRAM_CHANNELS_EXTRA_JSON` (`{"channels": [...]}`, misma forma) guarda los canales añadidos desde el 25/12/2026: un alta no obliga a reescribir el secreto grande, que no tiene copia.
- El ciclo escribe en el registro qué grupos de Telegram están guardados por `@nombre`: esos dejan de recibir si el canal pasa a privado o cambia de nombre.
- Telegram admite 10 canales con nombre público por cuenta (20 con Premium). Están los 10 usados; el resto entra por enlace de invitación. El 25/12/2026 «Próximos lanzamientos» y «Ensayo» cedieron el suyo a Kindle y Audiolibros, que son los que más se buscan.
- **Sin marcas de Amazon en los nombres.** Las políticas de Afiliados (Requisitos de Participación, 1(g)) prohíben «Kindle», «Amazon» o «Audible» en el nombre, enlace o icono de un canal o grupo; en el texto de los mensajes sí se puede decir. El id interno `kindle` no se ve. Cada canal nuevo con enlaces se declara en la lista de sitios de Afiliados (máximo 50).
- **Dos enlaces por mensaje en Kindle y Audiolibros**, en este orden: el alta de la prueba gratis (`scripts/pruebas_amazon.py`) y el libro. Llevan el mismo `tag` y Amazon los paga por separado. Sin precio en los audiolibros: el del catálogo puede tener días.
- El worker lee `data/communities.json` de `main`: **mergear antes de actualizar el secreto** si este nombra grupos nuevos, o el ciclo falla en `resolve_groups`.
- Nunca guardar en el repositorio tokens de bot, `chat_id` privados ni URLs de webhook.

## Configuración recomendada

### Telegram

- **Canales, no grupos, para los avisos.** En un canal solo publica el bot, nadie ve el número de los demás y no hace falta moderar.
- **Canales públicos con nombre de usuario.** Telegram publica una vista previa indexable en `t.me/s/<nombre>` que enlaza a la web, y los canales aparecen en la búsqueda global.
- **Un bot para todos los canales**, administrador con permiso para publicar. Los canales por género reutilizan el filtro `categories` de su grupo.
- La descripción («about») de un canal admite unos 255 caracteres. Editar muchos seguidos provoca `FLOOD_WAIT` de unos 15 minutos.

### Discord

- Los avisos van por **webhooks por canal**: una URL secreta por canal y un `POST` en JSON, sin bot conectado al gateway.
- Los canales de «AL DÍA» y de «RESUMEN POR GÉNERO» son de anuncios: otros servidores pueden seguirlos.
- La invitación de la web es permanente y lleva a la bienvenida.

### Otras plataformas

| Plataforma | ¿Bot o API para publicar? | Recomendación |
| --- | --- | --- |
| Canales de WhatsApp | No hay API oficial para publicar en canales; la API de WhatsApp Business sirve para mensajes 1:1 (de pago por conversación) | **No automatizar.** Si se abre, un canal manual con un resumen semanal |
| Bluesky / Mastodon | Sí, API abierta y gratuita | Ya hay perfiles. Se podría añadir una cuenta-bot de novedades, aunque tiene menos sentido que Telegram |
| RSS | Sí (feed estático) | Es barato y lo leen agregadores y apps. Buen complemento: `/recomendaciones/novedades.xml` |
| Boletín por correo | Sí, mediante un proveedor (Buttondown, MailerLite…) | Es la mejor retención a largo plazo. Requiere aviso de privacidad y doble confirmación |
| Signal | No hay canales de difusión públicos | Descartar |

Orden sugerido: completar Telegram (enlaces y canales por género), luego Discord por webhooks, después RSS y, por último, el boletín.

## SEO de `/comunidad/`

- **Etiquetas de la página**
  - Título: «Comunidad lectora en Telegram y Discord | David Porto Díaz» (menos de 60 caracteres útiles antes de la marca).
  - Descripción con las palabras clave «novedades editoriales», «resumen diario», «próximos lanzamientos» y «por género».
  - Canonical, Open Graph y Twitter con la imagen de compartir de la web.
- **Datos estructurados (JSON-LD)**
  - `CollectionPage` con `ItemList` de los grupos.
  - `BreadcrumbList` (Inicio › Redes sociales › Comunidad), con migas visibles.
  - Las preguntas frecuentes son `<details>` visibles, pero no se marcan como `FAQPage`: Google ya no muestra ese resultado enriquecido en webs como esta.
- **Enlazado interno**
  - Llegan enlaces desde el pie de todas las páginas, `/redes-sociales/`, `/recomendaciones/` y el mapa del sitio.
  - Cada tarjeta tiene un ancla (`/comunidad/#thriller`) para enlazarla desde las páginas de cada género.
- **Siguiente mejora**
  - Enlazar cada página de categoría del catálogo con su canal (por ejemplo, de `/recomendaciones/terror/` a `/comunidad/#terror`) cuando el canal esté activo.
  - Cuando haya canales públicos, mostrar en la página las últimas publicaciones de Telegram (`t.me/s/<nombre>`) como contenido fresco, sin incrustar *widgets* de terceros que carguen cookies.
- **Índice de búsqueda interno (Pagefind)**: pendiente de regenerar con `python scripts/build-pagefind-index.py` en una copia con `node_modules`.
