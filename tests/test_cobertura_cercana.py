import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import cobertura_cercana as cc  # noqa: E402

HOST = 'https://www.todostuslibros.com/libros/'


def pagina(*isbns):
    return ''.join(f'<a href="{HOST}libro-{i}_{i[:3]}-{i[3:5]}-{i[5:]}">x</a>' for i in isbns)


def ficha(fecha):
    return f'<dt>Fecha publicación</dt><dd>{fecha}</dd>' if fecha else ''


class LeerListado(unittest.TestCase):
    def fetch_de(self, paginas, fechas):
        def fetch(url):
            if '/categoria/' in url:
                n = int(url.rsplit('page=', 1)[1])
                return pagina(*paginas[n - 1]) if n <= len(paginas) else ''
            isbn = url.rsplit('_', 1)[1].replace('-', '')
            return ficha(fechas.get(isbn))
        return fetch

    def test_pagina_entera_dentro_y_frontera_ficha_a_ficha(self):
        a, b, c, d = '9788400000103', '9788400000202', '9788400000301', '9788400000400'
        fechas = {a: '15-11-2026', b: '16-11-2026', c: '16-11-2026', d: '20-11-2026'}
        fetch = self.fetch_de([[a, b], [c, d]], fechas)
        dentro = cc.leer_listado(fetch, 'x', 'proximas_apariciones', 'asc', '2026-11-14', '2026-11-16')
        self.assertEqual(set(dentro), {a, b, c})

    def test_pagina_con_primer_extremo_fuera_va_ficha_a_ficha(self):
        a, b = '9788400000103', '9788400000202'
        fetch = self.fetch_de([[a, b]], {a: '15-11-2026', b: '16-11-2026'})
        self.assertEqual(set(cc.leer_listado(fetch, 'x', 'proximas_apariciones', 'asc', '2026-11-16', '2026-11-18')), {b})

    def test_fecha_ilegible_en_el_extremo_no_corta_la_paginacion(self):
        """Codex P2 (#2685): sin fecha legible fuera de la ventana, la página siguiente se sigue leyendo."""
        a, b, c = '9788400000103', '9788400000202', '9788400000301'
        fetch = self.fetch_de([[a, b], [c]], {b: '15-11-2026', c: '16-11-2026'})  # a sin fecha
        dentro = cc.leer_listado(fetch, 'x', 'proximas_apariciones', 'asc', '2026-11-14', '2026-11-16')
        self.assertEqual(set(dentro), {b, c})

    def test_fecha_legible_pasada_la_ventana_si_corta(self):
        a, b, c = '9788400000103', '9788400000202', '9788400000301'
        base, pedidas = self.fetch_de([[a, b], [c]], {b: '20-11-2026', c: '21-11-2026'}), []

        def fetch(url):
            pedidas.append(url)
            return base(url)
        cc.leer_listado(fetch, 'x', 'proximas_apariciones', 'asc', '2026-11-14', '2026-11-16')
        self.assertFalse(any('page=2' in u for u in pedidas))

    def test_listado_que_repite_pagina_se_corta(self):
        a = '9788400000103'
        base, pedidas = self.fetch_de([[a], [a], [a]], {a: '14-11-2026'}), []

        def fetch(url):
            pedidas.append(url)
            return base(url)
        self.assertEqual(set(cc.leer_listado(fetch, 'x', 'novedades', 'desc', '2026-11-14', '2026-11-16')), {a})
        self.assertEqual(sum('/categoria/' in u for u in pedidas), 2)  # la 3 no se pide: la 2 repite la 1


class Frontera(unittest.TestCase):
    @staticmethod
    def con_control(doce):
        return doce + str(-sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(doce)) % 10)

    def leer(self, fechas, orden, desde, hasta):
        isbns = [self.con_control(f'97884000{n:04d}') for n in range(1, 33)]  # una página de 32 tarjetas
        tabla, pedidas = dict(zip(isbns, fechas)), []

        def fetch(url):
            if '/categoria/' in url:
                return pagina(*isbns) if url.endswith('page=1') else ''
            pedidas.append(url)
            return ficha(tabla[url.rsplit('_', 1)[1].replace('-', '')])
        dentro = cc.leer_listado(fetch, 'x', 'proximas_apariciones', orden, desde, hasta)
        return isbns, dentro, len(pedidas)

    def test_el_corte_se_busca_por_biseccion(self):
        fechas = ['17-11-2026'] * 9 + ['18-11-2026'] * 4 + ['25-11-2026'] * 40
        isbns, dentro, fichas = self.leer(fechas, 'asc', '2026-11-16', '2026-11-18')
        self.assertEqual(set(dentro), set(isbns[:13]))
        self.assertLess(fichas, len(isbns) / 2)

    def test_descendente_y_tramo_en_medio(self):
        fechas = ['25-11-2026'] * 3 + ['18-11-2026'] * 5 + ['10-11-2026'] * 40
        isbns, dentro, _fichas = self.leer(fechas, 'desc', '2026-11-16', '2026-11-18')
        self.assertEqual(set(dentro), set(isbns[3:8]))

    def test_fecha_ilegible_vuelve_a_ficha_a_ficha(self):
        fechas = ['17-11-2026', '', '17-11-2026'] + [''] * 20 + ['25-11-2026'] * 40
        isbns, dentro, fichas = self.leer(fechas, 'asc', '2026-11-16', '2026-11-18')
        self.assertEqual(set(dentro), {isbns[0], isbns[2]})
        self.assertEqual(fichas, len(isbns))  # todas, y ninguna dos veces


class PresupuestoTests(unittest.TestCase):
    A, B, C, D = '9788400000103', '9788400000202', '9788400000301', '9788400000400'
    FECHAS = {A: '15-11-2026', B: '15-11-2026', C: '16-11-2026', D: '16-11-2026'}
    LISTADOS = [('uno', 'novedades', 'desc'), ('dos', 'novedades', 'desc')]

    def fuente(self, pedidas):
        """Dos categorías de dos páginas cada una, todas dentro de la ventana."""
        paginas = {'uno': [[self.A], [self.B]], 'dos': [[self.C], [self.D]]}

        def get(url):
            pedidas.append(url)
            if '/categoria/' in url:
                categoria = next(c for c in paginas if f'/{c}' in url)
                n = int(url.rsplit('page=', 1)[1])
                return pagina(*paginas[categoria][n - 1]) if n <= 2 else ''
            return ficha(self.FECHAS[url.rsplit('_', 1)[1].replace('-', '')])
        return get

    def recoger(self, presupuesto):
        return cc.recoger(presupuesto.fetch, self.LISTADOS, '2026-11-14', '2026-11-16')

    def test_sin_tope_lo_recorre_todo(self):
        libros, a_medias, rondas, motivo = self.recoger(cc.Presupuesto(self.fuente([]), 999, 999))
        self.assertEqual((set(libros), a_medias, motivo), ({self.A, self.B, self.C, self.D}, [], ''))
        self.assertEqual(libros[self.C]['categoria'], 'dos')
        self.assertGreaterEqual(rondas, 2)

    def test_va_por_rondas_la_pagina_1_de_todos_antes_que_la_2(self):
        pedidas = []
        self.recoger(cc.Presupuesto(self.fuente(pedidas), 999, 999))
        listados = [u for u in pedidas if '/categoria/' in u]
        self.assertTrue(all('page=1' in u for u in listados[:2]), listados[:3])

    def test_tope_de_peticiones_deja_informe_parcial(self):
        # 4 peticiones = la primera ronda entera (listado + ficha por categoría); la segunda no empieza.
        presupuesto = cc.Presupuesto(self.fuente([]), 4, 999)
        libros, a_medias, rondas, motivo = self.recoger(presupuesto)
        self.assertEqual(set(libros), {self.A, self.C})
        self.assertEqual((a_medias, rondas, presupuesto.peticiones), (['uno/novedades', 'dos/novedades'], 1, 4))
        self.assertIn('peticiones', motivo)

    def test_tope_de_tiempo(self):
        reloj = iter(range(0, 10000, 10))
        _libros, a_medias, rondas, motivo = self.recoger(
            cc.Presupuesto(self.fuente([]), 999, 25, reloj=lambda: next(reloj)))
        self.assertTrue(a_medias)
        self.assertIn('minutos', motivo)
        self.assertEqual(rondas, 0)  # ni la primera ronda: main lo da por fallo

    def test_fuente_caida_se_corta_pronto(self):
        pedidas = []

        def get(url):
            pedidas.append(url)
            raise OSError('timed out')
        presupuesto = cc.Presupuesto(get, 999, 999, max_errores_seguidos=3)
        libros, a_medias, _rondas, motivo = cc.recoger(
            presupuesto.fetch, [(str(n), 'novedades', 'desc') for n in range(9)], '2026-11-14', '2026-11-16')
        self.assertEqual((libros, len(pedidas)), ({}, 3))
        self.assertEqual(len(a_medias), 9)  # los 3 que fallaron también quedan a medias
        self.assertIn('seguidas', motivo)
        self.assertEqual(len(presupuesto.errores), 3)

    def test_un_listado_que_falla_no_cuenta_como_terminado(self):
        """Codex P2 (#2613): un único timeout en la primera página no da el informe por completo."""
        def get(url):
            raise OSError('timed out')
        presupuesto = cc.Presupuesto(get, 999, 999)
        libros, a_medias, rondas, motivo = cc.recoger(
            presupuesto.fetch, [('uno', 'novedades', 'desc')], '2026-11-14', '2026-11-16')
        self.assertEqual((libros, a_medias, rondas), ({}, ['uno/novedades'], 1))
        self.assertIn('falló la petición', motivo)


class Clasificar(unittest.TestCase):
    def test_situaciones(self):
        isbn = '9788400000103'
        asin = '8400000102'
        vacio = ({}, {}, {})
        self.assertEqual(cc.clasificar(isbn, {isbn}, *vacio, '2026-11-14')[0], 'en_la_web')
        self.assertEqual(cc.clasificar(isbn, set(), {}, {}, {isbn: 'Amazon no lo tiene'}, '2026-11-14'),
                         ('descartado', 'Amazon no lo tiene'))
        pend = {asin: {'motivo': 'aplazado por cupo de altas'}}
        self.assertEqual(cc.clasificar(isbn, set(), {}, pend, {}, '2026-11-14')[0], 'aplazado_por_cupo')
        cola = {isbn: {'intentos': 0, 'siguiente': '2026-11-14'}}
        self.assertEqual(cc.clasificar(isbn, set(), cola, {}, {}, '2026-11-14')[0], 'en_cola')
        # Ya pedida sin respuesta de Amazon: aparte, no cuenta como hueco nuestro.
        cola = {isbn: {'intentos': 1, 'siguiente': '2026-11-15'}}
        self.assertEqual(cc.clasificar(isbn, set(), cola, {}, {}, '2026-11-14')[0], 'no_en_amazon_aun')
        self.assertEqual(cc.clasificar(isbn, set(), *vacio, '2026-11-14')[0], 'sin_explicar')

    def test_979_se_sigue_por_isbn13_y_cuarentena(self):
        isbn = '9791399282313'  # sin ISBN-10: su ASIN es B0…
        pend = cc.pendientes_por_isbn({'B0ABCDEFGH': {'motivo': 'aplazado por cupo de altas', 'isbn13': isbn}})
        self.assertEqual(cc.clasificar(isbn, set(), {}, pend, {}, '2026-11-14')[0], 'aplazado_por_cupo')
        self.assertEqual(cc.clasificar(isbn, set(), {}, pend, {isbn: 'Amazon no lo tiene'}, '2026-11-14')[0],
                         'aplazado_por_cupo')  # volvió a la cola: manda lo activo, no el descarte antiguo
        self.assertEqual(cc.clasificar(isbn, set(), {}, {}, {}, '2026-11-14', {isbn: 'sinopsis'}),
                         ('en_cuarentena', 'sinopsis'))


    def test_obras_ediciones_y_disponibilidad_confirmada(self):
        isbn, otra, dia = '9788400000103', '9788400000202', '2027-01-02'
        obra = {isbn: {'motivo': 'otra edición de una obra del catálogo', 'obra': otra}}
        idioma = {isbn: {'motivo': 'idioma: ingles'}}
        visto = {isbn: {'visto': '2027-01-01', 'otras_ediciones': [otra]}}

        def situacion(publicados=(), cola=None, rechazados=None, listados=None):
            return cc.clasificar(isbn, set(publicados), cola or {}, {}, {}, dia, None, rechazados, listados)
        self.assertEqual(situacion([otra], rechazados=obra)[0], 'otra_edicion')
        self.assertEqual(situacion([otra], listados=visto)[0], 'otra_edicion')
        self.assertEqual(situacion(rechazados=obra)[0], 'fuera_por_norma')  # la otra edición ya no está en la web
        self.assertEqual(situacion(rechazados=idioma), ('fuera_por_norma', 'idioma: ingles'))
        self.assertEqual(situacion(listados=visto)[0], 'ausente_en_amazon')
        self.assertEqual(situacion()[0], 'sin_explicar')
        self.assertEqual(situacion([isbn], rechazados=idioma)[0], 'en_la_web')
        cola = {isbn: {'intentos': 0, 'siguiente': dia}}
        self.assertEqual(situacion(cola=cola, rechazados=idioma)[0], 'en_cola')  # manda lo activo
        self.assertTrue(cc.en_amazon(isbn, 'en_cola', visto))
        self.assertFalse(cc.en_amazon(isbn, 'en_cola', {}))


class PublicadosEnLaWeb(unittest.TestCase):
    def test_borrador_no_cuenta_como_en_la_web(self):
        """Codex P2 (#2685): la regla de published_books(): solo estado publicado."""
        catalogo = {'libros': [{'isbn13': '9788400000103', 'estado': 'publicado'},
                               {'isbn13': '9791387526863', 'estado': 'borrador'}]}
        publicados = cc.publicados_en_la_web(catalogo)
        self.assertEqual(publicados, {'9788400000103'})
        self.assertEqual(cc.clasificar('9791387526863', publicados, {}, {}, {}, '2026-11-14')[0], 'sin_explicar')


class Coberturas(unittest.TestCase):
    def test_editorial_sin_autoediciones_y_979_cuenta_como_editorial(self):
        detalle = [{'isbn13': '9788409000001', 'situacion': 'en_cola', 'en_amazon': False},
                   {'isbn13': '9788409000002', 'situacion': 'no_en_amazon_aun', 'en_amazon': False},
                   {'isbn13': '9791399000001', 'situacion': 'ausente_en_amazon', 'en_amazon': True},
                   {'isbn13': '9788467000001', 'situacion': 'en_la_web', 'en_amazon': True}]
        r = cc.coberturas(detalle)
        self.assertEqual(r['autoediciones'], 2)
        self.assertEqual(r['cobertura'], 0.25)
        self.assertEqual(r['cobertura_amazon'], 0.5)
        self.assertEqual(r['sin_confirmar_en_amazon'], 2)
        self.assertEqual(r['cobertura_editorial'], 0.5)

    def test_por_obras_cuenta_la_otra_edicion_y_quita_lo_que_no_cabe_por_norma(self):
        detalle = [{'isbn13': f'978846700000{n}', 'situacion': s, 'en_amazon': s != 'sin_explicar'} for n, s in enumerate(
            ('en_la_web', 'otra_edicion', 'fuera_por_norma', 'ausente_en_amazon', 'sin_explicar'))]
        r = cc.coberturas(detalle)
        self.assertEqual(r['cobertura_amazon'], 0.25)
        self.assertEqual(r['cobertura_obras'], 0.667)

    def test_vacio(self):
        self.assertEqual(cc.coberturas([]), {'cobertura': None, 'cobertura_amazon': None, 'cobertura_obras': None,
                                              'sin_confirmar_en_amazon': 0,
                                              'cobertura_editorial': None, 'autoediciones': 0})


if __name__ == '__main__':
    unittest.main()
