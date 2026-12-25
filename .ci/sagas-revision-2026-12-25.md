# Revisión de sagas del catálogo — 25/12/2026

Rama `sagas-revision-clases`. Sin navegador ni ChatGPT (todo salió de los datos). Sin tocar `data/reading-catalogue`:
la carga aplicará las reglas al reconstruir (todo se calcula al construir: el «Siguiente» de la ficha y las páginas de saga).

## Clases encontradas (datos de origin/main, 29.924 libros, 29.768 publicados, 547 con `saga_amazon`)

| Clase | Ejemplos | Regla (en origen) |
|---|---|---|
| Mismo número, dos ediciones contadas como dos tomos («Siguiente» llevaba de una edición a la otra) | Pecados 6, Twisted 3 y 4, Harry Potter 1-7, Fjällbacka 1, Nyaxia 2, Spirou Integral 17 | `orden_sagas.sagas`: un número es una entrega; sus ediciones comparten vecinos |
| Orden distinto del número: posición en la lista del texto del autor (cuenta precuelas y novelas cortas) frente al número declarado | La asistenta te vigila (3) iba 4.ª; Zodiac Academy 1 = 2; Torre Oscura 5-7; Lightlark 4; Archivo de las Tormentas 4-5 (45 casos) | el número de Amazon o del título manda; lo que no lleva número va detrás del anterior numerado |
| Colección editorial o cifra que no es tomo | (Tucán +10), (Cuatrovientos +12), (Español Somos8), (Centenario Generación del 27), Electromedicina 5.0, (La Palma, 5-7 de…), No. 1-[3], (Module 6) | `del_titulo` rechaza «+N», «de/del N», cifra pegada, decimales, intervalos y «Module/Unidad» |
| Packs y estuches contados como tomo | Divergente (estuche…), Alatriste (edición pack…), Pack Wistoria 1 y 2, Pack Dick Tracy, Me llamo Goa estuche | `es_pack`: fuera de «Siguiente» y de las páginas |
| Tomo de una subserie con el número de la serie | Magic Animals. Misiones especiales 1 y 2 = Magic Animals 1 y 2 en Amazon | `subseries`: solo si choca con un tomo de la serie (Criaturas imposibles: «lema: 1» se queda) |
| Números que faltan con el libro en el catálogo (sin `saga_amazon`) | Diario de Greg 4-6, 10-15, 17-19; Unicornia 2-19; Magic Animals 4-6, 10-11; Jack Stapleton 6-7; Villa de las telas 1 | `build_amazon_sagas`: si la saga ya tiene página por Amazon, un libro del mismo autor cuyo título dice serie y número que falta ocupa el hueco (nunca crea saga ni cambia un número de Amazon) |
| Grafía duplicada | «Bilogía Oscuridad» / «Oscuridad» | las páginas agrupan con `nombre_serie` (sin «Serie/Saga/Trilogía/Bilogía» ni artículo) |

## Medida (catálogo actual, antes → después)

- «Siguiente»: 936 → 919 sagas; 2.856 → 2.800 libros en saga; **161 libros cambian de vecinos**; 56 salen (packs,
  colecciones, intervalos, «sagas» que eran dos ediciones de un tomo); ninguno entra.
- Páginas: 46 → 46, mismas URL; **+46 tomos** en 13 sagas (huecos por título) y −2 (Misiones especiales). Aspecto sin cambios.

## Comprobación a mano (≈45 sagas contra `saga_amazon` y la numeración editorial conocida)

Bien: Harry Potter (1-8), El Talismán, Familia Cole, Rokesby, Diario de Greg, Villa de las telas, Lightlark, Nunca Jamás,
Reinos de Nyaxia, Eversand, De un sapiens…, Crónicas del parásito, Trilogía de Unter, Trilogía de las esferas, Las Tres
Noches, Criaturas imposibles, Carl el Mazmorrero, Bevilacqua (3, 7, 14), Amanda Black, Magic Animals, Unicornia, Las
Ratitas, Zodiakids, Pandilla Paloma, Los PATIO, El Rulas, Superpatata, Nana, Kare Kano, Sweet Home, Beet, Balada del
norte, Obra periodística, y en «Siguiente» Zodiac Academy, La asistenta, Torre Oscura, Divergente, Pecados, Twisted.

## Dudoso (sin regla clara; no se ha tocado)

1. Dioses y monstruos: Amazon da 3 a «La furia de los caídos», el título dice 4 (y «El ocaso del rey» es 5).
2. Jack Stapleton: Amazon 13 a «Maneras de morir», el título dice 14.
3. Café del Ángel: Amazon 5 a «Una época dorada» (¿trilogía en España?).
4. Las Siete Hermanas 2 y 4, Fjällbacka 3 y 5: están en el catálogo pero sin número en título ni Amazon.
5. «Rey de la IRA: 1 (Pecados)»: el patrón «Título: N (Serie)» también lo usan colecciones («La hora zulú: 370 (Gran Angular)»).
6. El mundo amarillo: Amazon mete «El mundo azul» como 3. Bad Ash 6 = «Tyler. Piezas rotas» (¿spin-off?).
7. Twisted Wonderland Octavinelle / Savanaclaw nº 1 en una misma saga del texto de autor.

## Verificado

- `tests/test_orden_sagas.py` y `tests/test_paginas_saga.py`: 5 pruebas nuevas que fallan sin el arreglo (13 fallos
  con subtests sobre origin/main) y pasan con él; 103 pruebas de sagas, JSON-LD de saga, ficha y las 4 de antes del push en verde.
- `import-reading-sheet.py --check` OK.
- `puerta_previa.py` (16 contratos) parada a los 10 min: incluye `test-reading-catalogue.py` (catálogo entero,
  prohibido en local). La cubre Actions.

## Pendiente

- Que la carga reconstruya y comprobar en el sitio publicado los 161 «Siguiente» y las 13 páginas con tomos nuevos.
- Decidir la lista de dudosos.
