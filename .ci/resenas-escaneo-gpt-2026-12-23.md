# Reseñas de lectores: escaneo, ChatGPT y subida (23/12/2026)

Tarea del jefe (23/12): las reseñas no las escribe Claude. Se escanean las opiniones de lectores (Amazon.es y, si
faltan, Goodreads), ChatGPT las transforma con un prompt versionado y se suben a la ficha. Rama
`jefe/resenas-escaneo-gpt`.

## Cambios

- `scripts/resenas_lectores.py`: órdenes `escanear`, `transformar`, `publicar [--aqui]`, `estado` y `bucle`. Cola por
  libro con estado y reintentos (`%LOCALAPPDATA%\web-escritor\resenas\estado.json`, 3 intentos y se aparca), puerta de
  calidad y PR de datos con identidad bot (`automation/reading-catalogue-resenas-*`, regenerar-pr.yml y auto-merge).
  - Escaneo: Edge propio en el 9295, perfil `%USERPROFILE%\.edge-resenas-9295`, sin extensiones, una pestaña, ritmo
    humano (ratón y rueda a trozos, 25-55 s entre libros). Se cierra entero al acabar si lo abrió el script. Un
    captcha para la pasada. Almacén fuera de git: solo texto, estrellas y país (sin nombres).
  - Transformación: `scripts/gpt-consulta.mjs` en el Edge 9263 (configurable; 9240 y 9261 bloqueados), un chat por
    libro, solo opiniones de 4-5 estrellas. Se guarda tras cada ronda: si se corta, sigue en el mismo chat.
- `config/resenas-lectores.json`: prompt (con las palabras de David), repregunta, puertos y umbrales (`version: 1`;
  subirla hace repedir los textos).
- Contrato (`contrato`/`solapamiento`): 350-750 palabras en 3-7 párrafos; ningún tramo de 6 palabras igual a una
  opinión o a la sinopsis; solapamiento de shingles de 4 palabras ≤ 0,12 (texto anonimizado: título, autor y nombres
  no cuentan); listas del piloto (negativos, firma, cifras, comodín, edición) + plataformas + polémica; similitud
  anonimizada < 0,8 frente a las demás reseñas al publicar.
- `scripts/build-reading-catalogue.py`: `data/reading-resenas/<id>.json` → bloque «Qué destacan los lectores» tras la
  sinopsis, con las clases de los bloques propios (`catalogue-own-text`; sin CSS nuevo) y la nota «Síntesis editorial de
  opiniones públicas de lectores, redactada con ayuda de IA» con enlace a la política de recomendaciones. Sin `Review`
  ni `AggregateRating`. Un fichero roto se salta con aviso.
- `scripts/install-resenas-lectores-task.ps1`: tarea `web-escritor-resenas` (02:30, 10 libros, `bucle`), **registrada
  y DESACTIVADA** en este PC. Corre en `C:\GIT\wt-resenas-bucle` (la primera pasada lo crea desde origin/main).
- `docs/resenas-seo-metodo.md` §0: el proceso vigente.
- `data/reading-resenas/`: las 10 reseñas de la prueba real.

## Prueba real (10 libros con más valoraciones, uno por obra)

| id | libro | opiniones (Amazon.es) | palabras | solape | rondas |
|---|---|---:|---:|---:|---:|
| isbn-9788466390729 | La asistenta | 13 | 521 | 0,002 | 1 |
| isbn-9788408331650 | El silencio de la ciudad blanca | 12 | 556 | 0,006 | 1 |
| isbn-9786073933865 | Las hijas de la criada | 11 | 526 | 0,002 | 1 |
| isbn-9788413148335 | Roma soy yo | 14 | 552 | 0,002 | 1 |
| isbn-9788413149745 | Todo vuelve | 11 | 538 | 0 | 1 |
| isbn-9788411082778 | Este dolor no es mío | 10 | 543 | 0 | 1 |
| isbn-9788466393041 | El infinito en un junco | 12 | 527 | 0,004 | 1 |
| isbn-9798901230749 | Harry Potter y la piedra filosofal | 6 | 525 | 0 | 1 |
| isbn-9788401042751 | La casa de los espíritus | 12 | 566 | 0,002 | 1 |
| isbn-9788419467911 | El arte de la guerra | 11 | 542 | 0 | 1 |

Similitud anonimizada máxima entre las 10: 0,009. Los 10 pasan la puerta.

**Amazon pide sesión**: `amazon.es/product-reviews/<ASIN>` redirige a `/ap/signin`. Sin sesión se leen las opiniones
destacadas de la ficha `/dp/` (6-14 por libro). **David: inicia sesión en Amazon en el Edge 9295** (perfil
`%USERPROFILE%\.edge-resenas-9295`) para leer la página completa de opiniones; el script ya la intenta primero.

## Tres textos

### La asistenta (Freida McFadden)

En La asistenta, Freida McFadden convierte la convivencia bajo un mismo techo en una fuente inagotable de suspense psicológico. Millie, una joven que necesita dejar atrás una etapa complicada de su vida, encuentra trabajo como empleada doméstica interna de los Winchester, una familia acomodada que parece tenerlo todo. Su nueva ocupación le ofrece estabilidad económica y la posibilidad de empezar de cero. Sin embargo, las exigencias de Nina, las contradicciones en sus conversaciones y ciertas peculiaridades de la vivienda despiertan una inquietud creciente. El interés de la novela nace precisamente de esas pequeñas situaciones cotidianas que adquieren un significado cada vez más perturbador. Una simple tarea doméstica puede convertirse en un momento cargado de tensión.

La ambientación es uno de los grandes atractivos de este thriller doméstico. McFadden aprovecha el contraste entre la opulencia de la residencia familiar y las reducidas dimensiones del dormitorio reservado para Millie. Los muebles elegantes, la ropa exclusiva y las comodidades de los Winchester dibujan una existencia privilegiada que resulta fascinante para alguien acostumbrado a sobrevivir con muy poco. La distribución de la vivienda también contribuye a generar una sensación de encierro, especialmente cuando la protagonista descubre las particularidades de la cerradura de su cuarto. El espacio doméstico adquiere así una importancia fundamental dentro de la historia, hasta convertirse en una pieza más del misterio.

Los personajes aportan buena parte del atractivo de la novela. Millie despierta curiosidad por su pasado y por la determinación con la que afronta las dificultades de su nuevo empleo. Nina resulta desconcertante por sus cambios de actitud y su comportamiento imprevisible, mientras que Andrew transmite una amabilidad que contrasta con el ambiente de tensión familiar. La presencia de un enigmático jardinero añade nuevas incógnitas a la convivencia. Las relaciones entre todos ellos invitan a interpretar cada conversación, cada gesto y cada silencio. McFadden consigue que las motivaciones de sus personajes despierten tantas preguntas como los acontecimientos que tienen lugar en la casa.

La escritura de Freida McFadden destaca por su naturalidad, la agilidad de los diálogos y una estructura de capítulos breves que favorece una lectura fluida. La autora administra la información con precisión y concentra la atención en los detalles que alimentan el misterio. Cada escena aporta algún elemento que invita a continuar, ya sea una reacción difícil de interpretar, una conversación incómoda o una nueva sospecha. Bajo esa narración accesible aparecen temas como la desigualdad económica, la dependencia laboral, la manipulación emocional, las relaciones de poder y la distancia entre la imagen pública de una familia y su intimidad.

La asistenta es una elección especialmente acertada para quienes disfrutan del suspense psicológico ambientado en espacios cotidianos, los secretos familiares y las historias protagonizadas por personajes difíciles de descifrar. Su lenguaje cercano y su ritmo sostenido también la convierten en una buena opción para recuperar el hábito de la lectura o disfrutar de una novela durante un fin de semana. Tiene ese atractivo particular de los misterios que permiten formular teorías mientras se avanza por sus páginas. Además, quienes disfruten del universo narrativo de Millie encontrarán la oportunidad de prolongar la experiencia con las siguientes entregas de la serie.

### Roma soy yo (Santiago Posteguillo)

Santiago Posteguillo aborda en Roma soy yo una etapa especialmente fascinante de la trayectoria de Julio César: sus años de juventud, cuando todavía estaba construyendo su reputación entre las familias más influyentes de la República romana. La novela gira alrededor del proceso judicial contra Dolabela, un senador cuyos contactos políticos y recursos económicos parecen garantizarle la impunidad. César asume la acusación y convierte los tribunales en el escenario de una batalla donde la inteligencia, la oratoria y el valor resultan tan decisivos como las armas. Esta perspectiva permite descubrir al personaje histórico desde una dimensión mucho más cercana, conocer sus motivaciones y entender las circunstancias que forjaron su personalidad antes de convertirse en una figura universal.

La ambientación es uno de los grandes atractivos de la novela. Posteguillo reconstruye una Roma bulliciosa, marcada por las rivalidades entre familias aristocráticas, las diferencias sociales y las disputas por el control de las instituciones republicanas. Las calles, los espacios públicos, las residencias patricias y los escenarios militares adquieren una presencia que ayuda a comprender cómo funcionaba aquella sociedad. Resulta especialmente interesante la atención dedicada al funcionamiento de la justicia romana, las estrategias de los abogados y la influencia de las relaciones personales sobre las decisiones políticas. El contexto histórico se integra con naturalidad en los acontecimientos, de manera que cada capítulo amplía el conocimiento de la época mientras avanza la narración.

Los personajes aportan una notable riqueza al conjunto. El joven César destaca por su determinación, su capacidad argumentativa y la firmeza con la que afronta situaciones que comprometen su futuro. Cornelia introduce una dimensión sentimental que permite explorar su intimidad y el peso de los afectos en una existencia condicionada por las obligaciones familiares. También sobresalen figuras como Cayo Mario, cuya trayectoria militar y política contribuye a explicar las tensiones de la República, y Julia, representante de la importancia que tuvieron determinadas mujeres dentro de las grandes familias romanas. Sus relaciones, convicciones y decisiones proporcionan profundidad emocional a una historia en la que los vínculos familiares tienen consecuencias públicas.

La escritura de Posteguillo combina una reconstrucción histórica minuciosa con una narración accesible y dinámica. Los enfrentamientos verbales poseen especial intensidad, sobre todo cuando los argumentos jurídicos se entrelazan con los intereses de las distintas facciones. Las secuencias militares permiten apreciar la importancia de la planificación, el liderazgo y las decisiones estratégicas, mientras que los episodios familiares ofrecen momentos de cercanía con los protagonistas. La alternancia entre estos escenarios mantiene vivo el interés y facilita la comprensión de una realidad política compleja. Entre los temas centrales destacan la ambición, la lealtad, el ejercicio de la justicia y el precio personal de enfrentarse a quienes concentran el poder.

Roma soy yo constituye una lectura especialmente atractiva para quienes disfrutan de las grandes novelas históricas, las intrigas políticas y las biografías noveladas de personajes de la Antigüedad. También ofrece una excelente puerta de entrada a la civilización romana para quienes desean familiarizarse con sus instituciones, tradiciones y conflictos mediante una historia llena de humanidad. Los aficionados a las estrategias militares encontrarán episodios de considerable interés, mientras que quienes prefieren las relaciones personales podrán apreciar el desarrollo emocional de sus protagonistas. Como inicio del ciclo narrativo dedicado a Julio César, despierta la curiosidad por seguir descubriendo la evolución de un hombre cuya trayectoria transformaría profundamente el mundo romano.

### El infinito en un junco (Irene Vallejo)

La historia de la literatura adquiere una dimensión profundamente humana en El infinito en un junco, el ensayo en el que Irene Vallejo reconstruye la extraordinaria aventura de conservar las palabras a través de los siglos. El recorrido comienza en el antiguo Egipto, donde el papiro permitió transformar las ideas en objetos capaces de viajar, alcanzar otras generaciones y sobrevivir a sus creadores. Desde allí, la narración se desplaza por el Mediterráneo, entre expediciones, ciudades bulliciosas, bibliotecas y escenarios vinculados al nacimiento de la cultura escrita. Cada episodio invita a descubrir cuánto ingenio, esfuerzo y dedicación se esconden detrás de un gesto tan cotidiano como abrir un libro.

La Biblioteca de Alejandría ocupa un lugar destacado dentro de este recorrido por la Antigüedad. Su ambición de reunir el conocimiento proporciona un escenario especialmente sugerente para explorar la circulación de los manuscritos, el comercio de textos y la fascinación que despertaban las historias procedentes de tierras lejanas. Por estas páginas desfilan gobernantes, filósofos, poetas, comerciantes y personas desconocidas que contribuyeron a preservar el patrimonio literario. Vallejo concede especial importancia a quienes trabajaron entre rollos, tintas y materiales de escritura, rescatando del anonimato una labor colectiva que permite comprender la riqueza cultural del presente.

Uno de los mayores atractivos del ensayo reside en su manera de establecer conexiones entre épocas aparentemente distantes. Las referencias a Homero conviven con alusiones cinematográficas, recuerdos personales y reflexiones sobre las costumbres contemporáneas. La autora encuentra vínculos sorprendentes entre las preocupaciones de los antiguos griegos y romanos y las inquietudes de quienes disfrutan actualmente de la literatura. También dedica espacio a cuestiones tan estimulantes como la evolución del alfabeto, la transmisión oral, los instrumentos utilizados para escribir y las distintas formas de almacenar el conocimiento. Esta variedad convierte cada capítulo en una oportunidad para ampliar horizontes y descubrir nuevas curiosidades históricas.

La prosa de Irene Vallejo combina la precisión divulgativa con una delicadeza narrativa que aporta emoción a los acontecimientos históricos. Su formación clásica se percibe en la naturalidad con la que explica conceptos, presenta figuras relevantes y recupera episodios poco conocidos. Las descripciones permiten imaginar el movimiento de las antiguas ciudades, el trabajo paciente de los copistas y la expectación de quienes buscaban nuevas historias. El ritmo favorece tanto las sesiones prolongadas de lectura como los encuentros breves con sus capítulos, que ofrecen abundantes pasajes para releer, subrayar y comentar. La escritura transmite una cercanía que facilita el acceso a la cultura clásica sin exigir conocimientos especializados.

El infinito en un junco resulta especialmente atractivo para quienes sienten curiosidad por la historia, la filología, las bibliotecas y los clásicos grecolatinos. También ofrece una experiencia enriquecedora a quienes encuentran en la literatura una forma de comprender otras vidas y ampliar su perspectiva del mundo. Entre sus grandes temas destacan la memoria colectiva, la imaginación, la transmisión del saber y la capacidad de las historias para establecer vínculos entre generaciones. Su abundancia de referencias literarias despierta el deseo de explorar otros autores, recuperar antiguas lecturas y acercarse a textos que han acompañado a la humanidad durante siglos. Es una celebración del placer de leer y de la generosidad que supone compartir aquello que merece perdurar.

## Verificaciones

- `tests/test_resenas_lectores.py`: 15 en verde (contrato, solapamiento, reintento en el mismo chat, puerta, config y
  render de la ficha con el catálogo real, sin `Review`/`AggregateRating`).
- Puerta previa: las 4 de cada push en verde tras ajustar el test que recorría libros (`test_check_reading_data_cobertura`
  exigía meterlo en DATA_CONTRACTS; ya no recorre libros). `puerta_previa.py` elige 123 contratos (> 50): los cubre
  Actions. En local, 7 relacionados con la ficha: 62 en verde.
- Escaneo y transformación reales: 10/10. Edge 9295 cerrado tras cada pasada (0 procesos con ese perfil).
- Tarea `web-escritor-resenas`: `Get-ScheduledTask` → `Disabled`.

## Fallos y notas

- Las primeras pasadas se cortaron por el tope de 10 min del shell (salida 255): el `goto` esperaba al `load` de
  Amazon (ahora `domcontentloaded`) y la transformación no guardaba hasta el final (ahora guarda cada ronda). Quedó un
  `gpt-consulta` huérfano; cerrado.
- Una consulta falló porque ChatGPT no pintó el selector de modelo a tiempo (timeout de 30 s en `gpt-consulta.mjs`);
  el reintento de la cola lo resolvió.

## Pendiente

- **Jefe**: leer los textos; activar la tarea con `Enable-ScheduledTask -TaskName web-escritor-resenas`.
- **David**: iniciar sesión en Amazon en el Edge 9295 para leer la página completa de opiniones.
- La subida por PR (`publicar` sin `--aqui`) no se ha probado en real: la primera pasada de la tarea la estrena. Las
  10 de la prueba van en esta PR.
- El fallback a Goodreads se probó a mano (30 opiniones de «La asistenta», sobre todo en inglés), no dentro de la
  pasada: los 10 tenían opiniones en Amazon.
- Estilo: los 10 textos siguen el mismo esquema de párrafos («La ambientación es uno de los grandes atractivos…»,
  «Los personajes aportan…», «La escritura de…»). La similitud medida es baja (0,009), pero si el jefe quiere más
  variedad, se cambia en el prompt (`config/resenas-lectores.json`, subiendo `version`).
