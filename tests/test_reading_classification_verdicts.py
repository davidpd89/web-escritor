"""Veredictos automáticos de clasificación (scripts/reading-classification-verdicts.py, 27/11).

Cubre la parte que no necesita ChatGPT: validación de respuestas, reglas de decisión R2/R3/R4, cola por huella
de la ficha y fusión con lo publicado sin pisar veredictos vigentes."""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('verdicts_auto', ROOT / 'scripts/reading-classification-verdicts.py')
va = importlib.util.module_from_spec(spec)
spec.loader.exec_module(va)

GEN = {'fantasia': ('Fantasía', ''), 'romance': ('Romance', ''), 'narrativa': ('Narrativa', ''),
       'misterio-y-thriller': ('Misterio', ''), 'infantil': ('Infantil', ''), 'terror': ('Terror', '')}


def libro(i, **kw):
    return {'id': i, 'estado': 'publicado', 'titulo': 'T' + i, 'autores': ['A'], 'editorial': 'E',
            'descripcion_breve': 'sinopsis', **kw}


def catalogo(*libros, rels=()):
    cats = [{'id': g, 'nombre': n, 'tipo': 'genero', 'activa': True} for g, (n, _) in GEN.items()]
    cats.append({'id': 'juvenil', 'nombre': 'Juvenil', 'tipo': 'edad'})
    return {'categorias': cats, 'libros': list(libros),
            'libro_categorias': [{'libro_id': i, 'categoria_id': c} for i, c in rels]}


class Validacion(unittest.TestCase):
    def test_extrae_json_entre_texto_y_citas(self):
        r = 'Aquí va:\n{"libros": [{"id": "b01", "pub": "a", "gen": ["fantasia"]}]}\nFuentes: {x}'
        self.assertEqual(va.extraer(r), [{'id': 'b01', 'pub': 'a', 'gen': ['fantasia']}])
        self.assertIsNone(va.extraer('sin json'))

    def test_descarta_ids_ajenos_repetidos_y_generos_fuera_de_taxonomia(self):
        r = json.dumps({'libros': [
            {'id': 'b01', 'pub': 'a', 'gen': ['fantasia', 'romance']},
            {'id': 'b02', 'pub': 'a', 'gen': ['inventado']},
            {'id': 'b03', 'pub': 'a', 'gen': ['terror']}, {'id': 'b03', 'pub': 'j', 'gen': ['terror']},
            {'id': 'b99', 'pub': 'a', 'gen': ['terror']},
            {'id': 'b04', 'pub': 'x', 'gen': ['terror']}]})
        out = va.validar('r2', r, ['b01', 'b02', 'b03', 'b04'], GEN)
        self.assertEqual(list(out), ['b01'])
        self.assertEqual(out['b01'], {'gen': ['fantasia', 'romance'], 'pub': 'a', 'dudoso': False})

    def test_un_id_que_no_es_texto_no_tumba_la_noche(self):
        r = json.dumps({'libros': [{'id': [], 'pub': 'a', 'gen': ['terror']}, {'id': {'x': 1}}, 7,
                                   {'id': 'b01', 'pub': 'a', 'gen': ['fantasia']}]})
        self.assertEqual(list(va.validar('r2', r, ['b01'], GEN)), ['b01'])
        self.assertEqual(va.validar('r2', '{"libros": {"id": "b01"}}', ['b01'], GEN), {})

    def test_normaliza_narrativa_y_generos_adultos_en_infantil(self):
        self.assertEqual(va.normalizar({'pub': 'a', 'gen': ['narrativa', 'terror']}, GEN), (('terror',), 'a'))
        self.assertEqual(va.normalizar({'pub': 'i', 'gen': ['romance']}, GEN), (('infantil',), 'i'))
        self.assertEqual(va.normalizar({'pub': 'a', 'gen': ['fantasia', 'romance', 'terror', 'narrativa']}, GEN)[0],
                         ('fantasia', 'romance', 'terror'))

    def test_un_solo_lado_del_eje_manda_el_principal(self):
        gen = {**GEN, 'filosofia': ('Filosofía', '')}
        self.assertEqual(va.normalizar({'pub': 'a', 'gen': ['narrativa', 'filosofia']}, gen), (('narrativa',), 'a'))
        self.assertEqual(va.normalizar({'pub': 'a', 'gen': ['filosofia', 'terror']}, gen), (('filosofia',), 'a'))

    def test_r4_exige_confianza(self):
        r = json.dumps({'libros': [{'id': 'b01', 'elige': 'A', 'pub': 'a', 'gen': ['terror'], 'conf': 'alta', 'fuente': 'u'},
                                   {'id': 'b02', 'elige': 'B', 'pub': 'a', 'gen': ['terror']}]})
        self.assertEqual(list(va.validar('r4', r, ['b01', 'b02'], GEN)), ['b01'])

    def test_prompt_ciego_no_ensena_la_etiqueta_de_las_reglas(self):
        t = va.prompt('r2', [('b01', libro('isbn-1'))], GEN)
        self.assertIn('b01 | Tisbn-1', t)
        self.assertNotIn('\nisbn-1 |', t)
        self.assertNotIn('A: pub=', t)


class Decision(unittest.TestCase):
    R = (frozenset({'terror'}), 'a')

    def test_r2_igual_a_las_reglas_acepta(self):
        e = {'r2': {'gen': ['terror'], 'pub': 'a', 'dudoso': False}}
        self.assertEqual(va.decidir(self.R, e), ('acepta', ['terror'], 'a', 'r2'))

    def test_r2_dudoso_o_distinto_pide_r3(self):
        self.assertEqual(va.decidir(self.R, {'r2': {'gen': ['terror'], 'pub': 'a', 'dudoso': True}}), ('r3', None, None, None))
        self.assertEqual(va.decidir(self.R, {'r2': {'gen': ['fantasia'], 'pub': 'a', 'dudoso': False}}), ('r3', None, None, None))

    def test_r3_coincide_con_r2_en_principal_y_publico(self):
        e = {'r2': {'gen': ['fantasia', 'romance', 'terror'], 'pub': 'j', 'dudoso': False},
             'r3': {'gen': ['fantasia', 'terror'], 'pub': 'j', 'dudoso': False}}
        self.assertEqual(va.decidir(self.R, e), ('acepta', ['fantasia', 'terror'], 'j', 'r2r3'))

    def test_r3_coincide_con_las_reglas(self):
        e = {'r2': {'gen': ['fantasia'], 'pub': 'a', 'dudoso': False}, 'r3': {'gen': ['terror'], 'pub': 'a', 'dudoso': False}}
        self.assertEqual(va.decidir(self.R, e), ('acepta', ['terror'], 'a', 'r3=reglas'))

    def test_desacuerdo_va_a_r4_y_baja_se_queda_con_reglas(self):
        e = {'r2': {'gen': ['fantasia'], 'pub': 'a', 'dudoso': False}, 'r3': {'gen': ['romance'], 'pub': 'a', 'dudoso': False}}
        self.assertEqual(va.decidir(self.R, e), ('r4', None, None, None))
        e['r4'] = {'gen': ['romance'], 'pub': 'a', 'conf': 'media'}
        self.assertEqual(va.decidir(self.R, e), ('acepta', ['romance'], 'a', 'r4'))
        e['r4']['conf'] = 'baja'
        self.assertEqual(va.decidir(self.R, e), ('reglas', None, None, None))

    def test_opciones_r4_barajan_segun_semilla(self):
        e = {'r2': {'gen': ['fantasia'], 'pub': 'a'}, 'r3': {'gen': ['romance'], 'pub': 'a'}}
        vistos = {va.opciones_r4(f's{n}', e)[0][0][0] for n in range(20)}
        self.assertEqual(vistos, {'fantasia', 'romance'})

    def test_orden_estable_y_distinto_por_semilla(self):
        ids = [f'isbn-{n}' for n in range(30)]
        self.assertEqual(va.orden(ids, 'a'), va.orden(list(reversed(ids)), 'a'))
        self.assertNotEqual(va.orden(ids, 'a'), va.orden(ids, 'b'))


class Cola(unittest.TestCase):
    def test_pendientes_por_huella_e_intentos(self):
        a, b, c, d = libro('isbn-a'), libro('isbn-b'), libro('isbn-c'), libro('isbn-d')
        data = catalogo(a, b, c, d, libro('isbn-x', estado='borrador'))
        veredictos = {'isbn-a': {'gen': ['terror'], 'pub': 'a'},                      # antiguo sin huella: vale
                      'isbn-b': {'gen': ['terror'], 'pub': 'a', 'h': 'otra'}}         # ficha cambiada: vuelve
        estado = {'isbn-c': {'h': va.huella(c), 'intentos': va.INTENTOS}}              # agotado con esta ficha
        self.assertEqual(va.pendientes(data, veredictos, estado), ['isbn-b', 'isbn-d'])
        c['descripcion_breve'] = 'sinopsis nueva'
        self.assertIn('isbn-c', va.pendientes(data, veredictos, estado))

    def test_etiquetas_de_las_reglas(self):
        data = catalogo(libro('isbn-a'), rels=[('isbn-a', 'terror'), ('isbn-a', 'juvenil'), ('isbn-b', 'infantil')])
        r = va.etiquetas_reglas(data)
        self.assertEqual(r['isbn-a'], (frozenset({'terror'}), 'j'))
        self.assertEqual(r['isbn-b'], (frozenset(), 'i'))


class Fusion(unittest.TestCase):
    def test_fusiona_sin_pisar_vigentes_ni_fichas_cambiadas(self):
        a, b, c = libro('isbn-a'), libro('isbn-b'), libro('isbn-c')
        with tempfile.TemporaryDirectory() as d:
            tree = Path(d)
            (tree / 'data').mkdir()
            (tree / 'data/reading-catalogue.json').write_text(json.dumps(catalogo(a, b, c)), encoding='utf-8')
            (tree / va.VERDICTS).write_text(json.dumps({'isbn-a': {'gen': ['romance'], 'pub': 'a'}}), encoding='utf-8')
            acept = lambda x, h: {'aceptado': {'gen': ['terror'], 'pub': 'a', 'h': h, 'm': 'r2', 'v': '1'}}
            estado = {'isbn-a': acept(a, va.huella(a)), 'isbn-b': acept(b, va.huella(b)), 'isbn-c': acept(c, 'vieja')}
            (tree / 'estado.json').write_text(json.dumps(estado), encoding='utf-8')
            self.assertEqual(va.fusionar(tree, tree / 'estado.json'), 1)
            out = json.loads((tree / va.VERDICTS).read_text(encoding='utf-8'))
            self.assertEqual(out['isbn-a'], {'gen': ['romance'], 'pub': 'a'})
            self.assertEqual(out['isbn-b']['gen'], ['terror'])
            self.assertNotIn('isbn-c', out)
            self.assertEqual(va.fusionar(tree, tree / 'estado.json'), 0)  # idempotente
            raw = (tree / va.VERDICTS).read_bytes()
            self.assertNotIn(b'\r', raw)
            self.assertEqual(raw.count(b'\n'), 4)  # llaves + un libro por línea: diffs mínimos

    def test_el_publicador_acepta_el_fichero_de_veredictos(self):
        spec = importlib.util.spec_from_file_location('pub_refresh', ROOT / 'scripts/publish-reading-refresh.py')
        pub = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pub)
        self.assertTrue(pub.allowed_path(va.VERDICTS))


class Parada(unittest.TestCase):
    """Del 01/12 al 03/12 el conductor no arrancaba (sin playwright en el worktree): cientos de lotes en falso cada
    noche y la tarea acababa en 0. Ahora se para en el acto y la salida no es 0."""

    def correr(self, preguntar):
        import argparse
        from unittest.mock import patch
        data = catalogo(*[libro(f'isbn-{n:03d}') for n in range(300)])
        llamadas = []

        def falso(texto, puerto):
            llamadas.append(1)
            return preguntar()

        with tempfile.TemporaryDirectory() as tmp,              patch.object(va, 'ESTADO', Path(tmp) / 'estado.json'), patch.object(va, 'METRICAS', Path(tmp) / 'm.jsonl'),              patch.object(va, 'catalogo_main', return_value=data), patch.object(va, 'veredictos_main', return_value={}),              patch.object(va, 'edge_vivo', return_value=True), patch.object(va, 'preguntar', side_effect=falso):
            args = argparse.Namespace(puerto=9262, pestanas=1, lote=10, max_libros=0)
            return va.run(args), len(llamadas)

    def test_sin_respuesta_para_a_los_cuatro_lotes(self):
        rc, n = self.correr(lambda: '')
        self.assertEqual(rc, 4)
        self.assertLess(n, 8)  # 30 lotes en cola: no se gastan todos

    def test_conductor_roto_para_al_primero(self):
        def roto():
            raise va.ConductorRoto("Error: Cannot find module 'playwright' MODULE_NOT_FOUND")
        rc, n = self.correr(roto)
        self.assertEqual((rc, n), (5, 1))

    def test_la_parada_la_decide_el_codigo_de_salida_no_el_texto(self):
        import subprocess
        from unittest.mock import patch

        def salida(code, stderr):
            return subprocess.CompletedProcess([], code, stdout='', stderr=stderr)

        with patch.object(va.subprocess, 'run', return_value=salida(va.SIN_DEPENDENCIA, 'otro texto')):
            with self.assertRaises(va.ConductorRoto):
                va.preguntar('p', 9262)
        with patch.object(va.subprocess, 'run', return_value=salida(1, "Cannot find module 'x' MODULE_NOT_FOUND")):
            self.assertEqual(va.preguntar('p', 9262), '')



class Carril(unittest.TestCase):
    """26/12/2026: la clasificación corre en el carril de ChatGPT (Edge 9240, su conductor) por franjas de minutos."""

    def correr(self, responder, minutos=0, estado=None, n=90, reloj=None, en_main=None):
        import argparse
        from unittest.mock import patch
        data = catalogo(*[libro(f'isbn-{k:03d}') for k in range(n)], rels=[(f'isbn-{k:03d}', 'fantasia') for k in range(n)])
        llamadas = []

        def falso(texto):
            llamadas.append(texto)
            return responder(texto)

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(va, 'ESTADO', Path(tmp) / 'estado.json'), patch.object(va, 'METRICAS', Path(tmp) / 'm.jsonl'), \
                patch.object(va, 'catalogo_main', return_value=data), \
                patch.object(va, 'veredictos_main', return_value=en_main or {}), \
                patch.object(va, 'edge_vivo', side_effect=AssertionError('en el carril no se abre ningún Edge')), \
                patch.object(va, 'preguntar', side_effect=AssertionError('en el carril no se usa gpt-consulta')), \
                patch.object(va, 'preguntar_carril', side_effect=falso), \
                patch.object(va.time, 'monotonic', side_effect=reloj or (lambda: 0.0)):
            if estado:
                va.write_json(va.ESTADO, estado(data))
            args = argparse.Namespace(puerto=9262, pestanas=2, lote=30, max_libros=0, carril=True, minutos=minutos)
            rc = va.run(args)
            return rc, llamadas, va.read_json(va.ESTADO, {})

    @staticmethod
    def todos_fantasia(texto):
        ids = re.findall(r'^(b\d\d) \|', texto, re.M)
        return json.dumps({'libros': [{'id': i, 'pub': 'a', 'gen': ['fantasia']} for i in ids]})

    def test_acepta_con_su_conductor_sin_abrir_edge(self):
        rc, llamadas, estado = self.correr(self.todos_fantasia)
        self.assertEqual((rc, len(llamadas)), (0, 3))
        self.assertTrue(all(e['aceptado']['m'] == 'r2' for e in estado.values()))

    def test_no_relee_los_que_ya_tienen_veredicto_aunque_este_caducado(self):
        en_main = {f'isbn-{k:03d}': {'gen': ['fantasia'], 'pub': 'a', 'h': 'vieja'} for k in range(60)}
        rc, llamadas, estado = self.correr(self.todos_fantasia, en_main=en_main)
        self.assertEqual((rc, len(llamadas)), (0, 1))  # 30 sin veredicto = un lote; los 60 caducados no gastan consultas
        self.assertEqual(set(estado), {f'isbn-{k:03d}' for k in range(60, 90)})

    def test_no_empieza_lotes_pasada_la_franja(self):
        t = [0.0]

        def lento(texto):
            t[0] += 6 * 60  # cada lote, 6 min
            return self.todos_fantasia(texto)
        rc, llamadas, estado = self.correr(lento, minutos=10, n=300, reloj=lambda: t[0])
        self.assertEqual(rc, 0)
        self.assertEqual(len(llamadas), 2)  # el de 0 min y el de 6 min; a los 12 ya no empieza otro
        self.assertEqual(sum(1 for e in estado.values() if e.get('aceptado')), 60)  # lo hecho queda guardado

    def test_sin_cupo_acaba_la_franja_con_76(self):
        def sin_cupo(_texto):
            raise va.CarrilSinCupo('ChatGPTUnusualActivity')
        rc, llamadas, _ = self.correr(sin_cupo)
        self.assertEqual((rc, len(llamadas)), (va.SIN_CUPO, 1))

    def test_antes_los_libros_a_medias_que_los_nuevos(self):
        """Con franjas cortas, r3 y r4 van delante de r2: si no, 16.000 r2 no dejarían cerrar ningún veredicto."""
        def a_medias(data):
            out = {}
            for b in data['libros'][:30]:  # 30 libros ya con r2 distinto de las reglas: les toca r3
                out[b['id']] = {'h': va.huella(b), 'intentos': 0, 'r2': {'gen': ['romance'], 'pub': 'a', 'dudoso': False}}
            return out
        rc, llamadas, _ = self.correr(self.todos_fantasia, estado=a_medias, n=90)
        self.assertEqual(rc, 0)
        self.assertTrue(all(f'Tisbn-{k:03d} |' in llamadas[0] for k in range(30)))  # el primer lote es el de r3

    def test_conductor_del_carril_distingue_sin_cupo_de_un_lote_fallido(self):
        from unittest.mock import patch

        class ChatGPTUnusualActivity(RuntimeError):
            pass

        def chat_que(exc=None, respuesta='{"libros": []}'):
            def chat(texto, puerto, espera, seguir):
                self.assertEqual(puerto, 9240)
                if exc:
                    raise exc
                seguir(respuesta, 1)
            return type('rt', (), {'chat': staticmethod(chat)})

        with patch.object(va, 'textos', return_value=chat_que()):
            self.assertEqual(va.preguntar_carril('p'), '{"libros": []}')
        with patch.object(va, 'textos', return_value=chat_que(RuntimeError('pestaña cerrada'))):
            self.assertEqual(va.preguntar_carril('p'), '')
        with patch.object(va, 'textos', return_value=chat_que(ChatGPTUnusualActivity('pausa'))):
            with self.assertRaises(va.CarrilSinCupo):
                va.preguntar_carril('p')

    def test_el_conductor_del_carril_existe_en_reading_texts(self):
        import inspect
        self.assertEqual(list(inspect.signature(va.textos().chat).parameters)[:4], ['question', 'port', 'wait_min', 'follow_up'])

    def test_9240_solo_con_carril(self):
        from unittest.mock import patch
        with self.assertRaises(SystemExit):
            va.main(['run', '--puerto', '9240'])
        with patch.object(va, 'run', return_value=0) as run:
            self.assertEqual(va.main(['run', '--carril', '--minutos', '15']), 0)
            self.assertTrue(run.call_args[0][0].carril)

    def test_sin_veredicto_antes_que_caducado_y_urgentes_delante(self):
        from datetime import date
        hoy = date(2026, 12, 26)
        libros = {'a': {}, 'b': {}, 'c': {'fecha_publicacion': '2026-12-30'}, 'd': {}}
        self.assertEqual(va.prioridad(['a', 'b', 'c', 'd'], libros, hoy, {'a', 'c'}), ['c', 'b', 'd', 'a'])

    def test_una_sola_ejecucion_a_la_vez(self):
        import argparse
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(va, 'ESTADO', Path(tmp) / 'estado.json'), \
                patch.object(va, '_run', side_effect=AssertionError('no debe correr')):
            sys.path.insert(0, str(ROOT / 'scripts'))
            from meta_control import file_lock
            with file_lock(Path(tmp) / 'run.lock', blocking=False):
                self.assertEqual(va.run(argparse.Namespace()), 0)


if __name__ == '__main__':
    unittest.main()
