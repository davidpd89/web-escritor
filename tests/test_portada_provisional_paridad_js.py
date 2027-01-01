"""Los QA de navegador cuentan los libros con página con la misma regla que el generador (en_la_web).

qa/lib/reading-catalogue.mjs repite portada_provisional.en_la_web en JS. Si se separan, el QA espera fichas que no
se generan (23/12: 26032 !== 28156 en el humo del catálogo, #2703). Casos sintéticos, sin catálogo real.
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import portada_provisional  # noqa: E402

CASOS = [
    {'estado': 'publicado'},
    {'estado': 'borrador'},
    {'estado': 'publicado', 'portada_fuente_url': 'https://www.todostuslibros.com/libros/x'},
    {'estado': 'publicado', 'portada_fuente_url': 'https://WWW.TODOSTUSLIBROS.COM/libros/x'},
    {'estado': 'publicado', 'portada_fuente_url': 'https://www.todostuslibros.com/x', 'portada_sustituida': True},
    {'estado': 'publicado', 'autorizacion_o_base_uso': portada_provisional.GENERATED_BASIS + ' (Amazon)'},
    {'estado': 'publicado', 'portada_fuente_url': 'https://m.media-amazon.com/images/I/x.jpg'},
    {'estado': 'publicado', 'portada_fuente_url': 'no es una url'},
    {'estado': 'publicado', 'portada_fuente_url': None, 'autorizacion_o_base_uso': None},
    {'estado': 'listo', 'autorizacion_o_base_uso': 'Cubierta oficial'},
    {'estado': 'publicado', 'autopublicado': True},
    {'estado': 'publicado', 'autopublicado': True, 'portada_sustituida': True},
    {'estado': 'publicado', 'autopublicado': False},
    {'estado': 'publicado', 'autopublicado': True, 'isbn13': '9788400000004'},
    *({'estado': 'publicado', 'autopublicado': True, 'isbn13': i}
      for i in sorted(portada_provisional.AUTOPUBLICADOS_CON_PAGINA)),
    {'estado': 'publicado', 'titulo': 'Untitledja4687'},
    {'estado': 'publicado', 'titulo': ' Untitled Sl6101 '},
    {'estado': 'publicado', 'titulo': 'Untitled'},
]


class ParidadJs(unittest.TestCase):
    def test_constantes_iguales(self):
        src = (ROOT / 'qa/lib/reading-catalogue.mjs').read_text(encoding='utf-8')
        self.assertIn(json.dumps(list(portada_provisional.COVER_HOSTS)).replace('"', "'"), src)
        self.assertIn(f"'{portada_provisional.GENERATED_BASIS}'", src)

    @unittest.skipUnless(shutil.which('node'), 'sin node')
    def test_misma_decision_en_js(self):
        codigo = ("import fs from 'node:fs'; import {enLaWeb} from './qa/lib/reading-catalogue.mjs';"
                  "const casos = JSON.parse(fs.readFileSync(0, 'utf8'));"
                  "console.log(JSON.stringify(casos.map(enLaWeb)));")
        salida = subprocess.run(['node', '--input-type=module', '-e', codigo], input=json.dumps(CASOS),
                                cwd=ROOT, capture_output=True, text=True, timeout=60, check=True).stdout
        self.assertEqual(json.loads(salida), [portada_provisional.en_la_web(c) for c in CASOS])


if __name__ == '__main__':
    unittest.main()
