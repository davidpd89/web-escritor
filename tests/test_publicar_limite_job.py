"""Límite común del job para el publicador (scripts/publish-radar-refresh.py: limite_del_job).

Clase de fallo: atlas-directory-sync cancelado por timeout (09/11, 16/11) esperando a la carga en un segundo intento
con presupuesto nuevo. Todo job que publica fija PUBLICAR_HASTA y el publicador recorta sus esperas a ese límite.
"""
import importlib.util
import re
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('publication', ROOT / 'scripts/publish-radar-refresh.py')
publication = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publication)
PUBLICA = re.compile(r'scripts/(refresh-atlas-directory|refresh-reading-catalogue)\.py --publish'
                     r'|scripts/publish-(radar|reading)-refresh\.py')
MARGEN = 10


def cargar_lectura():
    ruta = importlib.util.spec_from_file_location('lectura_cesion', ROOT / 'scripts/publish-reading-refresh.py')
    modulo = importlib.util.module_from_spec(ruta)
    ruta.loader.exec_module(modulo)
    return modulo


class LimiteDelJob(unittest.TestCase):
    def test_sin_variable_no_hay_limite(self):
        self.assertIsNone(publication.limite_del_job({}))
        self.assertEqual(publication.recortar_al_job(500.0, {}), 500.0)

    def test_convierte_epoch_a_reloj_monotono(self):
        self.assertEqual(publication.limite_del_job({'PUBLICAR_HASTA': '1600'}, ahora=1000, reloj=50), 650)

    def test_recorta_un_presupuesto_nuevo(self):
        """El segundo intento pide 90 min, pero al job le quedan 5: manda el límite del job."""
        import time
        hasta = str(time.time() + 300)
        recortado = publication.recortar_al_job(time.monotonic() + 5400, {'PUBLICAR_HASTA': hasta})
        self.assertLess(recortado - time.monotonic(), 301)

    def test_esperar_escritores_suelta_al_llegar_al_limite(self):
        original, versionado = publication.gh, publication.materializar.versionado
        publication.gh = lambda *a: '[{"databaseId": 1}]'
        publication.materializar.versionado = lambda *a: True  # camino previo al corte (ADR 0002)
        try:
            with self.assertRaises(TimeoutError):
                publication.esperar_escritores(('reading-catalogue-sync.yml',), 0, poll=0)
        finally:
            publication.gh, publication.materializar.versionado = original, versionado

    def test_tras_el_corte_no_espera_a_la_carga(self):
        original, versionado = publication.gh, publication.materializar.versionado
        publication.gh = lambda *a: '[{"databaseId": 1}]'
        publication.materializar.versionado = lambda *a: False
        try:
            publication.esperar_escritores(('reading-catalogue-sync.yml',), 0, poll=0)
        finally:
            publication.gh, publication.materializar.versionado = original, versionado


class TandasEsperanALaCarga(unittest.TestCase):
    """29/12: las PR de textos #3401 y #3408 entraron en plena carga y dejaron la suya en conflicto."""

    def esperar(self, respuestas, deadline):
        pendientes, dormidas = list(respuestas), []

        def gh(*_):
            respuesta = pendientes.pop(0) if len(pendientes) > 1 else pendientes[0]
            if isinstance(respuesta, Exception):
                raise respuesta
            return respuesta
        with mock.patch.object(publication, 'gh', gh), \
                mock.patch.object(publication.materializar, 'versionado', lambda *a: False), \
                mock.patch.object(publication.time, 'sleep', dormidas.append):
            publication.esperar_escritores(('reading-catalogue-sync.yml',), deadline, datos=True)
        return len(dormidas)

    def test_con_datos_espera_aunque_no_haya_paginas_en_git(self):
        lejos = publication.time.monotonic() + 9999
        self.assertEqual(self.esperar(['[{"databaseId": 1}]', '[{"databaseId": 1}]', '[]'], lejos), 2)

    def test_sin_respuesta_de_github_no_fusiona(self):
        lejos = publication.time.monotonic() + 9999
        self.assertEqual(self.esperar([publication.subprocess.CalledProcessError(1, 'gh'), '[]'], lejos), 1)

    def test_vencido_el_plazo_deja_la_pr_abierta(self):
        with self.assertRaises(publication.PrAbierta):
            self.esperar(['[{"databaseId": 1}]'], 0)

    def test_solo_la_pr_de_la_carga_no_se_espera(self):
        lectura = cargar_lectura()
        self.assertEqual(lectura.cede_a_la_carga('automation/reading-catalogue-2026-12-29-52416073385'), ())
        for tanda in ('textos-20261229-013223', 'resenas-20261229', 'amazon-20261229'):
            self.assertEqual(lectura.cede_a_la_carga('automation/reading-catalogue-' + tanda), ('reading-catalogue-sync.yml',))

    def test_el_publicador_de_lectura_pide_la_cesion(self):
        lectura = cargar_lectura()
        pr = '{"number": 7, "headRefOid": "a", "mergeStateStatus": "CLEAN", "mergeable": "MERGEABLE"}'
        for rama, cede in (('automation/reading-catalogue-textos-1', True),
                           ('automation/reading-catalogue-2026-12-29-1', False)):
            with mock.patch.object(lectura.publication, 'gh', lambda *a: pr), \
                    mock.patch.object(lectura.publication, 'publish_generated') as publicar:
                lectura.run(rama, 60)
            self.assertIs(publicar.call_args.kwargs['ceder_datos'], cede)

    def test_en_el_pc_el_plazo_llega_al_final_de_la_carga(self):
        self.assertGreater(publication.plazo_de_carga(0, {}), publication.time.monotonic() + 5 * 3600)


class WorkflowsQuePublican(unittest.TestCase):
    def test_fijan_el_limite_antes_de_publicar(self):
        vistos = []
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            datos = yaml.safe_load(wf.read_text(encoding='utf-8')) or {}
            for nombre, job in (datos.get('jobs') or {}).items():
                pasos = job.get('steps') or []
                publica = [i for i, p in enumerate(pasos) if PUBLICA.search(str(p.get('run', '')))]
                if not publica:
                    continue
                vistos.append(f'{wf.name}:{nombre}')
                fija = [i for i, p in enumerate(pasos) if 'PUBLICAR_HASTA=' in str(p.get('run', ''))]
                self.assertTrue(fija and fija[0] < publica[0], f'{wf.name}:{nombre} publica sin PUBLICAR_HASTA')
                minutos = int(re.search(r'\+ (\d+) \* 60', pasos[fija[0]]['run']).group(1))
                self.assertEqual(minutos, int(job['timeout-minutes']) - MARGEN,
                                 f'{wf.name}:{nombre}: PUBLICAR_HASTA debe ser timeout-minutes - {MARGEN}')
        # El radar salió de la lista (17/12): abre la PR, activa el auto-merge y termina, sin esperas que recortar.
        self.assertGreaterEqual(len(vistos), 2, vistos)


if __name__ == '__main__':
    unittest.main()
