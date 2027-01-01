"""Preguntas y correos de «La voz del libro»: lo que se pregunta es lo que se sabe leer de vuelta. Todo inventado."""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import entrevista_borrador as borrador  # noqa: E402
import entrevista_correo as correo  # noqa: E402
import entrevista_cuestionario as cuestionario  # noqa: E402
import entrevista_paginas as paginas  # noqa: E402
import entrevistas  # noqa: E402

PROPIAS = ['¿Por qué el faro no se ve nunca en la novela?', '¿Qué hay de tu abuela en Clara?']
PERSONA = {**correo.NUEVA, 'slug': 'ana-prueba', 'nombre': 'Ana Prueba', 'libro': 'El faro', 'apertura': 'Me gustó lo del faro.',
           'presentacion': 'Ana Prueba escribe de noche.\nVive cerca del mar.', 'propias': PROPIAS, 'editorial': 'Sello de prueba', 'apertura_segundo': 'Qué bien.'}
POR_CLAVE = {c['clave']: c['p'] for c in cuestionario.BANCO}


def marcado(**r):
    return '\n\n'.join(f'1. {POR_CLAVE[k]}\n{v}' for k, v in r.items())


def visible(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html))


class SinLibro(unittest.TestCase):
    def test_a_quien_no_tiene_libro_propio_no_se_le_habla_de_su_libro(self):
        persona = {**PERSONA, 'oficio': 'Ilustración', 'libro': '', 'sin_libro': True, 'editorial': ''}
        texto = visible(' '.join(correo.preguntas(persona))).lower().replace('la voz del libro', '')
        for frase in ('tu libro', 'del libro', '«»', 'la portada', 'cerrar el tuyo'):
            self.assertNotIn(frase, texto)
        cuestionario_suyo = [x for _, grupo in cuestionario.correo(persona) for x in grupo]
        r, _, _ = cuestionario.leer('\n'.join(f'{n}. {p}\nResponde {n}.' for n, _, p, _ in cuestionario_suyo), persona)
        self.assertEqual({r[k] for k in ('sobre_el_libro', 'estanteria', 'extras')},
                         {f'Responde {n}.' for n, k, _, _ in cuestionario_suyo if k in ('sobre_el_libro', 'estanteria', 'extras')})

    def test_el_aviso_de_publicada_tampoco_nombra_un_libro_que_no_hay(self):
        texto = visible(' '.join(correo.publicada({**PERSONA, 'libro': '', 'sin_libro': True}))).lower()
        for frase in ('«»', 'la del libro', 'un libro nuevo'):
            self.assertNotIn(frase, texto)

    def test_su_web_y_sus_enlaces_tampoco_hablan_de_su_libro(self):
        dato = {**PERSONA, 'libro': '', 'sin_libro': True, 'en_la_web': {**PERSONA['en_la_web'], 'libro': correo.SITIO + '/x/'}}
        ayudas = [a for _, campos in cuestionario.correo({**dato, 'web': 'https://example.org/'}) for *_, a in campos]
        self.assertNotIn('la del libro', ' '.join(filter(None, ayudas)))
        self.assertNotIn('Tu libro', visible(' '.join(correo.publicada(dato))))


class Ficha(unittest.TestCase):
    def test_un_texto_suelto_no_se_parte_en_letras(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'persona.json'
            ruta.write_text(json.dumps({**PERSONA, 'repregunta': '¿Y la llave?', 'faltan': ''}), encoding='utf-8')
            dato = correo.cargar(ruta)
        self.assertEqual((dato['repregunta'], dato['faltan']), (['¿Y la llave?'], []))
        self.assertEqual(set(cuestionario.LISTAS), {k for k, v in correo.NUEVA.items() if isinstance(v, list)})


class Lectura(unittest.TestCase):
    def test_entiende_un_correo_anterior_a_un_cambio_del_cuestionario(self):
        viejo = [(titulo, [(n, k, f'Antes decía {n}, ¿no?', f'Ayuda antigua {n}.') for n, k, _, _ in grupo])
                 for titulo, grupo in cuestionario.correo(PERSONA)]
        with tempfile.TemporaryDirectory() as d:
            ruta, original = Path(d) / 'persona.json', cuestionario.correo
            cuestionario.correo = lambda dato: viejo
            try:
                cuestionario.recordar(ruta, PERSONA)
            finally:
                cuestionario.correo = original
            guardado = cuestionario.enviado(ruta)
        self.assertEqual(guardado, viejo)
        texto = '\n'.join(f'{n}. {p}\n{ayuda}\n' + ('De una foto.\n' if k == 'chispa' else '') for _, grupo in guardado for n, k, p, ayuda in grupo)
        r, libres, _ = cuestionario.leer(texto, {**PERSONA, 'enviado': guardado})
        self.assertEqual((r, libres), ({'chispa': 'De una foto.'}, []))

    def test_reconoce_cada_pregunta_por_su_texto(self):
        r, libres, sueltas = cuestionario.leer(marcado(web='Todavía no.', estanteria='1. Rebeca, Daphne du Maurier: por la casa\n2. Nada: sí')
                                               + f'\n\n2. {PROPIAS[0]}\nPorque se oye.', PERSONA)
        self.assertEqual(r['web'], 'Todavía no.')
        self.assertEqual(r['estanteria'].count('\n'), 1)
        self.assertEqual(libres, [{'p': PROPIAS[0], 'r': 'Porque se oye.'}])
        self.assertEqual(sueltas, [])

    def test_contestar_debajo_de_cada_pregunta(self):
        """Ida y vuelta con el correo de verdad, citado con «> » y sin citar: a ninguna respuesta se le pega texto del correo."""
        for oficio in entrevistas.OFICIOS:
            persona = {**PERSONA, 'oficio': oficio}
            _, texto = correo.preguntas(persona)
            todas = {n: (clave, ayuda) for _, g in cuestionario.correo(persona) for n, clave, _, ayuda in g}
            for citado in ('> ', ''):
                lineas, abierta = [], None
                for linea in texto.split('\n'):
                    lineas.append(citado + linea)
                    m = re.match(r'(\d+)\. ', linea)
                    abierta = int(m[1]) if m else abierta
                    if abierta and linea.strip() == (todas[abierta][1] or linea.strip()):
                        lineas += ['', f'Respuesta {abierta}, con «¿dudas?» y todo.', 'Segunda línea.', '']
                        abierta = None
                r, libres, _ = cuestionario.leer('\n'.join(lineas), persona)
                for n, (clave, _) in todas.items():
                    with self.subTest(oficio=oficio, citado=citado, clave=clave):
                        dada = libres[clave[1]]['r'] if isinstance(clave, tuple) else r.get(clave)
                        self.assertEqual(dada, f'Respuesta {n}, con «¿dudas?» y todo.\nSegunda línea.')

    def test_preguntas_partidas_al_citar(self):
        texto = '> 12. ¿Puedo publicar tus respuestas e imágenes en davidportodiaz.com y en\n> mis redes?\nSí, claro.'
        self.assertEqual(cuestionario.leer(texto)[0], {'permiso': 'Sí, claro.'})

    def test_solo_con_los_numeros_y_el_correo_debajo(self):
        _, original = correo.preguntas(PERSONA)
        n = {c: k for _, g in cuestionario.correo(PERSONA) for k, c, _, _ in g}
        mia = (f'Hola, David:\n1. Está bien\n{n["sobre_el_libro"]}) Va de un faro.\n{n["estanteria"]}. Estos:\n1. Rebeca, Daphne du Maurier: por la casa\n'
               f'{n["permiso"]}. Sí\n{n["colaborar"]}. El rincón\n\n')
        for cita in ('El lun, 4 ene 2027 a las 10:00, David Porto escribió:\n' + original, '\n'.join('> ' + x for x in original.split('\n'))):
            r, _, sueltas = cuestionario.leer(mia + cita, PERSONA)
            self.assertEqual((r['presentacion'], r['sobre_el_libro'], r['permiso'], r['colaborar']), ('Está bien', 'Va de un faro.', 'Sí', 'El rincón'))
            self.assertIn('1. Rebeca', r['estanteria'])
            self.assertEqual(sueltas, ['Hola, David:'])

    def test_enlaces(self):
        d = cuestionario.direcciones('mi web es ana.example y http://www.instagram.com/ana, no amazon.es/dp/1 ni ana@correo.example.')
        self.assertEqual(d, [{'nombre': 'Su web', 'url': 'https://ana.example'}, {'nombre': 'Instagram', 'url': 'https://www.instagram.com/ana'}])

    def test_ramas(self):
        for dicho, tiene in (('Sí', 'si'), ('ana.example', 'si'), ('No', 'no'), ('No, pero me gustaría', 'quiere'), ('No, no sé por dónde empezar', 'quiere'), ('Todavía no, más adelante', 'quiere'), ('No, y no me interesa', 'no'), ('', '')):
            with self.subTest(dicho):
                self.assertEqual(cuestionario.web({'web': dicho} if dicho else {})[0], tiene)
        self.assertEqual(cuestionario.colaboraciones({'colaborar': 'No, gracias, reseñas no'}), [])
        self.assertEqual(cuestionario.colaboraciones({'colaborar': 'Escribir reseñas y un rincón'}), ['resenas', 'rincon'])
        for clave, (_, nombre, _) in cuestionario.COLABORA.items():
            self.assertEqual(cuestionario.colaboraciones({'colaborar': nombre}), [clave])
        self.assertEqual(set(correo.ENCARGOS), set(cuestionario.COLABORA))

    def test_ficha_que_admite_la_web(self):
        r, libres, _ = cuestionario.leer(marcado(sobre_el_libro='Un faro.', estanteria='Rebeca, Daphne du Maurier: la casa', redes='instagram.com/ana',
                                                 pagina='La 40.', heredada='¿A qué hora paras?', permiso='Sí, puedes publicarlas'), PERSONA)
        ficha = cuestionario.a_ficha(r, libres)
        self.assertEqual(ficha['estanteria'], [{'titulo': 'Rebeca', 'autor': 'Daphne du Maurier', 'motivo': 'la casa'}])
        self.assertEqual([x['r'] for x in ficha['preguntas']], ['¿A qué hora paras?', 'La 40.'])
        self.assertNotIn('permiso', json.dumps(ficha))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data/entrevistas').mkdir(parents=True)
            (root / 'assets/entrevistas').mkdir(parents=True)
            (root / 'assets/entrevistas/a.webp').write_bytes(b'x')
            (root / 'data/entrevistas/ana-prueba.json').write_text(json.dumps(
                {'slug': 'ana-prueba', 'nombre': 'Ana Prueba', 'oficio': 'Escritura', 'profesion': 'Escritora', 'libro': 'El faro', 'frase': 'La luz.', 'foto': '/assets/entrevistas/a.webp',
                 'fecha': '2027-01-15', 'aprobada': True, **ficha}), encoding='utf-8')
            self.assertEqual(len(entrevistas.load(root)), 1)

    def test_pregunta_copiada_con_algo_detras_y_cabecera_de_cita(self):
        enviado = [('La entrevista', [(1, 'presentacion', '¿Está bien así?', ''), (2, 'chispa', '¿De dónde salió?', 'La imagen con la que empezó.'),
                                      (3, 'cajon', '¿Se me ha olvidado algo?', '')])]
        texto = ('1. ¿Está bien así? (presentación)\nSí.\n\n2. ¿De dónde salió? La imagen con la que empezó.\nDe un café.\n\n'
                 '3. ¿Se me ha olvidado algo? No, nada.\nOn Fri, 1 Jan 2027 09:52:34 +0100, Ana <ana@ejemplo.es> wrote:')
        r, _, _ = cuestionario.leer(texto, {'enviado': enviado})
        self.assertEqual(r, {'presentacion': 'Sí.', 'chispa': 'De un café.', 'cajon': 'No, nada.'})

    def test_recomendacion_contada_de_corrido_va_como_respuesta(self):
        prosa = 'No suelo recomendar libros a casi nadie porque leo de todo y casi nunca novela, pero mi favorito es uno de terror.'
        ficha = cuestionario.a_ficha({'estanteria': prosa})
        self.assertEqual(ficha['estanteria'], [])
        self.assertEqual([x['r'] for x in ficha['preguntas']], [prosa])


class Correos(unittest.TestCase):
    def test_el_primero_lleva_todas_y_cabe_en_gmail(self):
        html, texto = correo.preguntas(PERSONA)
        for _, grupo in cuestionario.correo(PERSONA):
            for n, _, frase, _ in grupo:
                self.assertIn(f'{n}. {frase}', texto)
                self.assertIn(frase, visible(html))
        self.assertLess(len(html.encode()), 60_000)  # Gmail recorta a partir de unos 102 KB
        self.assertNotRegex(html, r'<(details|script|style|form)\b|\*\*|\]\(|None')

    def test_lo_necesario_va_antes_que_lo_opcional(self):
        _, texto = correo.preguntas({**PERSONA, 'enlaces': ['https://www.instagram.com/ana/'], 'portada': 'https://ejemplo.example/faro.jpg'})
        antes, despues = texto.split(cuestionario.FIN)
        for trozo in ('Ana Prueba escribe de noche.', 'instagram.com/ana', 'faro.jpg', POR_CLAVE['permiso']):
            self.assertIn(trozo, antes)
        for trozo in (POR_CLAVE['colaborar'], POR_CLAVE['cable'], POR_CLAVE['cajon'], cuestionario.RESUMEN.upper()):
            self.assertIn(trozo, despues)

    def test_sus_enlaces_se_confirman_en_la_misma_pregunta(self):
        con = {**PERSONA, 'enlaces': ['https://www.instagram.com/ana/', 'https://ana.example/libros/']}
        _, texto = correo.preguntas(con)
        self.assertNotIn(POR_CLAVE['redes'], texto)
        bloque = texto.split(cuestionario.CON_ENLACES['p'])[1].split('04 ')[0]
        self.assertIn('ana.example/libros', bloque)
        for sin_citar in (bloque, bloque.replace('- ', '')):
            r, _, _ = cuestionario.leer(f"1. {cuestionario.CON_ENLACES['p']}{sin_citar}\nSí, y tiktok.com/@ana\n\n04\n\nFotos y permiso\n", con)
            self.assertEqual(r['redes'], 'Sí, y tiktok.com/@ana')

    def test_el_aviso_va_arriba_y_no_se_habla_de_ia(self):
        html, texto = correo.preguntas(PERSONA)
        self.assertLess(texto.index('DEBEN SER INÉDITOS'), texto.index(POR_CLAVE['presentacion']))
        self.assertIn(correo.ROJO, html)
        for pieza in (html, correo.segundo(PERSONA, '')[0], correo.publicada(PERSONA)[0], str(paginas.capitulos())):
            self.assertNotRegex(pieza, r'(?i)inteligencia artificial|\bIA\b')

    def test_a_quien_ya_dio_su_web_no_se_le_pregunta_si_tiene(self):
        con = {**PERSONA, 'web': 'https://ana.example/'}
        _, texto = correo.preguntas(con)
        self.assertNotIn(POR_CLAVE['web'], texto)
        self.assertNotIn('Si no la tienes', texto)
        r, libres, _ = cuestionario.leer(texto.replace(cuestionario.CON_WEB['p'], cuestionario.CON_WEB['p'] + '\nA la portada'), con)
        self.assertEqual(r['web'], 'A la portada')
        self.assertEqual(cuestionario.web(r, con['web']), ('si', 'https://ana.example/'))
        self.assertEqual(cuestionario.a_ficha(r, libres, con['web'])['redes'], [{'nombre': 'Su web', 'url': 'https://ana.example/'}])
        self.assertIn('https://ana.example/', correo.segundo(con, 'nada')[1])

    def test_investigar_no_cuenta_nada_privado(self):
        texto = correo.investigar({**PERSONA, 'apertura': 'Me dijo que está enferma.'})
        self.assertIn('Ana Prueba', texto)
        for privado in ('enferma', 'escribe de noche', PROPIAS[1]):
            self.assertNotIn(privado, texto)

    def test_el_segundo_solo_lo_que_toca(self):
        ya = {**PERSONA, 'editorial': '', 'en_la_web': {'libro': correo.SITIO + '/l/', 'autor': '', 'editorial': ''}}
        _, completo = correo.segundo(ya, marcado(sobre_el_libro='Un faro.', permiso='Sí'))
        self.assertIn('Lo tengo todo', completo)
        self.assertNotIn('01 ', completo)
        _, largo = correo.segundo({**PERSONA, 'repregunta': ['¿Y el perro?'], 'frase': 'La luz no se ve, se oye.', 'contesto': ['Lo del mapa, sí.']}, marcado(web='Sí, ana.example', colaborar='Reseñas'))
        for trozo in ('¿Y el perro?', 'La luz no se ve, se oye.', 'Lo del mapa, sí.', 'Tu permiso', 'https://ana.example', 'SELLO DE PRUEBA', 'TUS RESEÑAS'):
            self.assertIn(trozo, largo)
        self.assertNotIn('Has elegido varias', largo)
        self.assertIn('Has elegido varias', correo.segundo(PERSONA, marcado(colaborar='Reseñas y un rincón'))[1])
        for ajeno in ('TU RINCÓN', 'FUTURA WEB', 'SIN WEB'):
            self.assertNotIn(ajeno, largo)

    def test_publicada(self):
        html, texto = correo.publicada(PERSONA)
        self.assertIn(correo.SITIO + '/recomendaciones/entrevistas/ana-prueba/', texto)
        self.assertIn('&lt;a href=', html)
        self.assertIn('Aquel faro.', correo.publicada({**PERSONA, 'compartir': 'Aquel faro.'})[1])
        for paso in ('preguntas', 'segundo', 'publicada'):
            self.assertTrue(correo.asunto(paso, PERSONA).startswith('Ana, '))

    def test_los_datos_no_entran_en_el_repositorio(self):
        with self.assertRaises(SystemExit):
            correo.cargar(ROOT / 'data/entrevistas/ejemplo.json')

    def test_los_enlaces_a_la_guia_existen(self):
        html = ''.join(correo.preguntas(PERSONA)[0] + correo.segundo(PERSONA, marcado(web=w))[0] for w in ('Sí', 'No', 'Me gustaría')) + correo.publicada(PERSONA)[0]
        anclas = {a for a, _, _ in paginas.capitulos()}
        self.assertLessEqual(set(re.findall(re.escape(paginas.GUIA) + r'#([\w-]+)', html)), anclas)


class Paginas(unittest.TestCase):
    def test_todas_las_preguntas_y_una_sola_vez(self):
        claves = [c['clave'] for c in cuestionario.BANCO]
        self.assertEqual(len(claves), len(set(claves)))
        self.assertEqual(len({c['p'] for c in cuestionario.BANCO}), len(claves))

    def test_la_guia_cuenta_todas_las_colaboraciones(self):
        html = ' '.join(str(x) for x in paginas.capitulos())
        for _, nombre, _ in cuestionario.COLABORA.values():
            self.assertIn(nombre, html)

    def test_los_ejemplos_existen(self):
        for _, ruta in paginas.EJEMPLOS.values():
            tipo, slug = ruta.strip('/').split('/')[1:]
            fichero = {'autores': 'data/reading-authors.json', 'entrevistas': 'data/entrevistas/ejemplo.json'}.get(tipo)
            if fichero:
                self.assertIn(slug, (ROOT / fichero).read_text(encoding='utf-8'))


class Borrador(unittest.TestCase):
    def test_se_pega_el_cuerpo_sin_el_titulo_del_documento(self):
        html, _ = correo.preguntas(PERSONA)[-2:]
        dentro = borrador.cuerpo(html)
        self.assertNotIn('<title', dentro)
        self.assertIn('max-width:600px', dentro)


if __name__ == '__main__':
    unittest.main()
