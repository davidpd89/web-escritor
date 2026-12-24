# Revisión de novedades del 24/12/2026 al 15/01/2027 (24/12/2026)

Muestra de 60 fichas publicadas (565 de esas fechas en origin/main), repartidas por fecha y género (semilla 2412),
mirando la web publicada (davidportodiaz.com) y los datos. Sin Amazon ni navegador: solo la página propia y su portada.

## Cambio (PR de esta tarea)

- `reading_titles.campana_en_titulo` / `sin_campana_en_titulo`: «Edición limitada a precio especial» → «Edición limitada»
  (72 fichas de Planeta y sellos) y «contiene: contiene» → «contiene» (0 hoy en datos; queda cubierto). Un detector,
  tres usos: `tidy_title` al entrar, regla `campana_en_titulo` de `reparar_en_origen` y el contrato
  `tests/test_reading_title_campana.py` (en DATA_CONTRACTS). El slug no cambia; tras reparar no hay dos fichas de la
  misma obra y autor con el mismo título mostrado (lo comprueba el contrato). Los datos los corrige la próxima carga.

## Fallos por clase en la muestra (60)

| Clase | N | Ejemplos | Estado |
|---|---|---|---|
| Ficha publicada en datos sin página (404) | 6 | 9788429030471, 9788448271992, 9791399336221, 9791399335101, 9788448272012, 9788480037457 | pendiente: ver por qué el generador no la emite |
| Título de relleno de la fuente | 1 (3 en todo el catálogo) | «Untitledja4687» (9786073874687, portada de 3 KB), «Untitled Sl6101» (9788427256101), «Sin título» (9788412837926) | pendiente: regla nueva (cuarentena o título por ISBN) |
| Traducción inglesa tras barra | 3 | «El Divorcio / The Divorce», «Tierra de Fantasmas / Land of Ghosts» (las repara ya la regla de hoy en la próxima carga); «Secreto nazi / Nazi Secret» NO la detecta | pendiente: ampliar traduccion_inglesa |
| Resto «: N» de colección al final | 1 (1 037 en todo el catálogo) | «Trece cuentos: Edición especial con cantos tintados: 4» | pendiente: clase grande, toca títulos y contratos |
| Resto «: Narrativa/Novela» | 1 (11 en catálogo) | «Roblox Story 2. La invasión de los monstruos: Narrativa» (además categoría «terror» dudosa) | pendiente |
| Mayúsculas sueltas | 2 | «Headliners: La música de league OF legends», «FE Y TRABAJO: …» (no salta grita_al_inicio por la «Y») | pendiente |
| Sinopsis acabada en elogios/lista | 5 | «…Elogios para El camino del artista:» (cortada), citas de prensa o lista de la saga al final | pendiente: recorte de elogios en sinopsis |
| Sin sinopsis completa | 3 | 9791370330446, 9791370202132, 9791399072891 | informativo |
| Formato sin precio | 2 | 9788423371129 (bolsillo), 9788425371387 (tapa blanda) | informativo |
| Portada de poco peso | 2 | 9786073874687 (3 KB, probable genérica), 9791370330446 (4,8 KB) | pendiente con «Untitled» |

Sin fallo en la muestra: autor y sello presentes en la página, enlace de Amazon con el ISBN/ASIN de los datos en las
54 páginas servidas, portada principal servida y con el ISBN de la ficha, categorías coherentes salvo Roblox/terror.

Nota: el atributo `width` de la portada principal es < 450 en 44 de 54 páginas (Planeta sirve 329×500). El jefe midió
6 < 450 con otro criterio; no se repite la medida.

## Verificación

- `pytest` base de la norma + `test_reading_title_campana`, `test_reading_title_traduccion_inglesa`,
  `test_reading_author_page`, `test_reading_display_title`, `test_reading_editorial_shouting`,
  `test_reading_intake_pipeline`: verdes. `import-reading-sheet.py --check`: OK.
- `puerta_previa.py`: verde salvo 4 contratos que leen páginas generadas («ficha inexistente», el worktree parcial no las
  tiene): los cubre Actions.
- Main rojo 18:31 (sinopsis repetida, accesibilidad): esos tests pasan en la cabeza de main rebasada; se empuja.

## Pendiente

- Que la PR fusione y la siguiente carga reescriba los 72 títulos; comprobar una ficha («Cómo ser un estoico»).
- Abrir tareas para las clases pendientes de la tabla (404, «Untitled», traducción sin palabra vacía, «: N»).
