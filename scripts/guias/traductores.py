"""Traductor autónomo: clientes directos. Freelance Translator Academy (Awin 126567). Precio visto el 02/01/2027."""

ACADEMIA = 'https://translations.thinkific.com/bundles/Freelance-Translator-Academy'


def guia(b) -> dict:
    def ir(evento, texto):
        return b.boton(b.awin(126567, evento, ACADEMIA), texto, evento)

    return {
        'slug': 'traductor-autonomo-clientes-directos',
        'miga': 'Traductor autónomo',
        'etiqueta': 'Guía para traductores',
        'titulo': 'Traductor autónomo: cómo conseguir clientes directos',
        'h1': 'Traducir sin depender solo de agencias',
        'descripcion': ('Cómo empezar como traductor autónomo y conseguir clientes directos: especialidad, muestras, tarifas, '
                        'contacto y el papel de la inteligencia artificial.'),
        'frase': 'Saber dos idiomas es la mitad. La otra mitad es que te encuentre quien necesita traducir.',
        'retrato': ('traductores/carteles', 'Persona de espaldas ante una calle llena de carteles en japonés'),
        'acciones': '<a class="solapa-boton" href="#pasos">Los pasos</a><a class="solapa-boton pk-boton2" href="#curso">El curso</a>',
        'entradilla': ('La agencia pone el cliente y se queda una parte. Buscar clientes propios cuesta más al principio y '
                       'da más margen y más control.'),
        'secciones': [
            ('pasos', 'Los pasos', 'Seis pasos para empezar', '''
<ol>
<li><strong>Elige una especialidad:</strong> legal, marketing, técnica, audiovisual o editorial. Quien sirve para todo cuesta encontrarlo.</li>
<li><strong>Prepara tres muestras</strong> de esa especialidad, con textos que puedas enseñar.</li>
<li><strong>Calcula tu tarifa</strong> desde lo que necesitas ganar al mes, no desde la más baja que veas.</li>
<li><strong>Ten una página sencilla</strong> que diga qué traduces, de qué idioma a cuál y cómo contactarte.</li>
<li><strong>Escribe a empresas concretas</strong> de tu sector, con un mensaje corto y sobre ellas.</li>
<li><strong>Cuida al primero:</strong> el segundo encargo y la recomendación salen de ahí.</li>
</ol>'''),
            ('ia', 'La IA', 'La inteligencia artificial, a favor', '''
<p>La traducción automática ha abaratado el texto plano. Lo que se sigue pagando es criterio: terminología del sector, tono, revisión responsable y saber cuándo la máquina se equivoca con seguridad. Di a tu cliente qué haces con sus textos y no subas a ningún servicio lo confidencial.</p>'''),
            ('editorial', 'Libros', '¿Y traducir libros?', '''
<p>La traducción editorial funciona de otra manera: contrato con una editorial, derechos de autor y propuestas de obras. En el catálogo puedes ver <a href="/recomendaciones/traductores/">quién traduce los libros que lees</a>.</p>'''),
            ('curso', 'El curso', 'Un curso para aprender el sistema (en inglés)',
             '<p>Freelance Translator Academy, de la agencia Lugano Translations, reúne cursos sobre cómo montar el negocio, '
             'usar la inteligencia artificial, LinkedIn y clientes directos. Está <strong>en inglés</strong>. El 2 de enero de '
             '2027 su página anunciaba 49,99 $ al mes, cancelable; comprueba el precio y las condiciones antes de pagar.</p>'
             f'<p>{ir("traductores-curso", "Ver el curso")}</p>'),
        ],
        'preguntas': [
            ('¿Hace falta un título para traducir?',
             'Para traducir como autónomo, en general no; para la traducción jurada sí hace falta un nombramiento oficial.'),
            ('¿Cómo se cobra una traducción?', 'Lo habitual es por palabra del texto original, con un mínimo por encargo.'),
        ],
        'relacionados': [
            ('/recomendaciones/traductores/', 'Traductores del catálogo'),
            ('/recursos/aprender-idiomas-leyendo/', 'Aprender idiomas leyendo'),
            ('/herramientas/contador-palabras/', 'Contador de palabras'),
        ],
    }
