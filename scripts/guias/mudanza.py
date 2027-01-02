"""Mudarse o irse de Erasmus con libros: Sinmaletas (Awin 18124). Sin su cupón. Web vista el 01/01/2027."""

SINMALETAS = 'https://www.sinmaletas.com/'


def guia(b) -> dict:
    def ir(evento, texto, ruta=''):
        return b.boton(b.awin(18124, evento, SINMALETAS + ruta), texto, evento)

    return {
        'slug': 'mudanza-erasmus-con-libros',
        'miga': 'Mudanza y Erasmus con libros',
        'etiqueta': 'Guía para estudiantes y mudanzas',
        'titulo': 'Cómo enviar libros y maletas: mudanza pequeña y Erasmus',
        'h1': 'Mudarte (o irte de Erasmus) con tus libros',
        'descripcion': ('Cómo embalar libros, cuánto cabe en una caja sin pasarte de peso y cómo enviar maletas y cajas puerta '
                        'a puerta para una mudanza pequeña o un Erasmus.'),
        'frase': 'Los libros son lo que más pesa de cualquier mudanza. Así no te rompen la espalda ni la maleta.',
        'retrato': ('mudanza/maletas', 'Viajera sentada junto a tres maletas apiladas'),
        'acciones': ir('mudanza-cabecera', 'Calcular un envío') + '<a class="solapa-boton pk-boton2" href="#embalar">Cómo embalar</a>',
        'entradilla': ('Veinte libros pesan como una maleta pequeña. Antes de facturarlos o cargarlos por el metro, echa cuentas.'),
        'secciones': [
            ('decidir', 'Qué llevar', 'Primero, decide qué viaja', '''
<ul>
<li><strong>Imprescindibles:</strong> manuales, los que estás leyendo y los que no podrías reponer.</li>
<li><strong>Sustituibles:</strong> lo que puedes leer en digital o sacar de una biblioteca del destino.</li>
<li><strong>Para casa:</strong> el resto. La mudanza no es buen momento para pasear la biblioteca entera.</li>
</ul>'''),
            ('embalar', 'Embalar', 'Cómo embalar libros', '''
<ol>
<li>Cajas pequeñas: una grande llena de libros se desfonda.</li>
<li>No pases de 15 a 20 kilos por caja.</li>
<li>De plano o de pie con el lomo abajo, nunca con el lomo hacia arriba.</li>
<li>Rellena los huecos y cierra el fondo con doble cinta.</li>
<li>Apunta en cada caja lo que lleva.</li>
</ol>'''),
            ('enviar', 'Enviar', 'Enviar maletas y cajas puerta a puerta',
             '<p>Sinmaletas, de Granollers, recoge maletas y cajas donde le digas y las entrega en destino, también en el '
             'extranjero. Tiene envío estándar, exprés y flexible, y guarda equipaje unos días si lo necesitas. El seguro básico '
             'es el del transporte por carretera: para algo valioso, mira la protección adicional y la lista de artículos '
             'restringidos antes de enviar.</p>'
             f'<p>{ir("mudanza-erasmus", "Envíos para Erasmus", "enviar-paquete-erasmus.html")} '
             f'{ir("mudanza-pequena", "Mini mudanzas", "minimudanzas-nacionales-internacionales.html")}</p>'),
            ('comparar', 'Antes de elegir', 'Compara antes de pagar', '''
<ul>
<li>El recargo por exceso de equipaje de tu aerolínea.</li>
<li>El precio puerta a puerta para el mismo peso.</li>
<li>Los plazos: si llegas antes que tus cajas, lleva lo urgente contigo.</li>
</ul>'''),
        ],
        'preguntas': [
            ('¿Cuántos libros caben en una caja?', 'En una caja pequeña, entre 15 y 25 novelas, que ya rondan los 10 a 15 kilos.'),
            ('¿Sale a cuenta enviar los libros en vez de facturarlos?',
             'Depende del peso y del destino: compara el recargo de la aerolínea con el precio del envío antes de decidir.'),
        ],
        'relacionados': [
            ('/recursos/organizar-biblioteca-en-casa/', 'Cómo organizar tu biblioteca en casa'),
            ('/recursos/internet-movil-en-el-extranjero-esim/', 'Internet en el móvil en el extranjero'),
            ('/recomendaciones/audiolibros/', 'Audiolibros: libros que no pesan'),
        ],
    }
