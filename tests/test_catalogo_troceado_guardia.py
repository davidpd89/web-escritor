"""Nadie lee el catálogo real a mano: siempre por `reading_catalogue_store` (Python) o `qa/lib/reading-catalogue.mjs`.

1/12/2026: al trocear `data/reading-catalogue.json` en `data/reading-catalogue/`, 9 tests y un checkout disperso que
lo abrían con `json.loads(... .read_text())` cayeron con FileNotFoundError. Esta guardia cubre la clase: cualquier
lectura directa del catálogo del repo (ruta con `ROOT`, `readFileSync`, `git show <ref>:data/reading-catalogue.json`).
Los fixtures en directorios temporales (`root / ...` en minúscula) escriben la forma antigua a propósito y no cuentan.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIRECTORIOS = ('scripts', 'qa', 'tests', 'research')
PERMITIDOS = {'scripts/reading_catalogue_store.py', 'qa/lib/reading-catalogue.mjs', 'tests/test_catalogo_troceado_guardia.py',
              'tests/test_check_reading_data_cobertura.py',  # este lleva el patrón como texto de un caso de prueba
              # Lee a propósito las dos formas (fichero único y trozos) y corre suelto en la puerta, antes de instalar nada.
              'scripts/check-catalogue-shrink.py'}
# Líneas sueltas que nombran el catálogo sin leerlo: (fichero, fragmento de la línea).
LINEAS_PERMITIDAS = {
    ('scripts/check-reading-data.py', 'AMPLIA_RASTROS'),  # busca la cadena en el código de los tests, no lee el catálogo
}
PATRONES = (
    re.compile(r"ROOT\b[^\n]*reading-catalogue\.json['\"]\)?\s*\)?\.(read_text|read_bytes|open)\("),
    re.compile(r"open\(\s*ROOT\b[^\n]*reading-catalogue\.json"),
    re.compile(r"readFileSync\([^\n]*reading-catalogue\.json"),
)
# `git show` en tests trabaja sobre repos temporales con la forma antigua; en scripts y QA leería el de verdad.
GIT_SHOW = re.compile(r"(origin/main|HEAD):data/reading-catalogue\.json")
# 2/12/2026: la CI de #1702 cayó en lecturas indirectas que la versión anterior no veía: una constante del catálogo
# (`CATALOG = Path('data/reading-catalogue.json')`, `reading_quarantine.CATALOGUE`) leída con un lector genérico
# (`json_read`, `read_json`, `read_text`...). Fuera de tests, cualquier lector que no sea el store y reciba una
# constante del catálogo (propia o `modulo.CATALOG*`) cuenta como lectura a mano.
CONSTANTE = re.compile(r"^\s*([A-Z_][A-Z0-9_]*)\s*(?::[^=]+)?=[^=][^\n]*reading-catalogue\.json")
LECTOR = re.compile(r"\b(read_text|read_bytes|json\.loads?|json_read|read_json|load_json|readFileSync|open)\(")


class CatalogoTroceado(unittest.TestCase):
    def test_nadie_lee_el_catalogo_a_mano(self):
        fallos = []
        for carpeta in DIRECTORIOS:
            for path in (ROOT / carpeta).rglob('*'):
                if path.suffix not in ('.py', '.mjs', '.js') or 'node_modules' in path.parts:
                    continue
                rel = path.relative_to(ROOT).as_posix()
                if rel in PERMITIDOS:
                    continue
                lineas = path.read_text(encoding='utf-8', errors='replace').splitlines()
                constantes = {m.group(1) for linea in lineas if (m := CONSTANTE.match(linea))}
                indirecta = re.compile(r"\.CATALOG(UE)?\b" + ''.join(rf"|\b{c}\b" for c in constantes))
                for n, linea in enumerate(lineas, 1):
                    if any(rel == f and frag in linea for f, frag in LINEAS_PERMITIDAS):
                        continue
                    fuera_de_tests = carpeta != 'tests'
                    a_mano = fuera_de_tests and 'catalogue_store' not in linea and LECTOR.search(linea) and indirecta.search(linea)
                    if any(p.search(linea) for p in PATRONES) or (fuera_de_tests and GIT_SHOW.search(linea)) or a_mano:
                        fallos.append(f'{rel}:{n}: {linea.strip()[:120]}')
        self.assertEqual(fallos, [], 'Leer el catálogo con reading_catalogue_store (o qa/lib/reading-catalogue.mjs):\n'
                         + '\n'.join(fallos))


if __name__ == '__main__':
    unittest.main()
