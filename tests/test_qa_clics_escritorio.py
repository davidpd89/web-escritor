"""Contrato offline de qa/recorrido-clics-escritorio.mjs (jefe19, 16/12/2026).

El recorrido corre contra el sitio vivo en el flujo automático (fuente «escritorio» de scripts/bugs_web.py); aquí se
comprueba lo que no necesita red: que las mutaciones de autocomprobación siguen encajando en reading-catalogue.js
(si el código cambia y la mutación ya no encaja, el recorrido dejaría de demostrar que sabe ponerse rojo) y que el
informe mantiene el formato {hallazgos:[{tipo,detalle,ruta}]} que leen los adaptadores.
"""
import re
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
RECORRIDO = (RAIZ / 'qa' / 'recorrido-clics-escritorio.mjs').read_text(encoding='utf-8')
CATALOGO = (RAIZ / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')


class RecorridoClicsEscritorio(unittest.TestCase):
    def test_mutaciones_encajan_en_el_catalogo(self):
        bloque = RECORRIDO[RECORRIDO.index('const MUTACIONES'):RECORRIDO.index('if (process.env.QA_MUTAR)')]
        patrones = re.findall(r"\[/(.+?)/, '", bloque)
        self.assertEqual(len(patrones), 2, 'se esperaban las dos mutaciones (sin-desactivar, casilla-sin-filtrar)')
        for patron in patrones:
            traducido = patron.replace(chr(92) * 2, chr(92))
            self.assertRegex(CATALOGO, traducido, f'la mutación ya no encaja en reading-catalogue.js: {patron}')

    def test_informe_con_formato_de_bugs_web(self):
        self.assertIn('hallazgos.push({ tipo, detalle, ruta: RUTA })', RECORRIDO)
        self.assertIn('process.exit(hallazgos.length ? 1 : 0)', RECORRIDO)

    def test_invariantes_declarados(self):
        for tipo in ('casilla-sin-filtrar', 'valor-sin-libros-activo', 'ordenar-no-lleva-al-inicio', 'reiniciar-no-restaura'):
            self.assertIn(tipo, RECORRIDO)


if __name__ == '__main__':
    unittest.main()
