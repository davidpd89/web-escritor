# Textos de ficha con el árbol de Amazon: tarea web-escritor-textos (23/12/2026)

Tarea del jefe: rehacer la primera de las tareas de textos que David desactivó el 22/12 (web-escritor-textos) para que use
el tipo, el género y el subgénero de Amazon (#2686, árbol #2728) y no las categorías de IA. Prueba en seco con 5 libros.
**La tarea de Windows sigue DESACTIVADA**: la reactiva el jefe cuando haya leído los 5 textos de abajo.

## Comprobado antes de empezar

- #2686 (filtros tipo > género > subgénero de Amazon) fusionada el 22/12 y #2728 (árbol de géneros, ADR 0012) el 23/12,
  las dos en origin/main (`data/reading-amazon-rutas.json`, `config/generos-jerarquia.json`).
- Proceso: tarea `web-escritor-textos` (Disabled) → `pythonw -u C:\GIT\wt-textos-bucle\.local\reading-texts\bucle.py`
  (no hay ejecutar.cmd) → `scripts/reading-texts.py run --publish-at 21 --agrupar-autor --batch 5 --refresh-data`,
  que corre desde origin/main. Al fusionar, el bucle coge el cambio solo; `bucle.py` no hay que tocarlo.

## Cambios (`scripts/reading-texts.py`, `scripts/templates/reading-texts-prompt.md`)

- **Entrada**: nueva evidencia `genero_amazon` = «Tipo > Género > Subgénero» de cada ruta del libro (hasta 4), sacada de
  `build-reading-catalogue.amazon_routes()` (lo mismo que los filtros, con tramo de edad en infantil y juvenil). Sin
  ruta queda `categorias_amazon` (departamentos de la ficha). La evidencia `categorias` (de IA) sale del prompt.
- **`que_formato_elegir` ya no se pide** (`RETIRED_MODULES`): rellenaba con obviedades (28.045 bloques, «X edita Y en
  tapa blanda. Son 108 páginas», `.ci/textos-intercambiables-2026-12-23.md`) y el selector de formatos ya lo dice.
- **Lo publicado no se retira**: la web solo oculta esos bloques en el grupo de tratamiento de D4 (`seo_grupos.FASE`,
  con grupo de control). `valid_blocks`/`saved_summary` validan lo guardado con `legado` (módulo retirado y evidencia
  `categorias` de antes); el prompt y el hash no ven el legado.
- **Contrato de calidad** (solo en lo nuevo, `validate_text`): un bloque que solo cite datos de ficha (`BASIC`) o la
  clasificación (`genero_amazon`, `categorias_amazon`, `formatos_disponibles`) se rechaza y vuelve a «corregir».
- `para_quien` ya no depende de las categorías de IA (siempre se pide); `encaje_documentado` pide sinopsis ≥ 400 y
  clasificación de Amazon.
- `source_hash` no incluye `genero_amazon` (las rutas aprendidas cambian con cada barrido) ni el legado.
- Prompt: explica `genero_amazon` (para situar al lector, nunca como único apoyo), sin módulo de formatos, se quita el
  ejemplo de formato («La edición de Suma de Letras…», que además abría con fórmula gastada) y entra el ejemplo
  prohibido «Es una novela de fantasía para lectores de fantasía».

**Efecto al reactivar**: el hash cambia una vez en todos los libros (sale `categorias` de la entrada y `que_formato_elegir`
de los módulos), así que **toda la cola (~28.000 fichas) vuelve a pendiente** y se reescribe con la entrada nueva. Lo
publicado sigue en la web hasta que llega su texto nuevo.

## Verificaciones

- `tests/test_textos_genero_amazon.py` (nuevo, 9 tests, sin catálogo ni IA): árbol leído de las rutas, prompt sin
  `categorias` ni `que_formato_elegir`, contrato de calidad, legado no retirado, hash estable. 9 passed.
- `tests/test_reading_texts.py`: fixtures adaptadas (libro de prueba con 4 módulos propios, evidencia de Amazon, afín
  sin forma corta compartida, umbral comprobado por los dos caminos). 66 passed + los 2 barridos aparte: 2 passed.
- Obligatorios antes del push (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 54 passed.
- Contratos directos: test_reading_texts_amazon, pending_texts, opiniones, modulos_con_evidencia, second_opinion_genres
  (21 passed); reencolado, textos_marcado_smoke, casi_duplicados, texto_proveedores_integracion (51 passed; uno dio
  PermissionError del temporal de pytest y pasó con `--basetemp` propio).
- `puerta_previa.py`: 238 contratos afectados (> 50): no se corrió entera en local; **la cubre Actions**.

## Prueba en seco: 5 libros reales de la carga del 21/12 (sin guardar ni publicar)

Script local `.local/pt/seco.py` (no versionado): prompt real de `build_prompt`, ChatGPT Instant por el 9263
(`scripts/gpt-consulta.mjs`, pestaña propia), validación con `validate_text`, una ronda de corrección en el mismo chat
(como `REPAIR_TURNS` del bucle). Primera vuelta: 11 de 13 bloques válidos; los 2 rechazados (copia de 8 palabras de la
sinopsis, «ritmo») se corrigieron en la segunda. Resultado: 5 de 5 libros con todos sus módulos válidos.
Chat: https://chatgpt.com/c/6b2c1ed5-a858-83ed-abd8-80befa02e069

### El cerebro infantil y adolescente (isbn-9788426743169)
Amazon: Estudio y trabajo > Universitarios > Ciencia y matemáticas · Ciencias sociales · Medicina y ciencias de la salud
- **para_quien** [autores, sinopsis_editorial]: Padres, madres y educadores encontrarán explicaciones sobre el origen de las reacciones emocionales durante la infancia y la adolescencia. Rafa Guerrero utiliza el modelo pedagógico de los cuatro cerebros para relacionar la maduración neurológica con situaciones de aprendizaje, miedo y frustración.
- **lecturas_afines** [autores, afines_catalogo, sinopsis_editorial]: Cerebro y pantallas: Cómo las pantallas impactan en el desarrollo cognitivo en la infancia y la adolescencia (Divulgación) comparte el interés por la maduración cerebral, pero estudia específicamente los efectos de la exposición a dispositivos. El niño feliz (fuera de colección) coincide en la atención al desarrollo infantil desde la autoestima, mientras que Rafa Guerrero amplía el estudio a la genética, el ambiente y la plasticidad cerebral.

### Biblioteca los nuevos titanes 01 (isbn-9791370582036)
Amazon: Cómic y manga
- **para_quien** [genero_amazon, sinopsis_editorial]: Los aficionados a los cómics clásicos del Universo DC tienen aquí una recopilación de historietas de los años ochenta. El volumen reúne material de DC Comics Presents 26 y de los números 1-8 de The New Teen Titans.
- **encaje_documentado** [titulo, autores, editorial, numero_paginas, sinopsis_editorial]: Biblioteca los nuevos titanes 01 recupera una etapa del cómic estadounidense mediante una recopilación de entregas originales. Panini DC presenta el trabajo de Marv Wolfmann y George Perez en un volumen de 240 páginas.
- **lecturas_afines** [titulo, afines_catalogo, sinopsis_editorial]: Biblioteca superman 19 y Biblioteca superman 20 comparten el planteamiento de recuperar historietas de distintas publicaciones de DC. Ambos reúnen entregas de Superman, Action Comics y The Adventures of Superman, mientras que Biblioteca los nuevos titanes 01 recupera los primeros números de The New Teen Titans.

### Dc young adults. La supercyclopedia de jimmy olsen (isbn-9791370582111)
Amazon: Infantil y juvenil > Infantil (edad sin indicar) > Cómic y novela gráfica
- **para_quien** [genero_amazon, numero_paginas, sinopsis_editorial]: Los pequeños lectores interesados en los superhéroes encontrarán una historia centrada en las inseguridades de Jimmy Olsen. A lo largo de 160 páginas de cómic, el protagonismo recae sobre un chico que se compara con su amigo Superman y sus extraordinarias capacidades.
- **lecturas_afines** [afines_catalogo, sinopsis_editorial]: 4 cobayas mutantes. La bestia de las profundidades (4 guinea pigs. The beast of the deep) comparte la presencia de personajes vinculados a capacidades extraordinarias. La diferencia está en sus protagonistas: las cobayas mutantes de Artur Laperla frente a Jimmy Olsen, un muchacho que vive junto a un superhéroe sin poseer sus facultades.

### El cine que prefiguró a Hitler: 3 (Espejos) (isbn-9791399268737)
Amazon: Historia y ensayo > Arte y fotografía
- **para_quien** [autores, genero_amazon, sinopsis_editorial]: El expresionismo cinematográfico alemán constituye el punto de partida para lectores interesados en las relaciones entre arte e historia política. Jesús González Requena examina películas como El gabinete del doctor Caligari y Metrópolis para estudiar su posible influencia en la construcción de la imagen pública de Adolf Hitler.
- **temas_y_enfoque** [sinopsis_editorial]: Los vínculos entre la experiencia íntima de Hitler y el imaginario cinematográfico se estudian desde una perspectiva psicoanalítica. El análisis incluye El triunfo de la voluntad, película de Leni Riefenstahl, y plantea hipótesis sobre la representación de la autoridad y la movilización social durante el ascenso del nazismo.
- **lecturas_afines** [titulo, afines_catalogo, sinopsis_editorial]: Clásico, manierista, postclásico: Los modos del relato en el cine de Hollywood comparte el estudio de las formas cinematográficas, pero centra su atención en las estructuras narrativas de Hollywood. El cine que prefiguró a Hitler: 3 (Espejos) examina las producciones alemanas de los años veinte desde una perspectiva psicológica e histórica.

### Todos los viernes a medianoche (Runas) (isbn-9791370093778)
Amazon: Novela > Fantasía > Acción y aventura · Dragones y criaturas míticas · Militar · Paranormal y urbana
- **para_quien** [autores, genero_amazon, sinopsis_editorial]: La fantasía oscura de José Antonio Cotrina Gómez interesa a lectores que buscan conflictos de supervivencia narrados desde la perspectiva de sus protagonistas. Lara, procedente de Marasir, cuenta en primera persona su experiencia bajo un régimen que castiga los errores con enterramientos en vida.
- **encaje_documentado** [genero_amazon, sinopsis_editorial]: El Palacio de las Diez Mil Estancias sirve de escenario a una fantasía de acción basada en pruebas obligatorias. Quince representantes provinciales reciben encargos del Emperador los viernes a medianoche, bajo un sistema de castigos que establece la muerte como consecuencia del quinto incumplimiento.
- **lecturas_afines** [titulo, afines_catalogo, sinopsis_editorial]: Akame GA kill! Edición coleccionista 02: 2 comparte el conflicto entre unos personajes amenazados y una autoridad imperial. Mientras los integrantes del Night Raid afrontan la persecución de los Jaegers, Todos los viernes a medianoche (Runas) concentra la amenaza en un grupo de representantes provinciales sometidos a las órdenes del Emperador.

### Lectura del verificador

- Ningún bloque habla del formato ni repite solo la etiqueta; todos citan la sinopsis.
- **Jimmy Olsen**: «pequeños lectores» sigue a la ruta de Amazon (Infantil, edad sin indicar), pero la colección es
  «DC Young Adults», que es juvenil. El fallo está en la ruta de Amazon o en la edad, no en el prompt: revisar el tramo
  de edad de los libros sin edad recomendada (`banda_edad`).
- «Akame GA kill!» como afín de una novela de Cotrina es un afín flojo (lo elige el código, `afines_catalogo`).
- «Nuevos titanes», encaje_documentado: la segunda frase es casi de ficha (editorial, autores, páginas); pasa porque
  también cita la sinopsis.

## Pendiente

- **Jefe**: leer los 5 textos y reactivar `web-escritor-textos` (`Enable-ScheduledTask web-escritor-textos`), sabiendo
  que toda la cola vuelve a pendiente.
- Decidir si la segunda opinión de clasificación (`clasificacion_actual`, géneros de IA y `GENEROS`) se quita o pasa
  al árbol de Amazon: aquí no se ha tocado porque alimenta los veredictos y las temporadas.
- Las otras tres tareas (textos-meta, gemini-meta-9229-9239, expertos), una por sesión. Las que llamen a
  `reading-texts.py` heredan este cambio: comprobarlo en su sesión.
- CI de la PR: la siguen el jefe y el auto-merge.
