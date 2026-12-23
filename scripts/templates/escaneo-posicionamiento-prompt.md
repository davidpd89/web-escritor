<!-- Prompt fijo del escaneo de posicionamiento (D1, versión 1). Lo usa scripts/escaneo_posicionamiento.py; si lo cambias, sube VERSION. -->

En esta consulta NO busques en internet ni uses lo que sepas: trabaja SOLO con las páginas numeradas de abajo, que son
webs reales sobre «{{NOMBRE}}» ({{TIPO}}) con su URL. Escribe en español de España un texto propio y descriptivo para su
ficha en un catálogo de libros.

Reglas del texto:
- De 2 a 4 frases y 850 caracteres como máximo. Nombra a «{{NOMBRE}}» en el texto.
- Solo hechos que estén en esas páginas: origen, trayectoria, obras con su año, géneros, premios, sellos o catálogo.
  Ninguna cifra, fecha, lugar, obra ni nombre propio que no aparezca en ellas. Si dos páginas se contradicen, omite ese dato.
- Redacción nueva: no copies frases ni repitas cinco palabras seguidas de ninguna página. Los títulos de obras van entre «».
- Sin juicios ni valoraciones (nada de «brillante», «imprescindible», «aclamado», «de referencia», «ideal para»), sin
  consensos («los lectores destacan», «la crítica coincide»), sin experiencia propia («nos ha parecido»), sin preguntas
  ni exclamaciones, como mucho un adverbio en «-mente» y sin que dos frases empiecen con la misma palabra.
- No hables de las páginas, las fuentes ni de lo que falta («según las fuentes», «no se detalla»): solo los hechos.
- Si las páginas no permiten identificar con seguridad a «{{NOMBRE}}» o no dan al menos dos hechos de dos webs distintas,
  devuelve "texto": "" y "evidencias": [].

Evidencias: una por cada hecho del texto, de 2 a 12, de al menos dos webs distintas. Cada una con
- "dato": el hecho en tus palabras (una línea corta),
- "url": la URL exacta de la página tal como aparece abajo,
- "cita": un trozo LITERAL de esa página, copiado tal cual, de 3 a 40 palabras, que contenga el hecho.

Devuelve solo esto, en un único bloque ```json:
{"slug": "{{SLUG}}", "texto": "...", "evidencias": [{"dato": "...", "url": "https://...", "cita": "..."}]}

Páginas:

{{PAGINAS}}
