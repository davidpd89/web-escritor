# Sinopsis de los ya publicados sin fuente: librerías + sinopsis documentada (26/12/2026)

Rama `sinopsis-fuentes-ia` (continúa el intento samuel__n8, parado a los 11 min). PR sin auto-merge: la revisa David.

## Recuento desde main (origin/main 9abcc7d, catalogo-estado del 26/12)

- 31.028 libros publicados; 4.171 sin sinopsis en el catálogo; 22 ya recogidas en `sinopsis.json` y pendientes de
  colocar; 2.184 con sinopsis de Amazon en el estado local del lector (aún no colocada).
- **1.965 sin sinopsis en ninguna fuente**: 190 aún no han salido, 6 sin fecha, **1.769 ya publicados** (fecha ≤ 26/12).
  Fechas: 622 de 10/2026, 495 de 11/2026, 293 de 12/2026, 115 de 09/2026. Todos llegaron por Amazon (`fuente_bibliografica_url`).
- Editoriales con más casos: Palmito Books 113, El Séptimo Cielo 99, Ediciones Playa Blanca 62, Bubok 39, Liberlibro 33.

## 1. Muestra de 60 ya publicados (51 editoriales; 18 de 10/2026, 15 de 11/2026, 10 de 12/2026, 5 de 09/2026, 12 anteriores)

Una petición por segundo por web (Agapea, a 5 s: su Crawl-delay), robots.txt respetado. Las fichas de editorial las
localizó ChatGPT Instant (3 consultas de 20 libros); cada URL se pidió y se comprobó a mano (ISBN, o título y autor).

| Fuente | Sinopsis literal en página de ese ISBN | Nota |
|---|---|---|
| Web de la propia editorial | **7** (+2 dudosas, sin ISBN en la página) | fabulatorio, colex, tirant, loslibrosdelsalvaje, hiperion, eltransbordador, penguinrandomhouse.com. Cada web es distinta: no hay ruta común por ISBN |
| Marcial Pons (`/libros/x/<ISBN>/`) | **3** | ficha por ISBN; el JSON-LD recorta las largas, la pestaña «Resumen» trae el texto entero |
| El Argonauta | 2 | robots.txt veta `/busqueda/`: solo con la URL que dé ChatGPT |
| Popular Libros | **1** | buscador permitido; el ISBN va con guiones en su JSON-LD |
| Abacus, Feran, Bookish (Lé), Minas de Moria | 1 cada una | solo con la URL que dé ChatGPT |
| Agapea | 0 útiles (4 cortadas) | la ficha solo trae un avance con «Leer más»; el texto entero va por `/ajax/funcionesAjaxResumen.inc.php`, que su robots.txt **veta** (el código de n8 lo usaba: quitado) |
| Open Library | 0 | 53 sin ficha, 7 sin descripción |
| Casa del Libro | no medible | robots.txt veta `/busqueda*` y no hay ficha por ISBN sin buscar; su JSON-LD trae un avance recortado («Con humor,...») |
| La Central | no medible | robots.txt veta `/buscador` |
| **Unión** | **12-13 de 60 (20-22 %)** | |

## 2. Cambios

- `scripts/sinopsis_almacen.py` (mismo almacén `sinopsis.json`): tras todostuslibros mira **Marcial Pons** y **Popular
  Libros**; sinopsis literal, con URL, solo si el JSON-LD de la página declara ese ISBN (con o sin guiones); misma
  `valida` + rechazo de avances recortados («…, Con humor,...»). Fuente que frena (403/429) se deja sin parar las otras.
  `pedidor` respeta robots.txt (y `Content-Signal: ai-input=no` cuando el texto va a la IA), una petición/s por web.
- **Regla de fechas**: marca «no la tiene» con `hasta/mirado/miradas`. Libro aún no salido: se vuelve a mirar **el día
  de su salida** (antes esperaba REINTENTO_DIAS = 30 aunque saliera mañana); salido esta semana: a los 2 días; resto, 30.
  Una marca anterior a la salida vence ese día. `para_ia`: solo «si» para un libro ya publicado y mirado de nuevo
  por todas las fuentes después de salir; futuros y sin fecha, nunca. Amazon ya repasa cada 7 días (1 si falla) y
  Google Books cada 2 (comprobado en el código).
- Guardado con compare-and-swap (`catalogo_estado.escribir(rehacer=...)`): sube solo lo que cambió esta pasada sobre la
  cabeza de la rama, para no pisar lo que escribe el carril.
- `scripts/sinopsis_documentada.py` (nuevo, mismo almacén): ChatGPT busca páginas → el código las pide y comprueba →
  si una ficha trae la sinopsis en su JSON-LD con ese ISBN, **literal** (extracto editorial); si no, ChatGPT redacta
  2-3 frases solo con extractos del cuerpo de esas páginas y el código comprueba que **cada nombre propio y cada cifra**
  sale de ellos (o de título/autor/editorial). Se guarda como `sinopsis_tipo: resumen_documentado` (solo
  `sinopsis_breve`, nunca `sinopsis_completa`) con `fuentes` (todas las URL) en el almacén. Sin páginas comprobadas, a
  `sinopsis-revision.json` (catalogo-estado) con el motivo; los sin fecha también. Reintento a los 30 días.
- Contrato: `resumen_documentado` admitido en `build-reading-catalogue.py` y `reading-mood-verdicts.py`; la carga lo
  conserva como el resumen propio (`reading_intake_pipeline.py`, `backfill-reading-metadata.py`). `sin_sinopsis` no
  cambia: un libro con `sinopsis_breve` ya no es candidato.
- Automático: Actions `reading-sinopsis.yml` ya ejecuta `sinopsis_almacen.py` (sin cambiar el workflow). La documentada,
  en el carril de ChatGPT (`textos_carril_unico.py`): franja `Sinopsis` de 15 min cada hora, media hora después de la
  clasificación, con el conductor y el Edge del carril (9240), sin otro Edge ni otra tarea.

## 3. Verificaciones

- Pruebas: `test_sinopsis_fechas_fuentes.py` (15, incluida «víspera no, día de salida sí»), `test_sinopsis_documentada.py`
  (7), `test_textos_carril_unico.py` (+2), `test_sinopsis_almacen.py`; con las de lo tocado y las 4 de antes de cada
  push: 209 en verde. `import-reading-sheet.py --check` OK.
- `puerta_previa.py`: 42 contratos bien; 6 sin resultado local porque leen lo generado (`recomendaciones/*.html`, `.ics`,
  ausente en este worktree parcial) o pasan de 300 s (`test-reading-catalogue.py`, `test-portadas-preconnect.py`,
  `test-release-calendar-cross-parity.py`): los comprueba la CI.
- **Prueba real, 40 libros ya publicados** (fuera de la muestra, sin escribir en catalogo-estado; Edge 9263, Instant):
  - Librerías: 3 literales (Marcial Pons 2, Popular Libros 1); 1 de ellas no pasa la vara compartida (la editorial la deja sin punto final).
  - Carril: 37 en cola → 1 literal (Librería San Pablo) + 1 rechazada por recortada (Casa del Libro), **9 documentadas**,
    2 rechazadas por nombre sin fuente («Sacromonte» cuando la página dice «Sacro Monte»; «Imperio»), 16 con páginas
    que no dicen de qué trata (precio, páginas), 7 sin páginas, 1 con páginas que no eran del libro.
  - **`aplicar` coloca 12 de 40 (30 %)**. Un lote de 8 tarda ~3,5 min (200 s de media en 5 lotes).
- Evidencia (5 completas + 1) en el cuerpo de la PR.

## Cobertura y plazo

- Cobertura esperada de los 1.769: **~30 % (~530)**: ~7 % literal de librerías en Actions, ~3 % literal hallada por el
  carril, ~20-23 % documentada. El ~70 % restante (~1.240) queda en `sinopsis-revision.json` con su motivo (sobre
  todo «páginas sin contenido» y «sin páginas»): no hay de dónde sacar hechos sin inventar.
- Plazo: la primera noche de `reading-sinopsis.yml` (01:07, 330 min) mira Marcial Pons y Popular Libros para los ~4.150
  pendientes (~3 peticiones por libro, cabe en una pasada). Desde el día siguiente, el carril: ~4 lotes y ~30 libros
  por franja de 15 min, una por hora → ~1.690 libros ≈ 55 h de carril activo ≈ **3-4 días** con el carril encendido
  ~18-20 h/día (pausas y horas de silencio aparte).

## Pendiente / riesgos

- Sin ejecutar en real dentro del carril (9240 está produciendo; probado con el Edge 9263 y el mismo prompt): la
  primera franja se verá en el registro del carril (`sinopsis: sinopsis (0)`).
- La ficha pinta `resumen_documentado` igual que el resumen propio (sin rótulo propio): si se quiere rótulo, es diseño.
- `resumenes_propios.py` dice que copiar la sinopsis de librerías no se amplía por sus avisos legales; David pidió
  guardar la editorial literal: se hace con Marcial Pons/Popular Libros y fichas con ese ISBN. Decisión a confirmar en la revisión.
- Edge 9263 estaba apagado al empezar: lo arranqué con su perfil (PID 17624) y lo cerré al acabar.
