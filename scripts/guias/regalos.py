"""Regalos para lectores: libros (Amazon) y piezas de Enjoy the Wood (Awin 26012). Precios vistos el 01/01/2027."""

TIENDA = 'https://enjoythewood.com/es/products/'


def guia(b) -> dict:
    def madera(imagen, nombre, texto, ficha, evento):
        url = b.awin(26012, evento, TIENDA + ficha)
        return b.producto(imagen, nombre, texto, url, 'Ver en Enjoy the Wood', evento)

    def libro(texto, busqueda, evento):
        return f'<li>{b.boton(b.amazon(busqueda), texto, evento, "g-enlace")}</li>'

    libros = ('<p>El regalo que menos falla sigue siendo un libro, sobre todo en una edición que no se compraría por sí misma.</p><ul>'
              + libro('Harry Potter en edición ilustrada', 'harry potter edición ilustrada', 'regalos-libro-hp')
              + libro('El Señor de los Anillos ilustrado', 'el señor de los anillos edición ilustrada', 'regalos-libro-tolkien')
              + libro('Estuches y sagas completas', 'estuche saga libros fantasía', 'regalos-libro-estuches')
              + libro('Diarios de lectura', 'diario de lectura para anotar libros', 'regalos-libro-diario')
              + '</ul><p>Si no sabes qué ha leído ya, mira el <a href="/recomendaciones/sagas/">orden de las sagas</a> o los '
                '<a href="/recomendaciones/premios/">libros premiados</a> antes de elegir.</p>')

    return {
        'slug': 'regalos-para-lectores',
        'miga': 'Regalos para lectores',
        'etiqueta': 'Guía de regalos',
        'titulo': 'Regalos para lectores: libros, Harry Potter, Tolkien y viajes',
        'h1': 'Regalos para lectores que no sean otro marcapáginas',
        'descripcion': ('Ideas de regalo para quien lee: ediciones especiales, detalles de Harry Potter y la Tierra Media, y '
                        'mapas de madera para lectores viajeros, con precios orientativos y lo que conviene saber antes.'),
        'frase': 'Libros, la Tierra Media, Hogwarts y mapas para quien viaja leyendo.',
        'retrato': ('regalos/hp-maqueta', 'Maqueta de Hogwarts de Enjoy the Wood iluminada sobre una cómoda'),
        'acciones': '<a class="solapa-boton" href="#harry-potter">Harry Potter</a><a class="solapa-boton pk-boton2" href="#libros">Libros</a>',
        'entradilla': ('Regalar a alguien que lee tiene un riesgo: que ya tenga el libro. Aquí van ideas por mundos y por manera '
                       'de leer, con lo que cuesta cada cosa y lo que conviene saber antes de pagar.'),
        'secciones': [
            ('libros', 'Libros', 'Un libro, pero en su mejor versión', libros),
            ('harry-potter', 'Harry Potter', 'Regalos de Harry Potter para la estantería',
             '<p>Piezas de madera pensadas para convivir con los libros. Los precios son los vistos el 1 de enero de 2027, con '
             'rebajas: pueden cambiar.</p>' + b.rejilla([
                 madera('regalos/hp-maqueta', 'Maqueta de Hogwarts para montar', 'Unos 29 €. El regalo para quien disfruta montando.',
                        'harry-potter-diy-kit-memory-city-hogwarts', 'regalos-hp-maqueta'),
                 madera('regalos/hp-sujetalibros', 'Sujetalibros «Draco dormiens»', 'Unos 48 €. Útil de verdad: sostiene la saga.',
                        'harry-potter-bookends-draco-dormiens', 'regalos-hp-sujetalibros'),
                 madera('regalos/hp-lampara', 'Lámpara de noche «Viaje a Hogwarts»', 'Unos 86 €. Para leer con poca luz.',
                        'wooden-paper-night-light-journey-to-hogwarts', 'regalos-hp-lampara'),
             ])),
            ('tierra-media', 'Tierra Media', 'Para quien volvería a Rivendel',
             '<p>La colección de El Señor de los Anillos son lámparas con escenas y lugares: la Comarca, Rivendel, Lothlórien, '
             'Gandalf o los Nazgûl.</p>' + b.rejilla([
                 madera('regalos/tolkien-comarca', 'Lámpara de la Comarca', 'Unos 86 €.',
                        'the-lord-of-the-rings-wooden-night-light-the-shire', 'regalos-tolkien-comarca'),
                 madera('regalos/tolkien-rivendel', 'Lámpara de Rivendel', 'Unos 86 €.',
                        'the-lord-of-the-rings-wooden-night-light-rivendell', 'regalos-tolkien-rivendel'),
             ])),
            ('viajeros', 'Viajeros', 'Para quien lee viajando (o viaja leyendo)',
             '<p>Un mapa en la pared sirve para marcar dónde pasan sus libros. Puedes sacar ideas del '
             '<a href="/atlas-literario/">Atlas literario</a>.</p>' + b.rejilla([
                 madera('regalos/mapa-madera', 'Mapamundi de madera en 3D', 'Desde unos 87 € en oferta, según tamaño.',
                        '3d-multilayered-world-map-multicolor', 'regalos-mapa'),
                 madera('regalos/album-viaje', 'Álbum de fotos de madera', 'Unos 39 €. Para el cuaderno de un viaje literario.',
                        'wooden-photo-album-world-map', 'regalos-album'),
             ])),
            ('antes-de-comprar', 'Antes de comprar', 'Antes de comprar en Enjoy the Wood', '''
<ul>
<li><strong>Puede haber aduana.</strong> La tienda avisa de que los aranceles e impuestos los paga quien compra y que suelen ir de 30 a 100 dólares. Míralo antes de pagar.</li>
<li><strong>Plazos.</strong> Preparan los pedidos en 3 a 7 días y luego hay que sumar el transporte. No garantizan fecha: con un cumpleaños cerca, pide con margen.</li>
<li><strong>Devoluciones.</strong> Anuncian 100 días de devolución y garantía de por vida; lee las condiciones de cada producto.</li>
<li><strong>Los nombres en español son una traducción automática</strong> y a veces se repiten: fíjate en la foto.</li>
</ul>'''),
        ],
        'preguntas': [
            ('¿Qué le regalo a alguien que ya tiene muchos libros?',
             'Algo para la estantería o para el momento de leer: sujetalibros, una lámpara, un diario de lectura o una edición '
             'ilustrada de un libro que ya le gusta.'),
            ('¿Qué regalo de Harry Potter cuesta poco?',
             'De lo que recogemos aquí, la maqueta de Hogwarts para montar, de unos 29 euros, es lo más barato.'),
            ('¿Llegan a España los pedidos de Enjoy the Wood?',
             'Sí, envían a todo el mundo, pero avisan de posibles aranceles a cargo del comprador y no garantizan fechas.'),
        ],
        'relacionados': [
            ('/recomendaciones/sagas/', 'Sagas en orden de lectura'),
            ('/recursos/organizar-biblioteca-en-casa/', 'Cómo organizar tu biblioteca en casa'),
            ('/recomendaciones/audiolibros/', 'Audiolibros'),
            ('/herramientas/que-tipo-de-lector-eres/', '¿Qué tipo de lector eres?'),
        ],
    }
