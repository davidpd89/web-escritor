# Textos de ficha con el árbol de Amazon: tarea web-escritor-textos-meta (23/12/2026)

Segunda de las cuatro tareas de la fila `.ci/pendientes/formatos-precios/2026-12-22-rehacer-fichas-con-amazon`.
Modelo a seguir: `.ci/textos-fichas-rehacer-2026-12-23.md` (#2811). **La tarea de Windows sigue DESACTIVADA**: la
reactiva el jefe.

## Lo que hace la tarea

- `web-escritor-textos-meta` (Disabled) → `pythonw -u C:\GIT\wt-textos-meta\scripts\meta_bucle.py --agrupar-autor --batch 20`
  (directorio `C:\GIT\wt-textos-meta`; hoy en b9341913, anterior a #2811).
- `meta_bucle.py`, en cada tanda de 1 h: `refrescar_arbol()` deja el árbol en `origin/main` y ejecuta
  `scripts/reading-texts.py run --proveedor meta --meta-port 9265 --refresh-data --agrupar-autor --batch 20`.
- En `reading-texts.py`, `--proveedor meta` **solo cambia el canal de envío** (`args.send = meta_web.make_send(...)`):
  `payload`, `build_prompt`, `validate_text`, `RETIRED_MODULES` y el hash son los mismos que en ChatGPT.
  `meta_web.py` no tiene prompt ni validador propios.

**Conclusión: hereda `reading-texts.py` y ya coge el cambio de #2811** (tipo > género > subgénero de Amazon, sin
categorías de IA, sin `que_formato_elegir`, contrato de calidad). La primera tanda tras reactivarla actualiza el árbol
de `wt-textos-meta` a origin/main antes de escribir nada, así que no hay que tocar ni el lanzador ni el árbol a mano.
No hace falta cambiar ni la entrada ni el prompt.

## Cambio

- `tests/test_textos_meta_hereda_amazon.py` (nuevo, 5 tests): fija que la tanda llama a `reading-texts.py run
  --proveedor meta`, que cada tanda actualiza el árbol, que la rama `meta` de `loop` solo pone el `send`, que
  `build_prompt`/`validate_text` no dependen del proveedor, que `meta_web.py` no tiene prompt ni validador propios
  y que el prompt común lleva `genero_amazon` y no `categorias`. Si alguien diera a Meta un prompt propio, falla.
  El contrato de calidad del texto es el de #2811 (`tests/test_textos_genero_amazon.py`), que Meta hereda.

## Verificaciones

- `tests/test_textos_meta_hereda_amazon.py` + `tests/test_meta_bucle.py`: 19 passed.
- Obligatorios antes del push (reparar_en_origen, cobertura, gh_listas, git_rutas_nul): 54 passed.
- `puerta_previa.py`: todo en verde (5 contratos).

## Prueba en seco: 5 libros reales de la carga (sin guardar ni publicar)

Script local `.local/pt/seco.py` (no versionado): catálogo de origin/main, los últimos libros publicados con ruta de
Amazon y sinopsis ≥ 400, uno por tipo de Amazon (distintos de los 5 de #2811), `payload` y `build_prompt` reales,
ChatGPT Instant por el Edge 9263 (`scripts/gpt-consulta.mjs`, pestaña propia que el script cierra), `validate_text`
y una ronda de corrección en el mismo chat (el bucle real hace hasta 3). El prompt enviado (30 KB) no lleva
`categorias` ni `que_formato_elegir` y nombra `genero_amazon`. Ojo: la tarea real escribe con Meta AI (Edge 9265);
la prueba se hizo con ChatGPT Instant, como pedía el encargo. El prompt y el validador son los mismos.

Primer intento perdido: el primer envío dio TimeoutError al conectar al 9263 y la corrección cayó en un chat nuevo sin
el prompt (el modelo se inventó módulos). Fue un fallo de mi script, no del prompt. Lo arreglé reintentando el primer
envío. Segunda vuelta: **13 de 14 bloques válidos en el primer turno**. El rechazado (Valle-Inclán, `para_quien`,
copia 8 palabras seguidas de la sinopsis) no se arregló en la única corrección: el contrato lo para y no se
guardaría; en el bucle real quedan 2 turnos más o vuelve a la cola. 4 de 5 libros con todos sus módulos válidos.
Chat: https://chatgpt.com/c/6b2c4748-91c8-83eb-a6fd-c3e53e333309

### La máscara maravillosa: El misterio de Valle-Inclán (Ensayo) (isbn-9791388236495)
Amazon: Novela > Biográfica y autoficción · Novela > Ciencia ficción > Historia y crítica · Historia y ensayo > Ensayo y crítica literaria > Historia, teoría literaria y crítica

- **temas_y_enfoque** [autores, sinopsis_editorial]: La dimensión espiritual y filosófica de Valle-Inclán ocupa un lugar central, con especial atención al platonismo, la mística y las corrientes esotéricas. Ernesto Pérez Zúñiga examina también la influencia de Dioniso para explicar el vínculo entre la identidad del escritor, su estética y sus posiciones políticas.
- **lecturas_afines** [afines_catalogo, autores, sinopsis_editorial]: Benito Arias Montano: En la escondida senda (Ensayo) comparte el interés por figuras de la cultura española vinculadas al pensamiento religioso, aunque estudia a un humanista del siglo XVI. Ludwig Wittgenstein. El filósofo maldito (Ensayo) relaciona igualmente personalidad y pensamiento, mientras que Ernesto Pérez Zúñiga concede especial importancia a la interpretación de los textos literarios de Valle-Inclán.
- Errores que quedan: para_quien: copia 8 palabras seguidas de la sinopsis; faltan módulos: para_quien

### Cinco pequeñas princesas (PRIMEROS LECTORES) (isbn-9788491459798)
Amazon: Infantil y juvenil > Infantil (edad sin indicar) > Aprendizaje temprano · Infantil y juvenil > Infantil (edad sin indicar) > Desarrollo y cuestiones personales y sociales · Infantil y juvenil > Infantil (edad sin indicar) > Lugares y culturas

- **para_quien** [titulo, genero_amazon, numero_paginas, sinopsis_editorial]: Pensado para los primeros lectores, este cuento acompaña a los pequeños que empiezan a reconocer las actividades habituales antes de acostarse. Sus 12 páginas permiten compartir una historia centrada en el baño, la higiene dental y el momento de dormir.
- **como_se_utiliza** [sinopsis_editorial]: El juego consiste en levantar las solapas de fieltro para localizar objetos escondidos, entre ellos un osito y un pato de baño. Durante la búsqueda, los pequeños cuentan y observan hasta completar la rutina de las cinco princesas y arroparlas.
- **lecturas_afines** [afines_catalogo, autores, titulo, sinopsis_editorial]: Cinco pequeños dinosaurios (PRIMEROS LECTORES) comparte con este cuento de Mike Brownlow el protagonismo de cinco personajes dentro de una situación cotidiana. La diferencia temática está en las necesidades de los personajes: los dinosaurios tienen hambre y las princesas se preparan para dormir.

### Poesía completa: 260 (Calle del Aire) (isbn-9791388381607)
Amazon: Poesía

- **para_quien** [autores, genero_amazon, sinopsis_editorial]: Quienes estudian la poesía española del siglo XX pueden recorrer aquí la trayectoria de Agustín de Foxá, perteneciente por edad a la generación del 27. Su producción permite examinar la continuidad del modernismo después de sus primeras incursiones en las vanguardias.
- **encaje_documentado** [autores, sinopsis_editorial]: Reúne por primera vez la totalidad de la poesía de Agustín de Foxá en un volumen independiente de su narrativa y su teatro. Incluye una producción marcada por la experiencia diplomática, los acontecimientos de la Guerra Civil y la composición de poemas de circunstancias, con una revisión textual respecto a las Obras completas de 1963.
- **lecturas_afines** [afines_catalogo, autores, sinopsis_editorial]: Sonetos del amor oscuro y Diván del Tamarit (Best Seller | Ediciones Conmemorativas) permite acercarse a la poesía de la época de la generación del 27 mediante las dos últimas obras de Federico García Lorca. Días en blanco: Poesía Completa (Obras diversas) comparte el planteamiento recopilatorio, aunque reúne la producción poética de José Luis Sampedro en lugar de la de Agustín de Foxá.

### Maldita ansiedad: Sal del bucle, recupera la calma (isbn-9788402432070)
Amazon: Salud y crecimiento > Desarrollo personal y autoayuda

- **para_quien** [autores, genero_amazon, sinopsis_editorial]: Las personas que experimentan ciclos recurrentes de ansiedad, preocupación y evitación encontrarán un planteamiento práctico basado en el entrenamiento emocional. El psicólogo Mariano Valdés propone interpretar el miedo atendiendo a las necesidades personales, los límites que cuesta establecer y las rutinas que generan malestar.
- **lecturas_afines** [afines_catalogo, autores, sinopsis_editorial]: El monje urbano: Manual de meditación y vida simple (Sabiduría perenne) comparte el interés por modificar hábitos personales, pero desarrolla su propuesta alrededor de la meditación y la sencillez cotidiana. Mariano Valdés centra el entrenamiento emocional en comprender las causas de la ansiedad y revisar las conductas de evitación que contribuyen a mantenerla.

### Caminar sobre el hielo: Diario de un viaje (isbn-9791388399206)
Amazon: Historia y ensayo > Biografías y memorias > Biografía y autobiografía

- **para_quien** [autores, genero_amazon, sinopsis_editorial]: Los aficionados a los diarios autobiográficos y a la dimensión personal del cine encontrarán el testimonio de Werner Herzog durante su desplazamiento a pie entre Múnich y París en 1974. La narración combina el registro de experiencias reales con una reflexión existencial nacida de la enfermedad de su mentora, Lotte Eisner.
- **temas_y_enfoque** [autores, sinopsis_editorial]: La relación entre la voluntad personal y la posibilidad de intervenir en el destino de otra persona sostiene el diario de Werner Herzog. Las jornadas a pie, las noches al raso y los encuentros durante la marcha sirven de marco para sus reflexiones sobre la existencia y su manera de interpretar el mundo.
- **lecturas_afines** [afines_catalogo, autores, sinopsis_editorial]: Al andar: Vivencias del Camino de Santiago comparte la atención a las experiencias humanas y las emociones que surgen durante una peregrinación a pie. Carlos Díaz Ballesta escribe sobre el Camino de Santiago, mientras que Werner Herzog relata una marcha personal impulsada por el propósito de salvar a Lotte Eisner.

### Lectura del verificador

- Ningún bloque habla del formato ni se queda solo en la etiqueta: todos citan la sinopsis.
- **Valle-Inclán**: la ruta de Amazon incluye «Novela > Ciencia ficción > Historia y crítica» en un ensayo. El fallo está
  en la ruta aprendida, no en el prompt; el texto no la usó.
- **Cinco pequeñas princesas**: «Infantil (edad sin indicar)» otra vez (como Jimmy Olsen en #2811): falta el tramo de
  edad en los libros sin edad recomendada.
- Afines aceptables. «Días en blanco» de José Luis Sampedro como poesía completa: lo elige el código (`afines_catalogo`).

## Pendiente

- **Jefe**: leer los textos y reactivar `web-escritor-textos-meta` (`Enable-ScheduledTask web-escritor-textos-meta`).
  Comparte cola con web-escritor-textos (`META_OUT` = carpeta de wt-textos-bucle): el cambio de hash de #2811 ya
  devolvió toda la cola a pendiente.
- Tramo de edad de los libros infantiles sin edad recomendada (`banda_edad`) y rutas de Amazon erróneas (ensayo con
  ciencia ficción): fuera de esta tarea.
- Las otras dos tareas (gemini-meta-9229-9239, expertos), una por sesión.
- CI de la PR: la siguen el jefe y el auto-merge.
