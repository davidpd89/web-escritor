"""Fondo de catálogo del barredor de listados (scripts/amazon_listados.py): todo Amazon por departamentos hasta las
hojas, sin corte de fecha, en ciclos; con páginas sintéticas y sin red."""
import gzip
import json
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_listados as al  # noqa: E402
from test_amazon_listados import LectorFalso, isbn13_de, pagina, tarjeta  # noqa: E402

HOY = '2026-12-21'
RAIZ = [{'nombre': 'Libros', 'nodo': al.BOOKS_NODE}, {'nombre': 'Arte', 'nodo': '11'},
        {'nombre': 'Fantasía', 'nodo': '12'}]


class Arbol(unittest.TestCase):
    def test_registra_nombres_y_padres(self):
        estado = {}
        self.assertEqual(al.registrar(estado, al.BOOKS_NODE, pagina([], departamentos=RAIZ)), ['11', '12'])
        hijo = [{'nombre': '‹ Libros', 'nodo': al.BOOKS_NODE}, {'nombre': 'Fantasía', 'nodo': '12'},
                {'nombre': 'Épica', 'nodo': '121'}]
        self.assertEqual(al.registrar(estado, '12', pagina([], departamentos=hijo)), ['121'])
        self.assertEqual(estado['arbol']['121'], {'nombre': 'Épica', 'padre': '12'})
        self.assertEqual(estado['arbol'][al.BOOKS_NODE], {'nombre': 'Libros', 'padre': None})
        self.assertEqual(estado['arbol']['12']['padre'], al.BOOKS_NODE)


class FiltroNoEsDepartamento(unittest.TestCase):
    """El rh de cada enlace del panel lleva «p_n_feature_browse-bin:<idioma>» al final: no es un departamento."""
    RH = f'n:{al.BOOKS_NODE},n:902486031,p_n_feature_browse-bin:{al.CASTELLANO}'

    def test_el_extractor_toma_solo_segmentos_n(self):
        js = al.EXTRACTOR.read_text(encoding='utf-8')
        literal = re.search(r'rh\.matchAll\(/(.+?)/g\)', js).group(1)
        self.assertEqual(re.findall(literal, self.RH), [al.BOOKS_NODE, '902486031'])

    def test_registrar_ignora_el_filtro(self):
        estado = {}
        panel = RAIZ + [{'nombre': 'Tienda Kindle', 'nodo': al.CASTELLANO}]
        self.assertEqual(al.registrar(estado, al.BOOKS_NODE, pagina([], departamentos=panel)), ['11', '12'])
        self.assertNotIn(al.CASTELLANO, estado['arbol'])

    def test_sanear_quita_el_filtro_y_relee_el_padre(self):
        estado = {'arbol': {al.BOOKS_NODE: {'nombre': 'Libros', 'padre': None},
                            al.CASTELLANO: {'nombre': 'Tienda Kindle', 'padre': al.BOOKS_NODE}},
                  'partidos': {}, 'trozos': {al.BOOKS_NODE: {'pagina': 3}},
                  'fondo': {'ciclo': 1, 'partidos': {al.BOOKS_NODE: [al.CASTELLANO]},
                            'trozos': {al.BOOKS_NODE: {'pagina': 1, 'hecho': 'partido'},
                                       al.CASTELLANO: {'pagina': 2}}}}
        al.sanear(estado)
        self.assertEqual(list(estado['arbol']), [al.BOOKS_NODE])
        self.assertEqual(estado['trozos'], {al.BOOKS_NODE: {'pagina': 3}})
        self.assertEqual(estado['fondo']['partidos'], {})
        self.assertEqual(estado['fondo']['trozos'], {al.BOOKS_NODE: {'pagina': 1}})
        self.assertEqual(al.siguiente(al.preparar_fondo(estado, HOY)), (al.BOOKS_NODE, 1))

    def test_pagina_que_no_avanza_cierra_el_trozo(self):
        estado = {'fondo': {'trozos': {'11': {'pagina': 2}}}}
        repetida = pagina([tarjeta('846666666')], 1, 3, True)
        self.assertEqual(al.avanzar(estado, '11', repetida, HOY, fondo=True), 'fin')
        self.assertEqual(estado['fondo']['trozos']['11'], {'pagina': 2, 'hecho': 'fin'})


class Ciclo(unittest.TestCase):
    def test_baja_hasta_las_hojas_sin_corte_y_vuelve_a_empezar(self):
        estado = {}
        fondo = al.preparar_fondo(estado, HOY)
        self.assertEqual(fondo['ciclo'], 1)
        self.assertEqual(al.siguiente(fondo), (al.BOOKS_NODE, 1))
        self.assertEqual(al.avanzar(estado, al.BOOKS_NODE, pagina([tarjeta('842222222')], departamentos=RAIZ), HOY,
                                    fondo=True), 'partido')
        self.assertEqual(al.siguiente(fondo), ('11', 1))
        # Una hoja con libros viejos no corta: el fondo no tiene fecha límite.
        viejo = pagina([tarjeta('843333333', '1 de enero de 1999')], departamentos=RAIZ)
        self.assertEqual(al.avanzar(estado, '11', viejo, HOY, fondo=True), 'sigue')
        ultima = pagina([tarjeta('844444444', '1 de enero de 1990')], 2, 2, False, departamentos=RAIZ)
        self.assertEqual(al.avanzar(estado, '11', ultima, HOY, fondo=True), 'fin')
        self.assertEqual(al.avanzar(estado, '12', pagina([tarjeta('845555555')], 1, 1, False), HOY, fondo=True), 'fin')
        self.assertIsNone(al.siguiente(fondo))
        otra = al.preparar_fondo(estado, '2027-01-10')
        self.assertEqual((otra['ciclo'], sorted(otra['trozos'])), (2, ['11', '12']))
        # El barrido de novedades sigue con su propio árbol: no hereda las hojas del fondo.
        self.assertEqual(al.hojas(al.preparar(estado, HOY)), [al.BOOKS_NODE])


class Barredor(unittest.TestCase):
    def test_tras_las_novedades_sigue_el_fondo(self):
        conocido = isbn13_de('846666666')
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            with patch.object(al, 'ESTADO', d / 'estado.json'), patch.object(al, 'SALIDA', d / 'l.json'), \
                    patch.object(al, 'FONDO', d / 'fondo.jsonl'), patch.object(al, 'MAS_VENDIDOS', d / 'mv.json'):
                lector = LectorFalso([
                    pagina([tarjeta('842222222')], 1, 1, False),  # novedades: un trozo de una página
                    pagina([tarjeta('848888888')], 1, 1, False),  # más vendidos del día (orden por defecto)
                    pagina([], departamentos=RAIZ[:2]),  # fondo: la raíz se parte en «Arte»
                    pagina([tarjeta('846666666', '1 de enero de 2001'), tarjeta('847777777', '2 de enero de 2001')],
                           1, 1, False),
                ])
                barredor = al.Barredor(lector, extractor='js', pausa=(0, 0), fondo=True)
                barredor.conocidos = {conocido}
                self.assertEqual([barredor.turno(HOY) for _ in range(4)], ['fin', 'fin', 'partido', 'fin'])
                # Árbol de una hoja: la vuelta del fondo acaba aquí y el motor se cierra hasta mañana (David, 22/12).
                self.assertFalse(barredor.pendiente(HOY))
                manana = (date.fromisoformat(HOY) + timedelta(days=1)).isoformat()
                self.assertTrue(barredor.pendiente(manana))
                listado = json.loads((d / 'l.json').read_text(encoding='utf-8'))
                # Al listado publicado van las novedades y lo del catálogo; el resto del fondo, solo a fondo.jsonl.
                self.assertEqual(sorted(listado), sorted([isbn13_de('842222222'), conocido]))
                fondo = al.leer_fondo(d / 'fondo.jsonl')
                self.assertEqual(len(fondo), 2)
                self.assertEqual(fondo[conocido]['nodos'], ['11'])

    def test_rapido_solo_novedades_el_fondo_lo_lee_el_barrido(self):
        # 23/12: con el barrido rápido en el mismo Edge, el barredor no entra en el fondo aunque lo tenga activado.
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            with patch.object(al, 'ESTADO', d / 'estado.json'), patch.object(al, 'SALIDA', d / 'l.json'), \
                    patch.object(al, 'FONDO', d / 'fondo.jsonl'), patch.object(al, 'MAS_VENDIDOS', d / 'mv.json'):
                lector = LectorFalso([pagina([tarjeta('842222222')], 1, 1, False),
                                      pagina([tarjeta('848888888')], 1, 1, False)])  # más vendidos: también con rápido
                barredor = al.Barredor(lector, extractor='js', pausa=(0, 0), fondo=True, rapido=True)
                self.assertEqual(barredor.turno(HOY), 'fin')
                self.assertEqual(barredor.turno(HOY), 'fin')
                self.assertIsNone(barredor.turno(HOY))
                self.assertFalse(barredor.pendiente(HOY))
                self.assertEqual(len(lector.urls), 2)

    def test_leer_fondo_une_departamentos_y_se_salta_lineas_rotas(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'fondo.jsonl'
            path.write_text('\n'.join([json.dumps(['9781', {'visto': '2026-12-01', 'nodos': ['11'], 'precio_centimos': 900}]),
                                       '["9781", {"visto": "2026-12-2',
                                       json.dumps(['9781', {'visto': '2026-12-20', 'nodos': ['12'], 'precio_centimos': 950}])])
                            + '\n', encoding='utf-8')
            filas = al.compactar_fondo(path)
            self.assertEqual(filas['9781'], {'visto': '2026-12-20', 'nodos': ['11', '12'], 'precio_centimos': 950})
            self.assertEqual(len(path.read_text(encoding='utf-8').splitlines()), 1)

    def test_filas_del_fondo_como_texto_se_comportan_como_un_dict(self):
        filas = al.Filas()
        filas['9781'] = {'visto': '2026-12-24', 'titulo': 'Ñu'}
        copia = filas.copy()
        copia['9782'] = {'visto': '2026-12-23'}
        copia['9781'] = {**copia['9781'], 'nodos': ['1']}
        self.assertEqual(filas, {'9781': {'visto': '2026-12-24', 'titulo': 'Ñu'}})  # la copia no toca la caché
        self.assertEqual(copia['9781'], {'visto': '2026-12-24', 'titulo': 'Ñu', 'nodos': ['1']})
        self.assertEqual((len(copia), '9783' in copia, copia.get('9783')), (2, False, None))
        self.assertTrue(al.Filas() == {} and not al.Filas())

    def test_leer_fondo_incremental_lee_solo_lo_nuevo_y_relee_si_se_reescribe(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'fondo.jsonl'
            path.write_text(json.dumps(['9781', {'visto': '2026-12-01', 'nodos': ['11']}]) + '\n', encoding='utf-8')
            primera = al.leer_fondo(path)
            primera['9999'] = {'visto': 'x'}  # el dict devuelto es del que llama: no ensucia la caché
            with open(path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(['9782', {'visto': '2026-12-02'}]) + '\n')
                f.write('["9783", {"visto": "2026-12-0')  # a medias: aún no cuenta
            leidas = []
            original = al._unir_linea
            with patch.object(al, '_unir_linea', side_effect=lambda filas, linea: (leidas.append(linea), original(filas, linea))):
                filas = al.leer_fondo(path)
            self.assertEqual(len(leidas), 1)  # solo la línea nueva completa
            self.assertEqual(sorted(filas), ['9781', '9782'])
            with open(path, 'a', encoding='utf-8') as f:
                f.write('3"}]\n')
            self.assertIn('9783', al.leer_fondo(path))
            al.compactar_fondo(path)  # reescribe el fichero: se relee desde cero, mismo resultado
            self.assertEqual(sorted(al.leer_fondo(path)), ['9781', '9782', '9783'])
            path.write_text(json.dumps(['9790', {'visto': '2026-12-05'}]) + '\n' * 3000, encoding='utf-8')
            self.assertEqual(sorted(al.leer_fondo(path)), ['9790'])  # reescrito y más largo: no mezcla lo viejo

    def test_subir_fondo_crea_la_release_y_sustituye_el_fichero(self):
        llamadas = []

        class Hecho:
            def __init__(self, code):
                self.returncode = code

        def run(cmd, **kw):
            llamadas.append(cmd[:3])
            return Hecho(1 if cmd[:3] == ['gh', 'release', 'view'] else 0)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'fondo.jsonl'
            path.write_text(json.dumps(['9781', {'visto': HOY}]) + '\n', encoding='utf-8')
            with patch.object(al.subprocess, 'run', side_effect=run):
                self.assertEqual(al.subir_fondo(path), 1)
            with gzip.open(Path(tmp) / 'fondo.jsonl.gz', 'rt', encoding='utf-8') as f:
                self.assertIn('9781', f.read())
        self.assertEqual(llamadas, [['gh', 'release', 'view'], ['gh', 'release', 'create'], ['gh', 'release', 'upload']])


if __name__ == '__main__':
    unittest.main()
