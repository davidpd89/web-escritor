"""La puerta de PR omite en release-readiness solo lo que content-index-check ejecuta igual tras cada fusión (ADR 0009)."""
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rr", ROOT / "scripts/release-readiness.py")
rr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rr)
WORKFLOW = (ROOT / ".github/workflows/content-index-check.yml").read_text(encoding="utf-8")


class Cubiertos(unittest.TestCase):
    def test_sin_bandera_corre_todo(self):
        run, skipped = rr.checks_to_run(False)
        self.assertEqual(run, list(rr.CHECKS))
        self.assertEqual(skipped, [])

    def test_omitidos_estan_en_el_workflow_y_el_resto_corre(self):
        run, skipped = rr.checks_to_run(True)
        self.assertTrue(skipped, "debería haber checks cubiertos")
        self.assertEqual(len(run) + len(skipped), len(rr.CHECKS))
        for _label, command in skipped:
            script = command.split()[1]
            self.assertIn(script, WORKFLOW)

    def test_recorridos_que_los_tests_de_mutacion_ya_no_repiten(self):
        # 05/12: test-dom-integrity.py y test-seo-meta-quality.py solo prueban mutaciones con fixtures; el recorrido
        # del sitio real lo hacen estos dos comandos. Si salen de CHECKS (o la PR los omite), nadie recorre el sitio.
        run, skipped = rr.checks_to_run(True)
        cubiertos = {" ".join(c.split()) for _l, c in run + skipped}
        for command in ("python scripts/check-dom-integrity.py", "python scripts/check-seo-meta-quality.py"):
            self.assertIn(command, cubiertos)
        for text in (ROOT / "tests/test-dom-integrity.py", ROOT / "tests/test-seo-meta-quality.py"):
            self.assertNotRegex(text.read_text(encoding="utf-8"), r"check_(?:dom_integrity_sitewide|seo_meta_quality)\(\)",
                                f"{text.name} vuelve a recorrer el sitio entero")

    def test_content_index_corre_tras_cada_fusion(self):
        # 23/12 (ADR 0009): los checks omitidos en la puerta los repite content-index-check en main y de noche. Desde
        # el corte del ADR 0004 (23/12) la lanza main-qa tras cada despliegue en verde con paths ['**'] y la base en
        # su último run: ningún commit de main se queda sin ellos (un filtro de rutas sí podría dejarlo fuera).
        on = WORKFLOW.split("\njobs:")[0]
        self.assertNotIn("\n  push:", on)
        self.assertIn("\n  workflow_dispatch:", on)
        self.assertIn("\n  schedule:", on)
        self.assertNotIn("paths", on)
        inventario = json.loads((ROOT / 'config' / 'qa-main.json').read_text(encoding='utf-8'))['workflows']
        self.assertEqual(inventario['content-index-check.yml']['paths'], ['**'])

    def test_bloques_plegados_y_literales(self):
        text = (
            "steps:\n"
            "  - run: python a.py --x\n"
            "  - run: >\n"
            "      python b.py\n"
            "      --y\n"
            "  - run: |\n"
            "      python c.py\n"
            "      python d.py   --z\n"
            "  - name: otro\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "w.yml"
            path.write_text(text, encoding="utf-8")
            self.assertEqual(
                rr.workflow_commands(path),
                {"python a.py --x", "python b.py --y", "python c.py", "python d.py --z"},
            )

    def test_solo_cuenta_lo_posterior_a_materializar(self):
        text = (
            "steps:\n"
            "  - run: python antes.py\n"
            "  - name: Materializar generados\n"
            "    uses: ./.github/actions/materializar\n"
            "  - run: python despues.py\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "w.yml"
            path.write_text(text, encoding="utf-8")
            self.assertEqual(rr.workflow_commands(path, after_step=rr.MATERIALIZE_STEP), {"python despues.py"})
        self.assertIn(f"- name: {rr.MATERIALIZE_STEP}\n", WORKFLOW)

    def test_la_puerta_usa_la_bandera_solo_en_pull_request_y_postdeploy_no(self):
        # Un workflow_dispatch de la puerta no dispara content-index-check: ahí no se puede omitir nada.
        gate = (ROOT / ".github/workflows/required-merge-gate.yml").read_text(encoding="utf-8")
        self.assertIn("github.event_name == 'pull_request' && '--omitir-cubiertos' || ''", gate)
        self.assertRegex(gate, r"release-readiness\.py[^\n]*\$OMITIR")
        post = (ROOT / ".github/workflows/postdeploy-deep-audit.yml").read_text(encoding="utf-8")
        self.assertNotIn("--omitir-cubiertos", post)
        self.assertTrue(re.search(r"release-readiness\.py", post))


if __name__ == "__main__":
    unittest.main()
