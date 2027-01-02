"""Premios literarios: quién ganó cada uno (Wikidata), con qué libro del catálogo se enlaza y qué páginas salen. Sin red."""
import datetime as dt
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import palmares_premios as pp  # noqa: E402
import premios_libros as pl  # noqa: E402


def cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


enrich = cargar('enrich_premios', 'enrich-reading-authors.py')
build = cargar('build_premios', 'build-reading-catalogue.py')

HOY = dt.date(2026, 12, 29)
CONF = {'grupos': [{'id': 'novela', 'nombre': 'Novela'}, {'id': 'trayectoria', 'nombre': 'A toda una obra'}],
        'premios': [{'slug': 'planeta', 'nombre': 'Premio Planeta', 'grupo': 'novela', 'qids': ['Q1'], 'que': 'x', 'unico': True},
                    {'slug': 'nobel', 'nombre': 'Premio Nobel de Literatura', 'grupo': 'trayectoria', 'qids': ['Q2', 'Q3'], 'que': 'y'}],
        'excluidos': [['Q1', 'colado', '1999']]}


def autor(n, **extra):
    return {'slug': f'autor-{n}', 'nombre': f'Autor {n}', 'wikidata': f'Q10{n}', **extra}


def gana(n, *premios):
    return {f'autor-{n}': {'qid': f'Q10{n}', 'premios': [{'premio': p, 'anio': a, 'obra': o, 'refs': r} for p, a, o, r in premios]}}


def libro(titulo, **extra):
    return {'titulo': titulo, **extra}


class Palmares(unittest.TestCase):
    def test_sin_anio_no_cuenta_y_va_del_mas_reciente_al_mas_antiguo(self):
        datos = {**gana(1, ('Q2', '1990', None, 0)), **gana(2, ('Q3', '2001', None, 0)), **gana(3, ('Q2', None, None, 5))}
        filas = pl.palmares(CONF, datos, [autor(1), autor(2), autor(3)])['nobel']
        self.assertEqual([(f['autor']['slug'], f['anio']) for f in filas], [('autor-2', '2001'), ('autor-1', '1990')])

    def test_el_finalista_anotado_como_ganador_no_entra(self):
        datos = {**gana(1, ('Q1', '2010', 'A', 2)), **gana(2, ('Q1', '2010', 'B', 0))}
        self.assertEqual([f['autor']['slug'] for f in pl.palmares(CONF, datos, [autor(1), autor(2)])['planeta']], ['autor-1'])

    def test_si_no_se_sabe_cual_de_los_dos_gano_ninguno(self):
        datos = {**gana(1, ('Q1', '2010', 'A', 0)), **gana(2, ('Q1', '2010', 'B', 0))}
        self.assertEqual(pl.palmares(CONF, datos, [autor(1), autor(2)])['planeta'], [])

    def test_un_premio_compartido_que_no_es_unico_vale_para_los_dos(self):
        datos = {**gana(1, ('Q2', '1974', None, 0)), **gana(2, ('Q2', '1974', None, 0))}
        self.assertEqual(len(pl.palmares(CONF, datos, [autor(1), autor(2)])['nobel']), 2)

    def test_una_fila_repetida_junta_la_obra_y_las_referencias(self):
        for filas in ((('Q1', '2010', None, 3), ('Q1', '2010', 'A', 0)), (('Q1', '2010', 'A', 0), ('Q1', '2010', None, 3))):
            [fila] = pl.palmares(CONF, gana(1, *filas), [autor(1)])['planeta']
            self.assertEqual((fila['obra'], fila['refs']), ('A', 3))

    def test_un_dato_roto_deja_fuera_su_fila_y_nada_mas(self):
        buena = {'premio': 'Q2', 'anio': '1990', 'obra': None, 'refs': 0}
        autores = {'bien': {'qid': 'Q1', 'premios': [buena]},
                   'a-medias': {'qid': 'Q1', 'premios': [buena, {'premio': None}, 'x', {**buena, 'anio': '19'}, {**buena, 'obra': 3}]},
                   'sin-qid': {'premios': [buena]}, 'vacio': {'qid': 'Q1', 'premios': []}, 'texto': 'x'}
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(pl.leer(tmp), {})
            path = Path(tmp) / pl.DATOS
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({'autores': autores}), encoding='utf-8')
            self.assertEqual(pl.leer(tmp), {s: {'qid': 'Q1', 'premios': [buena]} for s in ('bien', 'a-medias')})
            path.write_text('{"autores": ', encoding='utf-8')
            self.assertEqual(pl.leer(tmp), {})

    def test_excluido_a_mano(self):
        datos = {'colado': {'qid': 'Q9', 'premios': [{'premio': 'Q1', 'anio': '1999', 'obra': None, 'refs': 1}]}}
        self.assertFalse(pl.palmares(CONF, datos, [{'slug': 'colado', 'nombre': 'C', 'wikidata': 'Q9'}]).get('planeta'))

    def test_otra_identidad_no_hereda_los_premios(self):
        self.assertEqual(pl.palmares(CONF, gana(1, ('Q2', '1990', None, 0)), [autor(1, wikidata='Q777')]), {})

    def test_dos_firmas_de_una_persona_son_una_fila_y_los_dos_lo_llevan_en_su_ficha(self):
        otro = {'slug': 'black', 'nombre': 'Benjamin Black', 'wikidata': 'Q101'}
        datos = {**gana(1, ('Q2', '2005', 'El mar', 0)), 'black': {'qid': 'Q101', 'premios': gana(1, ('Q2', '2005', None, 0))['autor-1']['premios']}}
        ganadores = pl.palmares(CONF, datos, [otro, autor(1)], lambda a, obra: a['slug'] == 'autor-1')
        self.assertEqual([(f['autor']['slug'], f['obra'], [t['slug'] for t in f['tambien']]) for f in ganadores['nobel']],
                         [('autor-1', 'El mar', ['black'])])
        self.assertEqual(set(pl.de_cada_autor(CONF, ganadores, [])), {'autor-1', 'black'})

    def test_con_dos_ganadores_no_hay_pagina_y_con_tres_si(self):
        gente = [autor(n) for n in (1, 2, 3)]
        datos = {k: v for n in (1, 2, 3) for k, v in gana(n, ('Q2', f'200{n}', None, 0)).items()}
        self.assertEqual(pl.con_pagina(CONF, pl.palmares(CONF, datos, gente[:2])), [])
        [pagina] = pl.con_pagina(CONF, pl.palmares(CONF, datos, gente))
        self.assertEqual((pagina['url'], pagina['autores']), ('/recomendaciones/premios/nobel/', 3))


class ObraPremiada(unittest.TestCase):
    """Títulos reales del catálogo (28/12): Amazon cuelga del título el premio, la colección y el número."""
    SI = [('Los errantes', 'Los errantes: 1016 (Panorama de narrativas)'),
          ('Yo, Julia', 'Yo, Julia: Premio Planeta 2018 (Autores Españoles e Iberoamericanos)'),
          ('Terra Alta', 'Terra Alta: Terra Alta I: 1'),
          ('Los mares del Sur', 'Carvalho 3. Los mares del sur'),
          ('Las hijas de la criada', 'Las Hijas de la Criada. Premio Planeta 2023'),
          ('James (novela)', 'James (¿Qué nos contamos hoy?)')]
    SI += [('Patria', 'Patria. Edición especial con cantos tintados (Colección Especial)'),
           ('El perfume', 'El perfume: Historia de un asesino'),
           ('Armas, gérmenes y acero', 'Armas, gérmenes y acero: Breve historia de la humanidad en los últimos trece mil años')]
    NO = [('Binti', 'Binti: Fuego sagrado'), ('Terra Alta', 'Terra Alta: Independencia'), ('Dune', 'Dune. La Casa Harkonnen (Preludio a Dune 2)'),
          ('El psicoanalista', 'El psicoanalista en la mira (El Psicoanalista 3)'),
          ('G.', 'Encuentros y despedidas: Sobre imágenes y personas'),
          ('Matar un ruiseñor', 'Matar un ruiseñor (la novela gráfica) (Random Cómics)'),
          ('Saga', 'Saga Integral nº 04: 4 (Ciencia ficción)'),
          ('', 'Cualquiera')]

    def test_casa_la_edicion_y_no_otro_libro(self):
        for obra, titulo in self.SI:
            with self.subTest(titulo):
                self.assertTrue(pl.es_la_obra(obra, libro(titulo)))
        for obra, titulo in self.NO:
            with self.subTest(titulo):
                self.assertFalse(pl.es_la_obra(obra, libro(titulo)))

    def test_el_tomo_dos_de_una_saga_con_el_nombre_de_la_obra_no_es_la_obra(self):
        titulo = 'Terra Alta: Independencia'
        self.assertFalse(pl.es_la_obra('Terra Alta', libro(titulo, saga_amazon={'nombre': 'Terra Alta', 'numero': 2})))
        self.assertTrue(pl.es_la_obra('Terra Alta', libro(titulo, saga_amazon={'nombre': 'Terra Alta', 'numero': 1})))

    def test_el_libro_suelto_y_nunca_el_estuche(self):
        pack = {'id': 'a', 'titulo': 'Pack El cuento de la criada | Los testamentos', 'autor': 'M'}
        suelto = {'id': 'b', 'titulo': 'Los testamentos', 'autor': 'M'}
        self.assertEqual(build.libro_premiado('Los Testamentos', [pack, suelto])['id'], 'b')
        self.assertIsNone(build.libro_premiado(None, [suelto]))
        self.assertIsNone(build.libro_premiado('Los Testamentos', [pack]))

    def test_la_obra_que_dice_la_cubierta(self):
        def obra(premio, titulos, anio='2024'):
            ganadores = {premio: [{'autor': autor(1), 'anio': anio, 'obra': None, 'tambien': []}]}
            pl.obras_del_titulo(CONF, ganadores, {'Autor 1': [libro(t) for t in titulos]})
            return ganadores[premio][0]['obra']
        self.assertEqual(obra('planeta', ['Victoria: Premio Planeta 2024 (Autores)', 'Otro']), 'Victoria')
        self.assertEqual(obra('planeta', ['Victoria. Premio Planeta 2024', 'Victoria (Premio Planeta 2024)']), 'Victoria')
        self.assertIsNone(obra('planeta', ['Victoria: Premio Planeta 2024'], '2023'))
        self.assertIsNone(obra('planeta', ['Estuche Premio Planeta 2024']))
        self.assertIsNone(obra('planeta', ['A: Premio Planeta 2024', 'B: Premio Planeta 2024']))
        self.assertIsNone(obra('nobel', ['La vegetariana: Premio Nobel de Literatura 2024']), 'el Nobel no es por un libro')


class PalmaresEntero(unittest.TestCase):
    """scripts/palmares_premios.py: de las filas de Wikidata y las reglas de config/ a la lista año a año."""
    NOMBRES = {'Q101': 'Ana', 'Q102': 'Blas', 'Q103': 'Coro', 'Q201': 'Uno (novela)', 'Q202': 'Dos'}

    def lista(self, *filas, **regla):
        """Cada fila: (quién o qué, año, clave=valor)."""
        filas = [{'w': w, 'a': 'Q1', 'y': f'{a}-01-01', **({} if 'au' in x else {'hum': '1'}), **x} for w, a, x in filas]
        conf = {'premios': [{'slug': 'planeta', 'qids': ['Q1'], 'palmares': regla}, {'slug': 'nobel', 'qids': ['Q2']}]}
        salida = pp.construir(filas, conf, lambda q, idioma: self.NOMBRES.get(q), HOY)
        self.assertEqual(list(salida), ['planeta'])  # sin regla no hay palmarés
        return [(f['anio'], f['nombre'], f['obra']) for f in salida['planeta']]

    def test_del_mas_reciente_al_mas_antiguo_sin_futuro_ni_sin_fecha_ni_retirados(self):
        self.assertEqual(self.lista(('Q101', 2001, {'o': 'Q201'}), ('Q102', 2003, {}), ('Q103', 2030, {}), ('Q103', '', {}),
                                    ('Q103', 2002, {'rank': 'http://wikiba.se/ontology#DeprecatedRank'})),
                         [('2003', 'Blas', None), ('2001', 'Ana', 'Uno')])

    def test_el_premio_anotado_en_el_libro_vale_para_su_autor_y_no_se_repite_con_la_fecha_de_la_gala(self):
        self.assertEqual(self.lista(('Q201', 2001, {'au': 'Q101'})), [('2001', 'Ana', 'Uno')])
        self.assertEqual(self.lista(('Q101', 2002, {}), ('Q201', 2001, {'au': 'Q101'})), [('2002', 'Ana', None)])
        self.assertEqual(self.lista(('Q101', 2002, {'o': 'Q201'}), ('Q101', 2001, {'o': 'Q201'})), [('2001', 'Ana', 'Uno')])

    def test_dos_en_un_anio(self):
        dos = [('Q101', 2001, {}), ('Q102', 2001, {})]
        self.assertEqual(self.lista(*dos), [])  # no se sabe cuál
        self.assertEqual(len(self.lista(*dos, compartidos=['2001'])), 2)
        self.assertEqual(self.lista(*dos, quitar=[['2001', 'Q102']]), [('2001', 'Ana', None)])
        self.assertEqual(self.lista(('Q101', 2001, {'r': 'x'}), ('Q102', 2001, {})), [('2001', 'Ana', None)])
        self.assertEqual(self.lista(*dos, ('Q202', 2001, {'au': 'Q102'})), [('2001', 'Blas', 'Dos')])
        self.assertEqual(len(self.lista(*dos, ('Q202', 2001, {'au': 'Q101'}), ('Q202', 2001, {'au': 'Q102'}))), 2)  # a cuatro manos

    def test_lo_puesto_a_mano_solo_cubre_un_anio_vacio_y_la_obra_que_falta(self):
        self.assertEqual(self.lista(('Q101', 2001, {}), poner=[['2001', None, 'Otro', 'X'], ['2002', None, 'Nuevo', 'Y']], obras={'2001': 'Z'}),
                         [('2002', 'Nuevo', 'Y'), ('2001', 'Ana', 'Z')])

    def test_una_primera_fila_muy_suelta_es_una_fecha_mala(self):
        self.assertEqual([a for a, _, _ in self.lista(('Q101', 1900, {}), ('Q102', 1950, {}), ('Q103', 1951, {}))], ['1951', '1950'])

    def test_un_premio_que_pierde_filas_conserva_las_que_tenia(self):
        import libros_en_pantalla as wikidata
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'data').mkdir()
            conf = {'premios': [{'slug': 'planeta', 'qids': ['Q1'], 'palmares': {}}]}
            viejo = [{'anio': a, 'qid': None, 'nombre': 'N', 'obra': None} for a in ('2002', '2001')]
            ruta = Path(tmp) / pl.PALMARES
            ruta.write_text(json.dumps({'fecha': '2000-01-01', 'premios': {'planeta': viejo}}), encoding='utf-8')
            avisos = []
            with patch.object(pl, 'lista', return_value=conf), patch.object(wikidata, 'consulta', return_value=[]), \
                    patch.object(wikidata, 'entidades', return_value={}):
                pp.refrescar(tmp, log=avisos.append)
            self.assertEqual(pl.leer_palmares(tmp)['premios']['planeta'], viejo)
            self.assertTrue(avisos[0].startswith('::warning::'))
            with patch.object(pl, 'lista', return_value=conf), patch.object(wikidata, 'consulta', side_effect=AssertionError):
                self.assertEqual(pp.refrescar(tmp), 0)  # recién hecho: no se vuelve a preguntar

    def test_un_fichero_roto_no_tumba_la_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(pl.leer_palmares(tmp)['premios'], {})
            (Path(tmp) / 'data').mkdir()
            buena = {'anio': '2001', 'nombre': 'Ana'}
            for texto, sale in (('[]', {}), ('{"fecha": 1}', {}), ('{', {}),
                                (json.dumps({'fecha': '', 'premios': {'x': [buena, None, {'anio': 'ayer', 'nombre': 'B'}], 'y': 3}}), {'x': [buena]})):
                (Path(tmp) / pl.PALMARES).write_text(texto, encoding='utf-8')
                self.assertEqual(pl.leer_palmares(tmp)['premios'], sale)


class MandaElPalmares(unittest.TestCase):
    CONF = {**CONF, 'premios': [{**CONF['premios'][0], 'palmares': {}}, CONF['premios'][1]]}

    def cruza(self, datos, gente, *entero, libros_de=None):
        entero = [dict(zip(('anio', 'qid', 'nombre', 'obra'), f)) for f in entero]
        filas = pl.manda_el_palmares(self.CONF, pl.palmares(self.CONF, datos, gente), {'planeta': entero, 'nobel': []}, gente, libros_de)
        return filas, entero

    def test_quita_al_que_no_gano_y_completa_al_que_le_faltaba(self):
        datos = {**gana(1, ('Q1', '2001', 'A', 0), ('Q2', '1990', None, 0)), **gana(2, ('Q1', '2002', 'B', 0))}
        filas, entero = self.cruza(datos, [autor(1), autor(2), autor(3)],
                                   ('2003', 'Q103', 'Autor 3', 'C'), ('2002', 'Q999', 'De fuera', 'D'), ('2001', 'Q101', 'Autor 1', 'A'))
        self.assertEqual([(f['anio'], f['autor']['slug'], f['obra']) for f in filas['planeta']], [('2003', 'autor-3', 'C'), ('2001', 'autor-1', 'A')])
        self.assertEqual(['aqui' in x for x in entero], [True, False, True])
        self.assertEqual(len(filas['nobel']), 1)  # sin regla `palmares` no se toca

    def test_por_nombre_solo_cuando_no_hay_duda(self):
        sin_qid = autor(1, wikidata=None)
        casos = [([autor(1)], None, None, True),  # la fila no tiene identidad y hay un solo autor así llamado
                 ([autor(1), {**autor(2), 'nombre': 'Autor 1'}], None, None, False),
                 ([autor(1)], 'Q999', None, False),  # un homónimo con otra identidad
                 ([sin_qid], 'Q999', None, False),
                 ([sin_qid], 'Q999', {'Autor 1': [libro('Otra cosa')]}, False),
                 ([sin_qid], 'Q999', {'Autor 1': [libro('La obra')]}, True)]
        for gente, qid, libros_de, sale in casos:
            with self.subTest(gente=gente, qid=qid, libros_de=libros_de):
                filas, _ = self.cruza({}, gente, ('2001', qid, 'Autor 1', 'La obra'), libros_de=libros_de)
                self.assertEqual(len(filas['planeta']), int(sale))

    def test_los_anios_que_faltan(self):
        self.assertEqual(pl.sin_ganador([{'anio': '2004'}, {'anio': '2001'}, {'anio': '2002'}]), ['2003'])
        self.assertEqual(pl.sin_ganador([]), [])


def premio_wd(qid, anio=None, obra=None, refs=0, rango='normal'):
    detalle = {}
    if anio:
        detalle['P585'] = [{'datavalue': {'value': {'time': f'+{anio}-00-00T00:00:00Z'}}}]
    if obra:
        detalle['P1686'] = [{'datavalue': {'value': {'id': obra}}}]
    return {'mainsnak': {'datavalue': {'value': {'id': qid}}}, 'qualifiers': detalle, 'rank': rango, 'references': [{}] * refs}


class Recolector(unittest.TestCase):
    def pasada(self, payload, report, premios, entidades, hoy=HOY, titulos=None):
        with patch.object(enrich, 'entities', return_value=entidades) as pedido, \
                patch.object(enrich, 'place_labels', return_value=titulos or {}):
            return enrich.fill_awards_by_qid(payload, report, premios, CONF, today=hoy), pedido

    def test_lee_premio_anio_obra_y_referencias_solo_de_la_lista(self):
        entidad = {'claims': {'P166': [premio_wd('Q1', 2010, 'Q50', 2), premio_wd('Q999', 2011), premio_wd('Q2', rango='deprecated'),
                                       {'mainsnak': {'snaktype': 'novalue'}}]}}
        self.assertEqual(enrich.premios_de(entidad, pl.qids(CONF)), [{'premio': 'Q1', 'anio': '2010', 'obra': 'Q50', 'refs': 2}])

    def test_no_se_vuelve_a_preguntar_hasta_el_repaso(self):
        payload, report, premios = {'autores': [autor(1)]}, {'autor-1': {'qid': 'Q101'}}, {}
        entidades = {'Q101': {'claims': {'P166': [premio_wd('Q1', 2010, 'Q50', 1)]}}}
        self.assertEqual(self.pasada(payload, report, premios, entidades, titulos={'Q50': 'La obra'})[0], 1)
        self.assertEqual(premios['autor-1']['premios'][0]['obra'], 'La obra')
        _, pedido = self.pasada(payload, report, premios, entidades)
        pedido.assert_not_called()
        _, pedido = self.pasada(payload, report, premios, entidades, HOY + dt.timedelta(days=enrich.PREMIOS_DIAS))
        pedido.assert_called_once()

    def test_si_la_lista_de_premios_crece_se_relee(self):
        payload = {'autores': [autor(1)]}
        report = {'autor-1': {'qid': 'Q101', 'premios': f'otra {HOY.isoformat()}'}}
        _, pedido = self.pasada(payload, report, {}, {'Q101': {}})
        pedido.assert_called_once()

    def test_al_cambiar_de_identidad_se_quitan_y_se_leen_los_de_la_nueva(self):
        payload = {'autores': [autor(1, wikidata='Q500')]}
        report = {'autor-1': {'qid': 'Q500', 'premios': f'{pl.version(CONF)} {HOY.isoformat()}'}}
        premios = gana(1, ('Q1', '2010', 'A', 1))
        self.pasada(payload, report, premios, {'Q500': {'claims': {'P166': [premio_wd('Q2', 1990)]}}})
        self.assertEqual((premios['autor-1']['qid'], premios['autor-1']['premios'][0]['anio']), ('Q500', '1990'))

    def test_si_fallan_los_titulos_queda_la_obra_que_habia_y_se_reintenta(self):
        payload, report = {'autores': [autor(1)]}, {'autor-1': {'qid': 'Q101'}}
        premios = gana(1, ('Q1', '2010', 'La obra', 1))
        respuesta = {'Q101': {'claims': {'P166': [premio_wd('Q1', 2010, 'Q50', 1)]}}}
        with patch.object(enrich, 'entities', return_value=respuesta), patch.object(enrich, 'PAUSE', 0), \
                patch.object(enrich, 'get_json', return_value={'error': {'code': 'internal_api_error'}}):
            enrich.fill_awards_by_qid(payload, report, premios, CONF, today=HOY)
        self.assertEqual(premios['autor-1']['premios'][0]['obra'], 'La obra')
        self.assertNotIn('premios', report['autor-1'])

    def test_al_acabarse_el_tiempo_para_entre_lotes_y_guarda_lo_leido(self):
        gente = [autor(n) for n in range(120)]
        report = {a['slug']: {'qid': a['wikidata']} for a in gente}
        avisos = iter([False, True])
        with patch.object(enrich, 'entities', side_effect=lambda ids: {q: {} for q in ids}) as pedido:
            enrich.fill_awards_by_qid({'autores': gente}, report, {}, CONF, today=HOY, stop=lambda: next(avisos))
        self.assertEqual((pedido.call_count, sum('premios' in r for r in report.values())), (1, 50))

    def test_si_wikidata_cae_a_mitad_se_guardan_los_lotes_leidos(self):
        """Codex en #3402: el informe daba por leídos a los del primer lote y sus premios se perdían."""
        gente = [autor(n) for n in range(60)]
        report = {a['slug']: {'qid': a['wikidata']} for a in gente}
        lote = lambda ids: {q: {'claims': {'P166': [premio_wd('Q1', 2010)]}} for q in ids}  # noqa: E731
        respuestas = iter([lote, None])

        def pide(ids):
            return next(respuestas)(ids)  # el segundo lote revienta
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for ruta, dato in ((pl.LISTA, CONF), (pl.DATOS, {'autores': {}})):
                (root / ruta).parent.mkdir(parents=True, exist_ok=True)
                (root / ruta).write_text(json.dumps(dato), encoding='utf-8')
            with patch.object(enrich, 'entities', side_effect=pide), patch.object(enrich, 'place_labels', return_value={}):
                n = enrich.premios_de_autores({'autores': gente}, report, root, HOY, frozenset(), lambda: False, lambda _: None)
            guardados = pl.leer(root)
        self.assertEqual((n, len(guardados)), (50, 50))
        self.assertEqual(set(guardados), {s for s, r in report.items() if 'premios' in r})

    def test_quien_no_responde_se_reintenta(self):
        report = {'autor-1': {'qid': 'Q101'}}
        self.pasada({'autores': [autor(1)]}, report, {}, {})
        self.assertNotIn('premios', report['autor-1'])


class ListaPublicada(unittest.TestCase):
    """La lista de config/ y los datos guardados encajan entre sí."""
    @classmethod
    def setUpClass(cls):
        cls.conf = pl.lista(ROOT)

    def test_la_lista_no_se_repite_y_todo_tiene_su_grupo(self):
        slugs = [p['slug'] for p in self.conf['premios']]
        codigos = [q for p in self.conf['premios'] for q in p['qids']]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual(len(codigos), len(set(codigos)))
        grupos = {g['id'] for g in self.conf['grupos']}
        for premio in self.conf['premios']:
            with self.subTest(premio['slug']):
                self.assertRegex(premio['slug'], r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
                self.assertIn(premio['grupo'], grupos)
                self.assertTrue(premio['que'].strip())
                self.assertTrue(all(re.fullmatch(r'Q\d+', q) for q in premio['qids']))


    def test_los_palmares_publicados_cumplen_sus_reglas(self):
        datos = pl.leer_palmares(ROOT)
        reglas = {p['slug']: p['palmares'] for p in self.conf['premios'] if p.get('palmares') is not None}
        self.assertEqual(set(datos['premios']), set(reglas))
        self.assertRegex(datos['fecha'], r'^\d{4}-\d\d-\d\d$')
        for slug, regla in reglas.items():
            filas = datos['premios'][slug]
            with self.subTest(slug):
                self.assertLessEqual(set(regla), {'idioma', 'compartidos', 'quitar', 'poner', 'obras'})
                self.assertGreater(len(filas), 9)
                self.assertEqual([f['anio'] for f in filas], sorted((f['anio'] for f in filas), reverse=True))
                self.assertEqual(len(filas), len({(f['anio'], f['nombre']) for f in filas}))
                self.assertFalse({(f['anio'], f['qid']) for f in filas} & ({tuple(x) for x in regla.get('quitar', ())} - {tuple(x[:2]) for x in regla.get('poner', ())}))


class Paginas(unittest.TestCase):
    def setUp(self):
        self.gente = [autor(n) for n in (1, 2, 3)]
        libros = [{'id': f'l{n}{k}', 'slug': f'libro-{n}-{k}', 'titulo': t, 'autores': [f'Autor {n}'], 'editorial': 'Sello Sur', 'estado': 'publicado',
                   'idioma': 'es', 'fecha_publicacion': '2020-01-01', 'fecha_actualizacion': '2026-12-01', 'portada_local': '/assets/portadas/x.webp',
                   'portada_ancho': 320, 'portada_alto': 480, 'descripcion_breve': 'Sinopsis.'}
                  for n in (1, 2, 3) for k, t in enumerate([f'Premiada {n}: {n}00 (Narrativa)', f'Otra {n}'])]
        self.data = {'categorias': [], 'libros': libros, 'libro_categorias': []}
        self.plantilla = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
        build.index_categories(self.data)
        dobles = patch.object(build, 'image', return_value='')
        dobles.start()
        self.addCleanup(dobles.stop)
        datos = {k: v for n in (1, 2, 3) for k, v in gana(n, ('Q2', f'200{n}', f'Premiada {n}' if n < 3 else 'No está <aquí>', 0)).items()}
        self.ganadores = pl.palmares(CONF, datos, self.gente)
        self.paginas = pl.con_pagina(CONF, self.ganadores)

    def test_ganadores_del_mas_reciente_al_mas_antiguo_con_enlace_a_autor_y_a_la_obra(self):
        html = build.render_premio(self.paginas[0], self.data, self.plantilla)
        lista = re.search(r'id="premio-ganadores".*?</ul>', html, re.S).group(0)
        self.assertEqual(re.findall(r'<p>(\d{4})', lista), ['2003', '2002', '2001'])
        for a in self.gente:
            self.assertIn(build.author_url(a), lista)
        self.assertIn('libro-1-0/', lista)
        self.assertNotIn('libro-3-', lista)  # su obra premiada no está: se nombra sin enlace
        self.assertIn('No está &lt;aquí&gt;', lista)
        self.assertIn('También están 2 obras premiadas', html)
        self.assertEqual(html.count('<h1'), 1)
        for bloque in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
            json.loads(bloque)

    def test_la_pagina_con_palmares_da_todos_los_ganadores_los_tenga_o_no_el_catalogo(self):
        ajenos = [{'anio': str(a), 'qid': None, 'nombre': f'De <fuera> {a}', 'obra': None} for a in range(1980, 1999)]
        entero = [{'anio': '2004', 'qid': None, 'nombre': 'La última', 'obra': 'Reciente'},
                  *({'anio': f['anio'], 'qid': f['autor']['wikidata'], 'nombre': f['autor']['nombre'], 'obra': f['obra'], 'aqui': f} for f in self.paginas[0]['filas']),
                  *reversed(ajenos)]
        html = build.render_premio({**self.paginas[0], 'entero': entero, 'fecha': '2027-01-02'}, self.data, self.plantilla)
        seccion = re.search(r'id="premio-palmares".*?</section>', html, re.S).group(0)
        self.assertEqual(re.findall(r'<b>(\d{4})</b>', seccion), [f['anio'] for f in entero])
        self.assertEqual(seccion.count('<details'), 1)
        self.assertEqual(seccion.count('/recomendaciones/autores/'), 3)
        self.assertIn('libro-1-0/', seccion)
        self.assertIn('De &lt;fuera&gt; 1980', seccion)
        self.assertIn('1999', seccion)  # el año sin ganador se dice
        self.assertIn('Premio Nobel de Literatura 2004: La última, por «Reciente»', html)
        self.assertIn('todos los ganadores', re.search('<title>(.*?)</title>', html).group(1))
        self.assertNotIn('id="premio-palmares"', build.render_premio(self.paginas[0], self.data, self.plantilla))

    def test_las_fichas_con_portada_no_pierden_enlaces_ni_repiten_libro(self):
        libro = self.data['libros'][0]
        html = build.fichas_con_portada('x', 'Autores', 'de autores', [('/a/', 'Ana', '2 libros', [libro]), ('/b/', 'Blas', '1 libro', [libro]), (None, 'Coro', '1 libro', [])])
        self.assertEqual([html.count(f'<strong><a href="{u}">') + html.count(f'<li><a href="{u}">') for u in ('/a/', '/b/')], [1, 1])
        self.assertIn('<span>Coro</span>', html)
        self.assertIn('Otros 2', html)

    def test_el_indice_lleva_a_cada_premio_con_pagina(self):
        conf = {**CONF, 'grupos': CONF['grupos']}
        with patch.object(build.premios_libros, 'lista', return_value=conf):
            html = build.render_premios_indice(self.paginas, self.data, self.plantilla)
        self.assertIn('href="/recomendaciones/premios/nobel/"', html)
        self.assertNotIn('href="/recomendaciones/premios/planeta/"', html)

    def test_la_ficha_del_autor_enlaza_solo_los_premios_con_pagina(self):
        filas = [{'nombre': 'Premio Nobel de Literatura', 'anio': '2001', 'obra': None, 'url': '/recomendaciones/premios/nobel/'},
                 {'nombre': 'Premio Planeta', 'anio': '1999', 'obra': 'A & B', 'url': None}]
        html = build.premios_autor_html(filas)
        self.assertEqual(html.count('/recomendaciones/premios/'), 1)
        self.assertIn('A &amp; B', html)


if __name__ == '__main__':
    unittest.main()
