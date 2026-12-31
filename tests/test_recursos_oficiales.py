"""Recursos oficiales: solo lo que enlaza la ficha editorial de ESE ISBN, con su ámbito, y sin perderlo por un fallo."""
import json
import sys
import time
import unittest
from datetime import date
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import catalogo_estado  # noqa: E402
import recursos_almacen as almacen_r  # noqa: E402
import recursos_oficiales as r  # noqa: E402

HOY = date(2026, 12, 29)
PEN = 'https://www.penguinlibros.com/es/libros-autoayuda/634705-libro-como-hacer-las-cosas-bien-9788418053870'
PEN_ISBN = '9788418053870'
PLA = 'https://www.planetadelibros.com/libro-ninos-ancestrales/458553'
PLA_ISBN = '9788413445564'
MW = 'https://www.milkywayediciones.com/products/witch-watch-vol-22'
MW_ISBN = '9791388495410'


def penguin(ficha=PEN, fragmento=True, extra=''):
    boton = f'<div class="LeerFragmento"><a href="{ficha}/fragmento">Leer fragmento</a></div>' if fragmento else ''
    return f'<head><link rel="canonical" href="{ficha}"></head>{boton}{extra}'


def planeta(ficha=PLA, isbn=PLA_ISBN, cuerpo=''):
    return (f'<link rel="canonical" href="{ficha}"/>{cuerpo}<section><div class="fichaTecnicaTablesWrapper"><table><tr>'
            f'<th>ISBN</th><td>{isbn}</td></tr></table></div></section>')


def capitulo(numero='458553', estilo=''):
    return (f'<a class="b_buttonPrimary" {estilo} href="/libros-primeros-capitulos/ninos-ancestrales/{numero}">'
            '<span class="sr-only">Leer fragmento Niños ancestrales</span>Leer fragmento</a>')


def descarga(texto, url='https://proassetspdlcom.cdnstatics2.com/usuaris/libros_contenido/arxius/68/67109_1_x.pdf'):
    return f'<a target="_blank" class="umkD4a_descargas__link" href="{url}">{texto}</a>'


def milkyway(isbn=MW_ISBN, avance='https://preview.milkywayediciones.com/book/witch-watch/'):
    boton = f'<a href="{avance}" class="mwe-button--grey" target="_blank">Leer avance</a>' if avance else ''
    return (f'<link rel="canonical" href="{MW}">{boton}<script>var meta = {{"product":{{"id":1,"variants":[{{"id":5,"price":850,'
            f'"name":"Witch Watch, Vol. 22","sku":"{isbn}"}}],"remote":false}},"page":{{"pageType":"product"}}}};</script>')


class FichaEditorial(unittest.TestCase):
    def test_penguin_da_ficha_y_fragmento(self):
        self.assertEqual(r.en_ficha(penguin(), PEN, PEN_ISBN), {'ficha_editorial': PEN, 'fragmento': PEN + '/fragmento'})

    def test_penguin_sin_boton_no_inventa_el_fragmento(self):
        # /fragmento responde 200 aunque no exista: solo cuenta que la ficha lo enlace.
        otro = '<a href="https://www.penguinlibros.com/es/x/1-libro-otro-9788400000000/fragmento">Leer fragmento</a>'
        self.assertEqual(r.en_ficha(penguin(fragmento=False, extra=otro), PEN, PEN_ISBN), {'ficha_editorial': PEN})

    def test_la_ficha_de_otra_edicion_no_vale(self):
        self.assertIsNone(r.en_ficha(penguin(), PEN, '9788400000000'))
        self.assertIsNone(r.en_ficha(planeta(isbn='9788400000000'), PLA, PLA_ISBN))
        self.assertIsNone(r.en_ficha(milkyway(isbn='9791388495403'), MW, MW_ISBN))

    def test_planeta_capitulo_del_mismo_producto(self):
        esperado = 'https://www.planetadelibros.com/libros-primeros-capitulos/ninos-ancestrales/458553'
        self.assertEqual(r.en_ficha(planeta(cuerpo=capitulo()), PLA, PLA_ISBN), {'ficha_editorial': PLA, 'fragmento': esperado})

    def test_planeta_boton_apagado_o_de_otro_libro_no_vale(self):
        for cuerpo in (capitulo(estilo='style="opacity:0.5;pointer-events:none"'), capitulo('999')):
            self.assertEqual(r.en_ficha(planeta(cuerpo=cuerpo), PLA, PLA_ISBN), {'ficha_editorial': PLA})

    def test_planeta_el_fragmento_puede_ser_un_pdf_suyo(self):
        archivos = 'https://proassetspdlcom.cdnstatics2.com/usuaris/libros_contenido/arxius/69/'

        def boton(url, texto='Leer fragmento', estilo=''):
            return f'<a class="b_buttonPrimary" {estilo} href="{url}"><span class="sr-only">{texto} Entre dos siglos</span>{texto}</a>'

        def fragmento(cuerpo):
            return r.en_ficha(planeta(cuerpo=cuerpo), PLA, PLA_ISBN).get('fragmento')

        con_espacios = archivos + '1_TPC_Entre dos siglos.pdf'
        esperado = archivos + '1_TPC_Entre%20dos%20siglos.pdf'
        # La misma dirección suele repetirse en «Descargas» con el nombre del fichero.
        self.assertEqual(fragmento(boton(con_espacios) + descarga('TPC_Entre dos siglos.pdf', con_espacios)), esperado)
        self.assertEqual(r.errores(r.lista({'ficha_editorial': PLA, 'fragmento': esperado}, '2026-12-29')), [])
        for cuerpo in (boton(con_espacios, estilo='style="pointer-events:none"'), boton(archivos + '1_portada.jpg'),
                       boton('https://otra.com/a.pdf'), boton(con_espacios, 'Dosier de prensa'),
                       boton(con_espacios) + boton(archivos + '2_Otro.pdf'), descarga('Fragmento', con_espacios)):
            self.assertIsNone(fragmento(cuerpo), cuerpo)

    def test_planeta_descargas_solo_las_guias(self):
        for texto in ('Dosier de prensa - La enfermera', 'Descargar', 'Bases legales', 'Guía de viaje', 'Primer capítulo'):
            self.assertNotIn('guia_lectura', r.en_ficha(planeta(cuerpo=descarga(texto)), PLA, PLA_ISBN), texto)
        for texto in ('Guía de lectura', 'Guía didáctica - Yo, Julia', 'Propuesta didáctica'):
            self.assertIn('guia_lectura', r.en_ficha(planeta(cuerpo=descarga(texto)), PLA, PLA_ISBN), texto)
        self.assertNotIn('guia_lectura', r.en_ficha(planeta(cuerpo=descarga('Guía de lectura', 'https://otra.com/a.pdf')), PLA, PLA_ISBN))

    def test_witch_watch_el_avance_es_de_la_obra(self):
        lista = r.lista(r.en_ficha(milkyway(), MW, MW_ISBN), '2026-12-29')
        self.assertEqual([(x['tipo'], x['ambito']) for x in lista], [('ficha_editorial', 'edicion'), ('avance_obra', 'obra')])
        self.assertEqual(r.errores(lista), [])
        self.assertEqual({x['fuente_url'] for x in lista}, {MW})


class PaginaRota(unittest.TestCase):
    def test_una_pagina_mal_cerrada_no_atasca_la_noche(self):
        # Las expresiones de antes tardaban minutos con 20 KB de celdas sin cerrar.
        inicio = time.perf_counter()
        for trozo in ('<a>', '<a ', '<a href="x">', '<', '<link '):
            self.assertEqual(list(r._enlaces(trozo * 20000, PEN)), [])
            self.assertEqual(r._canonica(trozo * 20000, r.PENGUIN), '')
        for trozo in ('<th>', '<th></th><td>', '<th></th>', '<th'):
            self.assertEqual(r.isbn_de_planeta('fichaTecnicaTablesWrapper' + trozo * 20000), '')
        for mapa in ('<loc>https://a' + '/1-libro-' * 20000, '<loc>' * 20000):
            self.assertEqual(almacen_r.indice_penguin(leer=lambda _: mapa, dormir=lambda _: None)[1], 0)
        self.assertLess(time.perf_counter() - inicio, 10)

    def test_un_enlace_mal_escrito_no_tira_la_ficha(self):
        malo = '<a href="https://[">x</a>'
        self.assertEqual(r.en_ficha(malo + penguin(extra=malo), PEN, PEN_ISBN)['fragmento'], PEN + '/fragmento')

    def test_el_mapa_de_penguin_no_ofrece_el_ebook(self):
        mapa = ''.join(f'<url><loc>https://{r.PENGUIN}/es/x/{ruta}</loc></url>' for ruta in (
            '1-libro-uno-9788401028168', '2-ebook-nuevo-libro-dos-9788403522213', '3-ebook-tres-9788403523210'))
        buscar, total = almacen_r.indice_penguin(leer=lambda u: mapa if u.endswith('-1.xml') else None, dormir=lambda _: None)
        self.assertEqual((total, buscar({'isbn13': '9788401028168'})), (1, [f'https://{r.PENGUIN}/es/x/1-libro-uno-9788401028168']))

    def test_un_enlace_sin_cerrar_no_se_come_el_siguiente(self):
        self.assertEqual([u for _, u, _ in r._enlaces('<a href="/roto">x <a href="/bueno">y</a>', 'https://' + r.PLANETA)],
                         ['https://' + r.PLANETA + '/bueno'])


class Contrato(unittest.TestCase):
    def test_rechaza_lo_que_no_es_oficial(self):
        bueno = r.lista({'ficha_editorial': PEN, 'fragmento': PEN + '/fragmento'}, '2026-12-29')
        self.assertEqual(r.errores(bueno), [])
        for cambio in ({'url': 'http://www.penguinlibros.com/a'}, {'url': 'https://copia-pirata.com/a.pdf'}, {'tipo': 'otro'},
                       {'tipo': ['fragmento']}, {'tipo': {}},
                       {'ambito': 'obra'}, {'fuente_url': 'https://blog.com/x'}, {'fecha_verificacion': 'ayer'}, {'nota': 'x'}):
            self.assertTrue(r.errores([bueno[0], {**bueno[1], **cambio}]), cambio)
        self.assertTrue(r.errores([bueno[0], bueno[0]]))
        self.assertTrue(r.errores([]))

    def test_el_fichero_viaja_en_la_rama_de_estado(self):
        self.assertIn(almacen_r.NOMBRE, catalogo_estado.AJENOS)


class Entrevistas(unittest.TestCase):
    def hay(self, libro, titulo, url='https://www.revista.es/e'):
        return bool(r.entrevistas({'titulo': libro}, [{'titulo': titulo, 'url': url}]))

    def test_sobre_este_libro(self):
        self.assertTrue(self.hay('Yo, Julia (Novela)', 'Entrevista a Santiago Posteguillo sobre Yo, Julia'))
        self.assertTrue(self.hay('Los nombres propios', 'Entrevista a Marta Jiménez sobre la novela Los nombres propios | Zenda'))
        self.assertTrue(self.hay('Mantequilla', 'Entrevista con Asako Yuzuki sobre su libro Mantequilla'))

        self.assertTrue(self.hay('El camino', 'Entrevista a Miguel Delibes sobre «El camino», su tercera novela'))

    def test_la_fuente_comun_de_dos_coautores_sale_una_vez(self):
        fuente = {'titulo': 'Entrevista sobre Yo, Julia', 'url': 'https://www.revista.es/e'}
        self.assertEqual(r.entrevistas({'titulo': 'Yo, Julia'}, [fuente, dict(fuente)]), [fuente])

    def test_lo_que_no_lo_es(self):
        self.assertFalse(self.hay('El camino', 'Entrevista sobre El camino de los reyes'))
        self.assertFalse(self.hay('Conversaciones con mi gato', 'Conversaciones con mi gato'))
        self.assertFalse(self.hay('Poemas', 'Entrevista sobre poemas y canciones'))
        self.assertFalse(self.hay('Otro libro suyo', 'Entrevista a Santiago Posteguillo sobre Yo, Julia'))
        self.assertFalse(self.hay('Yo, Julia', 'Entrevista a Santiago Posteguillo, autor de Yo, Julia y otras'))
        self.assertFalse(self.hay('Yo, Julia', 'Entrevista sobre Yo, Julia', 'https://es.linkedin.com/x'))


def libro(isbn, titulo='Cómo hacer las cosas bien', editorial='Conecta', fecha='2020-01-01', **mas):
    return {'isbn13': isbn, 'titulo': titulo, 'editorial': editorial, 'fecha_publicacion': fecha, 'estado': 'publicado', **mas}


def pasada(libros, almacen, paginas, indices, hoy=HOY, retirados=()):
    """Una pasada con webs de mentira; `paginas[url]` es HTML, None (fallo) o una excepción."""
    leidas, guardados = [], []

    def pedir(url):
        leidas.append(url)
        valor = paginas.get(url, '')
        if isinstance(valor, Exception):
            raise valor
        return None if valor is None else ((url, valor) if valor else ('', ''))
    pedir.retirado = lambda url: url in retirados
    cuenta, avisos = almacen_r.recoger({'libros': libros}, almacen, hoy, pedir=lambda: pedir, segundos=1000, indices=indices,
                                       guardar=lambda a, c: guardados.append(json.loads(json.dumps(a))))
    return leidas, cuenta, avisos, guardados


def de_penguin(urls):
    return {r.PENGUIN: lambda: (lambda b: [urls[b['isbn13']]] if b['isbn13'] in urls else [], len(urls))}


class Recogida(unittest.TestCase):
    def test_encuentra_guarda_y_no_repite(self):
        almacen = {}
        leidas, _, avisos, guardados = pasada([libro(PEN_ISBN)], almacen, {PEN: penguin()}, de_penguin({PEN_ISBN: PEN}))
        self.assertEqual((leidas, avisos), ([PEN], []))
        self.assertEqual(guardados[-1][PEN_ISBN]['fragmento'], PEN + '/fragmento')
        self.assertGreater(almacen[PEN_ISBN]['hasta'], '2027-03-01')
        self.assertEqual(pasada([libro(PEN_ISBN)], almacen, {}, de_penguin({PEN_ISBN: PEN}))[0], [])

    def test_un_libro_futuro_sin_capitulo_se_mira_pronto(self):
        almacen = {}
        pasada([libro(PEN_ISBN, fecha='2027-02-01')], almacen, {PEN: penguin(fragmento=False)}, de_penguin({PEN_ISBN: PEN}))
        self.assertEqual(almacen[PEN_ISBN]['hasta'], '2027-01-08')

    def test_planeta_lee_cada_ficha_una_vez_y_reparte_ediciones(self):
        otra, otra_isbn = 'https://www.planetadelibros.com/libro-ninos-ancestrales/111', '9788408000006'
        xml = f'<loc>{otra}</loc><loc>{PLA}</loc>'
        indices = {r.PLANETA: lambda: almacen_r.indice_planeta(leer=lambda _: xml)}
        libros = [libro(PLA_ISBN, 'Niños ancestrales (No Ficción)', 'Editorial Planeta'),
                  libro(otra_isbn, 'Niños ancestrales', 'Booket', '2019-01-01'), libro('9788408000013', 'Niños ancestrales', 'Otra casa')]
        almacen = {}
        leidas, _, _, _ = pasada(libros, almacen, {otra: planeta(otra, otra_isbn), PLA: planeta()}, indices)
        self.assertEqual(sorted(leidas), sorted([otra, PLA]))
        self.assertEqual((almacen[PLA_ISBN]['ficha_editorial'], almacen[otra_isbn]['ficha_editorial']), (PLA, otra))
        self.assertEqual((almacen['p:111'], almacen['p:458553']), (otra_isbn, PLA_ISBN))
        self.assertNotIn('9788408000013', almacen)

    def test_slugs_de_planeta(self):
        self.assertIn('lamu-n-0817', almacen_r.slugs('Lamu nº 08/17'))
        self.assertIn('zodiac-academy-2-despiadados', almacen_r.slugs('Zodiac Academy 2. Despiadados (Ficción)'))
        self.assertIn('witch-watch-vol-22', almacen_r.slugs('Witch Watch, Vol. 22'))

    def test_un_fallo_pasajero_no_apunta_nada(self):
        previo = {PEN_ISBN: {'ficha_editorial': PEN, 'fragmento': PEN + '/fragmento', 'mirado': '2026-01-01', 'hasta': '2026-02-01'}}
        almacen = json.loads(json.dumps(previo))
        pasada([libro(PEN_ISBN)], almacen, {PEN: None}, de_penguin({}))
        self.assertEqual(almacen, previo)

    def test_enlace_caido_se_retira(self):
        almacen = {PEN_ISBN: {'ficha_editorial': PEN, 'fragmento': PEN + '/fragmento', 'mirado': '2026-01-01', 'hasta': '2026-02-01'}}
        b = libro(PEN_ISBN)
        almacen_r.aplicar({'libros': [b]}, almacen)
        _, _, avisos, _ = pasada([b], almacen, {PEN: penguin(fragmento=False)}, {r.PENGUIN: lambda: (lambda _b: [], 1)})
        almacen_r.aplicar({'libros': [b]}, almacen)
        self.assertEqual(([x['tipo'] for x in b['recursos_oficiales']], avisos), (['ficha_editorial'], []))
        almacen[PEN_ISBN]['hasta'] = '2026-02-01'
        pasada([b], almacen, {}, {r.PENGUIN: lambda: (lambda _b: [], 1)}, hoy=date(2027, 4, 1))
        self.assertTrue(almacen[PEN_ISBN]['caida'])
        almacen_r.aplicar({'libros': [b]}, almacen)
        self.assertNotIn('recursos_oficiales', b)

    def test_destino_roto_se_retira_aunque_la_ficha_lo_enlace(self):
        fragmento = 'https://www.planetadelibros.com/libros-primeros-capitulos/ninos-ancestrales/458553'
        b = libro(PLA_ISBN, 'Niños ancestrales', 'Editorial Planeta')
        for retirados, quedan in (((), ['ficha_editorial', 'fragmento']), ((fragmento,), ['ficha_editorial'])):
            almacen = {PLA_ISBN: {'ficha_editorial': PLA, 'fragmento': fragmento, 'mirado': '2026-01-01', 'hasta': '2026-02-01'}}
            pasada([b], almacen, {PLA: planeta(cuerpo=capitulo())}, {r.PLANETA: lambda: (lambda _b: [], 1)}, retirados=retirados)
            almacen_r.aplicar({'libros': [b]}, almacen)
            self.assertEqual([x['tipo'] for x in b['recursos_oficiales']], quedan)

    def _muchos(self, n):
        urls = {str(9788400000000 + i): f'https://www.penguinlibros.com/es/x/{i}-libro-t-{9788400000000 + i}' for i in range(n)}
        viejo = {i: {'ficha_editorial': u, 'fragmento': u + '/fragmento', 'mirado': '2026-01-01', 'hasta': '2026-02-01'}
                 for i, u in urls.items()}
        return urls, viejo

    def test_cortacircuitos_si_la_web_cambia(self):
        urls, viejo = self._muchos(60)
        almacen = json.loads(json.dumps(viejo))
        leidas, _, avisos, _ = pasada([libro(i) for i in urls], almacen, {u: penguin(u, False) for u in urls.values()}, de_penguin(urls))
        self.assertEqual(almacen, viejo)
        self.assertEqual((len(leidas), len(avisos)), (20, 1))
        nuevo = {}
        leidas, _, avisos, _ = pasada([libro(i) for i in urls], nuevo, {u: '<html>otra' for u in urls.values()}, de_penguin(urls))
        self.assertEqual((nuevo, len(leidas), len(avisos)), ({}, 50, 1))

    def test_si_la_web_frena_se_para_sin_perder_nada(self):
        urls, viejo = self._muchos(3)
        almacen = json.loads(json.dumps(viejo))
        freno = HTTPError('u', 429, 'x', {}, None)
        leidas, _, avisos, _ = pasada([libro(i) for i in urls], almacen, dict.fromkeys(urls.values(), freno), de_penguin(urls))
        self.assertEqual((almacen, len(leidas), len(avisos)), (viejo, 1, 1))

    def test_sin_mapa_web_avisa_y_repasa_lo_conocido(self):
        def roto():
            raise OSError('sin red')
        almacen = {PEN_ISBN: {'ficha_editorial': PEN, 'mirado': '2026-01-01', 'hasta': '2026-02-01'}}
        leidas, _, avisos, _ = pasada([libro(PEN_ISBN)], almacen, {PEN: penguin()}, {r.PENGUIN: roto})
        self.assertEqual((leidas, len(avisos)), ([PEN], 1))
        self.assertEqual(almacen[PEN_ISBN]['mirado'], '2026-12-29')

    def test_un_mapa_perdido_advierte_sin_poner_el_run_en_rojo(self):
        # 31/12/2026: Penguin retiró sus mapas (404) y el run salía en rojo cada día sin nada que hacer.
        def vacio():
            return (lambda _b: [], 0)
        almacen = {PEN_ISBN: {'ficha_editorial': PEN, 'mirado': '2026-01-01', 'hasta': '2026-02-01'}}
        _, _, avisos, _ = pasada([libro(PEN_ISBN)], almacen, {PEN: penguin()}, {r.PENGUIN: vacio})
        escritas = []
        self.assertIsNone(almacen_r.corte(avisos, escribir=escritas.append))
        self.assertEqual(len(escritas), 1)
        self.assertTrue(escritas[0].startswith('::warning::www.penguinlibros.com'))
        # Lo demás (web cambiada, 403/429) sigue cortando el run.
        fallo = almacen_r.corte(avisos + ['www.planetadelibros.com: rechaza las lecturas (403/429)'], escribir=escritas.append)
        self.assertEqual(fallo, '::error::www.planetadelibros.com: rechaza las lecturas (403/429)')


class Aplicar(unittest.TestCase):
    def test_no_toca_lo_no_mirado_ni_cambia_por_la_fecha(self):
        traido = r.lista({'ficha_editorial': PEN}, '2026-10-01')
        b = libro(PEN_ISBN, recursos_oficiales=list(traido))
        self.assertEqual(almacen_r.aplicar({'libros': [b]}, {}), 0)
        self.assertEqual(almacen_r.aplicar({'libros': [b]}, {PEN_ISBN: {'ficha_editorial': PEN, 'mirado': '2026-12-29', 'hasta': 'z'}}), 0)
        self.assertEqual(b['recursos_oficiales'], traido)

    def test_mirado_sin_ficha_no_deja_un_apartado_vacio(self):
        b = libro(PEN_ISBN)
        self.assertEqual(almacen_r.aplicar({'libros': [b]}, {PEN_ISBN: {'mirado': '2026-12-29', 'hasta': 'z'}, 'p:1': 'x'}), 0)
        self.assertNotIn('recursos_oficiales', b)


if __name__ == '__main__':
    unittest.main()
