"""Ninguna prueba queda por debajo de `if __name__ == '__main__'`: al lanzar el fichero, `unittest.main()` sale ahí mismo.

27/12/2026: dieciséis ficheros tenían clases o funciones debajo y esas pruebas no se ejecutaban nunca, en verde."""
import ast
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent


def fuera(codigo):
    """Nombres de clases y funciones definidas después del `if __name__ …` de un fichero."""
    cuerpo = ast.parse(codigo).body
    corte = next((i for i, n in enumerate(cuerpo) if isinstance(n, ast.If) and '__name__' in ast.unparse(n.test)), len(cuerpo))
    return [n.name for n in cuerpo[corte + 1:] if isinstance(n, (ast.ClassDef, ast.FunctionDef))]


class TodasSeEjecutanTest(unittest.TestCase):
    def test_el_detector_ve_lo_que_queda_debajo(self):
        self.assertEqual(fuera("if __name__ == '__main__':\n    main()\nclass Perdida: pass"), ['Perdida'])
        self.assertEqual(fuera("class Bien: pass\nif __name__ == '__main__':\n    main()"), [])

    def test_ningun_fichero_deja_pruebas_debajo(self):
        malos = {f.name: x for f in sorted(TESTS.glob('test*.py')) if (x := fuera(f.read_text(encoding='utf-8')))}
        self.assertEqual(malos, {}, 'mueve `if __name__ == "__main__": unittest.main()` al final del fichero')


if __name__ == '__main__':
    unittest.main()
