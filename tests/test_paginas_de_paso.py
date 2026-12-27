"""27/12: una saga y tres páginas de «parecidos» que dejaron de existir a mitad de la carga quedaron como redirección sin la
política de seguridad que exige test-security-published-csp, y la carga de 5.500 libros se perdió."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('catalogo_paso', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class PaginasDePaso(unittest.TestCase):
    def test_todas_llevan_la_politica_noindex_y_su_destino(self):
        paginas = {'/recomendaciones/': (m.saga_redirect(), m.category_redirect()),
                   '/recomendaciones/un-libro/': (m.parecidos_redirect('/recomendaciones/un-libro/'),)}
        for destino, textos in paginas.items():
            for texto in textos:
                politica, = re.findall(r'http-equiv="Content-Security-Policy" content="([^"]*)"', texto)
                self.assertTrue(all(d in politica for d in ("default-src 'none'", "script-src 'none'", "object-src 'none'", "base-uri 'none'")))
                self.assertIn('noindex,follow', texto)
                self.assertIn(f'content="0; url={destino}"', texto)
                self.assertIn(f'<a href="{destino}">', texto)

    def test_no_queda_ninguna_redireccion_escrita_a_mano(self):
        codigo = (ROOT / 'scripts/build-reading-catalogue.py').read_text(encoding='utf-8')
        self.assertEqual(codigo.count('http-equiv="refresh"'), 1)


if __name__ == '__main__':
    unittest.main()
