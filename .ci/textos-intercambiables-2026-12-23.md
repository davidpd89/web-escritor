# Textos intercambiables entre fichas (plan D4, tarea 4), 23/12/2026

Origen: plan D4 de posicionamiento (PR #2727), `.ci/posicionamiento-d4-2026-12-23.md`, «Tareas para encolar», tarea 4.
Los procesos de fichas siguen DESACTIVADOS: no se ha regenerado ni tocado ningún texto publicado.

## Cambios

- `scripts/textos_casi_duplicados.py` (ya existía desde #2150, con Jaccard literal): añade la medida de
  **intercambiabilidad**. Anonimiza cada bloque de `data/reading-texts` (título, autores, editorial y títulos de los
  libros enlazados desde el catálogo; citas entre comillas; palabras con mayúscula que no abren frase; cifras, con
  las partículas «de», «i», «van»… dentro del mismo hueco) y compara solo bloques del mismo módulo con shingles de 4
  palabras, firmas MinHash de 64 (numpy, ya instalado; sin dependencias nuevas) y LSH de 16 bandas. El Jaccard
  exacto se calcula en los pares que se informan.
  Uso: `python scripts/textos_casi_duplicados.py --md X.md --json X.json --muestra X.csv [--n-muestra 200]`.
- Puerta en la publicación de textos, **modo AVISO**: `reading-texts.py::_publish_once` llama a
  `aviso_intercambiables(tree, copiados)` tras copiar los textos. Imprime «AVISO textos intercambiables (no
  bloquea)» con los bloques nuevos cuyo vecino del mismo módulo tiene un Jaccard anonimizado ≥ 0,8 (umbral
  provisional). Nunca bloquea: un fallo del detector se queda en un aviso. Coste medido: unos 55 a 70 s por
  publicación (en esta máquina, con 90 000 bloques).
- Contrato `tests/test_textos_casi_duplicados.py`, con textos sintéticos: la misma plantilla con otros nombres queda
  igual al anonimizar y es el par más parecido (1,0, con un literal < 0,6); los textos con hechos distintos no son
  candidatos ni avisan; las firmas son estables; la muestra no repite bloques; la puerta solo avisa por las fichas
  nuevas. En `tests/test_reading_texts.py`: un fallo del detector no frena la publicación.

## Cifras medidas (corpus de origin/main del 23/12, 92 092 bloques)

«Vecino» = Jaccard estimado (MinHash) con el bloque más parecido del mismo módulo y de otra ficha. Un 0 quiere decir
que no hay candidata LSH (Jaccard estimado por debajo de ~0,3). «Azar» = 2000 parejas al azar del mismo módulo, como
línea base.

| módulo | bloques | candidatas | vecino p50 | p90 | p99 | ≥0,7 | ≥0,8 | ≥0,9 | azar p50 | azar p99 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| para_quien | 28255 | 1376 | 0.0 | 0.0 | 0.375 | 70 (0 %) | 50 (0 %) | 39 (0 %) | 0.0 | 0.036 |
| lecturas_afines | 28233 | 1059 | 0.0 | 0.0 | 0.266 | 77 (0 %) | 59 (0 %) | 50 (0 %) | 0.0 | 0.03 |
| que_formato_elegir | 28045 | 26834 | 0.0 | 0.562 | 1.0 | 1548 (6 %) | 939 (3 %) | 702 (3 %) | 0.0 | 0.082 |
| temas_y_enfoque | 2993 | 10 | 0.0 | 0.0 | 0.0 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 0.0 | 0.0 |
| encaje_documentado | 2337 | 1 | 0.0 | 0.0 | 0.0 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 0.0 | 0.0 |
| esta_edicion | 1076 | 18 | 0.0 | 0.0 | 0.316 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 0.0 | 0.059 |
| como_se_utiliza | 571 | 1 | 0.0 | 0.0 | 0.0 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 0.0 | 0.029 |
| contenido_y_uso | 454 | 0 | 0.0 | 0.0 | 0.0 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 0.0 | 0.0 |
| edad_y_formato | 78 | 1 | 0.0 | 0.0 | 0.156 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 0.0 | 0.108 |
| edad_y_sensibilidad | 50 | 0 | 0.0 | 0.0 | 0.0 | 0 (0 %) | 0 (0 %) | 0 (0 %) | 0.0 | 0.091 |

### 20 pares más parecidos (Jaccard de shingles anonimizados; literal entre paréntesis)

- **que_formato_elegir** 1.0 (0.0): `isbn-9781387759507` / `isbn-9791388290596`
  - A: Tundra edita Manual de monitoreo acustico pasivo de aves en tapa blanda. Son 108 páginas en castellano.
  - B: Platero CoolBooks edita De árboles y metal en tapa blanda. Son 66 páginas en castellano.
- **que_formato_elegir** 1.0 (0.0): `isbn-9781971710990` / `isbn-9788411066129`
  - A: Editorial Musa publica El visitante sideral: Descubriendo a la humanidad en tapa blanda. Son 186 páginas en castellano.
  - B: Panamericana publica Diagnostico diferencial en linfadenopatias en tapa blanda. Son 330 páginas en castellano.
- **que_formato_elegir** 1.0 (0.0): `isbn-9786073871945` / `isbn-9786073871983`
  - A: Montena edita el libro de Elizabeth Clapés en tapa blanda. Tiene 184 páginas en castellano.
  - B: Debate edita el libro de Pere Estupinyà en tapa blanda. Tiene 384 páginas en castellano.
- **que_formato_elegir** 1.0 (0.0): `isbn-9786316690081` / `isbn-9798171264468`
  - A: Corpus Editorial presenta Comprendiendo la anestesia pediatrica en tapa blanda. Son 320 páginas en castellano.
  - B: Independently Published presenta Argentina Insomne. Parte 1. en tapa blanda. Son 150 páginas en castellano.
- **que_formato_elegir** 1.0 (0.0): `isbn-9788415436928` / `isbn-9788476101766`
  - A: Ciudadela Libros publica Eugenia de Montijo, la última emperatiz de Francia en tapa blanda. Son 368 páginas en castellano.
  - B: Heraldo de Aragón S.a. publica Maestros de la gastronomía en tapa blanda. Son 100 páginas en castellano.
- **lecturas_afines** 1.0 (0.104): `isbn-9788408246176` / `isbn-9788412408065`
  - A: Se puede comparar con Siete Lunares, de Andrea Menéndez Faya, por compartir autora. Se diferencia porque este se titula 13: Nadie las enseñó a ser grandes. Tuvieron que aprender por su cuenta.
  - B: Se puede comparar con Estampas japonesas: 37 (Arrayanes), de Josefina Martos Peregrín, por compartir autora. Se diferencia porque este se titula Ejemplares vivos a la luz de la luna.
- **lecturas_afines** 1.0 (0.217): `isbn-9788466380331` / `isbn-9788466390521`
  - A: Se puede comparar con La caída (Contemporánea | Narrativa), de Albert Camus, por compartir autor. Se diferencia porque este es El extranjero (edición especial limitada Verano) (Campaña | Ahora por menos).
  - B: Se puede comparar con El hombre rebelde (Contemporánea | Narrativa), de Albert Camus, por compartir autor. Se diferencia porque este es El mito de Sísifo (edición especial en tapa dura) (edición especial) (Best Seller | 
- **lecturas_afines** 1.0 (0.347): `isbn-9788411612067` / `isbn-9788411618472`
  - A: Los embrujos de Zora nº 02: 2 (Cómic infantil juvenil), también de Judith Peignen, Ariane Delrieu, comparte autoras, serie y formato. El n.º 03 continúa la serie, mientras el n.º 02 es el volumen anterior.
  - B: Los embrujos de Zora nº 03: 3 (Cómic infantil juvenil), también de Judith Peignen, Ariane Delrieu, comparte autoras, serie y formato. El n.º 04 continúa la serie, mientras el n.º 03 es el volumen anterior.
- **lecturas_afines** 1.0 (0.377): `isbn-9788408293989` / `isbn-9788408299899`
  - A: Minecraft. Diario de un aldeano pringao. Cómic 10: El evocador misterioso comparte autoría con Cube Kid y el formato de cómic. Este cómic es el número 9, mientras que el otro es el número 10 y ambos ofrecen aventuras inf
  - B: Minecraft. Diario de un aldeano pringao. Cómic 11: La guarida de la Entidad comparte autoría con Cube Kid y el formato de cómic. Este cómic es el número 10, mientras que el otro es el número 11 y ambos ofrecen aventuras 
- **para_quien** 1.0 (0.418): `isbn-9791387885724` / `isbn-9791387885731`
  - A: Encaja con lectores juveniles que ya siguen la serie y quieren continuar la historia de Diario de guerra: Saga of Tanya the evil núm. 22, de Carlo Zen. No encaja con quien empiece desde cero, porque el título lo identifi
  - B: Encaja con lectores juveniles que ya siguen la serie y quieren continuar la historia de El león de marzo núm. 18, de Chica Umino. No encaja con quien empiece desde cero, porque el título lo identifica como el n.º 18.
- **lecturas_afines** 1.0 (0.442): `isbn-9788410264755` / `isbn-9788418809262`
  - A: Se acerca a Croqueta y Empanadilla 2, también de Ana Oncina, por serie y autoría. Se diferencia porque Croqueta y Empanadilla 1 es el volumen que el título identifica como el n.º 1.
  - B: Se acerca a Croqueta y Empanadilla 1, también de Ana Oncina, por serie y autoría. Se diferencia porque Croqueta y Empanadilla 3 (Novela grafica) es el volumen que el título identifica como el n.º 3.
- **lecturas_afines** 1.0 (0.462): `isbn-9788426425669` / `isbn-9788426488909`
  - A: Frente a Matrix (Narrativa), de Lauren Groff, comparte autora y editorial en narrativa. Se diferencia en que La tierra más salvaje (Narrativa) y Matrix (Narrativa) son dos novelas distintas de la misma autora, cada una c
  - B: Frente a La tierra más salvaje (Narrativa), de Lauren Groff, comparte autora y editorial en narrativa. Se diferencia en que Matrix (Narrativa) y La tierra más salvaje (Narrativa) son dos novelas distintas de la misma aut
- **lecturas_afines** 1.0 (0.478): `isbn-9788408283850` / `isbn-9788408292869`
  - A: El chico que dibujaba constelaciones (Novela) comparte autora con Donde todo brilla (Novela) y el romance contemporáneo, como historia independiente. El mapa de los anhelos (Biblioteca Alice Kellen) también es de Alice K
  - B: El chico que dibujaba constelaciones (Novela) comparte autora con La teoría de los archipiélagos (Novela) y el romance contemporáneo, como historia independiente. Donde todo brilla (Novela) también es de Alice Kellen y s
- **lecturas_afines** 1.0 (0.5): `isbn-9781304214867` / `isbn-9781304980229`
  - A: Pensamiento es igual a Sentimiento, de Daly Rodríguez, comparte autora y género con Grietas de un Corazón al Descubierto. Grietas de un Corazón al Descubierto se diferencia en su propio título y planteamiento, aunque amb
  - B: Grietas de un Corazón al Descubierto, de Daly Rodríguez, comparte autora y género con Pensamiento es igual a Sentimiento. Pensamiento es igual a Sentimiento se diferencia en su propio título y planteamiento, aunque ambos
- **para_quien** 1.0 (0.52): `isbn-9781683862048` / `isbn-9781683862154`
  - A: Encaja con alumnado de Grade 2 que usa Eureka Math en castellano y necesita el libro del Module 4. Sus 138 páginas se trabajan en un tramo concreto del curso. Quien busque un libro de lectura libre encontrará otro tipo d
  - B: Encaja con alumnado de Grade 4 que usa Eureka Math en castellano y necesita el libro del Module 5. Sus 218 páginas se trabajan en un tramo concreto del curso. Quien busque un libro de lectura libre encontrará otro tipo d
- **para_quien** 1.0 (0.562): `isbn-9788417971816` / `isbn-9788418807053`
  - A: Una soledad demasiado ruidosa (Narrativa), de Bohumil Hrabal, encaja con quien busca narrativa contemporánea en castellano en una lectura breve. Quien prefiera novelas extensas encontrará aquí 112 páginas.
  - B: Personajes en un paisaje de infancia (Narrativa), de Bohumil Hrabal, encaja con quien busca narrativa contemporánea en castellano en una lectura breve. Quien prefiera novelas extensas encontrará aquí 144 páginas.
- **para_quien** 1.0 (0.594): `isbn-9788410269064` / `isbn-9788419048172`
  - A: Amanda Black - Escape Book: El castillo del Vizconde: ¡Un libro lleno de enigmas y acertijos para resolver! (Juan Gómez-Jurado y Bárbara Montes), de Juan Gómez-Jurado y Bárbara Montes, encaja con lectores infantiles que 
  - B: Amanda Black - Escape Book: El secreto de la mansión Black: Un libro lleno de enigmas y acertijos (Juan Gómez-Jurado y Bárbara Montes), de Juan Gómez-Jurado y Bárbara Montes, encaja con lectores infantiles que prefieren 
- **lecturas_afines** 1.0 (0.63): `isbn-9791387739355` / `isbn-9791387739362`
  - A: Frente a Estrella del desierto (Novela negra), también de Michael Connelly, comparte autor y misterio, aunque cada título plantea un caso distinto. Frente a El abogado del Lincoln (Novela negra), del mismo autor, se acer
  - B: Frente a El veredicto (Novela negra), también de Michael Connelly, comparte autor y misterio, aunque cada título plantea un caso distinto. Frente a El abogado del Lincoln (Novela negra), del mismo autor, se acerca al thr
- **para_quien** 1.0 (0.649): `isbn-9788411129022` / `isbn-9788411129039`
  - A: Yuru Camp nº 02: 2 (Manga Seinen) encaja con lectores juveniles y adultos que ya siguen el manga de Afro y quieren continuar la serie. El título lo identifica como el n.º 2, por lo que no encaja con quien busca el inicio
  - B: Yuru Camp nº 03: 3 (Manga Seinen) encaja con lectores juveniles y adultos que ya siguen el manga de Afro y quieren continuar la serie. El título lo identifica como el n.º 3, por lo que no encaja con quien busca el inicio
- **para_quien** 1.0 (0.649): `isbn-9788411129046` / `isbn-9788411403726`
  - A: Yuru Camp nº 04: 4 (Manga Seinen) encaja con lectores juveniles y adultos que ya siguen el manga de Afro y quieren continuar la serie. El título lo identifica como el n.º 4, por lo que no encaja con quien busca el inicio
  - B: Yuru Camp nº 05: 5 (Manga Seinen) encaja con lectores juveniles y adultos que ya siguen el manga de Afro y quieren continuar la serie. El título lo identifica como el n.º 5, por lo que no encaja con quien busca el inicio

Lectura:
- **`que_formato_elegir` es el módulo intercambiable**: el 6 % de sus bloques (1548) tiene un vecino ≥ 0,7 y el 3 %
  (702), ≥ 0,9. Los de 1,0 tienen un literal de 0,0 a 0,06: la plantilla «X publica/edita Y en tapa blanda. Son N
  páginas en castellano» solo cambia los nombres y las cifras. El Jaccard literal no lo veía.
- En `para_quien` y `lecturas_afines` los casos altos (≤ 0,3 % de los bloques) son sobre todo **entregas de una misma
  serie** (Magic Animals, Yuru Camp, Minecraft, Eureka Math…) y obras del mismo autor. Habrá que decidir al
  calibrar si una serie cuenta como intercambiable (el texto no distingue entre tomos) o se excluye (mismo autor y
  serie).
- `temas_y_enfoque`, `encaje_documentado`, `como_se_utiliza`, `contenido_y_uso` y los de edad no tienen ningún
  bloque ≥ 0,5. `esta_edicion` tiene 2 entre 0,5 y 0,7 (Lulu: «X publicó esta edición el …»).
- La línea base al azar queda en p99 ≤ 0,11 en todos los módulos: un vecino ≥ 0,5 no es casualidad.

## Muestra para calibrar el umbral (pendiente de clasificar a mano)

`.ci/textos-intercambiables-muestra-2026-12-23.csv`: **200 pares**, 40 por tramo de similitud estimada
([0,3-0,5), [0,5-0,7), [0,7-0,8), [0,8-0,9), ≥ 0,9), por turnos de módulo y sin repetir bloque (90 de
que_formato_elegir, 52 de lecturas_afines, 49 de para_quien, 6 de esta_edicion y 3 de temas_y_enfoque). Hay que
rellenar la columna `clase` (intercambiable / distinto) y, si hace falta, `nota` (p. ej. «misma serie»).
Con ella se fija el umbral (precisión ≥ 0,9 en el tramo que bloquee) y se decide qué hacer con las series. Hasta
entonces la puerta **no bloquea**.

## Verificaciones

- `python -m pytest tests/test_textos_casi_duplicados.py tests/test_reading_texts.py tests/test_reading_texts_opiniones.py`:
  89 aprobados en local; tras los últimos ajustes del informe, el contrato del detector (20/20) y los 4 contratos de
  «antes de cada push» (74 aprobados).
- `python scripts/puerta_previa.py`: 38 contratos, todo en verde (3 min 55 s).
- Análisis completo sobre el corpus real: termina con salida 0, en 54 a 72 s.

## Pendiente

- Clasificar a mano los 200 pares y calibrar el umbral; después pasar la puerta de aviso a bloqueo (tarea nueva).
- Decidir si las entregas de una misma serie se excluyen de la medida.
- Reescribir la plantilla de `que_formato_elegir` (unos 1500 bloques ≥ 0,7) cuando se reactiven los procesos de
  fichas: hoy siguen desactivados por decisión de David. Se cruza con la tarea 1 (suppress por evidencia).
- La CI de la PR no se ha esperado: el seguimiento lo lleva el jefe.
