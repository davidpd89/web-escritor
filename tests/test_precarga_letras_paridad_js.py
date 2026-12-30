"""La vista esperada de producción precarga las letras igual que el despliegue.

qa/lib/cover-store-view.mjs repite scripts/precarga_letras.py en JS. Sin ese espejo, la auditoría de producción daba
rojo en /prensa (30/12): la página publicada lleva dos <link rel="preload"> que el fuente no tiene.
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from precarga_letras import con_precarga  # noqa: E402

HOJA = '<link rel="stylesheet" href="/assets/v1-fonts.css?v=1">'
UNA = '<link rel="preload" href="/assets/fonts/is-normal-400-latin.woff2" as="font" type="font/woff2" crossorigin>'
CASOS = [
    f'<head>{HOJA}</head><body>x</body>',
    f'<head>{UNA}{HOJA}</head>',
    f'<head><!-- {HOJA} --><title>x</title></head>',
    f'<head><!-- {UNA} --><noscript>{UNA}</noscript>{HOJA}</head>',
    f'<head><script>var a = 1;</script>\r\n{HOJA}\r\n</head>',
    f'<head><title>x</title></head><body>{HOJA}</body>',
    '<p>fragmento</p>',
]
GUION = ("import {expectedPublished} from './qa/lib/cover-store-view.mjs';import fs from 'node:fs';"
         "const s={base:'',stored:new Set(),extra:[],where:{}};"
         "console.log(JSON.stringify(JSON.parse(fs.readFileSync(0,'utf8')).map(t=>expectedPublished(t,{html:true,store:s}))))")


@unittest.skipUnless(shutil.which('node'), 'sin node')
class ParidadJs(unittest.TestCase):
    def test_misma_salida_que_el_despliegue(self):
        casos = CASOS + [(ROOT / 'prensa.html').read_bytes().decode('utf-8')]
        out = subprocess.run(['node', '--input-type=module', '-e', GUION], input=json.dumps(casos), cwd=ROOT,
                             capture_output=True, text=True, encoding='utf-8', check=True).stdout
        self.assertEqual(json.loads(out), [con_precarga(c) for c in casos])
        self.assertNotEqual(con_precarga(casos[-1]), casos[-1])  # /prensa es el caso real


if __name__ == '__main__':
    unittest.main()
