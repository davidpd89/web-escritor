"""Un ensayo (dry_run) no escribe en main: no congela las PR ni cuenta como carga."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import carga_en_curso  # noqa: E402
import congelar_main  # noqa: E402


def run(titulo):
    return {'databaseId': 1, 'status': 'queued', 'createdAt': '2026-11-30T13:53:21Z', 'displayTitle': titulo}


class EnsayoTests(unittest.TestCase):
    def activas(self, titulo, flujo=congelar_main.CARGA):
        return congelar_main.activas(lambda _f: [run(titulo)], (flujo,))

    def test_el_ensayo_no_congela(self):
        self.assertEqual(self.activas(congelar_main.ENSAYO), [])
        self.assertEqual(carga_en_curso.motivos([run(carga_en_curso.ENSAYO)], []), [])

    def test_una_carga_real_o_sin_titulo_si(self):
        for titulo in ('Reading catalogue intake', '', None):
            with self.subTest(titulo):
                self.assertTrue(self.activas(titulo))
                self.assertTrue(carga_en_curso.motivos([run(titulo)], []))

    def test_el_titulo_no_exime_a_otro_flujo(self):
        self.assertTrue(self.activas(congelar_main.ENSAYO, 'radar-clock-refresh.yml'))

    def test_el_run_name_del_flujo_es_el_que_se_compara(self):
        texto = (ROOT / '.github/workflows' / congelar_main.CARGA).read_text(encoding='utf-8')
        self.assertIn("run-name: ${{ inputs.dry_run && '" + congelar_main.ENSAYO + "' ||", texto)
        self.assertEqual(carga_en_curso.ENSAYO, congelar_main.ENSAYO)

    def test_las_consultas_piden_el_titulo(self):
        for nombre in ('congelar_main', 'carga_en_curso'):
            texto = (ROOT / f'scripts/{nombre}.py').read_text(encoding='utf-8')
            self.assertRegex(texto, "'databaseId,status,createdAt[a-z,]*,displayTitle'")
