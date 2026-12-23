"""Contrato: ningún QA de navegador (qa/*.mjs) lleva una lista literal de enlaces de menú (23/12/2026).

#2676 quitó «Géneros» del menú y dos QA lo seguían esperando con una copia a mano: humo rojo en #2686 y #2687.
Los menús salen de data/navigation.json (scripts/build-site-shell.py y scripts/build-section-context-nav.py); el QA
debe leer de ahí o del HTML servido, nunca de un array propio. Se considera lista de menú cualquier array literal con
solo textos y al menos tres etiquetas de menú, o dos si una es «Géneros», la que motivó este contrato (dos títulos
de libro sueltos, como consultas de búsqueda o encabezados de una página, no son un menú).
"""
import json
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
NAV = json.loads((RAIZ / 'data' / 'navigation.json').read_text(encoding='utf-8'))

ARRAY = re.compile(r"\[([^\[\]]*)\]", re.S)
CADENA = re.compile(r"""'([^'\n]*)'|"([^"\n]*)"|`([^`$\n]*)`""")


def etiquetas_de_menu() -> set[str]:
    etiquetas = {'Géneros'}
    for camino in NAV.get('caminos', []):
        for grupo in camino.get('grupos', []):
            etiquetas.update(e['label'] for e in grupo.get('enlaces', []))
    for items in NAV.get('menu', {}).values():
        etiquetas.update(i['label'] for i in items if isinstance(i, dict) and i.get('label'))
    return etiquetas


def listas_literales(texto: str, etiquetas: set[str]) -> list[list[str]]:
    halladas = []
    for m in ARRAY.finditer(texto):
        cuerpo = m.group(1)
        if CADENA.sub('', cuerpo).replace(',', '').strip():
            continue  # no es un array solo de textos
        cadenas = [next(g for g in c.groups() if g is not None) for c in CADENA.finditer(cuerpo)]
        de_menu = [c for c in cadenas if c in etiquetas]
        if len(de_menu) >= 3 or (len(de_menu) >= 2 and 'Géneros' in de_menu):
            halladas.append(de_menu)
    return halladas


class QaSinListasDeMenu(unittest.TestCase):
    def test_etiquetas_cargadas(self):
        self.assertGreater(len(etiquetas_de_menu()), 10)

    def test_detector_ve_la_lista_de_2676(self):
        # Autocomprobación: la copia que dejó rojo el humo debe detectarse.
        copia = "const catalogo = ['Catálogo de libros', 'Géneros', 'Autores', 'Editoriales', 'Atlas literario'];"
        self.assertTrue(listas_literales(copia, etiquetas_de_menu()))

    def test_ningun_qa_tiene_lista_literal_de_menu(self):
        etiquetas = etiquetas_de_menu()
        fallos = {}
        for ruta in sorted((RAIZ / 'qa').rglob('*.mjs')):
            halladas = listas_literales(ruta.read_text(encoding='utf-8'), etiquetas)
            if halladas:
                fallos[ruta.relative_to(RAIZ).as_posix()] = halladas
        self.assertEqual(fallos, {}, 'Lee los enlaces de data/navigation.json o del HTML servido, no de una lista propia')


if __name__ == '__main__':
    unittest.main()
