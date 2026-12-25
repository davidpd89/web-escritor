"""Una carga recoge todos los puntos de guardado, no uno (25/12/2026: 735 libros preparados esperando en diez ramas).

Repositorio git real con origin desnudo, como en test_reading_checkpoint.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_reading_branch_retry import CATALOGUE, Repo, refresh  # noqa: E402

DIA = '2026-12-25'
ESTADO = 'data/reading-intake-state.json'
BASE = 'abcdef'


def isbn(n):
    return f'97884000000{n:02d}'


def alta(n, titulo):
    return {'id': 'isbn-' + isbn(n), 'isbn13': isbn(n), 'titulo': titulo}


class ReunirGuardados(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Repo(tmp.name)
        os.environ.pop('GITHUB_RUN_ID', None)
        self.avisos = []
        for name, value in (('open_stuck_issue', lambda keep, body: self.avisos.append(keep)),
                            ('sin_tiempo_para_trasladar', lambda origen: False)):
            p = patch.object(refresh, name, value)
            p.start()
            self.addCleanup(p.stop)

    def guardar(self, sufijo, libros, sin_procedencia=()):
        """Un punto de guardado como lo deja una carga: catálogo y procedencia de sus altas sobre el main de entonces."""
        repo = self.repo
        repo.git('fetch', '-q', 'origin')
        repo.git('switch', '-q', '--detach', 'origin/main')
        base = [{'id': i, 'titulo': i.upper()} for i in BASE]
        items = {'isbn13:' + b['isbn13']: {'estado_ingesta': 'publicado', 'libro_id': b['id']}
                 for b in libros if b['id'] not in sin_procedencia}
        repo.write({CATALOGUE: json.dumps({'libros': base + libros}, indent=1) + '\n',
                    ESTADO: json.dumps({'schema_version': 1, 'items': items}, indent=1) + '\n'})
        rama = refresh.CHECKPOINT_PREFIX + DIA + '-' + sufijo
        self.assertEqual(refresh.save_checkpoint(DIA, root=repo.work, branch=rama), rama)
        self.limpiar()
        return rama

    def limpiar(self):
        self.repo.git('reset', '-q', '--hard')
        self.repo.git('clean', '-qfd')

    def en_disco(self):
        doc = json.loads((self.repo.work / CATALOGUE).read_text(encoding='utf-8'))
        return {b['id']: b['titulo'] for b in doc['libros'] if b['id'] not in BASE}

    def reunir(self):
        return refresh.reunir_guardados(DIA, root=self.repo.work)

    def ramas(self):
        return refresh.checkpoints(root=self.repo.work)

    def test_todos_los_puntos_viajan_en_una_carga_y_gana_el_dato_mas_nuevo(self):
        self.guardar('1', [alta(1, 'Uno'), alta(2, 'Dos viejo')])
        self.repo.main_moves({'otro.txt': 'x\n'})  # main avanza entre cargas
        self.guardar('2', [alta(2, 'Dos nuevo'), alta(3, 'Tres')])
        nuevo = self.guardar('3', [alta(4, 'Cuatro')])
        altas, destino = self.reunir()
        esperado = {'isbn-' + isbn(1): 'Uno', 'isbn-' + isbn(2): 'Dos nuevo',
                    'isbn-' + isbn(3): 'Tres', 'isbn-' + isbn(4): 'Cuatro'}
        self.assertEqual(sorted(altas), sorted(esperado))
        self.assertEqual(self.en_disco(), esperado)
        self.assertEqual((destino, self.ramas()), (nuevo, [nuevo]))
        # Y la rama que queda los contiene todos: si la carga se corta aquí, la siguiente no pierde ninguno.
        self.limpiar()
        self.assertEqual(sorted(refresh.carry(destino, root=self.repo.work)), sorted(esperado))
        procedencia = json.loads((self.repo.work / ESTADO).read_text(encoding='utf-8'))['items']
        self.assertEqual(len(procedencia), 4)

    def test_un_punto_que_no_se_puede_trasladar_no_se_lleva_los_demas(self):
        self.guardar('1', [alta(1, 'Uno')])
        roto = self.guardar('2', [alta(2, 'Dos')])
        self.guardar('3', [alta(3, 'Tres')])
        sumar = refresh.sumar

        def falla(branch, **k):
            if branch == roto:
                self.repo.write({CATALOGUE: 'a medias'})
                raise ValueError('blob que falta')
            return sumar(branch, **k)
        with patch.object(refresh, 'sumar', falla):
            altas, _ = self.reunir()
        self.assertEqual(sorted(altas), ['isbn-' + isbn(1), 'isbn-' + isbn(3)])
        self.assertEqual(self.en_disco(), {'isbn-' + isbn(1): 'Uno', 'isbn-' + isbn(3): 'Tres'})
        self.assertEqual(self.avisos, [refresh.STUCK_PREFIX + DIA + '-2'])  # apartado con copia, no perdido
        self.assertTrue(self.repo.git('ls-remote', 'origin', 'refs/heads/' + refresh.STUCK_PREFIX + DIA + '-2'))

    def test_si_no_se_puede_guardar_lo_reunido_no_se_borra_ninguna_rama(self):
        antes = [self.guardar('1', [alta(1, 'Uno')]), self.guardar('2', [alta(2, 'Dos')])]
        with patch.object(refresh, 'save_checkpoint', side_effect=RuntimeError('push rechazado')):
            altas, _ = self.reunir()
        self.assertEqual(len(altas), 2)
        self.assertEqual(self.ramas(), antes)

    def test_un_alta_sin_procedencia_se_aparta_y_el_resto_sigue(self):
        self.guardar('1', [alta(1, 'Uno'), alta(5, 'Sin origen')], sin_procedencia=('isbn-' + isbn(5),))
        self.guardar('2', [alta(2, 'Dos')])
        altas, _ = self.reunir()
        self.assertEqual(sorted(altas), ['isbn-' + isbn(1), 'isbn-' + isbn(2)])
        self.assertEqual(len(self.avisos), 1)

    def test_lo_ya_publicado_se_descarta_y_sin_ramas_no_hay_nada(self):
        self.assertIsNone(self.reunir())
        self.guardar('1', [])  # solo el estado de la ingesta, sin altas
        self.guardar('2', [alta(1, 'Uno')])
        altas, destino = self.reunir()
        self.assertEqual(altas, ['isbn-' + isbn(1)])
        self.assertEqual(self.ramas(), [destino])

    def test_sin_tiempo_para_ninguno_se_aplaza_y_con_alguno_reunido_se_sigue(self):
        antes = [self.guardar('1', [alta(1, 'Uno')]), self.guardar('2', [alta(2, 'Dos')])]
        with patch.object(refresh, 'sin_tiempo_para_trasladar', lambda origen: True):
            self.assertRaises(refresh.SinTiempo, self.reunir)
        with patch.object(refresh, 'sin_tiempo_para_trasladar', lambda origen: origen == antes[0]):
            altas, destino = self.reunir()
        self.assertEqual((altas, destino), (['isbn-' + isbn(2)], antes[1]))
        self.assertEqual(self.ramas(), antes)


if __name__ == '__main__':
    unittest.main()
