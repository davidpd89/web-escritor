# Nombres y grupos de sello limpios (27/12/2026)

Rama `portodiaz/nombres-de-sello`, desde `origin/main` 8e4a3982b1b. PR sin auto-merge y con «NO FUSIONAR»: la integra
el jefe cuando acabe la carga en marcha (toca `data/reading-publishers.json` y 62 trozos del catálogo).

## 1. Medida (guion `scripts/auditar_nombres_sello.py`)

Visibles = `portada_provisional.en_la_web`. Motivos: nombre solo de oficio, razón social (`LEGAL_FORM`), dominio,
cero pegado y rótulo del bloque «Datos del fabricante».

| | Antes (origin/main) | Después (esta rama) |
|---|---|---|
| Sellos con ficha | 27 sellos, 173 libros visibles | 1 sello, 1 libro (Edita.es, dudoso) |
| Nombres sin ficha (texto de Amazon) | 74 nombres, 161 libros (60 de ellos «Editorial») | 73 nombres, 101 libros (sin tocar, ver pendientes) |

| Libros | Antes: nombre / grupo | Después: nombre / grupo | Motivo |
|---:|---|---|---|
| 90 | Editorial Luis Vives / GRUPO EDITORIAL LUIS VIVES, Experiencia del cliente. | Editorial Luis Vives / Editorial Luis Vives | grupo: rótulo |
| 60 | Editorial (sin ficha) | Lefebvre-El Derecho / Lefebvre-El Derecho (ficha nueva `lefebvre-el-derecho`, 69 libros) | nombre genérico |
| 13 | Fandogamia Editorial, C.b. / ídem | Fandogamia Editorial / Fandogamia Editorial | razón social |
| 8 | A Fin de Cuentos Editorial / MiEditorial A fin de cuentos editorial | A Fin de Cuentos Editorial / ídem | grupo: rótulo |
| 8 | Librooks Barcelona S.l.l. / Librooks | Librooks Barcelona / Librooks | razón social |
| 7 | Editorial Masonica.es / ídem | Editorial Masonica / ídem | dominio |
| 6 | Ediciones Morata / Normativa de seguridad - Ediciones Morata | Ediciones Morata / ídem | grupo: rótulo |
| 5 | Liberlibro.com A.c. / ídem | Liberlibro / Liberlibro | razón social + dominio |
| 4 | Editorial Elba,s.l. / ídem | Editorial Elba / ídem | razón social |
| 3 | Conais Gestión, S.a.l. / ídem | Conais Gestión / ídem | razón social |
| 3 | Docecalles.com / Doce Calles | Doce Calles (fusionada en `doce-calles`) | dominio |
| 3 | Inkisle.com / ídem | Inkisle / Inkisle | dominio |
| 2 | Antonio Ramos Alves / Seguridad del producto - Antonio Ramos Alves | Antonio Ramos Alves / ídem | grupo: rótulo |
| 2 | Cuac / Olelibros.com | Cuac / Olelibros | grupo: dominio |
| 2 | Ediciones Universidad San Dámaso / www.sandamaso.es | … / Ediciones Universidad San Dámaso | grupo: dominio |
| 2 | Foca Ediciones y Distribuciones Generales / Ediciones Akal S.A. | … / Ediciones Akal | grupo: razón social |
| 2 | Libros Libres / www.libroslibres.com | Libros Libres / Libros Libres | grupo: dominio |
| 2 | Www.editoriallibrealbedrio.com / Editorial Libre Albedrío | fusionada en `editorial-libre-albedrio` | dominio |
| 2 | Www.siglantana.com / Editorial Siglantana | fusionada en `siglantana` | dominio |
| 1 | Betagarri Liburuak / Contacta Con La Editorial Betagarri Liburuak | Betagarri Liburuak / ídem | grupo: rótulo |
| 1 | Ediciones Camelot0 / ídem | fusionada en `ediciones-camelot` | cero pegado |
| 1 | Innovamat Education S.L.0 / ídem | Innovamat Education / ídem | cero + razón social |
| 1 | Khaf / GRUPO EDITORIAL LUIS VIVES, Experiencia del cliente. | Khaf / Grupo Editorial Luis Vives | grupo: rótulo |
| 1 | Olelibros.com / ídem | Olelibros / Olelibros | dominio |
| 1 | Qì Ediciones0 / ídem | Qì Ediciones / ídem | cero pegado |
| 1 | Voz de Papel / www.libroslibres.com | Voz de Papel / Libros Libres | grupo: dominio |
| 1 | Www.edicionesamara.com / Ediciones Amara | fusionada en `ediciones-amara` | dominio |
| 1 | Edita.es / Grupo Editorial - CEP i Nansa | **sin cambio** (dudoso) | dominio |

En total, 19 fichas renombradas, 5 fusionadas y 31 grupos reparados (con las fichas sin libros visibles: «María del
Carmen Bengoechea Bernal0», «Salto Al Vacío0», «El Museo Canario0», «Artelibro.es», «Edición Personal» y «Editorial
Ópera Prima» con grupo «MiEditorial»…). Los slugs se conservan; solo desaparecen los 5 fusionados.

## 2. «Editorial» a secas: 69 libros (60 visibles)

Por prefijo de ISBN solo 979-13-88366 coincide con libros de sello conocido (Francis Lefebvre, 4). Se cotejó en
todostuslibros (petición normal, 6 s entre peticiones, sin control antirrobots) con dos ISBN por prefijo, o uno si
el prefijo solo tiene un libro:

| Prefijo | Libros | ISBN consultados | Sello en todostuslibros |
|---|---:|---|---|
| 979-13-88366 | 30 | 9791388366000, 9791388366031 | Lefebvre-El Derecho, S.A.0 |
| 979-13-87925 | 21 | 9791387925000, 9791387925024 | Lefebvre-El Derecho, S.A.0 |
| 979-13-87732 | 6 | 9791387732554, 9791387732592 | Lefebvre-El Derecho, S.A.0 |
| 978-84-10128 | 1 | 9788410128880 | Lefebvre-El Derecho, S.A.0 |
| 978-84-10431 | 1 | 9788410431386 | Lefebvre-El Derecho, S.A.0 |
| 978-84-19896 | 1 | 9788419896124 | Lefebvre-El Derecho, S.A.0 |

La corrección no se hizo por prefijo, sino con el código de la carga (`por_isbn`, un ISBN por libro): los 69 libros
con ISBN español van al sello que consta en su registro. Resultado: los 69 en `lefebvre-el-derecho`.

## 3. Arreglo en origen

- `reading_catalogue_publishers.py`: `LEGAL_FORM` cubre S.A.L., S.L.L., S.L.N.E., A.C., S.Coop., E.I.R.L. y SRL
  (no S.A.C.S.); `bare_name` quita además el cero pegado y el dominio; `publisher_key` quita el cero, pero no el
  dominio («Edita.es» ≠ «Editorial Edita»). `nombre_de_sello`: con una dirección web por nombre manda la empresa si es
  la misma marca («Docecalles.com» → «Doce Calles»). `clean_group` quita los rótulos («MiEditorial (Atención al
  usuario)», «Normativa de seguridad - », «Seguridad del producto - », «Contacta con la editorial», «, Experiencia
  del cliente») y rechaza el grupo que sea solo oficio. `display_name` respeta la mayúscula tras un guion.
  `catalogue_publisher` toma como independiente el grupo que es el propio sello con razón social.
- `editoriales_desde_libros.py`: los libros con nombre solo de oficio y ISBN español entran en la cola por ISBN
  (antes, clave vacía = nunca se miraban); el lector quita también el «0» tras un punto («S.A.0»); `group_for` sin
  razón social ni dominio; `reparar_nombres` (fichas viejas: renombra o fusiona si es la misma empresa) corre en
  cada `procesar` de la carga nocturna junto a `reparar_grupos`.
- Pruebas nuevas en `tests/test_reading_catalogue_publishers.py` (4) y `tests/test_editoriales_desde_libros.py` (3).

## 4. Corrección de datos

`python scripts/reparar_nombres_sello.py --escribir` (con red, 2 s entre peticiones, 2 min 41 s), luego una pasada
`--sin-red` tras afinar `group_for`. La tercera pasada no cambia nada (idempotente). **Si la PR choca con la carga:**
quitar los cambios de `data/`, rebasar sobre main y volver a lanzar el script; o dejar que lo haga la carga nocturna
(`procesar` ya incluye todo). Ojo: el código sin los datos deja main en rojo («Sello duplicado por grafía: Ediciones
Camelot0»), así que código y datos se integran juntos.

## Comprobado

- Pruebas tocadas: 43 passed (`test_reading_catalogue_publishers`, `test_editoriales_desde_libros`).
- `test_catalogo_amazon`, `test_sellos_sin_tope`, `test_reading_quarantine` (contrato de sellos sobre los datos),
  `test_reading_publisher_card`, `test_editoriales_wikidata`, `test_gpt_editoriales_pipeline`: verdes.
- `scripts/puerta_previa.py`: 16 contratos en local, «todo en verde»; 280 delegados a Actions (sin ver).
- `scripts/import-reading-sheet.py --check`: OK.

## Dudosos y pendientes

- **Edita.es** (979-13-991006, grupo CEP i Nansa) frente a **Editorial Edita** (979-13-88539): no consta que sean el
  mismo sello; se deja el nombre con dominio. Decidir a mano.
- **Francis Lefebvre** (4 libros, 979-13-88366): todostuslibros da hoy «Lefebvre-El Derecho» también para
  9791388366529. Misma empresa; ¿unir las dos fichas? No se ha hecho.
- **9791387734381** «Iberoámerica, latinoamérica…» (editorial «Editorial y», no visible): el registro no dio sello.
- **Edición Personal** y **Editorial Ópera Prima**: su grupo era el rótulo «MiEditorial»; ahora son independientes.
  El contacto del registro es Ópera Prima, pero eso no basta para ponerlo de grupo.
- **Nombres sin ficha** (73 nombres, 101 libros visibles: «… LLC», «Inc», «Ltd», «Www.bnpublishing.com»…): no se
  tocan. Quitar la forma jurídica al texto de Amazon puede hacer que `reading_autopublicado` («el autor figura como
  editorial») oculte libros. Hace falta medirlo antes.
- `data/content-registry.json` (generado) y `data/editoriales-wikidata.json` aún citan los 5 slugs fusionados; los
  regenera la construcción o la carga. Las 5 direcciones fusionadas dejan de existir (no hay redirecciones de sello).
- Los 280 contratos delegados a Actions y el QA tras el despliegue están pendientes.
