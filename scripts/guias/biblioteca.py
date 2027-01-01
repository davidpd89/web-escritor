"""Organizar la biblioteca en casa: estanterías de fanmuebles (Awin 55123) y accesorios de Amazon.

Precios vistos el 01/01/2027.
"""

TIENDA = 'https://www.fanmuebles.com/estanterias/'


def guia(b) -> dict:
    def mueble(imagen, nombre, texto, ficha, evento):
        url = b.awin(55123, evento, TIENDA + ficha)
        return b.producto(imagen, nombre, texto, url, 'Ver en fanmuebles', evento)

    accesorios = ('<ul><li>' + b.boton(b.amazon('sujetalibros'), 'Sujetalibros', 'biblioteca-sujetalibros', 'g-enlace')
                  + ' para que las filas no se venzan.</li><li>'
                  + b.boton(b.amazon('anclaje antivuelco muebles pared'), 'Anclajes antivuelco', 'biblioteca-anclajes', 'g-enlace')
                  + ', imprescindibles con niños.</li><li>'
                  + b.boton(b.amazon('luz lectura con pinza recargable'), 'Luz de lectura', 'biblioteca-luz', 'g-enlace')
                  + ' para la butaca o la cama.</li></ul>')

    return {
        'slug': 'organizar-biblioteca-en-casa',
        'miga': 'Organizar tu biblioteca',
        'etiqueta': 'Guía para lectores',
        'titulo': 'Cómo organizar tu biblioteca en casa: estanterías, orden y cuidado',
        'h1': 'Cómo organizar tu biblioteca en casa',
        'descripcion': ('Cuántos libros caben en una balda, cuánto pesan, cómo ordenarlos y cuidarlos, y estanterías para libros '
                        'con precios orientativos y sus condiciones de envío.'),
        'frase': 'Medidas, peso, orden y estanterías para que los libros dejen de vivir en pilas.',
        'retrato': ('biblioteca/pared', 'Estantería de pared en zigzag llena de libros'),
        'acciones': '<a class="solapa-boton" href="#estanterias">Ver estanterías</a><a class="solapa-boton pk-boton2" href="#medidas">Calcular espacio</a>',
        'entradilla': ('Antes de comprar una estantería conviene saber cuántos libros tienes y cuánto van a pesar. Con dos cuentas '
                       'se evita la balda arqueada y la pila en el suelo.'),
        'secciones': [
            ('medidas', 'Medidas', 'Cuánto espacio necesitas', '''
<ul>
<li><strong>Bolsillo y rústica:</strong> la mayoría miden entre 18 y 24 cm de alto. Una balda con 25 cm libres sirve para casi todos.</li>
<li><strong>Arte, cómic y álbum ilustrado:</strong> cuenta con 30 a 35 cm y más fondo.</li>
<li><strong>Por metro de balda</strong> caben, a ojo, de 35 a 45 novelas de grosor medio.</li>
<li><strong>Deja un 20 % libre:</strong> la biblioteca crece.</li>
</ul>'''),
            ('peso', 'Peso y seguridad', 'El peso y la seguridad', '''
<p>Un metro lleno de libros puede pesar 25 kilos o más, y mucho más si son tomos de gran formato. Mira la carga máxima por balda del mueble, pon lo pesado abajo y ancla a la pared cualquier estantería alta, sobre todo si hay niños en casa.</p>'''),
            ('ordenar', 'Cómo ordenar', 'Cinco formas de ordenar los libros', '''
<ul>
<li><strong>Por autor:</strong> la más fácil de mantener si tienes muchos.</li>
<li><strong>Por género o tema:</strong> como en una librería; útil si compartes la casa.</li>
<li><strong>Leídos y pendientes:</strong> los pendientes a la vista se leen antes.</li>
<li><strong>Sagas juntas y en orden:</strong> si dudas, mira el <a href="/recomendaciones/sagas/">orden de lectura de cada saga</a>.</li>
<li><strong>Por color:</strong> queda bonito y cuesta encontrar nada.</li>
</ul>'''),
            ('cuidado', 'Cuidarlos', 'Cómo cuidarlos', '''
<ul>
<li>Lejos del sol directo: amarillea el papel y apaga los lomos.</li>
<li>Sin pegarlos a una pared con humedad; deja unos centímetros.</li>
<li>De pie y sin apretar, o en horizontal los muy grandes.</li>
<li>Quita el polvo por el canto superior, con el libro cerrado.</li>
</ul>'''),
            ('estanterias', 'Estanterías', 'Estanterías para libros, por tipo de espacio',
             '<p>De la tienda vasca fanmuebles. Los precios son los vistos el 1 de enero de 2027 y pueden cambiar. Envía a la '
             'península y Baleares; <strong>no a Canarias, Ceuta ni Melilla</strong>.</p>' + b.rejilla([
                 mueble('biblioteca/baja', 'Baja Athena', 'Unos 35 €. Bajo una ventana o como mesa auxiliar.',
                        '5451-estanteria-baja-blanca-8423490268125.html', 'biblioteca-baja'),
                 mueble('biblioteca/pared', 'De pared en zigzag', 'Unos 57 €. Mucho lomo a la vista.',
                        '1338-comprar-estanteria-blanca-zig-zag-barata-8423490268156.html', 'biblioteca-zigzag'),
                 mueble('biblioteca/juvenil', 'Columna de 5 huecos', 'Unos 67 €. Cabe en rincones estrechos.',
                        '1410-estanteria-ijoy-blanca-8423490266008.html', 'biblioteca-columna'),
                 mueble('biblioteca/escalera', 'En escalera', 'Unos 71 €. Separa ambientes.',
                        '1334-estanteria-blanca-barata-8423490262086.html', 'biblioteca-escalera'),
                 mueble('biblioteca/horizontal', 'Kawa, horizontal o vertical', 'Unos 73 €. 180 × 80 × 25 cm.',
                        '1646-estanteria-blanca-kawa-8423490265971.html', 'biblioteca-kawa'),
                 mueble('biblioteca/cubos', 'De cubos Noa', 'Unos 86 €. Cada cubo, un género.',
                        '5457-estanteria-cubos-noa-8423490267548.html', 'biblioteca-cubos'),
             ])),
            ('accesorios', 'Accesorios', 'Lo pequeño que ayuda', accesorios),
        ],
        'preguntas': [
            ('¿Cuántos libros caben en una estantería?',
             'Por cada metro de balda caben de 35 a 45 novelas de grosor medio. Multiplica por el número de baldas y deja un 20 % libre.'),
            ('¿Cuánto pesa una estantería llena de libros?',
             'Cuenta unos 25 kilos por metro de balda con novelas, y bastante más con libros de gran formato.'),
            ('¿Qué fondo debe tener una estantería para libros?',
             'Con 20 a 25 cm sirve para novelas; para arte y cómic de gran formato, 30 cm.'),
        ],
        'relacionados': [
            ('/recursos/regalos-para-lectores/', 'Regalos para lectores'),
            ('/recomendaciones/sagas/', 'Sagas en orden de lectura'),
            ('/recursos/mudanza-erasmus-con-libros/', '¿Te mudas? Cómo enviar tus libros'),
            ('/recomendaciones/', 'Catálogo de libros recomendados'),
        ],
    }
