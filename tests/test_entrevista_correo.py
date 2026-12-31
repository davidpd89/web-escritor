"""Cuestionario y correos de «La voz del libro»: lo que se pregunta es lo que se sabe leer de vuelta. Todo inventado."""
import base64
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import entrevista_correo as correo  # noqa: E402
import entrevista_cuestionario as cuestionario  # noqa: E402
import entrevista_paginas as paginas  # noqa: E402
import entrevistas  # noqa: E402

PROPIAS = ['¿Por qué el faro no se ve nunca en la novela?', '¿Qué hay de tu abuela en Clara?']
PERSONA = {**correo.NUEVA, 'slug': 'ana-prueba', 'nombre': 'Ana Prueba', 'libro': 'El faro', 'apertura': 'Me gustó lo del faro.',
           'presentacion': 'Ana Prueba escribe de noche.\nVive cerca del mar.', 'propias': PROPIAS, 'editorial': 'Sello de prueba', 'apertura_segundo': 'Qué bien.'}
POR_CLAVE = {c['clave']: c['p'] for c in cuestionario.campos()}


def marcado(**r):
    return '\n\n'.join(f'{cuestionario.MARCA} {POR_CLAVE[k]}\n{v}' for k, v in r.items())


def visible(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html))


class Lectura(unittest.TestCase):
    def test_lo_que_copia_la_pagina(self):
        r, libres, sueltas = cuestionario.leer(marcado(frase='Escribo de noche.', estanteria='1. Rebeca, Daphne du Maurier: por la casa\n2. Nada: sí')
                                               + f'\n\n{cuestionario.MARCA} {PROPIAS[0]}\nPorque se oye.', PROPIAS)
        self.assertEqual(r['frase'], 'Escribo de noche.')
        self.assertEqual(r['estanteria'].count('\n'), 1)
        self.assertEqual(libres, [{'p': PROPIAS[0], 'r': 'Porque se oye.'}])
        self.assertEqual(sueltas, [])

    def test_contestar_debajo_de_cada_pregunta(self):
        """Ida y vuelta con el correo de verdad, citado con «> » y sin citar."""
        _, texto = correo.preguntas(PERSONA)
        esperado = {}
        for citado in ('> ', ''):
            lineas = []
            for linea in texto.split('\n'):
                lineas.append(citado + linea)
                m = re.match(r'(\d+)\. ', linea)
                if m:
                    esperado[int(m[1])] = f'Respuesta {m[1]}, con «¿dudas?» y todo.'
                    lineas += ['', esperado[int(m[1])], 'Segunda línea.', '']
            r, libres, _ = cuestionario.leer('\n'.join(lineas), PROPIAS)
            claves = [(n, c) for _, g in cuestionario.correo(PROPIAS) for n, c, _, _ in g]
            with self.subTest(citado=citado):
                self.assertEqual(len(claves), len(esperado))
                for n, clave in claves:
                    dada = libres[clave[1]]['r'] if isinstance(clave, tuple) else r[clave]
                    self.assertTrue(dada.startswith(esperado[n] + '\nSegunda línea.'), (n, dada))
                self.assertNotIn('Qué haré', r['permiso'])

    def test_preguntas_partidas_al_citar(self):
        texto = '> 12. ¿Puedo publicar tus respuestas e imágenes en davidportodiaz.com y en\n> mis redes?\nSí, claro.'
        self.assertEqual(cuestionario.leer(texto)[0], {'permiso': 'Sí, claro.'})

    def test_solo_con_los_numeros_y_el_correo_debajo(self):
        _, original = correo.preguntas(PERSONA)
        mia = 'Hola, David:\n1. Está bien\n2) Escribo de noche.\n8. Estos:\n1. Rebeca, Daphne du Maurier: por la casa\n13. Sí\n\n'
        for cita in ('El lun, 4 ene 2027 a las 10:00, David Porto escribió:\n' + original, '\n'.join('> ' + x for x in original.split('\n'))):
            r, _, sueltas = cuestionario.leer(mia + cita, PROPIAS)
            self.assertEqual((r['presentacion'], r['frase'], r['permiso']), ('Está bien', 'Escribo de noche.', 'Sí'))
            self.assertIn('1. Rebeca', r['estanteria'])
            self.assertEqual(sueltas, ['Hola, David:'])

    def test_enlaces(self):
        d = cuestionario.direcciones('mi web es ana.example y http://www.instagram.com/ana, no amazon.es/dp/1 ni ana@correo.example.')
        self.assertEqual(d, [{'nombre': 'Su web', 'url': 'https://ana.example'}, {'nombre': 'Instagram', 'url': 'https://www.instagram.com/ana'}])

    def test_ramas(self):
        for dicho, tiene in (('Sí', 'si'), ('ana.example', 'si'), ('No', 'no'), ('No, pero me gustaría', 'quiere'), ('Todavía no, más adelante', 'quiere'), ('No, y no me interesa', 'no'), ('', '')):
            with self.subTest(dicho):
                self.assertEqual(cuestionario.web({'web': dicho} if dicho else {})[0], tiene)
        self.assertEqual(cuestionario.colaboraciones({'colaborar': 'No, gracias, reseñas no'}), [])
        self.assertEqual(cuestionario.colaboraciones({'colaborar': 'Escribir reseñas y un rincón'}), ['resenas', 'rincon'])
        opciones = next(c['opciones'] for c in cuestionario.campos() if c['clave'] == 'colaborar')
        self.assertEqual([cuestionario.colaboraciones({'colaborar': o}) for o in opciones], [[c] for c, _ in cuestionario.COLABORA])
        self.assertEqual(set(correo.ENCARGOS), {c for c, _ in cuestionario.COLABORA})

    def test_ficha_que_admite_la_web(self):
        r, libres, _ = cuestionario.leer(marcado(frase='Escribo.', trozo_cita='La luz.', estanteria='Rebeca, Daphne du Maurier: la casa', redes='instagram.com/ana',
                                                 pregunta='¿Duermes?\nPoco.', heredada='¿A qué hora paras?', permiso='Sí, puedes publicarlas'), PROPIAS)
        ficha = cuestionario.a_ficha(r, libres)
        self.assertEqual(ficha['estanteria'], [{'titulo': 'Rebeca', 'autor': 'Daphne du Maurier', 'motivo': 'la casa'}])
        self.assertEqual(ficha['propias'], [{'p': '¿Duermes?', 'r': 'Poco.'}])
        self.assertNotIn('permiso', json.dumps(ficha))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data/entrevistas').mkdir(parents=True)
            (root / 'assets/entrevistas').mkdir(parents=True)
            (root / 'assets/entrevistas/a.webp').write_bytes(b'x')
            (root / 'data/entrevistas/ana-prueba.json').write_text(json.dumps(
                {'slug': 'ana-prueba', 'nombre': 'Ana Prueba', 'oficio': 'Escritura', 'profesion': 'Escritora', 'libro': 'El faro', 'foto': '/assets/entrevistas/a.webp',
                 'fecha': '2027-01-15', 'aprobada': True, **ficha}), encoding='utf-8')
            self.assertEqual(len(entrevistas.load(root)), 1)


class Correos(unittest.TestCase):
    def test_el_primero_lleva_todas_y_cabe_en_gmail(self):
        html, texto = correo.preguntas(PERSONA)
        for _, grupo in cuestionario.correo(PROPIAS):
            for n, _, frase, _ in grupo:
                self.assertIn(f'{n}. {frase}', texto)
                self.assertIn(frase, visible(html))
        self.assertLess(len(html.encode()), 60_000)  # Gmail recorta a partir de unos 102 KB
        self.assertNotRegex(html, r'<(details|script|style|form)\b|\*\*|\]\(|None')

    def test_el_enlace_lleva_sus_datos(self):
        url = correo.enlace_cuestionario(PERSONA)
        crudo = url.split('#p=')[1]
        dato = json.loads(base64.urlsafe_b64decode(crudo + '=' * (-len(crudo) % 4)))
        self.assertEqual((dato['n'], dato['p']), ('Ana', PROPIAS))

    def test_el_segundo_solo_lo_que_toca(self):
        ya = {**PERSONA, 'editorial': '', 'en_la_web': {'libro': correo.SITIO + '/l/', 'autor': '', 'editorial': ''}}
        _, completo = correo.segundo(ya, marcado(frase='Escribo.', permiso='Sí'))
        self.assertIn('Lo tengo todo', completo)
        self.assertNotIn('01 ', completo)
        _, largo = correo.segundo({**PERSONA, 'repregunta': ['¿Y el perro?']}, marcado(web='Sí', web_url='ana.example', colaborar='Reseñas'))
        for trozo in ('¿Y el perro?', 'Tu permiso', 'https://ana.example', 'SELLO DE PRUEBA', 'TUS RESEÑAS'):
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
        claves = [c['clave'] for c in cuestionario.campos()]
        self.assertEqual(len(claves), len(set(claves)))
        html = paginas.cuestionario_html()
        for clave in claves:
            self.assertEqual(html.count(f'data-campo="{clave}"'), 1, clave)

    def test_los_ejemplos_existen(self):
        for _, ruta in paginas.EJEMPLOS.values():
            tipo, slug = ruta.strip('/').split('/')[1:]
            fichero = {'autores': 'data/reading-authors.json', 'entrevistas': 'data/entrevistas/ejemplo.json'}.get(tipo)
            if fichero:
                self.assertIn(slug, (ROOT / fichero).read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
