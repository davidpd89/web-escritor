"""Barrido rápido continuo (scripts/amazon_barrido.py): el coordinador con un trabajador falso (sin Edge) reparte el
árbol y las hojas, se reanuda desde estado.json, empieza cada vuelta nueva por lo nuevo y frena por captcha; la
rotación de tarjetas.jsonl no hace perder ni repetir líneas en importar_barrido."""
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_barrido as ab  # noqa: E402
import amazon_listados as al  # noqa: E402
from test_amazon_listados import tarjeta  # noqa: E402


class Sitio:
    """Amazon falso: árbol de nodos y, en cada hoja, una lista de libros ordenada de lo nuevo a lo viejo."""
    POR_PAGINA = 4

    def __init__(self, arbol, libros):
        self.arbol, self.libros = arbol, libros  # arbol: nodo -> [hijos]; libros: hoja -> [stem]
        self.leidas = []

    def __call__(self, nodo, pagina):
        self.leidas.append((nodo, pagina))
        orden, pagina = ab.orden_de(pagina), ab.pagina_real(pagina)
        hijos = self.arbol.get(nodo) or []
        deps = [{'nodo': nodo, 'nombre': f'N{nodo}'}] + [{'nodo': h, 'nombre': f'N{h}'} for h in hijos]
        lista = self.libros.get(nodo) or []
        if orden == 'price-asc-rank':
            lista = lista[len(lista) // 3:] + lista[:len(lista) // 3]  # otro orden, otra porción tras el tope
        elif orden == 'price-desc-rank':
            lista = lista[::-1]
        ultima = max(1, -(-len(lista) // self.POR_PAGINA))
        trozo = lista[(pagina - 1) * self.POR_PAGINA:pagina * self.POR_PAGINA]
        return {'departamentos': deps, 'tarjetas': [tarjeta(s) for s in trozo], 'ultima_pagina': ultima,
                'siguiente': pagina < ultima, 'resumen': f'{len(lista)} resultados'}


def correr(coord, sitio, tope=None, pestanas=3):
    """Bucle del barrido con el trabajador falso; para tras `tope` resultados o al terminar la vuelta."""
    n = 0
    while not coord.terminada():
        tareas = coord.tomar(pestanas)
        for nodo, pagina in tareas:
            coord.anotar(nodo, pagina, sitio(nodo, pagina))
            n += 1
            if tope and n >= tope:
                return n
    return n


def stems(prefijo, n):
    return [f'{prefijo}{i:07d}' for i in range(n)]


R = ab.RAIZ


class Reparto(unittest.TestCase):
    def test_arbol_hojas_y_tope_de_75(self):
        sitio = Sitio({R: ['A', 'B'], 'A': ['A1', 'A2']},
                      {'A1': stems('11', 10), 'A2': stems('12', 3), 'B': stems('13', 4 * 80)})
        filas = []
        coord = ab.Coordinador({}, filas.append)
        correr(coord, sitio)
        esperadas = {(n, 1) for n in (R, 'A', 'B', 'A1', 'A2')} | {('A1', 2), ('A1', 3)} | \
            {('B', p) for p in range(2, ab.TOPE + 1)} | \
            {('B', i * ab.SALTO + p) for i in (1, 2) for p in range(1, ab.TOPE + 1)}  # tope: otros órdenes
        self.assertEqual(set(sitio.leidas), esperadas)
        self.assertEqual(len(sitio.leidas), len(esperadas))  # nada dos veces
        self.assertEqual(set(coord.hojas), {'A1', 'A2', 'B'})
        self.assertEqual(coord.hojas['B']['ultima'], 80)
        self.assertTrue(coord.hojas['B']['tope'])
        self.assertEqual(coord.arbol['A1']['padre'], 'A')
        # tarjetas solo de hojas, con su nodo y página, en el formato que lee importar
        self.assertEqual(len(filas), 10 + 3 + 3 * 4 * ab.TOPE)
        # las 80 páginas de B quedan cubiertas: el desplazamiento por precio trae lo que pasa de la 75 por fecha
        vistos_b = {f['asin'] for f in filas if f['nodo'] == 'B'}
        self.assertEqual(len(vistos_b), 4 * 80)
        self.assertEqual({f['orden'] for f in filas if f['nodo'] == 'B'}, set(ab.ORDENES))
        self.assertTrue(all(1 <= f['pagina'] <= ab.TOPE for f in filas))
        self.assertIn('s=price-asc-rank&page=1', ab.url('B', ab.SALTO + 1))
        self.assertTrue({'nodo', 'pagina', 'orden', 'isbn', 'fecha_iso', 'asin'} <= set(filas[0]))
        self.assertEqual({f['nodo'] for f in filas}, {'A1', 'A2', 'B'})

    def test_paginas_1_antes_que_el_resto(self):
        sitio = Sitio({R: ['A', 'B']}, {'A': stems('11', 20), 'B': stems('12', 20)})
        correr(ab.Coordinador({}, lambda f: None), sitio, pestanas=1)
        primeras = [k for k in sitio.leidas if k[1] == 1]
        self.assertEqual(sitio.leidas[:3], primeras)


class Reanudar(unittest.TestCase):
    def test_sigue_donde_lo_dejo_sin_repetir(self):
        sitio = Sitio({R: ['A', 'B'], 'A': ['A1']}, {'A1': stems('11', 30), 'B': stems('12', 30)})
        est = {}
        coord = ab.Coordinador(est, lambda f: None)
        correr(coord, sitio, tope=7, pestanas=1)
        guardado = json.loads(json.dumps(coord.guardable()))  # ida y vuelta por estado.json
        self.assertEqual(len(guardado['hechas']), 7)
        coord2 = ab.Coordinador(guardado, lambda f: None)
        correr(coord2, sitio, pestanas=1)
        self.assertEqual(len(sitio.leidas), len(set(sitio.leidas)))
        self.assertEqual(len(coord2.hechas), 4 + 7 + 7)  # páginas 1 de R, A, A1, B + 2..8 de A1 y de B
        self.assertEqual(coord2.vuelta['n'], 1)

    def test_formato_del_barrido_a_mano(self):
        """estado.json del 22/12 (sin vuelta ni cabezas): la reanudación pide lo que falta de sus hojas."""
        est = {'arbol': {R: {'nombre': 'Libros', 'padre': None}, 'H': {'nombre': 'H', 'padre': R}},
               'hechas': [[R, 1], ['H', 1], ['H', 2]], 'hojas': {'H': {'ultima': 4, 'tope': False, 'resumen': 'x'}},
               'hechas_price-asc-rank': [['H', 1]]}
        coord = ab.Coordinador(est, lambda f: None)
        self.assertEqual(sorted(coord.tomar(10)), [('H', 3), ('H', 4)])
        self.assertIn('hechas_price-asc-rank', coord.guardable())


class VueltaNueva(unittest.TestCase):
    def test_empieza_por_lo_nuevo(self):
        viejos = stems('11', 40)
        sitio = Sitio({R: ['A', 'B']}, {'A': list(viejos), 'B': stems('12', 40)})
        coord = ab.Coordinador({}, lambda f: None, fecha=lambda: '2026-12-23T10:00:00')
        correr(coord, sitio)
        self.assertTrue(coord.terminada())
        coord.nueva_vuelta()
        self.assertTrue(coord.vuelta.pop('corta'))  # tras una completa toca corta; aquí se mide la completa
        self.assertEqual(coord.vuelta, {'n': 2, 'inicio': '2026-12-23T10:00:00'})
        self.assertEqual(coord.est['vueltas'][0]['paginas'], 3 + 9 + 9)
        self.assertFalse(coord.hechas)
        # en A salen 10 libros nuevos delante (dos páginas y media); B igual que antes
        sitio.libros['A'] = stems('19', 10) + viejos
        sitio.leidas = []
        correr(coord, sitio, pestanas=1)
        orden = sitio.leidas
        self.assertEqual(orden[:3], [(R, 1), ('A', 1), ('B', 1)])
        # lo nuevo de A (p2 y p3) va antes que cualquier otra página 2..; la p4 ya es casi todo conocido
        self.assertEqual(orden[3:5], [('A', 2), ('A', 3)])
        self.assertEqual(len(orden), len(set(orden)))
        self.assertEqual(len(orden), 3 + 12 + 9)  # y la vuelta entera se lee igual (A ya tiene 13 páginas)
        self.assertEqual(coord.hojas['A']['ultima'], 13)

    def test_cada_vuelta_guarda_su_historia(self):
        sitio = Sitio({R: ['A']}, {'A': stems('11', 5)})
        coord = ab.Coordinador({}, lambda f: None)
        for _ in range(3):
            correr(coord, sitio)
            coord.nueva_vuelta()
        self.assertEqual([v['n'] for v in coord.est['vueltas']], [1, 2, 3])
        self.assertEqual(coord.vuelta['n'], 4)


class Frenos(unittest.TestCase):
    def test_captcha_espera_y_reintenta_hasta_5(self):
        coord = ab.Coordinador({}, lambda f: None)
        self.assertEqual(coord.tomar(5), [(R, 1)])
        esperas = []
        for _ in range(ab.REINTENTOS + 1):
            esperas.append(coord.anotar(R, 1, {'captcha': True}))
            coord.tomar(5)
        self.assertEqual(esperas, [30, 60, 90, 120, 150, 180])
        self.assertTrue(coord.terminada())  # sexta vez: queda para la vuelta siguiente
        self.assertEqual(coord.captchas, 6)

    def test_error_429_espera_y_otro_error_no(self):
        coord = ab.Coordinador({}, lambda f: None)
        coord.tomar(1)
        self.assertEqual(coord.anotar(R, 1, None, 'HTTPError 429'), 30)
        coord.tomar(1)
        self.assertEqual(coord.anotar(R, 1, None, 'ValueError página sin tarjetas'), 0)

    def test_tarea_sin_respuesta_vuelve_a_la_cola(self):
        t = [1000.0]
        coord = ab.Coordinador({}, lambda f: None, reloj=lambda: t[0])
        self.assertEqual(coord.tomar(1), [(R, 1)])
        self.assertEqual(coord.vencidas(), [])
        t[0] += ab.VENCIDA_S + 1
        self.assertEqual(coord.vencidas(), [(R, 1)])
        self.assertEqual(coord.tomar(1), [(R, 1)])


class Rotacion(unittest.TestCase):
    def test_importar_barrido_sigue_tras_rotar_sin_perder_ni_repetir(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as pila:
            tmp = Path(tmp)
            for nombre, valor in {'FONDO': tmp / 'fondo.jsonl', 'IMPORTADO': tmp / 'imp.json',
                                  'ARBOL_BARRIDO': tmp / 'arbol.json'}.items():
                pila.enter_context(patch.object(al, nombre, valor))
            actual = tmp / 'tarjetas.jsonl'

            def anadir(prefijo, n):
                with open(actual, 'a', encoding='utf-8') as f:
                    for s in stems(prefijo, n):
                        f.write(json.dumps(ab.fila_tarjeta(tarjeta(s), al.BOOKS_NODE, 1)) + '\n')

            anadir('84', 3)
            self.assertEqual(al.importar_barrido('2026-12-23', actual)['lineas'], 3)
            anadir('85', 2)  # sin importar todavía cuando rota
            self.assertIsNone(ab.rotar(actual, rotar_mb=1))  # aún pequeño
            primero = ab.rotar(actual, rotar_mb=0, sello='20261223-100000')
            self.assertFalse(actual.exists())
            anadir('86', 4)
            ab.rotar(actual, rotar_mb=0, sello='20261223-110000')
            anadir('87', 1)
            self.assertEqual(al.importar_barrido('2026-12-23', actual)['lineas'], 2 + 4 + 1)
            self.assertEqual(al.importar_barrido('2026-12-23', actual)['lineas'], 0)
            filas = (tmp / 'fondo.jsonl').read_text(encoding='utf-8').splitlines()
            self.assertEqual(len(filas), 3 + 2 + 4 + 1)
            self.assertTrue(primero.exists())

    def test_rotar_guarda_solo_los_ultimos(self):
        with tempfile.TemporaryDirectory() as tmp:
            actual = Path(tmp) / 'tarjetas.jsonl'
            for h in range(4):
                actual.write_text('{}\n', encoding='utf-8')
                ab.rotar(actual, rotar_mb=0, archivos=2, sello=f'20261223-0{h}0000')
            self.assertEqual([p.name for p in ab.ficheros_tarjetas(actual)],
                             ['tarjetas-20261223-020000.jsonl', 'tarjetas-20261223-030000.jsonl'])


class GuardarEstado(unittest.TestCase):
    """28/12 09:26: «Acceso denegado» al reemplazar estado.json mató el hilo del barrido (3 h parado)."""

    def test_un_estado_ocupado_no_para_el_barrido(self):
        import meta_control
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / 'estado.json'
            self.assertTrue(ab.guardar_estado(ruta, {'a': 1}))
            with patch.object(meta_control.os, 'replace', side_effect=PermissionError(13, 'Acceso denegado')), \
                 patch.object(meta_control.time, 'sleep'):
                self.assertFalse(ab.guardar_estado(ruta, {'a': 2}))
            self.assertEqual(ab.leer_estado(ruta), {'a': 1})
            self.assertTrue(ab.guardar_estado(ruta, {'a': 3}))
            self.assertEqual(ab.leer_estado(ruta), {'a': 3})


class Pulso(unittest.TestCase):
    def test_linea_de_avance_casa_con_el_patron_del_pulso(self):
        import re
        import pulso
        coord = ab.Coordinador({}, lambda f: None)
        self.assertRegex(f'12:00:00 {coord.avance()}', re.compile(pulso.PATRONES['barrido']))
        config = json.loads((ROOT / 'config' / 'pulso.json').read_text(encoding='utf-8'))
        entradas = config['comprobaciones'] if isinstance(config, dict) else config
        # 23/12: un solo Edge; el barrido escribe en el registro del lector (tarea web-escritor-amazon), sin tarea propia.
        tareas = {c.get('tarea') for c in entradas}
        self.assertIn('web-escritor-amazon', tareas)
        self.assertFalse(tareas & {'web-escritor-amazon-barrido', 'web-escritor-amazon-listados'})
        rutas = {c.get('patron'): c.get('ruta') for c in entradas if c.get('patron')}
        self.assertEqual(rutas['barrido'], rutas['amazon'])
        self.assertEqual(rutas['listados'], rutas['amazon'])

    def test_barrer_se_para_con_el_evento_y_no_cierra_el_edge_compartido(self):
        import threading
        parar = threading.Event()
        parar.set()
        with tempfile.TemporaryDirectory() as tmp, patch.object(ab, 'preparar_edge') as preparar, \
                patch('multiprocessing.Process') as proceso:
            ab.barrer(pestanas=1, puerto=9275, horas=1, out=Path(tmp), perfil=Path(tmp) / 'lector',
                      cerrar_edge=False, parar=parar)
        preparar.assert_not_called()
        self.assertEqual(proceso.call_args.kwargs['args'][2], str(Path(tmp) / 'lector'))


class Cli(unittest.TestCase):
    def test_subcomando_barrer(self):
        with patch.object(ab, 'barrer') as barrer:
            self.assertEqual(al.main(['barrer', '--pestanas', '2', '--horas', '0.05']), 0)
        barrer.assert_called_once_with(pestanas=2, puerto=9290, horas=0.05)


if __name__ == '__main__':
    unittest.main()
