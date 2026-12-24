"""Huecos del 17/12 (.ci/cargas-2407-2399-2026-12-17.md): una PR de datos bloqueada no espera a la noche siguiente.

Hueco 1: main-contratos vuelve a verde tras un rojo y la PR de lote propio sigue roja -> un reintento (también de día),
como mucho uno por cabeza de PR y verde de main, nunca con otra carga activa.
Hueco 2: publish_generated cierra sus `pending` con `error` «publicación interrumpida» si sale sin veredicto, y la
siguiente publicación cierra los pending de un proceso matado más viejos que plazo_ci(). Nunca success.
"""
import importlib.util
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import noche  # noqa: E402
import reintento_main_verde as rmv  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_publisher_huecos', ROOT / 'scripts/publish-reading-refresh.py')
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)
publication = publisher.publication

UTC = timezone.utc
DIA = datetime(2026, 12, 17, 11, 0, tzinfo=UTC)      # 12:00 en Madrid: de día
RAMA = 'automation/reading-catalogue-2026-12-17-50117773869'
OBLIGATORIOS = {'Required merge gate', 'public-artifact-contract'}
ENTORNO = {'GITHUB_REPOSITORY': 'o/r', 'GITHUB_SHA': 'main2', 'GITHUB_RUN_ID': '100', 'GITHUB_RUN_ATTEMPT': '1'}


def gh_falso(*, previa='failure', intento_previo='failure', estado='failure', descripcion='x', cargas=(),
             rama=RAMA):
    def gh(*args):
        if args[0] == 'api' and '/attempts/' in args[1]:
            return json.dumps({'conclusion': intento_previo})
        if args[:2] == ('run', 'list') and rmv.FLUJO_MAIN in args:
            return json.dumps([{'databaseId': 100, 'status': 'completed', 'conclusion': 'success'},
                               {'databaseId': 99, 'status': 'completed', 'conclusion': 'cancelled'},
                               {'databaseId': 98, 'status': 'completed', 'conclusion': previa}])
        if args[:2] == ('run', 'list'):
            return json.dumps([{'databaseId': 7, 'status': s} for s in cargas])
        if args[:2] == ('pr', 'list'):
            return json.dumps([{'number': 2407, 'headRefName': rama, 'headRefOid': 'cabeza1'}])
        if args[-1].endswith('/status?per_page=100'):
            return json.dumps([{'statuses': [{'context': 'public-artifact-contract', 'state': estado, 'description': descripcion}]}])
        if '/check-runs' in args[-1]:
            return json.dumps([{'check_runs': []}])
        raise AssertionError(args)
    return gh


class ReintentoMainVerde(unittest.TestCase):
    def decidir(self, gh, entorno=ENTORNO):
        anotados, despachos = [], []
        # Sin PR roja, el libro (noche.py main-verde --cabeza sin-pr) dice que no paró por main rojo: 1, no despacha.
        # Ese otro camino lo prueban tests/test_carga_sin_publicar.py.
        resultado = rmv.decidir(gh, entorno, OBLIGATORIOS,
                                anotar=lambda c, m: 1 if c == rmv.SIN_PR else (anotados.append((c, m)) or 0),
                                despachar=lambda: despachos.append(1), imprimir=lambda *_: None)
        return resultado, anotados, despachos

    def test_verde_tras_rojo_con_pr_roja_despacha_una_vez(self):
        self.assertEqual(self.decidir(gh_falso()), ('despachado', [('cabeza1', 'main2')], [1]))

    def test_la_cancelada_no_cuenta_y_un_verde_sin_rojo_no_despacha(self):
        self.assertEqual(self.decidir(gh_falso(previa='success')), ('sin_rojo', [], []))

    def test_rerun_de_la_autorreparacion_mira_el_intento_anterior(self):
        entorno = {**ENTORNO, 'GITHUB_RUN_ATTEMPT': '2'}
        self.assertEqual(self.decidir(gh_falso(previa='success'), entorno)[0], 'despachado')
        self.assertEqual(self.decidir(gh_falso(intento_previo='success'), entorno)[0], 'sin_rojo')

    def test_otra_carga_en_cola_o_en_curso_no_despacha(self):
        for estado in ('queued', 'in_progress'):
            self.assertEqual(self.decidir(gh_falso(cargas=(estado,))), ('carga_activa', [], []))

    def test_sin_pr_propia_roja_no_despacha(self):
        self.assertEqual(self.decidir(gh_falso(estado='success'))[0], 'sin_pr')
        self.assertEqual(self.decidir(gh_falso(rama='automation/reading-catalogue-textos-1'))[0], 'sin_pr')
        # Una publicación interrumpida no es un rojo de la CI.
        self.assertEqual(self.decidir(gh_falso(estado='error', descripcion=rmv.INTERRUMPIDA))[0], 'sin_pr')

    def test_libro_que_no_toca_no_despacha(self):
        resultado = rmv.decidir(gh_falso(), ENTORNO, OBLIGATORIOS, anotar=lambda c, m: 1,
                                despachar=lambda: self.fail('despachó'), imprimir=lambda *_: None)
        self.assertEqual(resultado, 'libro')


class LibroMainVerde(unittest.TestCase):
    def test_de_dia_carga_y_no_repite_la_misma_cabeza_y_main(self):
        toca, _ = noche.toca_main_verde(None, DIA, 'cabeza1', 'main2')
        self.assertTrue(toca)
        libro = noche.pendiente(None, DIA, 'reintento', {'cabeza': 'cabeza1', 'main': 'main2'})
        cargar, porque, libro = noche.abrir(libro, DIA, 5, 1, 'sha', 'reintento')
        self.assertTrue(cargar, porque)
        self.assertEqual(libro['intentos'][-1]['main_verde'], {'cabeza': 'cabeza1', 'main': 'main2'})
        self.assertFalse(noche.toca_main_verde(libro, DIA, 'cabeza1', 'main2')[0])  # en curso
        libro = noche.cerrar(libro, DIA, 5, 1, 'failure')
        self.assertFalse(noche.toca_main_verde(libro, DIA, 'cabeza1', 'main2')[0])  # misma cabeza y main
        self.assertTrue(noche.toca_main_verde(libro, DIA, 'cabeza1', 'main3')[0])   # otro verde de main

    def test_un_reintento_normal_sigue_sin_cargar_de_dia(self):
        libro = noche.pendiente(None, DIA, 'reintento')
        self.assertFalse(noche.abrir(libro, DIA, 5, 1, 'sha', 'reintento')[0])

    def test_con_otro_despacho_pendiente_no_toca(self):
        libro = noche.pendiente(None, DIA, 'cadena')
        self.assertFalse(noche.toca_main_verde(libro, DIA, 'cabeza1', 'main2')[0])


class PublicacionInterrumpida(unittest.TestCase):
    def test_sale_sin_veredicto_cierra_los_pending_con_error(self):
        informes = []

        def interna(*_a, abiertos, **_k):
            abiertos[('o/r', 'sha', 'public-artifact-contract')] = 'u1'
            abiertos[('o/r', 'sha', 'Marcadores de salto de CI')] = 'u2'
            abiertos.pop(('o/r', 'sha', 'Marcadores de salto de CI'))  # este sí tuvo veredicto
            raise publication.PrAbierta('CI timed out')

        with patch.object(publication, '_publish_generated', interna), \
                patch.object(publication, 'report_job', lambda *a, **k: informes.append((a, k))):
            with self.assertRaises(publication.PrAbierta):
                publication.publish_generated(RAMA, lambda _: True, ['lighthouse-ci.yml'])
        self.assertEqual(informes, [(('o/r', 'sha', 'public-artifact-contract', 'error', 'u1'),
                                     {'description': publication.INTERRUMPIDA})])

    def test_con_veredicto_no_toca_nada(self):
        informes = []
        with patch.object(publication, '_publish_generated', lambda *a, abiertos, **k: 'ok'), \
                patch.object(publication, 'report_job', lambda *a, **k: informes.append(a)):
            self.assertEqual(publication.publish_generated(RAMA, lambda _: True, []), 'ok')
        self.assertEqual(informes, [])

    def test_recupera_solo_pending_viejos_propios_y_nunca_success(self):
        ahora = DIA
        viejo = (ahora - timedelta(hours=3)).isoformat().replace('+00:00', 'Z')
        nuevo = (ahora - timedelta(minutes=5)).isoformat().replace('+00:00', 'Z')
        estados = [{'context': 'public-artifact-contract', 'state': 'pending', 'updated_at': viejo, 'target_url': 'u'},
                   {'context': 'Marcadores de salto de CI', 'state': 'pending', 'updated_at': nuevo},
                   {'context': 'Required merge gate', 'state': 'success', 'updated_at': viejo},
                   {'context': 'CodeRabbit', 'state': 'pending', 'updated_at': viejo}]
        informes = []
        with patch.object(publication, 'gh', lambda *a: json.dumps([{'statuses': estados}])), \
                patch.object(publication, 'report_job', lambda *a, **k: informes.append((a, k))):
            cerrados = publication.cerrar_pendientes_viejos('o/r', 'sha', 5400, ahora)
        self.assertEqual(cerrados, ['public-artifact-contract'])
        self.assertEqual(informes, [(('o/r', 'sha', 'public-artifact-contract', 'error', 'u'),
                                     {'description': publication.INTERRUMPIDA})])
        self.assertNotIn('success', [a[3] for a, _ in informes])

    def test_failed_checks_no_cuenta_una_interrupcion_como_rojo(self):
        estados = [{'context': 'public-artifact-contract', 'state': 'error', 'description': publication.INTERRUMPIDA},
                   {'context': 'Marcadores de salto de CI', 'state': 'failure', 'description': 'x'}]
        with patch.object(publication, 'gh', lambda *a: json.dumps([{'statuses': estados}])):
            self.assertEqual(publisher.failed_checks('o/r', 'sha'), ['Marcadores de salto de CI'])


class TextosInterrumpidos(unittest.TestCase):
    def test_retoma_la_pr_de_textos_con_pending_viejos(self):
        spec_t = importlib.util.spec_from_file_location('reading_texts_huecos', ROOT / 'scripts/reading-texts.py')
        textos = importlib.util.module_from_spec(spec_t)
        spec_t.loader.exec_module(textos)

        class Pub:
            class publication:
                @staticmethod
                def gh(*args):
                    if args[:2] == ('repo', 'view'):
                        return 'o/r\n'
                    return json.dumps([{'number': 9, 'headRefName': 'automation/reading-catalogue-2026-x',
                                        'headRefOid': 'a'},
                                       {'number': 10, 'headRefName': 'automation/reading-catalogue-textos-1',
                                        'headRefOid': 'b'}])

                cerrar_pendientes_viejos = staticmethod(lambda repo, sha, plazo: ['public-artifact-contract'] if sha == 'b' else [])

            plazo_ci = staticmethod(lambda: 5400)

        self.assertEqual(textos.recuperar_interrumpida(Pub), (10, 'automation/reading-catalogue-textos-1'))


if __name__ == '__main__':
    unittest.main()
