"""Las órdenes de revisión las escribe una persona, no la App (08/12): de un bot las ignoran Codex y CodeRabbit."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import revision_disparos as rd  # noqa: E402
import revision_existente as re_  # noqa: E402


def pr(numero, rama, *comentarios):
    return {'number': numero, 'headRefName': rama,
            'comments': [{'author': {'login': a}, 'body': b} for a, b in comentarios]}


class PendientesTest(unittest.TestCase):
    def test_orden_del_bot_no_cuenta(self):
        prs = [pr(1, 'revision/paquete-1-2026-12-08', ('web-escritor-reparador', '@codex review'))]
        self.assertEqual(rd.pendientes(prs, 'david'), [(1, o) for o in rd.ORDENES])

    def test_ya_pedida_por_la_persona_no_se_repite(self):
        prs = [pr(2, 'revision/paquete-2-2026-12-08', ('david', '@codex review\n'))]
        self.assertEqual(rd.pendientes(prs, 'david'), [(2, '@coderabbitai full review')])

    def test_solo_cabezas_de_revision(self):
        prs = [pr(3, 'revision/base-paquete-3-2026-12-08'), pr(4, 'feat/otra')]
        self.assertEqual(rd.pendientes(prs, 'david'), [])


class MainTest(unittest.TestCase):
    def falso(self, login, prs):
        hechas = []

        def gh(*args):
            if args[:2] == ('api', 'user'):
                return login
            if args[:2] == ('pr', 'list'):
                return json.dumps(prs)
            hechas.append(args)
            return ''
        return gh, hechas

    def test_comenta_solo_con_publicar_y_con_repo_explicito(self):
        gh, hechas = self.falso('david', [pr(5, 'revision/paquete-5-2026-12-08')])
        rd.main([], gh=gh)
        self.assertEqual(hechas, [])
        rd.main(['--publicar'], gh=gh)
        self.assertEqual(len(hechas), 2)
        self.assertTrue(all('--repo' in a for a in hechas))

    def test_un_bot_no_puede_lanzarlo(self):
        gh, _ = self.falso('github-actions[bot]', [])
        with self.assertRaises(SystemExit):
            rd.main(['--publicar'], gh=gh)


class AppSinOrdenesTest(unittest.TestCase):
    def test_la_app_ya_no_escribe_ordenes_que_se_ignoran(self):
        self.assertEqual(re_.DISPAROS, ())


if __name__ == '__main__':
    unittest.main()
