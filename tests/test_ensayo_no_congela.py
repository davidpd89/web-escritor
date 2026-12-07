"""Un ensayo (dry_run) no escribe en main: no cuenta como carga."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import carga_en_curso  # noqa: E402


def run(titulo, flujo=carga_en_curso.WORKFLOW):
    return {'databaseId': 1, 'status': 'queued', 'createdAt': '2026-11-30T13:53:21Z', 'displayTitle': titulo,
            'flujo': flujo}


class EnsayoTests(unittest.TestCase):
    def test_el_ensayo_no_cuenta(self):
        self.assertEqual(carga_en_curso.motivos([run(carga_en_curso.ENSAYO)], []), [])

    def test_una_carga_real_o_sin_titulo_si(self):
        for titulo in ('Reading catalogue intake', '', None):
            with self.subTest(titulo):
                self.assertTrue(carga_en_curso.motivos([run(titulo)], []))

    def test_el_titulo_no_exime_a_otro_flujo(self):
        self.assertTrue(carga_en_curso.motivos([run(carga_en_curso.ENSAYO, 'radar-clock-refresh.yml')], []))

    def test_el_run_name_del_flujo_es_el_que_se_compara(self):
        texto = (ROOT / '.github/workflows' / carga_en_curso.WORKFLOW).read_text(encoding='utf-8')
        self.assertIn("run-name: ${{ inputs.dry_run && '" + carga_en_curso.ENSAYO + "' ||", texto)

    def test_la_consulta_pide_el_titulo(self):
        texto = (ROOT / 'scripts/carga_en_curso.py').read_text(encoding='utf-8')
        self.assertRegex(texto, "'databaseId,status,createdAt[a-z,]*,displayTitle'")


if __name__ == '__main__':
    unittest.main()
