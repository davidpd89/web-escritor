"""El oráculo de paridad (qa/catalogue-filter-reference.mjs) desempata igual que el motor del navegador.

14/12: #2238 añadió al motor «con portada real antes que provisional» ante un empate y no al oráculo; la paridad solo
corre en el carril de datos, así que no se vio hasta que la carga nocturna abrió su PR (20 de 160 consultas distintas:
páginas, precios). Clase de fallo: el motor y su oráculo divergen. Este control compara los criterios de desempate de
ambos en texto, para que un cambio en uno exija tocar el otro sin esperar a la carga.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MOTOR = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
ORACULO = (ROOT / 'qa/catalogue-filter-reference.mjs').read_text(encoding='utf-8')


# Con texto buscado y orden por defecto, ambos ordenan antes por relevancia (#2556); el resto del desempate se compara igual.
# El motor lo hace en dos pasos (orden guardado y, encima, la relevancia con una ordenación estable); el oráculo, en uno.
MOTOR_RELEVANCIA = r'if \(score\) found\.sort\(\(a, b\) => score\.get\(b\) - score\.get\(a\)\);'
ORACULO_RELEVANCIA = r'\(score \? score\.get\(b\) - score\.get\(a\) : 0\) \|\| '
MOTOR_RE = r'found = inOrder\(hits, v, \(a, b\) => compare\(a, b\)(.*?)\), visible'
ORACULO_RE = r'found\.sort\(\(a, b\) => (?:' + ORACULO_RELEVANCIA + r')?compare\(a, b\)(.*?)\);'


def desempates(fuente, patron):
    m = re.search(patron, fuente)
    assert m, 'no se encontró la ordenación final'
    return m.group(1)


class DesempateIgual(unittest.TestCase):
    def test_ambos_ordenan_por_relevancia_o_ninguno(self):
        con_relevancia = [bool(re.search(MOTOR_RELEVANCIA, MOTOR)),
                          bool(re.search(r'sort\(\(a, b\) => ' + ORACULO_RELEVANCIA, ORACULO))]
        self.assertEqual(con_relevancia[0], con_relevancia[1], 'solo uno de los dos ordena por relevancia')

    def test_ambos_ordenan_por_empate_con_portada_y_despues_orden_original(self):
        motor = desempates(MOTOR, MOTOR_RE)
        oraculo = desempates(ORACULO, ORACULO_RE)
        self.assertIn("noCover", motor)
        self.assertIn('sinPortada', oraculo)
        self.assertIn("'noCover' in", ORACULO)
        # Mismo orden de criterios: portada primero, orden de hidratación al final.
        self.assertLess(motor.index('noCover'), motor.index('a.order'))
        self.assertLess(oraculo.index('sinPortada'), oraculo.index('original.get'))

    def test_el_oraculo_no_ignora_ningun_criterio_nuevo_del_motor(self):
        criterios_motor = len(re.findall(r'\|\|', desempates(MOTOR, MOTOR_RE)))
        criterios_oraculo = len(re.findall(r'\|\|', desempates(ORACULO, ORACULO_RE)))
        self.assertEqual(criterios_motor, criterios_oraculo, 'el motor y el oráculo desempatan con distinto número de criterios')


if __name__ == '__main__':
    unittest.main()
