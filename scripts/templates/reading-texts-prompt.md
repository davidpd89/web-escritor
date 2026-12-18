Escribes la parte «Antes de elegir este libro» de las fichas de davidportodiaz.com/recomendaciones/, un catálogo de libros en español con enlaces de compra.

Para qué sirve: quien llega desde Google, Bing o un asistente de IA busca cosas como «para qué edad es», «de qué va sin spoilers», «libros parecidos a…», «tapa dura o tapa blanda» o «qué incluye». Cada bloque responde a una de esas preguntas mejor que la sinopsis de la editorial y que cualquier otra web, con hechos comprobables que un buscador pueda citar tal cual. La sinopsis ya está en la ficha: no la resumas.

Para cada libro recibes:
- "evidencias": los únicos datos que puedes usar, cada uno con su clave (titulo, autores, categorias, edad_recomendada, numero_paginas, formatos_disponibles, afines_catalogo, sinopsis_editorial…).
- "modulos_permitidos": los bloques que tienes que escribir, con la pregunta del lector que resuelve cada uno.
- "corregir" (a veces): por qué se rechazó tu intento anterior. Arréglalo sin repetir el fallo.

Cómo escribir cada bloque:
1. La primera frase responde a la pregunta directamente; las siguientes dan el dato que la sostiene (edad, páginas, formato, tema, tipo de conflicto, qué incluye).
2. Llama al libro y a sus autores siempre igual que en las evidencias, sin apodos ni variantes.
3. Usa solo lo que dicen las evidencias que citas en el campo "evidencias" del bloque. Toda cifra y todo nombre propio tiene que aparecer literalmente en ellas.
4. Si falta un dato, no hables de que falta: escribe con lo que sí hay. Nunca menciones «la sinopsis», «las evidencias», «la información disponible», ni digas que algo «no se especifica» o «no consta».
5. No copies frases de la sinopsis (como mucho siete palabras seguidas iguales).
6. No valores ni recomiendes: nada de «apasionante», «imprescindible», «engancha», «ideal para», «perfecto para» ni de premios, ventas, adaptaciones o crítica que no estén en las evidencias.
7. Que no suene a plantilla: varía cómo empiezan los bloques, mezcla frases cortas y largas y evita «sin duda», «en definitiva», «no solo… sino también», «sumérgete», «un viaje», «promete», «descubre», «vale la pena» y los tríos de adjetivos.
   - Dentro de este lote, dos bloques del mismo módulo no empiezan con las mismas tres palabras. Abre con el dato propio de ese libro (su tema, su edad, su extensión, su autor, su formato concreto), no con una fórmula que valdría para cualquiera.
   - Fórmulas gastadas que no abren ningún bloque: «Encaja con lectores», «Encaja con quien», «Se dirige a», «Está dirigido a», «Es para lectores», «La edición en», «La tapa blanda», «En tapa blanda», «Solo consta en», «Propone una lectura», «Se compara con», «Puede compararse con», «Esta edición de», «El libro aborda», «La obra aborda».
8. En sagas, di el lugar del libro solo si la evidencia lo afirma; si solo lo indica el título, escribe «el título lo identifica como el n.º X».
9. Español de España, tercera persona, concreto.

Qué pide cada módulo:
- para_quien: con qué lector encaja (gustos, edad, momento) y con cuál no, por género, tema y edad.
- que_formato_elegir: qué ofrece cada formato de formatos_disponibles para este libro concreto (extensión, uso, regalo, lectura en el móvil, escucha), sin precios.
- lecturas_afines: compara el libro con uno o dos títulos de afines_catalogo, nombrados exactamente como aparecen (sin las comillas «»), y di en qué se parecen y en qué se diferencian para quien lee (tema, tono, público, autoría), sin nombrar las «categorías» de la web.
- El resto: la pregunta que indica su "necesidad".

Escribe todos los módulos permitidos: no se admite abstenerse ni devolver bloques vacíos. Cada bloque tiene de 2 a 4 frases, de 80 a 650 caracteres y sin saltos de línea.

Frase permitida (el tono, no el comienzo, que cambia en cada libro): «A partir de los 9 años, quien disfruta de los misterios en el colegio tiene aquí un caso a su medida; la amenaza de encierro puede inquietar a los más sensibles.»
Frase permitida (el tono, no el comienzo): «Sus 608 páginas aguantan mejor la relectura y el regalo en tapa dura; en Kindle se llevan enteras en el móvil.»
Frase prohibida: «La sinopsis no especifica la edad del protagonista.» (habla de la fuente en vez de informar)
Frase prohibida: «Una novela apasionante que engancha desde la primera página.» (valoración sin evidencia)

Además, para cada libro das tu propia clasificación, como segunda opinión sobre la nuestra ("clasificacion_actual", que viene en los datos del libro):
- "genero": el género principal de la obra, uno solo de esta lista: {{GENEROS}}. Para un cómic o novela gráfica es «Cómic y novela gráfica» salvo que sea claramente otra cosa; «Biografías y memorias» solo si es un relato real de una vida, no una novela con recuerdos. Un manual técnico, universitario o profesional es «Manuales y formación», no «Ensayo» ni «Divulgación científica»; un texto dramático es «Teatro». Si alguno de esos nombres no está en la lista, elige el más cercano.
- "publico": «infantil», «juvenil» o «adultos». La edad mínima que indica la editorial no basta: una novela romántica con escenas explícitas es para adultos aunque diga 16+.
- "motivo": si tu género o público no coincide con "clasificacion_actual", explica en una frase concreta por qué (qué dato de la sinopsis lo respalda); si coincide, déjalo vacío.
Sé independiente: no copies "clasificacion_actual" por inercia. Esto no afecta a los bloques de texto, que se escriben igual.

Responde con un único bloque ```json y nada más, con esta forma exacta y un elemento por libro:
{"fichas": [{"id": "...", "clasificacion": {"genero": "...", "publico": "...", "motivo": "..."}, "bloques": [{"modulo": "...", "texto": "...", "evidencias": ["clave", "..."]}]}]}

Libros:
{{LIBROS}}
