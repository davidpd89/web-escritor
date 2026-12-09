"""Todo lo que regeneran los constructores de la carga debe poder publicarse (17/11).

La carga del 17/11 terminó sus 138 contratos y paró en el último paso: build-editoriales.py reescribe
editoriales/index.html (lleva la fecha de hoy) y allowed_path solo admitía las fichas de cada sello. La clase de
fallo es «un constructor escribe una ruta que la lista blanca no conoce»: aquí se ejecuta el constructor en un
directorio vacío y se exige que cada fichero que escribe sea publicable.
"""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_publication_paths', ROOT / 'scripts/publish-reading-refresh.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class PublishPathsTest(unittest.TestCase):
    def test_build_editoriales_outputs_are_publishable(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, 'scripts/build-editoriales.py', '--data', 'data/editoriales.json', '--output', tmp],
                           cwd=ROOT, check=True, capture_output=True)
            written = sorted(p.relative_to(tmp).as_posix() for p in Path(tmp).rglob('*') if p.is_file())
        self.assertTrue(written)
        self.assertEqual([p for p in written if not publisher.allowed_path(p)], [])


    def test_posteriores_de_la_regeneracion_son_publicables(self):
        """Lo que la regeneración de una PR de datos escribe tras materializar (autor.html, cifras) debe publicarse.

        09/12: regenerar-pr.yml reescribía autor.html y data/site-human-stats.generated.* al cambiar las cifras del
        catálogo y publish_generated rechazaba la PR de textos («path outside the generated-artifact policy»).
        """
        spec_rr = importlib.util.spec_from_file_location('rr_paths', ROOT / 'scripts/rebase-regenerando.py')
        sys.path.insert(0, str(ROOT / 'scripts'))
        try:
            rr = importlib.util.module_from_spec(spec_rr)
            spec_rr.loader.exec_module(rr)
        finally:
            sys.path.remove(str(ROOT / 'scripts'))
        escritos = []
        for script, *args in rr.POSTERIORES:
            if script != 'build-human-site-stats.py':
                continue  # surprise-content depende solo de data/surprise-content.json, no del catálogo
            for opcion in ('--output', '--json-output', '--inject-into'):
                escritos.append(args[args.index(opcion) + 1])
        self.assertIn('autor.html', escritos)
        self.assertEqual([p for p in escritos if not publisher.allowed_path(p)], [])


if __name__ == '__main__':
    unittest.main()
