"""Rendimiento e indexación de Search Console: informativo, solo un fallo de la API sale con 1."""
import importlib.util
import io
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gsc_rendimiento', ROOT / 'scripts/gsc_rendimiento.py')
gsc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gsc)

FILA = {'clicks': 3, 'impressions': 400, 'ctr': 0.0075, 'position': 8.2}
SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://davidportodiaz.com/recomendaciones/libro-a/</loc></url>
<url><loc>https://davidportodiaz.com/recomendaciones/libro-b/</loc></url>
<url><loc>https://davidportodiaz.com/</loc></url>
</urlset>"""


def falsa(metodo, url, token, cuerpo=None):
    if 'urlInspection' in url:
        indexada = cuerpo['inspectionUrl'].endswith('/') and 'libro-b' not in cuerpo['inspectionUrl']
        return {'inspectionResult': {'indexStatusResult': {
            'verdict': 'PASS' if indexada else 'NEUTRAL',
            'coverageState': 'Submitted and indexed' if indexada else 'Discovered - currently not indexed'}}}
    dims = cuerpo['dimensions']
    if cuerpo.get('type') in gsc.SUPERFICIES:
        assert 'scope' not in cuerpo and not (cuerpo['type'] == 'discover' and 'query' in dims), cuerpo
        fila = {'clicks': 4, 'impressions': 80, 'ctr': 0.05}
        return {'rows': [dict(fila, keys=[f'https://davidportodiaz.com/en-{cuerpo["type"]}/'] if dims else [])]}
    if cuerpo.get('scope') == 'generativeAi':
        assert cuerpo.get('type') == 'web' and 'query' not in dims, cuerpo
        if not dims:
            return {'rows': [{'clicks': 2, 'impressions': 70, 'ctr': 0.0286}]}
        return {'rows': [{'keys': ['https://davidportodiaz.com/recomendaciones/libro-ia/'], 'clicks': 2,
                          'impressions': 70, 'ctr': 0.0286}]}
    if not dims:
        return {'rows': [{'clicks': 10, 'impressions': 900, 'ctr': 0.011, 'position': 12.3}]}
    claves = {'query': 'libros | autores', 'page': 'https://davidportodiaz.com/recomendaciones/libro-a/'}
    return {'rows': [dict(FILA, keys=[claves.get(d, d) for d in dims]),
                     dict(FILA, keys=['lejos' for _ in dims], position=35)]}


class GscRendimientoTest(unittest.TestCase):
    def test_oportunidades_solo_posicion_5_a_20_por_impresiones(self):
        filas = [dict(FILA, keys=['a', '/a/'], impressions=10), dict(FILA, keys=['b', '/b/'], impressions=90, clicks=0),
                 dict(FILA, keys=['c', '/c/'], position=2), dict(FILA, keys=['d', '/d/'], position=21)]
        self.assertEqual([f['keys'][0] for f in gsc.oportunidades(filas)], ['/b/', '/a/'])

    def test_oportunidades_junta_las_busquedas_de_una_pagina(self):
        filas = [dict(FILA, keys=[q, '/reset/'], impressions=n, clicks=1, position=p)
                 for q, n, p in (('reset libro', 100, 6), ('reset', 300, 10), ('reset roca', 50, 6), ('reset pdf', 50, 6))]
        [o] = gsc.oportunidades(filas + [dict(FILA, keys=['otra', '/otra/'], impressions=400)], tope=1)
        self.assertEqual((o['impressions'], o['clicks'], o['total_consultas']), (500, 4, 4))
        self.assertAlmostEqual(o['position'], 8.4)
        self.assertEqual(o['consultas'], ['reset', 'reset libro', 'reset pdf'])
        self.assertIn('| /reset/ — reset, reset libro, reset pdf y 1 más | 4 | 500 |', gsc.informe([], [], [], [o], []))

    def test_muestra_incluye_fijas_y_es_reproducible(self):
        urls = [f'https://davidportodiaz.com/r/{i}/' for i in range(50)]
        a, b = gsc.muestra(urls, 5, (2026, 49)), gsc.muestra(urls, 5, (2026, 49))
        self.assertEqual(a, b)
        self.assertEqual(a[:len(gsc.FIJAS)], [gsc.ORIGEN + p for p in gsc.FIJAS])
        self.assertEqual(len(a), len(gsc.FIJAS) + 5)
        self.assertEqual(len(gsc.muestra(urls[:2], 9, 1)), len(gsc.FIJAS) + 2)

    def test_muestra_reparte_por_tipo_de_pagina(self):
        o = gsc.ORIGEN
        urls = ([f'{o}/recomendaciones/libros/l{i}/' for i in range(500)] + [f'{o}/recomendaciones/autores/a{i}/' for i in range(50)]
                + [f'{o}/recomendaciones/generos/g{i}/' for i in range(3)] + [f'{o}/prensa', f'{o}/ai/'])
        elegidas = gsc.muestra(urls, 20, 7)[len(gsc.FIJAS):]
        tipos = [gsc.tipo_de_pagina(u) for u in elegidas]
        self.assertEqual(len(elegidas), 20)
        self.assertEqual(tipos.count('genero'), 3)  # el tipo pequeño entra entero aunque sea el 0,5 %
        self.assertEqual(tipos.count('fija'), 2)
        self.assertGreaterEqual(tipos.count('autor'), 7)
        self.assertEqual(gsc.tipo_de_pagina(o + '/recomendaciones/libros/'), 'fija')
        self.assertEqual(gsc.tipo_de_pagina(o + '/editoriales/sm/'), 'editorial')
        self.assertEqual(gsc.tipo_de_pagina(o + '/recomendaciones/pagina/3/'), 'paginacion')

    def test_sin_sitemaps_locales_lee_el_publicado(self):
        indice = ('<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                  '<sitemap><loc>https://davidportodiaz.com/sitemap-libros-a.xml</loc></sitemap></sitemapindex>')
        pedidas = []

        def get(url):
            pedidas.append(url)
            return indice if url.endswith('/sitemap.xml') else SITEMAP
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(gsc, 'ROOT', Path(tmp)):
            self.assertEqual(len(gsc.urls_del_sitemap(get=get)), 3)
        self.assertEqual(pedidas[0], gsc.SITEMAP_PUBLICADO)

    def test_429_espera_lo_que_pide_retry_after_y_otros_errores_no_reintentan(self):
        esperas, llamadas = [], []

        def abrir(req, timeout):
            llamadas.append(req.full_url)
            if len(llamadas) < 3:
                raise HTTPError(req.full_url, 429, 'cuota', {'Retry-After': '7'}, io.BytesIO(b''))
            return io.BytesIO(b'{"ok": 1}')
        with mock.patch.object(gsc, 'urlopen', abrir):
            self.assertEqual(gsc.llamar('POST', gsc.INSPECCION, 't', {}, dormir=esperas.append), {'ok': 1})
        self.assertEqual(esperas, [7.0, 7.0])

        def prohibido(req, timeout):
            raise HTTPError(req.full_url, 403, 'no', {}, io.BytesIO(b''))
        with mock.patch.object(gsc, 'urlopen', prohibido), self.assertRaises(HTTPError):
            gsc.llamar('GET', gsc.API, 't', dormir=esperas.append)
        self.assertEqual(len(esperas), 2)

    def test_un_corte_de_red_o_un_503_se_reintenta(self):
        fallos = [TimeoutError('corte'), HTTPError(gsc.API, 503, 'no', {}, io.BytesIO(b'')), io.BytesIO(b'{"ok": 1}')]
        esperas = []
        with mock.patch.object(gsc, 'urlopen', side_effect=fallos):
            self.assertEqual(gsc.llamar('GET', gsc.API, 't', dormir=esperas.append), {'ok': 1})
        self.assertEqual(esperas, [1.0, 2.0])

    def test_resultados_enriquecidos_por_tipo_de_pagina(self):
        falta = {'issues': [{'issueMessage': 'Falta «image»', 'severity': 'ERROR'}]}
        respuesta = {'inspectionResult': {'indexStatusResult': {'verdict': 'PASS', 'coverageState': 'Indexed'},
                                          'richResultsResult': {'verdict': 'FAIL', 'detectedItems': [
                                              {'richResultType': 'Breadcrumbs', 'items': [{'name': 'a'}]},
                                              {'richResultType': 'Merchant listings', 'items': [falta, falta]}]}}}
        with mock.patch.object(gsc, 'llamar', lambda *a, **k: respuesta):
            i = gsc.inspeccionar('t', 'https://davidportodiaz.com/recomendaciones/libro-a/')
        self.assertEqual(i['enriquecidos'], {
            'Breadcrumbs': {'elementos': 1, 'problemas': []},
            'Merchant listings': {'elementos': 2, 'problemas': ['ERROR: Falta «image»']}})
        texto = gsc.informe([], [], [], [], [i])
        self.assertIn('| Breadcrumbs | 1 | ninguno |', texto)
        self.assertIn('| Merchant listings | 1 | ERROR: Falta «image» (1) |', texto)
        self.assertNotIn('Resultados enriquecidos', gsc.informe([], [], [], [], [dict(i, enriquecidos={})]))

    def test_inspecciona_varias_a_la_vez_y_conserva_el_orden(self):
        juntas = threading.Barrier(4, timeout=10)  # si fueran de una en una, la barrera vencería

        def lenta(token, url):
            juntas.wait()
            return url
        urls = [str(n) for n in range(8)]
        with mock.patch.object(gsc, 'inspeccionar', lenta):
            self.assertEqual(gsc.inspeccionar_todas('t', urls, a_la_vez=4), urls)

    def test_por_tipo_cuenta_estados_y_canonicas_distintas(self):
        o = gsc.ORIGEN
        filas = [{'url': o + '/recomendaciones/libros/x/', 'cobertura': 'Rastreada: actualmente sin indexar',
                  'canonical_google': o + '/recomendaciones/libros/y/', 'canonical_propia': o + '/recomendaciones/libros/x/'},
                 {'url': o + '/recomendaciones/libros/z/', 'cobertura': 'Enviada e indexada'}]
        fila = gsc.por_tipo(filas)['libro']
        self.assertEqual((fila['total'], fila['canónica distinta'], fila['Enviada e indexada']), (2, 1, 1))

    def test_urls_del_sitemap_lee_hijos_y_salta_xml_roto(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'sitemap-libros-a.xml').write_text(SITEMAP, encoding='utf-8')
            Path(tmp, 'sitemap-roto.xml').write_text('<urlset', encoding='utf-8')
            Path(tmp, 'sitemap.xml').write_text(SITEMAP, encoding='utf-8')
            self.assertEqual(len(gsc.urls_del_sitemap(Path(tmp))), 3)

    def test_main_resume_y_guarda_json_sin_tumbar_por_no_indexadas(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'sitemap-libros-a.xml').write_text(SITEMAP, encoding='utf-8')
            salida, resumen = Path(tmp, 'gsc.json'), Path(tmp, 'resumen.md')
            entorno = {'GSC_TOKEN': 'x', 'GITHUB_STEP_SUMMARY': str(resumen)}
            with mock.patch.dict('os.environ', entorno), mock.patch.object(gsc, 'llamar', falsa), \
                    mock.patch.object(gsc, 'ROOT', Path(tmp)), mock.patch('sys.stdout', io.StringIO()),                     mock.patch('pathlib.Path.cwd', return_value=Path(tmp)):
                rc = gsc.main(['--muestra', '5', '--salida', str(salida)])
                fuera = gsc.main(['--muestra', '-1', '--salida', str(Path(tmp).parent / 'fuera.json')])
            self.assertEqual(rc, 0)
            self.assertEqual(fuera, 2)
            datos = json.loads(salida.read_text(encoding='utf-8'))
            self.assertEqual([(f['keys'], f['consultas']) for f in datos['oportunidades']],
                             [(['https://davidportodiaz.com/recomendaciones/libro-a/'], ['libros | autores'])])
            texto = resumen.read_text(encoding='utf-8')
            self.assertIn('Clics 10', texto)
            self.assertIn(r'libros \| autores', texto)
            self.assertIn('Discovered - currently not indexed', texto)
            self.assertIn('/recomendaciones/libro-b/', texto)
            self.assertIn('Funciones de IA de Google', texto)
            self.assertIn('| /recomendaciones/libro-ia/ | 2 | 70 |', texto)
            self.assertEqual(datos['ia']['totales'][0]['impressions'], 70)
            # Todas las páginas de IA (paginadas), para sumarlas por grupo en scripts/seo_grupos.py.
            self.assertEqual(datos['ia']['todas_las_paginas'][0]['impressions'], 70)

    def test_imagenes_y_discover_salen_aparte_y_si_una_falla_sigue_la_otra(self):
        def sin_discover(metodo, url, token, cuerpo=None):
            if cuerpo and cuerpo.get('type') == 'discover':
                raise HTTPError('u', 400, 'type', {}, io.BytesIO(b'invalid'))
            return falsa(metodo, url, token, cuerpo)
        for llamar, discover in ((falsa, True), (sin_discover, False)):
            salida = io.StringIO()
            with mock.patch.dict('os.environ', {'GSC_TOKEN': 'x', 'GITHUB_STEP_SUMMARY': ''}), \
                    mock.patch.object(gsc, 'llamar', llamar), mock.patch('sys.stdout', salida), \
                    mock.patch('sys.stderr', io.StringIO()):
                self.assertEqual(gsc.main(['--muestra', '-1']), 0)
            self.assertIn('### Google Imágenes', salida.getvalue())
            self.assertIn('| /en-image/ | 4 | 80 |', salida.getvalue())
            self.assertEqual('| /en-discover/ | 4 | 80 |' in salida.getvalue(), discover)

    def test_generative_ai_rechazado_no_tumba_el_informe(self):
        def sin_ia(metodo, url, token, cuerpo=None):
            if cuerpo and cuerpo.get('scope'):
                raise HTTPError('u', 400, 'scope', {}, io.BytesIO(b'invalid scope'))
            return falsa(metodo, url, token, cuerpo)
        salida = io.StringIO()
        with mock.patch.dict('os.environ', {'GSC_TOKEN': 'x', 'GITHUB_STEP_SUMMARY': ''}), \
                mock.patch.object(gsc, 'llamar', sin_ia), mock.patch('sys.stdout', salida), \
                mock.patch('sys.stderr', io.StringIO()):
            self.assertEqual(gsc.main(['--muestra', '-1']), 0)
        self.assertIn('Clics 10', salida.getvalue())
        self.assertNotIn('Funciones de IA', salida.getvalue())

    def test_las_fichas_nuevas_se_miden_por_dias_desde_su_alta(self):
        hoy = gsc.dt.date(2026, 12, 26)
        ficha = 'https://davidportodiaz.com/recomendaciones/libros/obra-{}/'.format
        altas = {i: {'isbn13': i, 'publicado_en': dia} for i, dia in (
            ('9788400000001', '2026-12-18'), ('9788400000002', '2026-12-12'), ('9788400000003', '2026-12-05'),
            ('9788400000004', '2026-12-25'), ('9788400000005', None), ('9788400000006', '2026-12-10'))}
        urls = [ficha(f'978840000000{n}') for n in range(1, 6)] + ['https://davidportodiaz.com/']  # la 6 no está en el sitemap
        tandas = gsc.tandas_de_altas(altas, urls, hoy, 60, 's')
        self.assertEqual({t: sorted(u) for t, u in tandas.items()},
                         {(8, 14): [ficha('9788400000001'), ficha('9788400000002')], (15, 28): [ficha('9788400000003')], (29, 60): []})
        tabla = gsc.tabla_de_tandas(tandas, [{'url': ficha('9788400000001'), 'veredicto': 'PASS'},
                                             {'url': ficha('9788400000002'), 'veredicto': 'NEUTRAL'}])
        self.assertIn('| 8-14 | 2 | 1 (50 %) |', tabla)
        self.assertIn('| 29-60 | 0 | sin altas |', tabla)

    def test_con_el_registro_de_altas_el_informe_lleva_la_tabla(self):
        with tempfile.TemporaryDirectory() as tmp:
            altas = Path(tmp) / 'altas.json'
            altas.write_text(json.dumps({'items': {}}), encoding='utf-8')
            with mock.patch.dict('os.environ', {'GSC_TOKEN': 'x', 'GITHUB_STEP_SUMMARY': ''}), mock.patch.object(gsc, 'llamar', falsa), \
                    mock.patch.object(gsc, 'urls_del_sitemap', lambda: ['https://davidportodiaz.com/']), \
                    mock.patch('sys.stdout', io.StringIO()) as salida:
                self.assertEqual(gsc.main(['--muestra', '0', '--altas', str(altas)]), 0)
        self.assertIn('Fichas nuevas', salida.getvalue())

    def test_las_paginas_que_google_ensena_y_dan_404_salen_en_el_informe(self):
        def fila(ruta, clics, impresiones):
            return {'keys': [gsc.ORIGEN + ruta], 'clicks': clics, 'impressions': impresiones}
        filas = [fila('/viva/', 90, 100), fila('/recomendaciones/libros/ida/', 6, 40),
                 fila('/recomendaciones/libros/ida/#p', 1, 2), fila('/movida/', 3, 9), fila('/sin-respuesta/', 0, 5)]
        codigos = {'/recomendaciones/libros/ida/': 404, '/movida/': 301, '/sin-respuesta/': None}
        p = gsc.paginas_perdidas(filas, [gsc.ORIGEN + '/viva'], lambda u: codigos[u.replace(gsc.ORIGEN, '')])
        self.assertEqual([(r['url'], r['clics'], r['impresiones']) for r in p['rotas']],
                         [(gsc.ORIGEN + '/recomendaciones/libros/ida/', 7, 42)])
        texto = gsc.informe_perdidas(p)
        self.assertIn('1 direcciones dan 404 o 410: 7 clics en 28 días (7.0% del total)', texto)
        self.assertIn('| libro | 1 | 7 | 42 |', texto)
        self.assertIn('1 no contestaron', texto)
        # Sin sitemap no se sabe qué vive: no se acusa a nadie.
        self.assertEqual(gsc.informe_perdidas(gsc.paginas_perdidas(filas, [], lambda _u: 404)), '')

    def test_fallo_de_api_sale_con_1_y_sin_token_con_2(self):
        def rota(*_a, **_k):
            raise HTTPError('u', 403, 'prohibido', {}, io.BytesIO(b'sin permiso'))
        with mock.patch.dict('os.environ', {'GSC_TOKEN': 'x'}), mock.patch.object(gsc, 'llamar', rota), \
                mock.patch('sys.stderr', io.StringIO()):
            self.assertEqual(gsc.main(['--muestra', '-1']), 1)
        with mock.patch.dict('os.environ', {'GSC_TOKEN': ''}), mock.patch('sys.stderr', io.StringIO()):
            self.assertEqual(gsc.main([]), 2)


if __name__ == '__main__':
    unittest.main()
