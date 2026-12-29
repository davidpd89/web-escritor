"""Histórico semanal de visibilidad: semanas cerradas, clasificación, fusión sin pérdidas e informe sin inventar."""
import contextlib
import datetime as dt
import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import catalogo_estado  # noqa: E402
import visibilidad as v  # noqa: E402

LUNES = dt.date(2026, 12, 28)


def _cf(bots, muestreo=1.0):
    return {'bots': bots, 'otros_verificados': {}, 'sin_verificar': {}, 'tipos': {}, 'muestreo': muestreo}


def _gsc(impresiones, clics=10):
    bloque = {'clics': clics, 'impresiones': impresiones, 'cobertura': {'clics': 1.0, 'impresiones': 1.0},
              'tipos': {'libro': {'clics': clics, 'impresiones': impresiones, 'paginas': 3}}, 'top': []}
    return {'web': bloque, 'ia': json.loads(json.dumps(bloque))}


class Semanas(unittest.TestCase):
    def test_sabado_a_viernes_cerradas_y_sin_solape(self):
        s = v.semanas_cerradas(LUNES, 3, 3)
        self.assertEqual(s[0], (dt.date(2026, 12, 19), dt.date(2026, 12, 25)))
        self.assertEqual(s[1][1] + dt.timedelta(days=1), s[0][0])

    def test_el_viernes_reciente_espera_a_su_retraso(self):
        sabado = dt.date(2026, 12, 26)
        self.assertEqual(v.semanas_cerradas(sabado, 1, 1)[0][1], dt.date(2026, 12, 25))
        self.assertEqual(v.semanas_cerradas(sabado, 1, 3)[0][1], dt.date(2026, 12, 18))


class Recogida(unittest.TestCase):
    def test_rellena_solo_lo_que_falta_y_un_fallo_no_para_las_demas(self):
        pedidas = []

        def bien(a, b):
            pedidas.append(a.isoformat())
            return {'total': 1}

        def mal(a, b):
            raise v.SinDatos('HTTP 403')
        h = {'semanas': {'2026-12-19': {'goatcounter': {}}}, 'bing_ia': {}}
        nuevo, fallos = v.recoger(h, ['cloudflare', 'goatcounter'], 3, LUNES, {'goatcounter': bien, 'cloudflare': mal})
        self.assertEqual(pedidas, ['2026-12-12', '2026-12-05'])
        self.assertEqual(fallos, ['cloudflare 2026-12-19: HTTP 403'])
        self.assertNotIn('2026-12-19', nuevo['semanas'])

    def test_lo_que_quedo_a_medias_se_repite_y_avisa(self):
        h = {'semanas': {'2026-12-19': {'gsc': {'pendiente': 'x'}}, '2026-12-12': {'gsc': {}}}, 'bing_ia': {}}
        nuevo, fallos = v.recoger(h, ['gsc'], 2, LUNES, {'gsc': lambda a, b: {'pendiente': 'IA caída'}})
        self.assertEqual((list(nuevo['semanas']), fallos), (['2026-12-19'], ['gsc 2026-12-19: IA caída']))
        rehecho, _ = v.recoger(h, ['gsc'], 2, LUNES, {'gsc': lambda a, b: {}}, rehacer=True)
        self.assertEqual(len(rehecho['semanas']), 2)

    def test_sin_sitemap_se_guarda_lo_demas(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), \
                mock.patch.object(v.gsc, 'urls_del_sitemap', side_effect=urllib.error.URLError('x')), \
                mock.patch.dict(v.LECTORES, {'gsc': lambda a, b: _gsc(5)}):
            Path('g.json').write_text('{"inspecciones": []}', encoding='utf-8')
            self.assertEqual(v.main(['--archivo', 'h.json', 'recoger', '--fuentes', 'gsc', '--semanas', '1',
                                     '--gsc-json', 'g.json', '--parcial', 'p.json']), 1)
            fuentes = next(iter(json.loads(Path('p.json').read_text(encoding='utf-8'))['semanas'].values()))
        self.assertEqual(set(fuentes), {'gsc', 'sitio'})

    def test_no_escribe_fuera_del_directorio(self):
        lector = mock.Mock()
        with tempfile.TemporaryDirectory() as tmp, contextlib.chdir(tmp), mock.patch.dict(v.LECTORES, {'gsc': lector}):
            for orden in (['--archivo', '../h.json', 'informe'], ['--archivo', 'h.json', 'informe', '--salida', '../i.md'],
                          ['--archivo', 'h.json', 'recoger', '--fuentes', 'gsc', '--parcial', '../p.json']):
                with self.subTest(orden=orden), self.assertRaisesRegex(SystemExit, 'dentro del directorio'):
                    v.main(orden)
        lector.assert_not_called()

    def test_no_pide_a_cloudflare_lo_que_ya_borro(self):
        pedidas = []
        v.recoger(v._vacio(), ['cloudflare'], 10, LUNES,
                  {'cloudflare': lambda a, b: pedidas.append(a) or {}})
        self.assertGreaterEqual(min(pedidas), LUNES - dt.timedelta(days=v.CF_DIAS))

    def test_fundir_conserva_las_otras_fuentes(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / 'h.json'
            v.guardar({'semanas': {'2026-12-19': {'gsc': {'a': 1}}}}, f)
            v.guardar({'semanas': {'2026-12-19': {'cloudflare': {'b': 2}}, '2026-12-12': {'gsc': {}}}}, f)
            h = v.leer_historico(f)
        self.assertEqual(h['semanas']['2026-12-19'], {'gsc': {'a': 1}, 'cloudflare': {'b': 2}})
        self.assertEqual(list(h['semanas']), ['2026-12-12', '2026-12-19'])

    def test_la_carga_no_borra_el_historico(self):
        self.assertIn(v.FICHERO, catalogo_estado.AJENOS)


class Fuentes(unittest.TestCase):
    def test_goatcounter_mide_los_siete_dias_enteros_de_madrid(self):
        for a, b, esperado in (((2026, 12, 19), (2026, 12, 25), ('2026-12-18T23:00:00Z', '2026-12-25T22:59:59Z')),
                               ((2026, 10, 24), (2026, 10, 30), ('2026-10-23T22:00:00Z', '2026-10-30T22:59:59Z'))):
            r = urllib.parse.parse_qs(v._rango_goat(dt.date(*a), dt.date(*b)))
            self.assertEqual((r['start'][0], r['end'][0]), esperado)

    def test_gsc_conserva_la_web_si_solo_falla_la_ia(self):
        fallan = {'generativeAi'}

        def bloque(token, a, b, alcance):
            if alcance in fallan:
                raise urllib.error.URLError('red')
            return {'clics': 1}
        with mock.patch.dict('os.environ', {'GSC_TOKEN': 'x'}), mock.patch.object(v, '_bloque_gsc', bloque):
            r = v.leer_gsc(dt.date(2026, 12, 19), dt.date(2026, 12, 25))
            self.assertEqual((r['web'], r['ia']), ({'clics': 1}, None))
            self.assertIn('pendiente', r)
            self.assertNotIn('pendiente', v.leer_gsc(dt.date(2026, 5, 9), dt.date(2026, 5, 15)))
            fallan.add(None)
            with self.assertRaises(v.SinDatos):
                v.leer_gsc(dt.date(2026, 12, 19), dt.date(2026, 12, 25))

    def test_nombre_largo_antes_que_corto(self):
        self.assertEqual(v.bot_de('Mozilla/5.0 (compatible; Claude-SearchBot/1.0)'), ('Claude-SearchBot', 'respuesta de IA'))
        self.assertEqual(v.bot_de('GPTBot/1.3')[1], 'entrenamiento')
        self.assertEqual(v.bot_de('Mozilla/5.0 Chrome/140'), (None, None))

    def test_cloudflare_separa_verificados_de_declarados(self):
        def fila(n, ua, estado=200, cat='AI Search'):
            return {'count': n, 'avg': {'sampleInterval': 1},
                    'dimensions': {'userAgent': ua, 'edgeResponseStatus': estado, 'verifiedBotCategory': cat}}
        r = v.resumir_cloudflare({
            'verificados': [fila(90, 'OAI-SearchBot/1.0'), fila(10, 'OAI-SearchBot/1.0', 403), fila(5, 'Otro/1')],
            'declarados': [fila(7, 'PerplexityBot/1.0', cat='')], 't0': [fila(40, 'OAI-SearchBot/1.0')]})
        self.assertEqual(r['bots'], {'OAI-SearchBot': {'proposito': 'respuesta de IA', 'servidas': 90, 'bloqueadas': 10}})
        self.assertEqual(r['sin_verificar'], {'PerplexityBot': 7})
        self.assertEqual(r['otros_verificados'], {'AI Search': 5})
        self.assertEqual(r['tipos'], {'libro': {'respuesta de IA': 40}})

    def test_goatcounter_suma_referentes_y_da_la_pagina_de_llegada(self):
        def pedir(url, token, cuerpo=None):
            if 'stats/total' in url:
                return {'total': 50, 'total_events': 5}
            if 'toprefs?' in url:
                return {'more': False, 'stats': [
                    {'id': 'chatgpt.com', 'name': 'chatgpt.com', 'count': 4}, {'id': 'www.bing.com', 'name': 'www.bing.com', 'count': 2},
                    {'id': '', 'name': '', 'count': 9}, {'id': 'nochatgpt.com', 'name': 'nochatgpt.com', 'count': 3}]}
            self.assertIn('toprefs/chatgpt.com?', url)
            return {'more': False, 'stats': [{'name': '/recomendaciones/autores/x', 'count': 4}, {'name': 'evento', 'count': 1}]}
        import os
        os.environ['GOATCOUNTER_TOKEN'] = 'x'
        self.addCleanup(os.environ.pop, 'GOATCOUNTER_TOKEN', None)
        r = v.leer_goatcounter(LUNES, LUNES, pedir, lambda s: None)
        self.assertEqual((r['total'], r['sin_referente'], r['asistentes'], r['buscadores']),
                         (45, 9, {'ChatGPT': 4}, {'Bing': 2}))
        self.assertEqual(r['tipos_asistentes'], {'autor': 4})

    def test_csv_de_bing_suma_por_tipo_y_no_guarda_consultas(self):
        paginas = v.leer_csv_bing('\ufeffPage,Citations\nhttps://davidportodiaz.com/editoriales/sm,"1,046"\n')
        self.assertEqual(paginas['paginas']['tipos'], {'editorial': 1046})
        consultas = v.leer_csv_bing('Grounding Query;Citations\nlibro secreto;3\n')
        self.assertEqual(consultas, {'consultas': {'citas': 3, 'distintas': 1}})

    def test_csv_desconocido_se_rechaza(self):
        for texto in ('Cosa,Valor\na,1\n', ''):
            with self.assertRaises(v.SinDatos):
                v.leer_csv_bing(texto)


class Informe(unittest.TestCase):
    def test_sin_datos_lo_dice_y_no_da_cifras(self):
        texto = v.informe(v._vacio(), LUNES)
        for fuente in v.RETRASO:
            self.assertIn(f'Faltan datos de **{fuente}**', texto)
        self.assertIn('no se estima', texto)

    def test_avisa_de_bloqueo_real_y_no_del_que_infla_el_muestreo(self):
        def con(muestreo):
            bots = {'Googlebot': {'proposito': 'buscador', 'servidas': 900, 'bloqueadas': 100}}
            return v.avisos({'semanas': {'2026-12-19': {'cloudflare': _cf(bots, muestreo)}}, 'bing_ia': {}})
        self.assertIn('Googlebot', con(1.0)[0])
        self.assertEqual(con(100.0), [])

    def test_caida_solo_con_cuatro_semanas_previas(self):
        h = {'semanas': {'2026-12-19': {'gsc': _gsc(100)}, '2026-12-12': {'gsc': _gsc(1000)}}, 'bing_ia': {}}
        self.assertEqual(v.avisos(h), [])
        for s in ('2026-12-05', '2026-11-28', '2026-11-21'):
            h['semanas'][s] = {'gsc': _gsc(1000)}
        self.assertEqual(len(v.avisos(h)), 2)
        self.assertIn('-90 %', v.informe(h, LUNES))

    def test_un_tipo_que_desaparece_avisa_salvo_si_faltan_filas(self):
        semanas = ('2026-12-19', '2026-12-12', '2026-12-05', '2026-11-28', '2026-11-21')
        h = {'semanas': {s: {'gsc': _gsc(1000)} for s in semanas}, 'bing_ia': {}}
        web = h['semanas']['2026-12-19']['gsc']['web']
        web['tipos'] = {}
        web['cobertura']['impresiones'] = 0.95
        self.assertIn('**libro**: sin filas en Google', v.avisos(h)[0])
        self.assertNotIn(': 0 impresiones', v.avisos(h)[0])
        web['cobertura']['impresiones'] = 0.4
        self.assertIn('no se comparan', v.avisos(h)[0])

    def test_la_indexacion_de_otra_semana_no_se_da_por_actual(self):
        sitio = {'publicadas': {'libro': 777}, 'indexacion': {'libro': {'miradas': 6, 'indexadas': 0}}}
        h = {'semanas': {'2026-12-12': {'gsc': _gsc(9), 'sitio': sitio}, '2026-12-19': {'gsc': _gsc(9)}}, 'bing_ia': {}}
        self.assertEqual(v.avisos(h), [])
        self.assertNotIn('777', v.informe(h, LUNES))

    def test_cada_tipo_tiene_su_nombre(self):
        tipos = {t for t, _ in v.gsc.TIPOS}
        self.assertEqual(len({v.NOMBRES.get(t, t) for t in tipos}), len(tipos))

    def test_porcentaje_sin_base_no_se_da(self):
        self.assertEqual(v._cambio(9, 3), 'poca base')
        self.assertEqual(v._cambio(9, None), '—')


class Automatizacion(unittest.TestCase):
    def test_la_tarea_local_rehace_scripts_y_apunta_al_git_comun(self):
        ps1 = (ROOT / 'scripts/install-visibilidad-task.ps1').read_text(encoding='utf-8')
        self.assertIn('archive --format=tar', ps1)
        for nombre in ('GIT_DIR=', 'AUTOREPAIR_REPO=', 'goatcounter,cloudflare'):
            self.assertIn(nombre, ps1)

    def test_quien_escribe_en_el_repo_no_ve_la_credencial_de_google(self):
        texto = (ROOT / '.github/workflows/gsc-sitemaps.yml').read_text(encoding='utf-8')
        medir, escribir = texto.split('\n  visibilidad:\n')
        self.assertIn('GSC_SA_JSON', medir)
        self.assertNotIn('contents: write', medir)
        self.assertNotIn('GSC_SA_JSON', escribir)
        self.assertIn("github.ref == 'refs/heads/main'", escribir.split('steps:')[0])


if __name__ == '__main__':
    unittest.main()
