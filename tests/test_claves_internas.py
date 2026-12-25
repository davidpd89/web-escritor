"""Toda clave interna que recibe una IA está en la lista de lo que no puede salir en un texto publicado."""
import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('copy_tildes_claves', ROOT / 'scripts/check-copy-tildes.py')
tildes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tildes)


class ClavesInternas(unittest.TestCase):
    def test_ninguna_clave_del_encargo_llega_al_lector(self):
        fuente = (ROOT / 'scripts/reading-texts.py').read_text(encoding='utf-8')
        cuerpo = fuente[fuente.index('\ndef payload('):]
        cuerpo = cuerpo[:cuerpo.index('\ndef ', 5)]
        claves = set(re.findall(r"'([a-z]+(?:_[a-z]+)+)'", cuerpo))
        self.assertIn('genero_amazon', claves)
        for clave in sorted(claves):
            with self.subTest(clave=clave):
                self.assertNotIn(clave, tildes.clean_generated(f'Una historia de {clave} con dos hermanas.') or '')

    def test_un_nombre_con_guion_bajo_que_no_es_clave_se_conserva(self):
        texto = 'Ir_Zu vuelve al bosque y Falt_n lo espera.'
        self.assertEqual(tildes.clean_generated(texto), texto)


if __name__ == '__main__':
    unittest.main()
