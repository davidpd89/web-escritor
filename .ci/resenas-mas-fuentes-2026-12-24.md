# Reseñas: más opiniones por libro sin iniciar sesión (24/12/2026)

Tarea del jefe (24/12). Decisión de David: **no se inicia sesión en Amazon** ni en ningún sitio.

## Cambios (rama `resenas-mas-fuentes`)

- `scripts/resenas_lectores.py`
  - Se quita la visita a `/product-reviews/`: sin sesión redirige a `/ap/signin`. Comprobado el 24/12 en 4 libros
    (B0HMMTVD25 five_star+recent, 8411082776 four_star+recent, 607393386X three_star, 8413149746 recent). Edge 9295
    con perfil temporal, sin extensiones, cerrado al acabar.
  - Las fuentes se **suman** hasta `max_opiniones` (30): Amazon.es `/dp/` → Goodreads `/book/isbn/` → Lecturalia
    (ficha localizada con DuckDuckGo `site:`) → blogs (DuckDuckGo HTML `"título" autor reseña`, una entrada por
    dominio, máx. 6, solo el cuerpo de la entrada).
  - Buscador: DuckDuckGo HTML, porque `robots.txt` de Google y de Bing prohíbe `/search` (comprobado con robotparser).
  - `es_del_libro`: ISBN en la página, o título (también sin la coletilla «. Premio Planeta 2023») en la cabecera
    (pestaña/h1) y apellido del autor en la página. Evita la ficha de otro libro de la saga.
  - `permitido` (robots.txt por sitio), `visitar` (429/503 con Retry-After: una espera; verificación anti-robots o
    401/403 → `Bloqueado`, nunca se intenta saltar). Portal bloqueado → `_avisos.portales_bloqueados` en
    `estado.json`. Captcha de Amazon sigue parando la pasada. Un fallo de Amazon (timeout) ya no tumba el libro.
  - Cada opinión guarda `texto, estrellas, pais, fuente, url` (sin nombres ni perfiles); el fichero, `fuentes`.
  - `PLATAFORMAS` amplía con Lecturalia, Babelio, Casa del Libro, Fnac, blogs, booktubers, bookstagram, webs/portales
    de reseñas. `NO_BLOGS` excluye tiendas, redes, buscadores y resúmenes comerciales (12min, Blinkist, worldhistory…).
  - `escanear --ids … --rehacer` para volver a escanear libros ya hechos.
  - Fuera el «David iniciando sesión en Amazon» del Edge 9295.
- `config/resenas-lectores.json`: versión 3 (la regla 5 del prompt prohíbe citar Lecturalia, blogs, webs o portales
  de reseñas); `max_blogs`, `min/max_caracteres_blog`, `max_retry_after_s`.
- `docs/resenas-seo-metodo.md`: §0 reescrito (fuentes sumadas, sin sesión, Babelio descartado, contrato contra todas
  las fuentes). Quitado «Para leer más, David inicia sesión en Amazon en el Edge 9295».
- `tests/test_resenas_lectores.py`: clase `VariasFuentes` (frase copiada de un blog falla en transformación y en la
  puerta; el prompt lleva el blog sin URL; portales y blogs son plataforma; `es_del_libro`; DuckDuckGo y blogs;
  robots y Retry-After; `sumar`; sin inicio de sesión).

## Portales probados

| Portal | Resultado (24/12, sin sesión) | Uso |
|---|---|---|
| Amazon.es `/product-reviews/` | Redirige a `/ap/signin` | Quitado |
| Amazon.es `/dp/` | 6-11 destacadas | Sí |
| Goodreads `/book/isbn/` | ~19-27 reseñas si la edición existe; las ediciones españolas de 3 de 5 libros no tienen ficha | Sí |
| Lecturalia | 7-10 comentarios en español | Sí |
| es.babelio.com | 403 «Vérification de sécurité» | **Descartado** (`PORTALES_DESCARTADOS`) |
| Casa del Libro | `?query=<ISBN>` no abre la ficha | No se usa |
| DuckDuckGo HTML | Funciona, robots lo permite | Buscador |

## Prueba real (5 libros con pocas opiniones; almacén local, Edge 9295 propio cerrado al acabar)

| Libro | Antes | Después | amazon.es | goodreads | lecturalia | blog |
|---|---|---|---|---|---|---|
| Harry Potter y la piedra filosofal (isbn-9798901230749) | 6 | 20 | 6 | 0 | 10 | 4 |
| Este dolor no es mío (isbn-9788411082778) | 10 | 15 | 9 | 0 | 0 | 6 |
| Las hijas de la criada (isbn-9786073933865) | 11 | 21 | 11 | 0 | 7 | 3 |
| Todo vuelve (isbn-9788413149745) | 11 | 30 | 11 | 19 | — | — |
| El arte de la guerra (isbn-9788419467911) | 11 | 24 | 11 | 0 | 10 | 3 |

«Antes» = todo de amazon.es. Un blog se saltó por robots.txt (anikaentrelibros.com). Ningún portal bloqueó en la
prueba. Copia del almacén previo en `%TEMP%\resenas-sonda\almacen-antes` (local).

## Verificaciones

- `tests/test_resenas_lectores.py` 33/33 en el worktree (y la clase nueva otra vez tras el último cambio: 17/17).
- Rápidos de la norma (`test_reparar_en_origen`, `test_check_reading_data_cobertura`, `test_gh_listas`,
  `test_git_rutas_nul`): pasan.
- `puerta_previa.py`: 158 contratos (>50) → la cubre Actions.
- main en rojo (run 51579034390: `test_builders_lf`, `test_reading_sinopsis_cortada`): los dos pasan sobre
  origin/main 5e475a22437 → se empuja según la norma.

## Pendiente

- Transformar de nuevo (prompt v3) los 10 libros: no se ha lanzado (no lo pedía la tarea).
- Goodreads por ISBN falla en ediciones españolas sin ficha propia; podría buscarse la obra por título.
- Tarea de Windows `web-escritor-resenas`: sin tocar (sigue desactivada).
- Worktree creado en parcial reducido (scripts, tests, config, docs, .ci, .github, qa, data/*.json, catálogo,
  reseñas): el `checkout` completo de `wt.py` se murió por lentitud de git.
