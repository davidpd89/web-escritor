"""Ningún cambio de robots.txt vuelve a cerrar el paso a un buscador o agente de IA útil (D2, 23/12/2026).

La política y el evaluador RFC 9309 están en scripts/robots_politica.py. El fixture es el bloque gestionado que
Cloudflare anteponía en producción el 23/12: sirve para comprobar que nuestros grupos lo neutralizan mientras siga
activo en el panel.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import robots_politica as rp  # noqa: E402

ROBOTS = (ROOT / 'robots.txt').read_text(encoding='utf-8')
CLOUDFLARE = (ROOT / 'tests/fixtures/robots-cloudflare-gestionado-2026-12-23.txt').read_text(encoding='utf-8')


class PoliticaRobotsTest(unittest.TestCase):
    def test_el_robots_del_repo_cumple_la_politica(self):
        self.assertEqual(rp.fallos(ROBOTS), [])

    def test_sin_disallow_que_cierre_algo(self):
        cerrojos = [r for g in rp.grupos(ROBOTS) for r in g['reglas'] if r[0] == 'disallow' and r[1]]
        self.assertEqual(cerrojos, [], 'la web no tiene rutas que vetar: un Disallow necesita política nueva')

    def test_con_el_bloque_de_cloudflare_delante_siguen_permitidos(self):
        self.assertEqual(rp.fallos(CLOUDFLARE + '\n' + ROBOTS, explicitos=False), [])

    def test_el_evaluador_detecta_el_bloque_de_cloudflare_solo(self):
        self.assertFalse(rp.permitido(CLOUDFLARE, 'GPTBot', '/'))
        self.assertFalse(rp.permitido(CLOUDFLARE, 'Amazonbot', '/recomendaciones/'))
        self.assertTrue(rp.permitido(CLOUDFLARE, 'Googlebot', '/'))

    def test_un_bloqueo_futuro_falla(self):
        casos = {
            # Un Disallow más largo que el Allow: / sí cierra la ruta aunque el agente siga en nuestro grupo.
            'Googlebot': ROBOTS + '\nUser-agent: Googlebot\nDisallow: /recomendaciones/\n',
            # Cambiar el Allow del grupo explícito cierra a todos sus agentes.
            'OAI-SearchBot': ROBOTS.replace('Allow: /', 'Disallow: /', 1),
            # Sacar a un buscador del grupo y cerrar el comodín.
            'Bingbot': ROBOTS.replace('User-agent: Bingbot\n', '').replace('Allow: /\n\nSitemap', 'Disallow: /\n\nSitemap'),
        }
        for agente, texto in casos.items():
            self.assertTrue(any(f.startswith(f'{agente} bloqueado') for f in rp.fallos(texto)), agente)

    def test_reglas_rfc9309(self):
        texto = 'User-agent: X\nDisallow: /a\nAllow: /a/b\nDisallow: /*.pdf$\n'
        self.assertFalse(rp.permitido(texto, 'x', '/a/c'))
        self.assertTrue(rp.permitido(texto, 'X', '/a/b/c'))
        self.assertFalse(rp.permitido(texto, 'X', '/d/e.pdf'))
        self.assertTrue(rp.permitido(texto, 'X', '/d/e.pdf?x'))
        self.assertTrue(rp.permitido(texto, 'Otro', '/a'))
        self.assertTrue(rp.permitido('User-agent: X\nDisallow: /\nUser-agent: X\nAllow: /\n', 'X', '/'))

    def test_content_signal_abierto_en_todos_los_grupos(self):
        for g in rp.grupos(ROBOTS):
            self.assertIn(rp.CONTENT_SIGNAL, [rp.senales(s) for s in g['senales']], g['agentes'])

    def test_grupos_sin_huecos(self):
        # Los analizadores de estilo 1994 (y tests/test-root-discovery-regression.py) cierran el grupo en una línea
        # vacía o de solo comentario: entre un User-agent y su primera regla solo caben User-agent y Content-Signal.
        abierto = False
        for n, linea in enumerate(ROBOTS.splitlines(), 1):
            clave = linea.split(':', 1)[0].strip().lower() if ':' in linea.split('#', 1)[0] else ''
            if clave == 'user-agent':
                abierto = True
            elif clave in ('allow', 'disallow'):
                abierto = False
            elif abierto:
                self.assertEqual(clave, 'content-signal', f'robots.txt:{n} hueco dentro de un grupo: {linea!r}')

    def test_sitemap_canonico(self):
        self.assertIn(f'Sitemap: {rp.ORIGEN}/sitemap.xml', ROBOTS)


if __name__ == '__main__':
    unittest.main()
