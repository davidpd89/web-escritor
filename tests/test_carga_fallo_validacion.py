"""1/12: un fallo de validación que escapa de la carga (`isbn-9788410423084: la portada del almacén no coincide con su
huella`) no llevaba firma: el libro de la noche lo trató como transitorio, reintentó dos veces en 7 minutos con el mismo
resultado y la noche se agotó con MAX_FALLIDOS y 900 libros sin publicar. Ahora `main` firma el fallo con los atributos
estructurados del error (regla y libro), y con el mismo código ni el reintento ni los relojes lo repiten."""
import importlib.util
import json
import os
import sys
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import noche  # noqa: E402

spec = importlib.util.spec_from_file_location('refresh_fallo_validacion', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)

LIBRO = 'isbn-9788410423084'
T0 = datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc)


class FalloDeValidacionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.fallo = Path(self.tmp.name) / 'carga-fallo.json'

    def lanzar(self, error):
        with unittest.mock.patch.dict(os.environ, {'RUNNER_TEMP': self.tmp.name}), \
             unittest.mock.patch.object(refresh, 'refresh', side_effect=error), \
             self.assertRaises(type(error)):
            refresh.main(True)

    def test_un_fallo_de_validacion_deja_su_firma_estructurada(self):
        error = refresh.reading_quarantine.build.ValidationError(
            f'{LIBRO}: texto que puede cambiar', libro=LIBRO, regla='portada corrupta')
        self.lanzar(error)
        escrito = json.loads(self.fallo.read_text(encoding='utf-8'))
        self.assertEqual(escrito['clase'], noche.DETERMINISTA)
        self.assertEqual(escrito['firma'], f'validación: portada corrupta · {LIBRO}')

    def test_la_firma_no_depende_del_texto_del_error(self):
        a = refresh.firma_validacion(refresh.reading_quarantine.build.ValidationError('uno', libro=LIBRO, regla='r'))
        b = refresh.firma_validacion(refresh.reading_quarantine.build.ValidationError('otro', libro=LIBRO, regla='r'))
        self.assertEqual(a, b)
        sin_libro = refresh.firma_validacion(refresh.reading_quarantine.build.ValidationError('Error global: más de 20'))
        self.assertIn('sin libro', sin_libro)

    def test_una_regla_rota_deja_su_firma_estable(self):
        """2/12: «Cambios fuera de los artefactos permitidos: []» se repitió tres noches de ~1,5 h sin firma."""
        self.lanzar(refresh.ReglaRota('regla: rutas no permitidas', 'Cambios fuera de los artefactos permitidos: [x]'))
        escrito = json.loads(self.fallo.read_text(encoding='utf-8'))
        self.assertEqual(escrito['clase'], noche.DETERMINISTA)
        self.assertEqual(escrito['firma'], 'regla: rutas no permitidas')
        self.assertTrue(issubclass(refresh.ReglaRota, ValueError) and issubclass(refresh.ReglaRota, RuntimeError))

    def test_otros_errores_no_se_firman(self):
        self.lanzar(OSError('red caída'))
        self.assertFalse(self.fallo.exists())

    def test_un_error_de_codigo_deja_tipo_y_lugar(self):
        """05/12: un TypeError del propio código se reintentaba a ciegas hasta MAX_FALLIDOS."""
        def roto(**_):
            return None + 1
        with unittest.mock.patch.dict(os.environ, {'RUNNER_TEMP': self.tmp.name}),              unittest.mock.patch.object(refresh, 'refresh', side_effect=roto), self.assertRaises(TypeError):
            refresh.main(True)
        escrito = json.loads(self.fallo.read_text(encoding='utf-8'))
        self.assertEqual(escrito['clase'], noche.DETERMINISTA)
        self.assertRegex(escrito['firma'], r'^código: TypeError en tests/test_carga_fallo_validacion\.py:\d+$')

    def test_la_firma_de_codigo_no_depende_del_texto(self):
        def firma(texto):
            try:
                raise KeyError(texto)
            except KeyError as exc:
                return refresh.firma_codigo(exc)
        self.assertEqual(firma('uno'), firma('otro'))

    def test_los_fallos_del_entorno_no_cuentan_como_codigo(self):
        import subprocess
        for error in (OSError, TimeoutError, subprocess.CalledProcessError, ValueError):
            self.assertFalse(issubclass(error, refresh.ERRORES_DE_CODIGO), error)

    def test_con_la_firma_la_noche_no_gasta_el_reintento(self):
        libro = noche.abrir(None, T0, 1, 1, 'sha', 'manual', 'C1')[2]
        entrada = libro['intentos'][-1]
        entrada.update(resultado='fallido', fin='2026-12-01T00:24:07Z', clase=noche.DETERMINISTA,
                       firma=f'validación: portada corrupta · {LIBRO}', codigo='C1')
        ahora = T0 + timedelta(minutes=90)
        self.assertFalse(noche.toca_reintento(libro, ahora, 1, 1)[0])
        self.assertFalse(noche.abrir(libro, ahora, 2, 1, 'sha', 'cron', 'C1')[0])
        self.assertTrue(noche.abrir(libro, ahora, 3, 1, 'sha2', 'cron', 'C2')[0])  # un arreglo en main sí vuelve a cargar


if __name__ == '__main__':
    unittest.main()
