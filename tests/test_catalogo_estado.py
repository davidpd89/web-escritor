"""Estado de la ingesta Amazon en la rama catalogo-estado: ida y vuelta, sin commits vacíos, sin --force."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import catalogo_estado as estado


def run(*args, cwd):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class EstadoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.remote = base / 'remote.git'
        run('init', '--bare', '-q', str(self.remote), cwd=base)
        self.repos = []
        for name in ('a', 'b'):
            repo = base / name
            run('init', '-q', str(repo), cwd=base)
            run('remote', 'add', 'origin', str(self.remote), cwd=repo)
            self.repos.append(repo)

    def tearDown(self):
        self.tmp.cleanup()

    def use(self, repo):
        return patch.multiple(estado, ROOT=repo, WORK=repo / '.local/catalogo')

    def test_restaurar_borra_el_estado_local_que_el_remoto_ya_no_tiene(self):
        """R3-07 GPT: un segundo ciclo en el mismo runner no resucita un fichero de estado de un intento anterior."""
        a = self.repos[0]
        with self.use(a):
            self.assertEqual(estado.restaurar(), 0)
            work = a / '.local/catalogo'
            work.mkdir(parents=True, exist_ok=True)
            (work / 'semillas.json').write_text('{"cola": []}', encoding='utf-8')
            estado.guardar('uno')
            sobrante = next(n for n in estado.FILES if n != 'semillas.json' and '/' not in n)
            (work / sobrante).write_text('{"viejo": true}', encoding='utf-8')
            estado.restaurar()
            self.assertFalse((work / sobrante).exists(), f'{sobrante} sobrevivió al restaurar')
            self.assertTrue((work / 'semillas.json').exists())
            estado.guardar('dos')
        self.assertNotIn(sobrante, run('ls-tree', '--name-only', 'refs/heads/catalogo-estado', cwd=self.remote))

    def test_restaurar_borra_la_foto_de_revision_que_el_remoto_ya_no_tiene(self):
        """#1369: la foto de revisión también es estado gestionado; una sobrante de un intento anterior la tomaría
        guardar() como la última y catalogo_amazon como la anterior. Los crudos no son estado: se quedan."""
        a = self.repos[0]
        with self.use(a):
            work = a / '.local/catalogo'
            (work / 'revision').mkdir(parents=True)
            (work / 'semillas.json').write_text('{"cola": []}', encoding='utf-8')
            (work / 'revision/foto-2026-11-05.json').write_text('{}', encoding='utf-8')
            estado.guardar('uno')
            (work / 'revision/foto-2026-11-09.json').write_text('{"viejo": true}', encoding='utf-8')
            (work / 'raw').mkdir()
            (work / 'raw/2026-11-09.jsonl').write_text('crudo', encoding='utf-8')
            estado.restaurar()
            self.assertFalse((work / 'revision/foto-2026-11-09.json').exists(), 'la foto sobrante sobrevivió')
            self.assertTrue((work / 'revision/foto-2026-11-05.json').exists())
            self.assertTrue((work / 'raw/2026-11-09.jsonl').exists(), 'los crudos locales no se tocan')
            estado.guardar('dos')
        self.assertIn('foto-2026-11-05.json', run('ls-tree', '-r', '--name-only', 'refs/heads/catalogo-estado',
                                                  cwd=self.remote))

    def test_guardar_no_pisa_el_estado_que_otro_publico_desde_el_restaurar(self):
        """#1369: A y B restauran lo mismo y B guarda primero. El árbol de A encima de B sería fast-forward pero
        borraría el avance de B: A se detiene sin publicar. Si el estado lo comparte, A puede volver a restaurar."""
        a, b = self.repos
        with self.use(a):
            (a / '.local/catalogo').mkdir(parents=True)
            (a / '.local/catalogo/semillas.json').write_text('{"cola": [1, 2]}', encoding='utf-8')
            estado.guardar('inicial')
            estado.restaurar()
        with self.use(b):
            estado.restaurar()
            (b / '.local/catalogo/semillas.json').write_text('{"cola": [2]}', encoding='utf-8')
            de_b = estado.guardar('b consume 1')
        with self.use(a):
            (a / '.local/catalogo/sellos.json').write_text('{"a": 1}', encoding='utf-8')
            with self.assertRaises(estado.EstadoDesfasado):
                estado.guardar('a con estado viejo')
        self.assertEqual(run('rev-parse', 'refs/heads/catalogo-estado', cwd=self.remote), de_b, 'A no publicó')
        with self.use(a):
            estado.restaurar()
            self.assertEqual((a / '.local/catalogo/semillas.json').read_text(encoding='utf-8'), '{"cola": [2]}')
            (a / '.local/catalogo/sellos.json').write_text('{"a": 1}', encoding='utf-8')
            estado.guardar('a sobre lo de b')
            self.assertEqual(estado.leer('semillas.json'), b'{"cola": [2]}')

    def test_push_aceptado_sin_confirmar_no_se_toma_por_desfase(self):
        """Codex en #1921: el remoto acepta el push pero la conexión cae antes del acuse y git devuelve error. El
        reintento ve la rama en el commit propio: es lo guardado, no un cambio de otro. Uno ajeno sí se rechaza."""
        a, b = self.repos
        real = estado.git
        with self.use(a):
            (a / '.local/catalogo').mkdir(parents=True)
            (a / '.local/catalogo/semillas.json').write_text('{"cola": [1, 2]}', encoding='utf-8')
            estado.guardar('inicial')
            estado.restaurar()
            (a / '.local/catalogo/semillas.json').write_text('{"cola": [2]}', encoding='utf-8')
            cortes = [1]

            def git(*args, **kw):
                proc = real(*args, **kw)
                if args[0] == 'push' and cortes[0]:
                    cortes[0] -= 1
                    return subprocess.CompletedProcess(proc.args, 128, b'', b'fatal: the remote end hung up')
                return proc
            with patch.object(estado, 'git', side_effect=git), patch.object(estado.time, 'sleep'):
                guardado = estado.guardar('a consume 1')
            self.assertEqual(cortes, [0])
            self.assertEqual(run('rev-parse', 'refs/heads/catalogo-estado', cwd=self.remote), guardado)
            self.assertEqual((a / '.local/catalogo/.base-estado').read_text(encoding='ascii'), guardado)
        with self.use(b):
            estado.restaurar()
            (b / '.local/catalogo/semillas.json').write_text('{"cola": []}', encoding='utf-8')
            estado.guardar('b consume 2')
        with self.use(a):
            (a / '.local/catalogo/sellos.json').write_text('{"a": 1}', encoding='utf-8')
            with self.assertRaises(estado.EstadoDesfasado):
                estado.guardar('a sobre lo suyo, pero b avanzó')

    def test_guardar_sin_restaurar_no_pisa_una_rama_con_estado(self):
        """#1369: quien parte de cero (sin restaurar) tampoco borra el estado que ya hay en la rama."""
        a, b = self.repos
        with self.use(a):
            (a / '.local/catalogo').mkdir(parents=True)
            (a / '.local/catalogo/semillas.json').write_text('{"cola": [1]}', encoding='utf-8')
            estado.guardar('a')
        with self.use(b):
            (b / '.local/catalogo').mkdir(parents=True)
            (b / '.local/catalogo/sellos.json').write_text('{}', encoding='utf-8')
            with self.assertRaises(estado.EstadoDesfasado):
                estado.guardar('b sin restaurar')

    def test_first_run_starts_empty_and_saves_then_restores_elsewhere(self):
        a, b = self.repos[0], self.repos[1]
        with self.use(a):
            self.assertEqual(estado.restaurar(), 0)
            work = a / '.local/catalogo'
            (work / 'revision').mkdir(parents=True)
            (work / 'semillas.json').write_text('{"cola": ["9788400000001"]}', encoding='utf-8')
            (work / 'revision/foto-2026-11-05.json').write_text('{}', encoding='utf-8')
            (work / 'revision/foto-2026-11-06.json').write_text('{"n": 1}', encoding='utf-8')
            (work / 'raw').mkdir()
            (work / 'raw/2026-11-06.jsonl').write_text('crudo', encoding='utf-8')
            first = estado.guardar('uno')
            self.assertEqual(estado.guardar('igual'), first, 'sin cambios no hay commit nuevo')
        with self.use(b):
            self.assertEqual(estado.restaurar(), 2)
            work = b / '.local/catalogo'
            self.assertEqual((work / 'semillas.json').read_text(encoding='utf-8'), '{"cola": ["9788400000001"]}')
            self.assertTrue((work / 'revision/foto-2026-11-06.json').exists(), 'solo la última foto')
            self.assertFalse((work / 'revision/foto-2026-11-05.json').exists())
            self.assertFalse((work / 'raw').exists(), 'los crudos no viajan')
            (work / 'semillas.json').write_text('{"cola": []}', encoding='utf-8')
            second = estado.guardar('dos')
        self.assertEqual(run('rev-parse', f'{second}^', cwd=b), first, 'cada guardado cuelga del anterior')
        self.assertEqual(run('rev-parse', 'refs/heads/catalogo-estado', cwd=self.remote), second)


    def test_libro_de_la_noche_y_estado_no_se_pisan(self):
        """R4-1: noche.json lo escribe el job intake mientras la ingesta guarda su estado en la misma rama."""
        a, b = self.repos[0], self.repos[1]
        with self.use(a):
            (a / '.local/catalogo').mkdir(parents=True)
            (a / '.local/catalogo/semillas.json').write_text('{"cola": [1]}', encoding='utf-8')
            estado.guardar('estado')
            estado.restaurar()
        with self.use(b):
            estado.escribir('noche.json', b'{"dia": "2026-11-16"}', 'libro')
            self.assertEqual(estado.leer('semillas.json'), b'{"cola": [1]}', 'escribir conserva el resto')
        with self.use(a):
            (a / '.local/catalogo/semillas.json').write_text('{"cola": []}', encoding='utf-8')
            (a / '.local/catalogo/noche.json').write_text('{"dia": "viejo"}', encoding='utf-8')
            estado.guardar('estado 2')
            self.assertEqual(estado.leer('noche.json'), b'{"dia": "2026-11-16"}',
                             'guardar conserva el libro del remoto, no la copia restaurada')
            self.assertEqual(estado.leer('semillas.json'), b'{"cola": []}')
            self.assertIsNone(estado.leer('no-existe.json'))

    def test_un_error_de_red_suelto_no_tumba_la_carga(self):
        """R5 (25/11): un 502 de GitHub en ls-remote, fetch o push tumbaba restaurar() al empezar y guardar() justo
        después del checkpoint; y los 3 intentos del push iban seguidos, sin espera, así que un corte de unos
        segundos los gastaba todos. Las órdenes de red se repiten con espera; un error que no es de red, no."""
        a = self.repos[0]
        real = estado.git
        for orden in ('ls-remote', 'fetch', 'push'):
            with self.subTest(orden=orden):
                fallos, esperas = [2], []

                def git(*args, **kw):
                    if args[0] == orden and fallos[0]:
                        fallos[0] -= 1
                        proc = subprocess.CompletedProcess(['git', *args], 128, b'', b'fatal: unable to access: The '
                                                           b'requested URL returned error: 502')
                        if kw.get('check', True):
                            raise subprocess.CalledProcessError(128, proc.args, proc.stdout, proc.stderr)
                        return proc
                    return real(*args, **kw)
                with self.use(a), patch.object(estado, 'git', side_effect=git), \
                        patch.object(estado.time, 'sleep', side_effect=esperas.append):
                    (a / '.local/catalogo').mkdir(parents=True, exist_ok=True)
                    (a / '.local/catalogo/semillas.json').write_text('{"cola": ["%s"]}' % orden, encoding='utf-8')
                    self.assertTrue(estado.guardar('estado ' + orden))
                    self.assertEqual(estado.restaurar(), 1)
                self.assertEqual(fallos, [0])
                self.assertTrue(esperas and all(s > 0 for s in esperas), 'repite con espera, no seguido')
        with self.use(a), patch.object(estado.time, 'sleep') as dormir:
            with self.assertRaises(subprocess.CalledProcessError):
                estado.git('show', 'no-existe:nada')
            dormir.assert_not_called()


if __name__ == '__main__':
    unittest.main()
