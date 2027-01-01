"""Lo que se lee de la web de una editorial antes de encargar su ficha."""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import editoriales_web as ew  # noqa: E402

BASE = 'https://www.sellonorte.es/'
HISTORIA = 'Sello Norte nació en Oviedo en 1978 de la mano de dos libreras que querían publicar novela negra escrita en asturiano. ' * 5


def web(paginas):
    def traer(url):
        if url not in paginas:
            raise OSError(url)
        return paginas[url].encode(), url
    return traer


class WebDeEditorialTest(unittest.TestCase):
    def test_elige_las_paginas_que_hablan_de_ella(self):
        html = ''.join(f'<a href="{u}">{t}</a>' for u, t in [
            ('/quienes-somos', 'Quiénes somos'), ('/colecciones', 'Colecciones'), ('/manuscritos', 'Envío de originales'),
            ('/eventos/presentacion-de-un-libro', 'Presentación'), ('/la-coleccion-de-historias-perdidas_1', 'La colección de historias perdidas'),
            ('/presentacion-de-la-novela', 'Ver'), ('/politica-de-privacidad', 'Privacidad'), ('https://otra.es/quienes-somos', 'Quiénes somos')])
        self.assertEqual([x.removeprefix(BASE) for x in ew.enlaces(html, BASE)], ['quienes-somos', 'manuscritos', 'colecciones'])

    def test_lee_guarda_y_no_repite_el_pie(self):
        paginas = {BASE: '<a href="/historia">Historia</a><p>Calle Mayor, Oviedo</p>', BASE + 'historia': f'<p>{HISTORIA}</p><p>Calle Mayor, Oviedo</p>'}
        with tempfile.TemporaryDirectory() as tmp:
            x = ew.de('sello-norte', 'Sello Norte', BASE, Path(tmp), dt.date(2027, 1, 1), web(paginas))
            self.assertEqual(x['paginas'][0]['url'], BASE + 'historia')
            self.assertEqual(sum('Calle Mayor' in p['texto'] for p in x['paginas']), 1)
            self.assertEqual(ew.de('sello-norte', 'Sello Norte', BASE, Path(tmp), dt.date(2027, 2, 1), web({})), x)  # de la copia

    def test_respeta_robots(self):
        paginas = {BASE: f'<p>{HISTORIA}</p>', BASE + 'robots.txt': 'User-agent: *\nDisallow: /'}
        self.assertEqual(ew.leer_web(BASE, web(paginas)), [])

    def test_una_web_caida_se_reintenta_a_la_semana(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(ew.de('sello-norte', 'Sello Norte', BASE, Path(tmp), dt.date(2027, 1, 1), web({}))['caida'], 'OSError')
            self.assertIsNotNone(ew.guardada('sello-norte', Path(tmp), dt.date(2027, 1, 5)))
            self.assertIsNone(ew.guardada('sello-norte', Path(tmp), dt.date(2027, 1, 9)))

    def test_copiado_no_confunde_una_lista_de_nombres(self):
        self.assertTrue(ew.copiado(HISTORIA[:160], [{'texto': HISTORIA}]))
        lista = 'Ana Ruiz, Luis Mora, Eva Sanz, Juan Gil, Rosa Vega, Pedro Cano, Marta León, Hugo Paz'
        self.assertEqual(ew.copiado(lista, [{'texto': lista}]), '')


if __name__ == '__main__':
    unittest.main()
