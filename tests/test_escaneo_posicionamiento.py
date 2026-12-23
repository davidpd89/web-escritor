"""Contrato del posicionamiento por escaneo (D1, scripts/escaneo_posicionamiento.py).

1. El validador (inferencias de #2733 + `reading_evidence.clasificar_escaneo`) acepta un texto sostenido en las
   páginas y rechaza cada clase de fallo: cita que no está, URL ajena, una sola web, cifra o nombre inventados, calco,
   inferencia, valoración y preguntas. Las páginas son sintéticas.
2. Formato de lo publicado en data/posicionamiento-escaneo/: solo pasa lo validado, sin la cita literal, con fuentes de
   al menos dos webs que no son tiendas, y de autores o editoriales que existen.
3. El escaneo no usa puertos reservados ni el Edge 9240, y el builder no lee aún estos textos (piloto)."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import escaneo_posicionamiento as ep  # noqa: E402
import reading_evidence as ev  # noqa: E402

PAGINAS = [
    {'url': 'https://es.wikipedia.org/wiki/Marta_Rivas', 'titulo': 'Marta Rivas - Wikipedia',
     'texto': 'Marta Rivas (Soria, 1961) es una escritora española. Estudió Filología Hispánica en Salamanca. '
              'En 1994 publicó su primera novela, La casa del molino, con la que ganó el Premio Ciudad de Soria.'},
    {'url': 'https://www.editorialnorte.es/autores/marta-rivas', 'titulo': 'Marta Rivas | Editorial Norte',
     'texto': 'Marta Rivas ha publicado doce libros de relatos y novelas. Su obra más reciente es El invierno '
              'largo (2021), una novela ambientada en los pueblos de la sierra durante la posguerra.'},
]
TEXTO = ('Marta Rivas, autora nacida en Soria en 1961, se formó en Filología Hispánica en Salamanca. Debutó en la '
         'novela en 1994 con «La casa del molino», premiada con el Premio Ciudad de Soria. Entre sus títulos '
         'recientes figura «El invierno largo» (2021), situada en la sierra en los años de posguerra.')
EVIDENCIAS = [
    {'dato': 'Nació en Soria en 1961', 'url': PAGINAS[0]['url'], 'cita': 'Marta Rivas (Soria, 1961) es una escritora española'},
    {'dato': 'Primera novela en 1994 con premio', 'url': PAGINAS[0]['url'],
     'cita': 'En 1994 publicó su primera novela, La casa del molino'},
    {'dato': 'El invierno largo es de 2021', 'url': PAGINAS[1]['url'], 'cita': 'Su obra más reciente es El invierno largo (2021)'},
]
ESCANEO = {'tipo': 'autor', 'slug': 'marta-rivas', 'nombre': 'Marta Rivas', 'fecha': '2026-12-23', 'motor': 'google',
           'paginas': PAGINAS}


def registro(**cambios):
    return {'slug': 'marta-rivas', 'texto': TEXTO, 'evidencias': [dict(e) for e in EVIDENCIAS], **cambios}


class ValidadorTest(unittest.TestCase):
    def test_texto_sostenido_pasa(self):
        self.assertEqual(ep.validar(registro(), ESCANEO), [])

    def fallos(self, **cambios):
        return '; '.join(ep.validar(registro(**cambios), ESCANEO))

    def test_cada_clase_de_fallo_se_rechaza(self):
        otra = [dict(e) for e in EVIDENCIAS]
        otra[0]['cita'] = 'Marta Rivas nació en Burgos en 1961'
        self.assertIn('la cita no está', self.fallos(evidencias=otra))
        ajena = [dict(e) for e in EVIDENCIAS]
        ajena[2]['url'] = 'https://www.otra-web.es/marta'
        self.assertIn('no es de las páginas dadas', self.fallos(evidencias=ajena))
        una_web = [dict(EVIDENCIAS[0]), dict(EVIDENCIAS[1])]
        self.assertIn('dos webs distintas', self.fallos(evidencias=una_web))
        self.assertIn('cifra que no está', self.fallos(texto=TEXTO.replace('(2021)', '(2019)')))
        self.assertIn('nombre que no está', self.fallos(texto=TEXTO.replace('Salamanca', 'Valladolid')))
        calco = TEXTO.replace('Debutó en la novela en 1994 con «La casa del molino»', 'En 1994 publicó su primera novela')
        self.assertIn('calco', self.fallos(texto=calco))
        self.assertIn('inferencia', self.fallos(texto=TEXTO.replace('Entre sus títulos recientes figura',
                                                                    'Como sugiere el título, entre sus obras figura')))
        self.assertIn('valoración', self.fallos(texto=TEXTO.replace('situada en la sierra', 'una brillante novela situada en la sierra')))
        self.assertIn('preguntas', self.fallos(texto=TEXTO.replace('posguerra.', 'posguerra?')))
        self.assertIn('frases', self.fallos(texto='Marta Rivas nació en Soria en 1961 y estudió Filología Hispánica en Salamanca, '
                                                  'donde vivió varios años antes de dedicarse a la novela.'))
        self.assertIn('debe nombrar', self.fallos(texto=TEXTO.replace('Marta Rivas, autora', 'La autora')))

    def test_texto_vacio_no_se_publica(self):
        self.assertEqual(ep.validar(registro(texto='', evidencias=[]), ESCANEO), ['texto vacío'])
        self.assertIsNone(ep.publicable(registro(texto='', evidencias=[]), ESCANEO))

    def test_publicable_quita_la_cita_y_lista_las_fuentes(self):
        p = ep.publicable(registro(), ESCANEO)
        self.assertEqual([set(e) for e in p['evidencias']], [{'dato', 'url'}] * 3)
        self.assertEqual([f['url'] for f in p['fuentes']], [PAGINAS[0]['url'], PAGINAS[1]['url']])
        self.assertEqual(p['prompt'], 'scripts/templates/escaneo-posicionamiento-prompt.md')

    def test_reading_evidence_clasifica_keep_o_suppress(self):
        self.assertEqual(ev.clasificar_escaneo(TEXTO, EVIDENCIAS, PAGINAS, nombres=['Marta Rivas']), ('keep', []))
        estado, motivos = ev.clasificar_escaneo(TEXTO, [], PAGINAS)
        self.assertEqual(estado, 'suppress')
        self.assertTrue(motivos)


class EscaneoTest(unittest.TestCase):
    def test_filtro_de_webs(self):
        for url in ('https://www.amazon.es/dp/1', 'https://www.casadellibro.com/libro-x', 'https://www.google.com/search?q=x',
                    'https://www.instagram.com/x', 'https://html.duckduckgo.com/html/?q=x', 'https://www.fnac.es/a1',
                    'https://www.editorial.es/tienda/libro', 'ftp://x.es/a',
                    # Revisión del piloto (23/12): librerías con ficha de catálogo y nuestra propia web.
                    'https://www.libreriainusual.com/es/editorial/penguin-bolsillo/A3D/', 'https://www.bibabuk.es/es/autor/x',
                    'https://www.laratoneralibreria.com/es/autor/x/', 'https://davidportodiaz.com/recomendaciones/autores/x/',
                    'https://www.otrositio.es/es/editorial/penguin-bolsillo/A3D/'):
            self.assertFalse(ep.url_admitida(url), url)
        for url in ('https://es.wikipedia.org/wiki/X', 'https://www.lecturalia.com/autor/1/x', 'https://www.planetadelibros.com/autor/x/1'):
            self.assertTrue(ep.url_admitida(url), url)
        self.assertEqual(ep.desenvolver('https://duckduckgo.com/l/?uddg=https%3A%2F%2Fa.es%2Fb&rut=1'), 'https://a.es/b')

    def test_puertos_reservados_y_9240(self):
        for p in (9223, 9227, 9229, 9237, 9239, 9240, 9263, 9266, 9270, 9275, 9280):
            self.assertIn(p, ep.RESERVADOS)
        self.assertNotIn(ep.puerto_libre(), ep.RESERVADOS)
        with self.assertRaises(ValueError):
            ep.EdgeEscaneo(puerto=9263)
        with self.assertRaises(ValueError):
            ep.gpt('hola', puerto='9240')

    def test_prompt_fijo_versionado(self):
        plantilla = ep.PROMPT.read_text(encoding='utf-8')
        for marca in ('{{NOMBRE}}', '{{SLUG}}', '{{TIPO}}', '{{PAGINAS}}', 'NO busques en internet', '"cita"'):
            self.assertIn(marca, plantilla)
        prompt = ep.construir_prompt(ESCANEO)
        self.assertNotIn('{{', prompt)
        self.assertNotIn('<!--', prompt)
        self.assertIn(PAGINAS[1]['url'], prompt)

    def test_escribir_corrige_en_el_mismo_chat(self):
        enviados = []

        def enviar(pregunta, chat=None):
            enviados.append(chat)
            r = registro() if chat else registro(texto=TEXTO.replace('(2021)', '(2019)'))
            return '```json\n' + json.dumps(r, ensure_ascii=False) + '\n```', 'https://chatgpt.com/c/x'
        r = ep.escribir(ESCANEO, enviar=enviar)
        self.assertEqual(r['fallos'], [])
        self.assertEqual(enviados, [None, 'https://chatgpt.com/c/x'])


class DatosPublicadosTest(unittest.TestCase):
    CAMPOS = {'version', 'tipo', 'slug', 'nombre', 'texto', 'evidencias', 'fuentes', 'fecha_escaneo', 'fecha_revision',
              'paginas_escaneadas', 'motor', 'prompt'}

    def test_formato_de_lo_publicado(self):
        autores = {a['slug']: a['nombre'] for a in json.loads((ROOT / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']}
        sellos = {e['slug']: e['nombre'] for e in json.loads((ROOT / 'data/reading-publishers.json').read_text(encoding='utf-8'))['editoriales']}
        vistos = 0
        for tipo, (carpeta, _) in ep.TIPOS.items():
            for ruta in sorted((ROOT / 'data/posicionamiento-escaneo' / carpeta).glob('*.json')):
                vistos += 1
                with self.subTest(ruta=ruta.name):
                    d = json.loads(ruta.read_text(encoding='utf-8'))
                    self.assertEqual(set(d), self.CAMPOS)
                    self.assertEqual((d['tipo'], d['slug']), (tipo, ruta.stem))
                    self.assertEqual(d['nombre'], (autores if tipo == 'autor' else sellos).get(d['slug']))
                    self.assertEqual(ep.errores_forma(d['texto'], d['nombre']), [])
                    self.assertTrue(2 <= len(d['evidencias']) <= ev.MAX_EVIDENCIAS)
                    fuentes = {f['url'] for f in d['fuentes']}
                    for e in d['evidencias']:
                        self.assertEqual(set(e), {'dato', 'url'})
                        self.assertIn(e['url'], fuentes)
                    for u in fuentes:
                        self.assertTrue(u.startswith('https://') and ep.url_admitida(u), u)
                    self.assertGreaterEqual(len({re.sub(r'^www\.', '', u.split('/')[2]) for u in fuentes}), 2)
                    self.assertRegex(d['fecha_escaneo'], r'^\d{4}-\d{2}-\d{2}$')
                    self.assertEqual(d['prompt'], 'scripts/templates/escaneo-posicionamiento-prompt.md')
        self.assertGreater(vistos, 0, 'el piloto debe dejar al menos un texto validado')

    def test_el_builder_no_lo_publica_aun(self):
        for ruta in (ROOT / 'scripts').glob('build*.py'):
            self.assertNotIn('posicionamiento-escaneo', ruta.read_text(encoding='utf-8'), ruta.name)


if __name__ == '__main__':
    unittest.main()
