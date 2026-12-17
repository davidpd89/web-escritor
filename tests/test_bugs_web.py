"""Bucle cerrado de bugs de la web (jefe16): agrupar por causa, huella estable, abrir/actualizar/cerrar/reabrir."""
import importlib.util
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('bugs_web', ROOT / 'scripts' / 'bugs_web.py')
bw = importlib.util.module_from_spec(spec)
sys.modules['bugs_web'] = bw
spec.loader.exec_module(bw)

LECTOR = {'paginas': 3, 'hallazgos': [
    {'ruta': '/a/', 'vp': 'movil', 'tipo': 'consola', 'detalle': 'Failed to load https://x.test/img/1.png 404'},
    {'ruta': '/b/', 'vp': 'movil', 'tipo': 'consola', 'detalle': 'Failed to load https://x.test/img/22.png 404'},
    {'ruta': '/b/', 'vp': 'escritorio', 'tipo': 'consola', 'detalle': 'Failed to load https://x.test/img/9.png 404'},
    {'ruta': '/c/', 'vp': 'movil', 'tipo': 'desbordamiento', 'detalle': 'scrollWidth 500 > 390'},
    {'ruta': '/c/', 'vp': 'movil', 'tipo': 'fuera-de-pantalla', 'detalle': '.logo'},
]}


class Agrupar(unittest.TestCase):
    def test_misma_causa_en_muchas_urls_es_una_sola_issue(self):
        grupos = {g['clase']: g for g in bw.agrupar('lector', LECTOR)}
        self.assertEqual(grupos['consola']['total'], 3)
        self.assertEqual(sorted(grupos['consola']['donde']), ['/a/', '/b/'])
        self.assertEqual(len(grupos), 3)

    def test_la_huella_no_depende_de_numeros_ni_de_urls(self):
        self.assertEqual(bw.huella('lector', 'desbordamiento', 'scrollWidth 500 > 390'),
                         bw.huella('lector', 'desbordamiento', 'scrollWidth 612 > 320'))
        self.assertNotEqual(bw.huella('lector', 'consola', 'x'), bw.huella('interacciones', 'consola', 'x'))

    def test_rutas_distintas_de_una_misma_seccion_son_una_causa(self):
        # primera pasada (16/12): «404 /editoriales/<slug>/» abría una issue por editorial
        datos = {'hallazgos': [{'ruta': '/x/', 'tipo': 'peticion', 'detalle': f'404 /editoriales/{s}/'}
                               for s in ('alfaguara', 'alamut', 'akelarre')]
                 + [{'ruta': '/x/', 'tipo': 'peticion', 'detalle': '404 /recomendaciones/page-order/480.js'}]}
        self.assertEqual(sorted(g['total'] for g in bw.agrupar('lector', datos)), [1, 3])

    def test_enlaces_y_seo_agrupan_por_clase(self):
        enlaces = {'hallazgos': [{'clase': 'enlace_roto', 'url': '/x/'}, {'clase': 'enlace_roto', 'url': '/y/'}]}
        self.assertEqual([g['total'] for g in bw.agrupar('enlaces', enlaces)], [2])
        seo = {'ejemplos': {'canonical_roto': [['/a/', '404'], ['/b/', '404']], 'soft_404': []}}
        self.assertEqual([(g['clase'], g['total']) for g in bw.agrupar('seo', seo)], [('canonical_roto', 2)])

    def test_diseno_se_etiqueta_aparte(self):
        grupos = {g['clase']: g for g in bw.agrupar('lector', LECTOR)}
        self.assertTrue(grupos['fuera-de-pantalla']['diseno'])
        self.assertFalse(grupos['desbordamiento']['diseno'])


def issue(n, g, estado='OPEN', cuerpo=None):
    return {'number': n, 'state': estado, 'body': bw.cuerpo(g) if cuerpo is None else cuerpo, 'title': bw.titulo(g),
            'labels': [{'name': 'bug-web'}], 'createdAt': '2026-12-10T00:00:00Z', 'closedAt': None}


class Decidir(unittest.TestCase):
    def setUp(self):
        self.g = bw.agrupar('lector', LECTOR)

    def test_huella_nueva_abre_issue(self):
        acciones = bw.decidir(self.g, [], {'lector'})
        self.assertEqual([a[0] for a in acciones], ['crear'] * 3)

    def test_tormenta_de_causas_nuevas_se_limita(self):
        grupos = [dict(self.g[0], huella=f'{i:012x}') for i in range(bw.MAX_NUEVAS + 7)]
        self.assertEqual(len(bw.decidir(grupos, [], {'lector'})), bw.MAX_NUEVAS)

    def test_sin_cambios_no_hace_nada(self):
        existentes = [issue(i + 1, g) for i, g in enumerate(self.g)]
        self.assertEqual(bw.decidir(self.g, existentes, {'lector'}), [])

    def test_cambia_el_recuento_actualiza(self):
        existentes = [issue(i + 1, g) for i, g in enumerate(self.g)]
        self.g[0]['total'] += 5
        self.assertEqual([a[0] for a in bw.decidir(self.g, existentes, {'lector'})], ['actualizar'])

    def test_desaparece_se_cierra_solo_si_la_fuente_corrio(self):
        existentes = [issue(1, self.g[0])]
        self.assertEqual(bw.decidir(self.g[1:], existentes, {'lector'})[-1][:2], ('cerrar', 1))
        self.assertEqual([a for a in bw.decidir([], existentes, {'seo'}) if a[0] == 'cerrar'], [])

    def test_cerrada_que_vuelve_se_reabre(self):
        acciones = bw.decidir(self.g[:1], [issue(7, self.g[0], 'CLOSED')], {'lector'})
        self.assertEqual(acciones[0][:2], ('reabrir', 7))

    def test_aplicar_crea_con_etiqueta_diseno_david(self):
        llamadas = []
        bw.aplicar([('crear', g) for g in self.g], lambda *a: llamadas.append(a) or '')
        con_diseno = [a for a in llamadas if 'diseño-david' in a]
        self.assertEqual(len(con_diseno), 1)
        self.assertTrue(all('bug-web' in a for a in llamadas))


class Escritorio(unittest.TestCase):
    """Fuente `escritorio` (qa/recorrido-clics-escritorio.mjs): {base, hallazgos:[{tipo, detalle, ruta}]}."""

    def test_un_hallazgo_pasa_al_formato_comun(self):
        datos = {'base': 'publicada', 'hallazgos': [
            {'tipo': 'casilla', 'detalle': 'género 3 no marca', 'ruta': '/recomendaciones/'}]}
        (g,) = bw.agrupar('escritorio', datos)
        self.assertEqual((g['fuente'], g['clase'], g['total'], g['donde']),
                         ('escritorio', 'casilla', 1, ['/recomendaciones/']))
        self.assertFalse(g['diseno'])
        self.assertIn('recorrido-clics-escritorio', bw.cuerpo(g))

    def test_salida_vacia_no_da_causas(self):
        self.assertEqual(bw.agrupar('escritorio', {'base': 'publicada', 'hallazgos': []}), [])
        self.assertEqual(bw.agrupar('escritorio', {}), [])


class Metricas(unittest.TestCase):
    def test_abiertos_cerrados_y_edad_media(self):
        ahora = datetime(2026, 12, 16, tzinfo=timezone.utc)
        issues = [
            {'state': 'OPEN', 'createdAt': '2026-12-14T00:00:00Z', 'labels': [{'name': 'en-cola'}]},
            {'state': 'OPEN', 'createdAt': '2026-12-12T00:00:00Z', 'labels': []},
            {'state': 'CLOSED', 'createdAt': '2026-12-01T00:00:00Z', 'labels': []},
        ]
        m = bw.calcular_metricas(issues, ahora)
        self.assertEqual((m['abiertos'], m['cerrados'], m['edad_media_dias'], m['en_cola']), (2, 1, 3.0, 1))


if __name__ == '__main__':
    unittest.main()
