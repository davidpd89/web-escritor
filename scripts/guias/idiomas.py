"""Aprender idiomas leyendo: Lingzio (New Learning Network, Awin 127997) y libros de Amazon. Web vista el 01/01/2027."""

LINGZIO = 'https://lingzio.com/'


def guia(b) -> dict:
    def ir(evento, texto, ruta=''):
        return b.boton(b.awin(127997, evento, LINGZIO + ruta), texto, evento)

    def libro(texto, busqueda, evento):
        return f'<li>{b.boton(b.amazon(busqueda), texto, evento, "g-enlace")}</li>'

    return {
        'slug': 'aprender-idiomas-leyendo',
        'miga': 'Aprender idiomas leyendo',
        'etiqueta': 'Guía para lectores',
        'titulo': 'Aprender idiomas leyendo: cómo hacerlo, qué libros y qué práctica',
        'h1': 'Aprender idiomas leyendo',
        'descripcion': ('Cómo elegir lecturas por nivel (A1 a C2), qué hacer con las palabras nuevas y cómo practicar la '
                        'conversación que los libros no dan. Inglés, francés, alemán, italiano y más.'),
        'frase': 'Los libros dan vocabulario y oído de la frase. Hablar hay que practicarlo aparte.',
        'retrato': ('idiomas/lingzio', 'Profesora ante una pizarra con los idiomas que enseña Lingzio'),
        'acciones': '<a class="solapa-boton" href="#metodo">El método</a><a class="solapa-boton pk-boton2" href="#practicar">Practicar</a>',
        'entradilla': ('Leer en otro idioma es la forma más agradable de aprenderlo, si el libro está a tu altura. Demasiado '
                       'difícil y se abandona en la página diez.'),
        'secciones': [
            ('nivel', 'Elegir el nivel', 'Qué leer según tu nivel', '''
<ul>
<li><strong>A1 y A2:</strong> lecturas graduadas y cuentos breves con audio.</li>
<li><strong>B1:</strong> novela juvenil o una que ya hayas leído en español.</li>
<li><strong>B2:</strong> novela actual de diálogo ágil.</li>
<li><strong>C1 y C2:</strong> lo que leerías en español.</li>
</ul>
<p>La prueba rápida: si en una página no conoces más de cinco palabras, puedes con el libro.</p>'''),
            ('metodo', 'El método', 'Cómo leer para aprender', '''
<ol>
<li>No busques cada palabra: solo las que se repiten o impiden entender.</li>
<li>Apunta frases enteras, no palabras sueltas.</li>
<li>Combina libro y audiolibro del mismo título para fijar la pronunciación.</li>
<li>Poco cada día: quince minutos ganan a tres horas el domingo.</li>
</ol>'''),
            ('libros', 'Libros', 'Por dónde empezar',
             '<ul>' + libro('Lecturas graduadas en inglés', 'graded readers inglés con audio', 'idiomas-libros-ingles')
             + libro('Lecturas graduadas en francés', 'lectures faciles français', 'idiomas-libros-frances')
             + libro('Lecturas graduadas en alemán', 'lektüre deutsch als fremdsprache', 'idiomas-libros-aleman')
             + libro('Libros bilingües', 'libros bilingües adultos', 'idiomas-libros-bilingues')
             + '</ul><p>En el catálogo también hay <a href="/recomendaciones/audiolibros/">audiolibros</a>.</p>'),
            ('practicar', 'Practicar', 'Lo que el libro no da: hablar',
             '<p>Lingzio es un curso en línea de inglés, español, alemán, francés, italiano y japonés, con niveles A1 a C2, '
             'práctica de conversación, tarjetas de repaso, nota de pronunciación, certificado al terminar cada nivel y exámenes '
             'de práctica (PET, DELE, DELF, Goethe o CELI). Se puede usar en español. Sus exámenes no son los oficiales y la web '
             'no publica el precio: lo verás al registrarte, y conviene mirarlo antes de pagar.</p>'
             f'<p>{ir("idiomas-practicar", "Ver cursos de Lingzio")} {ir("idiomas-ingles", "Curso de inglés", "english")}</p>'),
        ],
        'preguntas': [
            ('¿Se puede aprender un idioma solo leyendo?',
             'Leyendo se gana mucho vocabulario y comprensión, pero para hablar hace falta practicar en voz alta.'),
            ('¿Es mejor leer un libro que ya conozco?',
             'Para empezar, sí: al saber la historia, las palabras nuevas se entienden por el contexto.'),
            ('¿Libro en papel o electrónico?',
             'El electrónico deja consultar una palabra con un toque; el papel distrae menos. Vale el que te haga leer más.'),
        ],
        'relacionados': [
            ('/recursos/traductor-autonomo-clientes-directos/', '¿Quieres dedicarte a traducir?'),
            ('/recomendaciones/audiolibros/', 'Audiolibros'),
            ('/recomendaciones/', 'Catálogo de libros'),
            ('/recursos/regalos-para-lectores/', 'Regalos para lectores'),
        ],
    }
