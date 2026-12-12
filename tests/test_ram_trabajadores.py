import datetime as dt
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('ram', Path(__file__).resolve().parents[1] / 'scripts/ram_trabajadores.py')
ram = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ram)
T = dt.datetime(2026, 12, 12, 12, tzinfo=dt.timezone.utc)
PERFIL = 'c:/workers/perfiles/samuel'


class Seguridad(unittest.TestCase):
    def proceso(self, **kw):
        return dict(pid=10, parent=99, name='claude.exe',
                    created='2026-12-12T08:00:00+00:00', cpu=1,
                    command=PERFIL + '/claude.exe --input-format stream-json --permission-prompt-tool=stdio',
                    network=False, **kw)

    def razon(self, p, extra=(), previo=None, perfiles=None):
        return ram.motivo(p, [p, *extra], [previo or p], perfiles if perfiles is not None else [PERFIL], T)

    def test_solo_huerfano_identificado_sin_actividad(self):
        p = self.proceso()
        self.assertEqual(self.razon(p), '')
        self.assertTrue(self.razon(p, perfiles=[]))
        self.assertTrue(self.razon({**p, 'command': 'c:/shared/claude.exe --add-dir ' + PERFIL + '/repo --input-format stream-json --permission-prompt-tool=stdio'}))
        for campo, valor in [('network', True), ('cpu', 2), ('created', '2026-12-12T11:50:00+00:00')]:
            mod = {**p, campo: valor}
            self.assertTrue(self.razon(mod, previo=p))

    def test_padre_vivo_hijos_y_pid_reutilizado(self):
        p = self.proceso()
        self.assertTrue(self.razon(p, [{**p, 'pid': 99}]))
        self.assertTrue(self.razon(p, [{**p, 'pid': 20, 'parent': 10}]))
        self.assertEqual(self.razon(p, [{**p, 'pid': 99, 'created': '2026-12-12T10:00:00+00:00'}]), '')
        self.assertTrue(self.razon(p, previo={**p, 'created': '2026-12-11T08:00:00+00:00'}))

    def test_servicios_edge_y_python_desconocido_se_conservan(self):
        p = self.proceso()
        for puerto in ram.PROTEGIDOS:
            self.assertTrue(self.razon({**p, 'command': p['command'] + ' --port ' + puerto}))
        for texto in ('bucle.py', 'reading-texts.py', 'remote-control', '--sdk-url'):
            self.assertTrue(self.razon({**p, 'command': p['command'] + ' ' + texto}))
        self.assertTrue(self.razon({**p, 'name': 'msedge.exe'}))
        self.assertTrue(self.razon({**p, 'name': 'python.exe'}))
        servir = {**p, 'name': 'python.exe', 'command': 'python.exe ' + PERFIL + '/servir.py'}
        self.assertEqual(self.razon(servir), '')
        self.assertTrue(self.razon({**servir, 'network': True}))


if __name__ == '__main__':
    unittest.main()
