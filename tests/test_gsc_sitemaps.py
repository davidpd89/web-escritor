"""Resumen de sitemaps de Search Console: errores al código de salida, avisos solo listados."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('gsc_sitemaps', ROOT / 'scripts/gsc_sitemaps.py')
gsc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gsc)

LEIDO = {'path': gsc.SITEMAP, 'lastSubmitted': '2026-12-04T07:00:00Z', 'lastDownloaded': '2026-12-04T08:00:00Z',
         'isPending': False, 'errors': '0', 'warnings': '2', 'contents': [{'type': 'web', 'submitted': '1500'}]}


class GscSitemapsTest(unittest.TestCase):
    def ejecutar(self, respuesta, *argv):
        llamadas = []

        def falsa(metodo, url, token):
            llamadas.append((metodo, url))
            if metodo != 'GET':
                return {}
            return respuesta.get('hijos', {}) if 'sitemapIndex=' in url else respuesta

        with mock.patch.dict('os.environ', {'GSC_TOKEN': 'x'}, clear=False), mock.patch.object(gsc, 'llamar', falsa):
            return gsc.main(list(argv)), llamadas

    def test_avisos_no_tumban_y_envia_el_sitemap_codificado(self):
        rc, llamadas = self.ejecutar({'sitemap': [LEIDO]})
        self.assertEqual(rc, 0)
        self.assertEqual(llamadas[0][0], 'PUT')
        self.assertTrue(llamadas[0][1].endswith('/sc-domain%3Adavidportodiaz.com/sitemaps/https%3A%2F%2Fdavidportodiaz.com%2Fsitemap.xml'))

    def test_errores_o_lista_vacia_salen_con_1(self):
        self.assertEqual(self.ejecutar({'sitemap': [dict(LEIDO, errors='3')]})[0], 1)
        self.assertEqual(self.ejecutar({})[0], 1)

    def test_los_errores_de_un_hijo_del_indice_tumban(self):
        indice = dict(LEIDO, isSitemapsIndex=True)
        hijo = dict(LEIDO, path='https://davidportodiaz.com/sitemap-libros-3.xml', errors='1')
        rc, llamadas = self.ejecutar({'sitemap': [indice], 'hijos': {'sitemap': [hijo]}})
        self.assertEqual(rc, 1)
        self.assertTrue(llamadas[-1][1].endswith('?sitemapIndex=https%3A%2F%2Fdavidportodiaz.com%2Fsitemap.xml'))
        self.assertEqual(self.ejecutar({'sitemap': [indice], 'hijos': {'sitemap': [dict(hijo, errors='0')]}})[0], 0)

    def test_sin_enviar_solo_consulta(self):
        _rc, llamadas = self.ejecutar({'sitemap': [LEIDO]}, '--sin-enviar')
        self.assertEqual([m for m, _u in llamadas], ['GET'])

    def test_resumen_suma_las_url_enviadas(self):
        filas, errores = gsc.resumen([LEIDO])
        self.assertEqual(errores, 0)
        self.assertIn('| 1500 | - |', filas[-1])
        filas, _ = gsc.resumen([dict(LEIDO, contents=[{'type': 'web', 'submitted': '1500', 'indexed': '900'}])])
        self.assertIn('| 1500 | 900 |', filas[-1])


if __name__ == '__main__':
    unittest.main()
