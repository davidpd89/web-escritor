"""Criterio de --asegurar-dia (refresco social): materializa como mucho una vez por día de Madrid.

El refresco social corre cada 6 h tras `reset --hard origin/main`; con la huella completa cualquier cambio en data/**
reconstruía el catálogo entero (~3,2 GB, ~20 min). Su commit no necesita generados: solo los pines de RRSS, que piden
que la ficha exista.
"""
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import materializar_generados as mat  # noqa: E402


class AsegurarDelDia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.construidos = []
        self.huella = 'h1'

        def construir(root, *a, **k):
            self.construidos.append(root)
            (root / mat.TESTIGO).parent.mkdir(parents=True, exist_ok=True)
            (root / mat.TESTIGO).write_text('x', encoding='utf-8')

        for nombre, valor in (('construir', construir), ('huella', lambda r=None: self.huella),
                              ('versionado', lambda r=None: False)):
            p = mock.patch.object(mat, nombre, valor)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def _dia(self, dia):
        return mock.patch.dict(os.environ, {'CATALOGO_HOY': dia})

    def test_una_vez_por_dia_aunque_main_cambie_data(self):
        with self._dia('2026-12-16'):
            self.assertTrue(mat.asegurar_del_dia(self.root))     # primer refresco: construye
            self.huella = 'h2'                                  # reset --hard a un main con data/** nuevo
            self.assertFalse(mat.asegurar_del_dia(self.root))    # mismo día: no reconstruye
            self.huella = 'h3'
            self.assertFalse(mat.asegurar_del_dia(self.root))
        with self._dia('2026-12-17'):
            self.assertTrue(mat.asegurar_del_dia(self.root))     # día nuevo de Madrid: una vez
            self.assertFalse(mat.asegurar_del_dia(self.root))
        self.assertEqual(len(self.construidos), 2)

    def test_dia_nuevo_sin_cambios_no_reconstruye(self):
        """La huella completa sigue mandando: si las fuentes y el día que ve asegurar() coinciden, no repite."""
        with self._dia('2026-12-16'):
            self.assertTrue(mat.asegurar_del_dia(self.root))
        with self._dia('2026-12-17'):
            self.assertFalse(mat.asegurar_del_dia(self.root))    # huella (mockeada) igual: asegurar() no construye
        self.assertEqual(len(self.construidos), 1)
        self.assertEqual((self.root / mat.HUELLA_DIA).read_text(encoding='utf-8'), '2026-12-17')

    def test_sin_testigo_construye_aunque_la_marca_sea_de_hoy(self):
        with self._dia('2026-12-16'):
            self.assertTrue(mat.asegurar_del_dia(self.root))
            (self.root / mat.TESTIGO).unlink()                  # alguien limpió lo generado
            (self.root / mat.HUELLA).unlink()
            self.assertTrue(mat.asegurar_del_dia(self.root))
        self.assertEqual(len(self.construidos), 2)

    def test_un_fallo_tambien_cuenta_como_el_intento_del_dia(self):
        """15-16/12: la cadena fallaba tras ~20 min en cada refresco; fallar una vez al día, no cuatro."""
        import subprocess

        def falla(root, *a, **k):
            self.construidos.append(root)
            raise subprocess.CalledProcessError(1, 'build-x.py')

        with mock.patch.object(mat, 'construir', falla), self._dia('2026-12-16'):
            with self.assertRaises(subprocess.CalledProcessError):   # el fallo sigue saliendo
                mat.asegurar_del_dia(self.root)
            (self.root / mat.TESTIGO).parent.mkdir(parents=True, exist_ok=True)
            (self.root / mat.TESTIGO).write_text('x', encoding='utf-8')   # las fichas sí quedaron en disco
            self.huella = 'h2'
            self.assertFalse(mat.asegurar_del_dia(self.root))
        self.assertEqual(len(self.construidos), 1)

    def test_antes_del_corte_no_hace_nada(self):
        with mock.patch.object(mat, 'versionado', lambda r=None: True), self._dia('2026-12-16'):
            self.assertFalse(mat.asegurar_del_dia(self.root))
        self.assertEqual(self.construidos, [])
        self.assertFalse((self.root / mat.HUELLA_DIA).exists())

    def test_cli_asegurar_dia_no_cae_en_asegurar(self):
        with mock.patch.object(mat, 'asegurar_del_dia') as dia, mock.patch.object(mat, 'asegurar') as completo:
            self.assertEqual(mat.main(['--asegurar-dia']), 0)
        dia.assert_called_once_with()
        completo.assert_not_called()


class ElRefrescoSocialUsaElDia(unittest.TestCase):
    def test_el_refresco_pide_asegurar_dia(self):
        """Guarda de origen: el refresco social no vuelve a la huella completa (--asegurar)."""
        texto = (ROOT / 'scripts' / 'research' / 'gpt_social_refresh.py').read_text(encoding='utf-8')
        cadenas = {n.value for n in ast.walk(ast.parse(texto)) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
        self.assertIn('--asegurar-dia', cadenas)
        self.assertNotIn('--asegurar', cadenas)

    def test_el_publicador_solo_toca_el_json_social(self):
        """Por qué basta el día: el commit social es de un único fichero de datos, fuera de FUENTES y de GENERADOS."""
        sys.path.insert(0, str(ROOT / 'scripts' / 'research'))
        import gpt_social_publish as pub
        self.assertEqual(pub.REL, 'redes-sociales/social-metrics.json')
        self.assertFalse(mat.entrada(pub.REL))


if __name__ == '__main__':
    unittest.main()
