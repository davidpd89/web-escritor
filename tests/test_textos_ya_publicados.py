"""La publicación revalida solo los textos nuevos o cambiados (y un turno diario del resto)."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import zlib
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import textos_ya_publicados as mod  # noqa: E402

spec = importlib.util.spec_from_file_location('limpiar_textos_marcado', ROOT / 'scripts/limpiar_textos_marcado.py')
limpiar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(limpiar)


def fuera_de_turno(*nombres):
    """Un día en que a ninguno de esos ficheros le toca revalidarse."""
    turnos = {zlib.crc32(n.encode()) % mod.TURNOS for n in nombres}
    return next(d for d in (date(2026, 12, 30) + timedelta(i) for i in range(40)) if d.toordinal() % mod.TURNOS not in turnos)


class YaPublicadosTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.local, self.main, self.estado = self.raiz / 'out', self.raiz / 'main', self.raiz / 'ya.json'
        self.local.mkdir()
        self.main.mkdir()
        self.hoy = fuera_de_turno('igual.json', 'nuevo.json', 'cambiado.json')

    def poner(self, carpeta, nombre, valor):
        (carpeta / nombre).write_text(json.dumps(valor), encoding='utf-8')

    def revisar(self, hoy=None):
        return [r.name for r in mod.por_revisar(self.local, self.main, self.estado, hoy or self.hoy)]

    def test_solo_los_nuevos_y_los_cambiados(self):
        self.poner(self.local, 'igual.json', {'bio': 'a', 'fuente_hash': 'interno'})
        self.poner(self.main, 'igual.json', {'bio': 'a'})
        self.poner(self.local, 'nuevo.json', {'bio': 'b'})
        self.poner(self.local, 'cambiado.json', {'bio': 'c2'})
        self.poner(self.main, 'cambiado.json', {'bio': 'c'})
        self.assertEqual(self.revisar(), ['cambiado.json', 'nuevo.json'])
        # Lo no igual no se apunta: si la publicación falla, la siguiente vuelve a revisarlo.
        self.assertEqual(list(json.loads(self.estado.read_text(encoding='utf-8'))), ['igual.json'])

    def test_un_cambio_posterior_se_vuelve_a_revisar(self):
        self.poner(self.local, 'igual.json', {'bio': 'a'})
        self.poner(self.main, 'igual.json', {'bio': 'a'})
        self.assertEqual(self.revisar(), [])
        self.poner(self.local, 'igual.json', {'bio': 'otra'})
        os.utime(self.local / 'igual.json', ns=(1, 1))
        self.assertEqual(self.revisar(), ['igual.json'])

    def test_si_main_lo_pierde_se_publica_otra_vez(self):
        self.poner(self.local, 'igual.json', {'bio': 'a'})
        self.poner(self.main, 'igual.json', {'bio': 'a'})
        self.revisar()
        (self.main / 'igual.json').unlink()
        self.assertEqual(self.revisar(), ['igual.json'])

    def test_todos_se_revalidan_una_vez_por_vuelta(self):
        nombres = [f'isbn-{i}.json' for i in range(60)]
        for n in nombres:
            self.poner(self.local, n, {'bio': 'a'})
            self.poner(self.main, n, {'bio': 'a'})
        vistos = [n for i in range(mod.TURNOS) for n in self.revisar(date(2026, 1, 1) + timedelta(i))]
        self.assertEqual(sorted(vistos), sorted(nombres))

    def test_estado_roto_o_ficheros_rotos_no_paran(self):
        self.estado.write_text('{roto', encoding='utf-8')
        self.poner(self.local, 'igual.json', {'bio': 'a'})
        self.poner(self.main, 'igual.json', {'bio': 'a'})
        self.poner(self.local, 'cambiado.json', {'bio': 'a'})
        (self.main / 'cambiado.json').write_text('', encoding='utf-8')
        self.assertEqual(self.revisar(), ['cambiado.json'])

    def test_sin_carpeta_publicada_se_revisa_todo(self):
        self.poner(self.local, 'nuevo.json', {'bio': 'a'})
        self.assertEqual(mod.por_revisar(self.local, self.raiz / 'no-existe', self.estado, self.hoy),
                         [self.local / 'nuevo.json'])

    def test_la_limpieza_se_limita_a_las_rutas_que_cambian(self):
        carpeta = self.raiz / 'data/reading-author-texts'
        carpeta.mkdir(parents=True)
        marca = '【entity-Daniela Ginestar¦canonical_name=Daniela Ginestar】'
        for n in ('a.json', 'b.json'):
            self.poner(carpeta, n, {'slug': n, 'bio': f'Obra de {marca}.'})
        limpiar.limpiar_arbol(self.raiz, aplicar=True, rutas=[
            'data/reading-author-texts/a.json', 'data/reading-author-texts/borrado.json', 'data/otra.json'])
        self.assertNotIn('entity', (carpeta / 'a.json').read_text(encoding='utf-8'))
        self.assertIn('entity', (carpeta / 'b.json').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
