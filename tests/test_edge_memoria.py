"""Solo se renueva el proceso gráfico hinchado de un Edge de trabajo."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import edge_memoria  # noqa: E402


def p(pid, padre, mb, orden):
    return {'ProcessId': pid, 'ParentProcessId': padre, 'mb': mb, 'CommandLine': orden}


LISTA = [p(1, 0, 300, 'msedge.exe --remote-debugging-port=9275'), p(2, 1, 1400, 'msedge.exe --type=gpu-process'),
         p(3, 1, 900, 'msedge.exe --type=renderer --remote-debugging-port=9275'),
         p(4, 0, 300, 'msedge.exe'), p(5, 4, 2000, 'msedge.exe --type=gpu-process'),
         p(6, 0, 300, 'msedge.exe --remote-debugging-port=9232'), p(7, 6, 2000, 'msedge.exe --type=gpu-process'),
         p(8, 0, 300, 'msedge.exe --remote-debugging-port=9239'), p(9, 8, 120, 'msedge.exe --type=gpu-process'), p(10, 8, 5, None)]


def callado(_texto):
    pass


class EdgeMemoria(unittest.TestCase):
    def test_solo_el_grafico_hinchado_de_los_nuestros(self):
        muertos = []
        self.assertEqual(edge_memoria.renovar(avisar=callado, listar=lambda: LISTA, matar=muertos.append), 1)
        self.assertEqual(muertos, [2])

    def test_un_fallo_al_mirar_no_para_a_quien_llama(self):
        def falla():
            raise OSError('sin powershell')
        self.assertEqual(edge_memoria.renovar(avisar=callado, listar=falla), 0)

    def test_ver_no_toca_nada(self):
        muertos = []
        edge_memoria.renovar(ver=True, avisar=callado, listar=lambda: LISTA, matar=muertos.append)
        self.assertEqual(muertos, [])


if __name__ == '__main__':
    unittest.main()
