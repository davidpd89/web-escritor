"""Fase 2 de la carga: ficha entera guardada por libro y cola de los que faltan (scripts/amazon_fichas_completas.py)."""
import importlib.util
import json
import re
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_edge  # noqa: E402
import amazon_fichas_completas as fc  # noqa: E402
from campos_ficha_amazon import campos_invalidos  # noqa: E402
from reading_amazon_market import page_ficha  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_amazon_audit_nuevos', ROOT / 'scripts/reading-amazon-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

HOY = '2026-12-25'


def documento(isbn='9788491296027', **cambios):
    bloque = {'titulo': 'Libro de prueba', 'portada': '71abc', 'migas': ['Libros', 'Literatura y ficción'],
              'firma': [{'nombre': 'Ana Ruiz', 'rol': 'Autor', 'id': None}],
              'detalles': {'Editorial': 'Suma', 'Idioma': 'Español', 'ISBN-13': f'{isbn[:3]}-{isbn[3:]}', 'Fecha de publicación': '8 enero 2027'},
              **cambios}
    return f'<script type="application/json" id="edge-extract">{json.dumps(bloque, ensure_ascii=False)}</script>'


class Cola(unittest.TestCase):
    def test_primero_hoy_y_lo_proximo_despues_lo_recien_salido(self):
        fondo = {'a': {'fecha': '2027-02-01'}, 'b': {'fecha': HOY}, 'c': {'fecha': '2026-12-20'}, 'd': {'fecha': '2026-12-24'},
                 'e': {'fecha': '2026-12-10'}, 'f': {'fecha': '2027'}, 'g': {}, 'h': {'fecha': '2026-12-28'}}
        self.assertEqual([i for i, _ in fc.faltan(fondo, {'h'}, date(2026, 12, 25))], ['b', 'a', 'd', 'c'])
        fondo = {'9798150000000': {'fecha': HOY}, '9788400000000': {'fecha': '2027-03-01'}, '9791370000000': {'fecha': '2027-02-01'}}
        self.assertEqual([i for i, _ in fc.faltan(fondo, set(), date(2026, 12, 25))], ['9798150000000', '9791370000000', '9788400000000'])
        # La semana manda; dentro de ella, con cubierta va antes.
        fondo = {'9788400000000': {'fecha': '2027-01-05', 'imagen': '71abc'}, '9798150000000': {'fecha': '2026-12-30'}, '9798150000001': {'fecha': '2026-12-31', 'imagen': '71abc'}}
        self.assertEqual([i for i, _ in fc.faltan(fondo, set(), date(2026, 12, 25))], ['9798150000001', '9798150000000', '9788400000000'])
        fondo = {'9798150000000': {'fecha': HOY, 'imagen': '71abc'}, '9788400000000': {'fecha': HOY}}
        self.assertEqual(fc.faltan(fondo, set(), date(2026, 12, 25))[0][0], '9798150000000')

    def test_al_final_el_fondo_de_los_autores_de_la_web_autor_por_autor(self):
        hoy = date(2026, 12, 25)
        libros = [{'estado': 'publicado', 'autores': ['Ana Ruiz', 'Varios autores'], 'fecha_publicacion': '2027-01-10'},
                  {'estado': 'publicado', 'autores': ['Leo Mar'], 'fecha_publicacion': '2026-12-27'},
                  {'estado': 'publicado', 'autores': ['Leo Mar'], 'fecha_publicacion': '2001-01-01'},
                  {'estado': 'publicado', 'autores': ['Eva Sol'], 'fecha_publicacion': '2020-01-01'},
                  {'estado': 'borrador', 'autores': ['Sin Publicar'], 'fecha_publicacion': HOY}]
        autores = fc.autores_por_cercania(libros, hoy)
        self.assertEqual(sorted(autores, key=autores.get), ['leomar', 'anaruiz', 'evasol'])

        def viejo(autor, fecha, **cambios):
            return {'fecha': fecha, 'imagen': '71abc', 'precio_centimos': 1500, 'autores': [{'id': None, 'nombre': autor}], **cambios}
        fondo = {'9788400000001': viejo('Eva Sol', '2015-01-01'), '9788400000002': viejo('Ruiz, Ana', '2010-01-01'),
                 '9788400000003': viejo('Leo Mar', '2010-01-01'), '9788400000004': viejo('Ana Ruiz', '2019-01-01'),
                 '9788400000005': viejo('Otra Persona', '2019-01-01'), '9788400000006': viejo('Varios autores', '2019-01-01'),
                 '9788400000007': viejo('Leo Mar', '2012-01-01', precio_centimos=None), '9788400000008': viejo('Leo Mar', '2012-01-01', imagen='01gris'),
                 '9780000000009': viejo('Leo Mar', '2012-01-01'), '9788400000010': viejo('Otra Persona', '2026-12-30')}
        orden = [i[-2:] for i, _ in fc.cola_de(fondo, set(), hoy, autores)]
        self.assertEqual(orden, ['10', '03', '04', '02', '01'])
        # Dos autores de la misma semana: antes el más leído, con todos sus libros seguidos.
        parejos = {'anaruiz': (1, 9), 'leomar': (1, 8)}
        fondo['9788400000002']['opiniones'] = 49
        self.assertEqual([i[-2:] for i, _ in fc.cola_de(fondo, set(), hoy, parejos)], ['10', '04', '02', '03'])
        # Un muy leído va delante de todos los autores, y solo él (David, 26/12: primero los más vendidos).
        fondo['9788400000003']['opiniones'] = 50
        self.assertEqual([i[-2:] for i, _ in fc.cola_de(fondo, set(), hoy, parejos)], ['10', '03', '04', '02'])

    def test_del_fondo_tambien_los_muy_leidos_de_autores_que_no_estan(self):
        def libro(autor, op, fecha='2016-09-06'):
            return {'fecha': fecha, 'titulo': 'Novela', 'imagen': '71abc', 'precio_centimos': 900, 'opiniones': op, 'autores': [{'nombre': autor}]}
        fondo = {'9788400000001': libro('Eva Poco', 49), '9788400000002': libro('Fernando Aramburu', 27000),
                 '9788400000003': libro('Ana Ruiz', 3), '9788400000004': libro('Marcos Chicot', 11200, None),
                 '9788400000005': libro('Eva Poco', 2, None), '9788400000006': libro('Leo Mar', 400)}
        autores = {fc.author_key('Ana Ruiz'): (1, 3), fc.author_key('Leo Mar'): (3, 900)}
        # Primero todos los muy leídos, estén o no sus autores en la web; después, autor por autor.
        self.assertEqual([i[-1] for i, _ in fc.cola_de(fondo, set(), date(2026, 12, 26), autores)], ['2', '4', '6', '3'])
        self.assertEqual(fc.cola_de(fondo, set(), date(2026, 12, 26), {}), [])  # con bastantes leídos no se abre fondo

    def test_las_novedades_de_90_dias_van_antes_que_el_fondo(self):
        """27/12: con 7 días, 1.583 novedades de octubre a diciembre esperaban detrás de todo el fondo, sin leer."""
        def libro(fecha, **cambios):
            return {'fecha': fecha, 'titulo': 'Novela', 'imagen': '71abc', 'autores': [{'nombre': 'Eva Poco'}], **cambios}
        fondo = {'9788400000001': libro('2016-01-01', opiniones=900, precio_centimos=900), '9788400000002': libro('2026-10-07'),
                 '9788400000003': libro('2026-11-24'), '9781530000004': libro('2026-11-10'), '9788400000005': libro('2026-11-10', imagen='01gris'),
                 '9788400000006': libro('2026-09-20'), '9788400000007': libro('2027-01-10')}
        cola = [i[-1] for i, _ in fc.cola_de(fondo, set(), date(2026, 12, 26), {'x': (1, 3)})]
        self.assertEqual(cola, ['7', '3', '2', '1'])
        # También cuando ya hay bastantes leídos y no se abre fondo; y a la carga van antes que el fondo.
        self.assertEqual([i[-1] for i, _ in fc.cola_de(fondo, set(), date(2026, 12, 26), {})], ['7', '3', '2'])
        self.assertLess(fc.orden_listo('2026-10-07', date(2026, 12, 26)), fc.orden_listo('2016-01-01', date(2026, 12, 26)))

    def test_solo_lo_que_sale_en_seis_meses(self):
        fondo = {'a': {'fecha': '2027-06-26'}, 'b': {'fecha': '2027-06-27'}, 'c': {'fecha': '2079-01-02'}, 'd': {'fecha': HOY}}
        self.assertEqual([i for i, _ in fc.faltan(fondo, set(), date(2026, 12, 25))], ['d', 'a'])

    def test_con_bastantes_leidos_sin_publicar_no_se_abre_mas_fondo(self):
        libros = [{'estado': 'publicado', 'autores': ['Ana Ruiz'], 'fecha_publicacion': HOY}]
        fondo = {'9788400000001': {'fecha': '2015-01-01', 'titulo': 'Uno', 'imagen': '71abc', 'precio_centimos': 900, 'autores': [{'nombre': 'Ana Ruiz'}]}}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(fc, 'LISTOS_MAX', 1):
            n = fc.Nuevos(None, tmp, lambda: fondo)
            self.assertEqual(n.poner_cola(set(), HOY, libros), 1)
            n.registro = {'9788400000099': {'estado': 'leido', 'fecha': '2026-12-24', 'asin': 'X'}}
            self.assertEqual(n.poner_cola(set(), HOY, libros), 0)
            self.assertEqual(n.poner_cola({'9788400000099'}, HOY, libros), 1)
            n.registro['9788400000099']['fecha'] = '2026-12-10'  # la carga no lo quiso: no para a los demás
            self.assertEqual(n.poner_cola(set(), HOY, libros), 1)

    def test_a_la_carga_van_antes_los_de_fecha_cercana(self):
        dia = date(2026, 12, 25)
        fechas = ['2026-12-20', '2010-01-01', '2027-03-01', None, HOY, '2026-12-28']
        self.assertEqual(sorted(fechas, key=lambda f: fc.orden_listo(f, dia)),
                         [HOY, '2026-12-28', '2027-03-01', '2026-12-20', '2010-01-01', None])

    def test_cuando_se_relee(self):
        with tempfile.TemporaryDirectory() as tmp:
            n = fc.Nuevos(None, tmp, dict)
            n.registro = {'ok': {'estado': 'leido', 'fecha': '2026-12-19'}, 'no-quiso': {'estado': 'leido', 'fecha': '2026-12-18', 'sale': '2027-02-01'},
                          'viejo': {'estado': 'leido', 'fecha': '2026-12-01', 'sale': '2015-01-01'}, 'viejo-espera': {'estado': 'espera', 'fecha': '2026-12-01', 'sale': '2015-01-01'},
                          'sin': {'estado': 'sin_portada', 'fecha': '2026-12-22'},
                          'pronto': {'estado': 'sin_portada', 'fecha': HOY},
                          'hoy': {'estado': 'espera', 'fecha': HOY}, 'ayer': {'estado': 'error', 'fecha': '2026-12-24'},
                          'sello': {'estado': 'espera', 'motivo': 'sin editorial', 'fecha': '2026-12-20'},
                          'sello7': {'estado': 'espera', 'motivo': 'sin editorial', 'fecha': '2026-12-18'},
                          'no': {'estado': 'descartado', 'fecha': '2026-01-01'}}
            hoy = date(2026, 12, 25)
            self.assertEqual({k: n.toca(k, hoy, {'imagen': '71abc'}) for k in ('ok', 'no-quiso', 'viejo', 'viejo-espera', 'sin', 'pronto', 'hoy', 'ayer', 'sello', 'sello7', 'no', 'otro')},
                             {'ok': False, 'no-quiso': True, 'viejo': False, 'viejo-espera': False, 'sin': True, 'pronto': False, 'hoy': False, 'ayer': True, 'sello': False, 'sello7': True, 'no': False, 'otro': True})
            # sin cubierta tampoco en el listado diario, no se vuelve a abrir
            self.assertFalse(n.toca('sin', hoy, {'imagen': '01GmVhVRioL'}))


class Turno(unittest.TestCase):
    def nuevos(self, tmp, respuesta):
        fetch = mock.Mock(side_effect=respuesta if isinstance(respuesta, Exception) else None, return_value=respuesta)
        n = fc.Nuevos(SimpleNamespace(fetch=fetch), tmp, lambda: {'9788491296027': {'fecha': '2027-01-08'}})
        n.poner_cola(set(), HOY)
        return n, fetch

    def test_ficha_leida_se_guarda_entera_y_no_se_repite(self):
        with tempfile.TemporaryDirectory() as tmp:
            n, fetch = self.nuevos(tmp, documento())
            self.assertEqual(n.turno(HOY), 'leido')
            fetch.assert_called_once_with('https://www.amazon.es/dp/8491296026', entera=True)
            guardada = n.almacen.leer('8491296026')
            self.assertEqual((guardada['entera'], guardada['bloque']['titulo']), (HOY, 'Libro de prueba'))
            otra = fc.Nuevos(None, tmp, n.fondo)
            self.assertEqual(otra.poner_cola(set(), HOY), 0)

    def test_veredictos(self):
        for doc, estado, motivo in ((documento('9788400000000'), 'descartado', 'ISBN'),
                                    (documento(detalles={'Idioma': 'Inglés'}), 'otro_idioma', 'Inglés'),
                                    (documento(firma=[]), 'espera', 'autor'),
                                    (documento(portada=None), 'sin_portada', None),
                                    (documento(portada='01GmVhVRioL'), 'sin_portada', None),
                                    (documento(detalles={'Idioma': 'Español', 'Editorial': 'Independently published', 'ISBN-13': '978-8491296027',
                                                          'Fecha de publicación': '8 enero 2027'}), 'leido', None),
                                    (documento(detalles={'Idioma': 'Español', 'ISBN-13': '978-8491296027', 'Fecha de publicación': '8 enero 2027'}), 'espera', 'sin editorial'),
                                    (documento(detalles={'Idioma': 'Polaco'}), 'otro_idioma', 'Polaco'),
                                    (documento(detalles={}), 'espera', 'fecha, ISBN'),
                                    (documento(titulo='Agenda 2027'), 'descartado', 'no es un libro de lectura'),
                                    (documento(titulo=''), 'error', 'sin ficha')):
            with self.subTest(motivo=motivo), tempfile.TemporaryDirectory() as tmp:
                n, _ = self.nuevos(tmp, doc)
                self.assertEqual(n.turno(HOY), estado)
                self.assertIn(motivo or '', n.registro['9788491296027'].get('motivo', ''))

    def test_por_tandas_un_freno_deja_sus_libros_delante(self):
        fondo = {i: {'fecha': HOY, 'titulo': 'Libro', 'imagen': '71abc'} for i in
                 ('9788491296027', '9788491296034', '9788491296041', '9788491296058')}
        paginas = {'9788491296027': documento(), '9788491296034': HTTPError('u', 503, 'freno', None, None),
                   '9788491296041': HTTPError('u', 404, 'no', None, None), '9788491296058': OSError('red')}
        por_url = {f'https://www.amazon.es/dp/{fc.isbn10(i)}': p for i, p in paginas.items()}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(sys.modules, {'amazon_plano': SimpleNamespace(con_bloque=lambda d, _: d)}):
            n = fc.Nuevos(None, tmp, lambda: fondo, ligero=SimpleNamespace(varias=lambda urls: {u: por_url[u] for u in urls}))
            n.poner_cola(set(), HOY)
            self.assertEqual(n.turno(HOY), 'captcha')
            self.assertEqual([i for i, _ in n.cola], ['9788491296034', '9788491296058'])
            self.assertEqual({i: r['estado'] for i, r in n.registro.items()}, {'9788491296027': 'leido', '9788491296041': 'error'})
            guardada = n.almacen.leer(fc.isbn10('9788491296027'))
            self.assertIsNone(guardada['entera'])  # el navegador aún puede completarla

    def test_autores_del_libro_nuevo_y_datos_desconocidos(self):
        autores = mock.Mock()
        firma = [{'nombre': 'Ana Ruiz', 'rol': 'Autor', 'id': 'B001H6V7I0'}]
        with tempfile.TemporaryDirectory() as tmp:
            n, _ = self.nuevos(tmp, documento(firma=firma, carruseles=[{'titulo': 'Amazon estrena esto', 'asins': ['8491291733']}]))
            n.autores = autores
            self.assertEqual(n.turno(HOY), 'leido')
            (fichas, _), _ = autores.primero_los_de.call_args
            self.assertEqual([a['id'] for a in fichas[0]['ficha']['autores_amazon']], ['B001H6V7I0'])
            campos = n.listos(HOY)['campos_nuevos']
            self.assertEqual([(k, v['veces']) for k, v in campos.items()], [('carrusel:Amazon estrena esto', 1)])
            autores.reset_mock()
            fc.Nuevos(None, tmp, n.fondo, autores=autores)  # al arrancar, los de lo ya leído
            autores.primero_los_de.assert_called_once()

    def test_lo_que_no_entra_no_se_abre(self):
        with tempfile.TemporaryDirectory() as tmp:
            n = fc.Nuevos(None, tmp, lambda: {'9788409000001': {'fecha': HOY, 'titulo': 'Mis versos'},
                                              '9788491296027': {'fecha': HOY, 'titulo': 'Agenda 2027'},
                                              '9788491296028': {'fecha': HOY, 'titulo': 'Una novela'}})
            n.poner_cola(set(), HOY)  # el autopublicado (978-84-09) entra; la agenda, no
            self.assertEqual(sorted(i for i, _ in n.cola), ['9788409000001', '9788491296028'])

    def test_un_cambio_de_reglas_vuelve_a_juzgar_sin_abrir_la_pagina(self):
        with tempfile.TemporaryDirectory() as tmp:
            n, _ = self.nuevos(tmp, documento(titulo='Agenda 2027'))
            n.turno(HOY)
            for r in n.registro.values():
                r.update(estado='leido', v=0)
            n.registro_ruta.write_text(json.dumps(n.registro), encoding='utf-8')
            otra = fc.Nuevos(None, tmp, n.fondo).registro['9788491296027']
            self.assertEqual((otra['estado'], otra['v']), ('descartado', fc.REGLAS_V))

    def test_un_apartado_antiguo_por_autopublicado_se_relee(self):
        with tempfile.TemporaryDirectory() as tmp:
            n, _ = self.nuevos(tmp, documento())
            n.registro = {'9788491296027': {'estado': 'autopublicado', 'fecha': HOY, 'v': 6}}
            self.assertTrue(n.toca('9788491296027', fc.date.fromisoformat(HOY)))

    def test_captcha_deja_el_libro_el_primero_y_un_fallo_no_para_la_cola(self):
        with tempfile.TemporaryDirectory() as tmp:
            n, _ = self.nuevos(tmp, documento(captcha=True))
            self.assertEqual(n.turno(HOY), 'captcha')
            self.assertEqual((len(n.cola), n.registro), (1, {}))
            n, _ = self.nuevos(tmp, HTTPError('u', 404, 'no', None, None))
            self.assertEqual((n.turno(HOY), n.cola), ('error', []))
            n, _ = self.nuevos(tmp, OSError('Edge cerrado'))
            n.registro = {}
            n.poner_cola(set(), HOY)
            self.assertEqual((n.turno(HOY), len(n.cola)), ('error', 1))


class Guardado(unittest.TestCase):
    def test_leer_sin_navegador_no_borra_lo_que_solo_da_el_navegador(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = fc.Almacen(tmp)
            a.guardar('A', {'titulo': 'x', 'carruseles': [1], 'videos': [2], 'precio': '1'}, '2026-12-24', entera=True)
            ficha = a.guardar('A', {'titulo': 'y', 'carruseles': [], 'videos': [], 'precio': '2'}, HOY)
            self.assertEqual(ficha['bloque'], {'titulo': 'y', 'carruseles': [1], 'videos': [2], 'precio': '2'})
            self.assertEqual((ficha['leida'], ficha['entera']), (HOY, '2026-12-24'))

    def test_la_auditoria_guarda_lo_que_lee(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = fc.Almacen(tmp)
            leer = a.guardando(lambda url: documento(), lambda: HOY)
            self.assertEqual(leer('https://www.amazon.es/dp/8491296026'), documento())
            self.assertEqual(a.leer('8491296026')['leida'], HOY)
            a.guardando(lambda url: documento(captcha=True), lambda: HOY)('https://www.amazon.es/dp/8400000000')
            self.assertIsNone(a.leer('8400000000'))


class Contrato(unittest.TestCase):
    def test_todo_lo_que_devuelve_el_extractor_tiene_destino(self):
        js = (ROOT / 'scripts/amazon_edge_extraer.js').read_text(encoding='utf-8')
        cuerpo = js[js.rindex('return JSON.stringify({'):]
        claves = set()
        for linea in cuerpo.splitlines()[1:]:
            if not re.match(r' {4}[a-z]', linea):
                continue
            linea = re.sub(r"'[^']*'|\"[^\"]*\"|`[^`]*`", '', linea)
            while (corta := re.sub(r'\([^()]*\)', '', linea)) != linea:
                linea = corta
            claves |= set(re.findall(r'(?:^|,)\s*([a-z_]+)\s*(?=[:,])', linea))
        self.assertGreater(len(claves), 30)
        self.assertEqual(claves - set(fc.CAMPOS_BLOQUE), set())

    def test_quien_firma_con_varios_papeles_es_autor(self):
        def personas(*firma):
            f = page_ficha(documento(firma=[{'nombre': n, 'rol': r, 'id': None} for n, r in firma]))
            return [a['nombre'] for a in f.get('autores_amazon') or []], f.get('ilustradores')
        self.assertEqual(personas(('Will H', 'Autor Ilustrador'), ('Eva T', 'Traductor')), (['Will H'], ['Will H']))
        self.assertEqual(personas(('Ana', 'Autor'), ('Leo', 'Redactor'), ('Mar', 'Ilustrador')), (['Ana'], ['Mar']))
        self.assertEqual(personas(('Sonia C', 'Redactor'), ('Eva T', 'Traductor')), (['Sonia C'], None))
        self.assertEqual(personas(('Mar', 'Ilustrador')), (['Mar'], ['Mar']))
        self.assertEqual(personas(('Eva T', 'Traductor'), ('Voz', 'Narrador'), ('Sello', 'Editorial')), ([], None))

    def test_a_la_carga_llega_como_autor_y_no_su_traductor(self):
        from amazon_ficha_item import listo
        bloque = json.loads(re.search(r'>(.*)</script>', documento(firma=[{'nombre': 'Eva T', 'rol': 'Traductor'}, {'nombre': 'Will H', 'rol': 'Autor Ilustrador'}]))[1])
        firmas = listo('9788491296027', '8491296026', bloque)['item']['itemInfo']['byLineInfo']['contributors']
        self.assertEqual([(c['name'], c['role']) for c in firmas], [('Eva T', 'Traductor'), ('Will H', 'Autor')])

    def test_comprados_juntos_y_carruseles_nuevos(self):
        ficha = page_ficha(documento(comprados_juntos=['842337050X', 'mal'], carruseles=[
            {'titulo': '¿Qué otros productos compran los clientes tras ver este producto?', 'asins': ['8491291733']},
            {'titulo': 'Títulos populares de este autor', 'asins': ['8491292187']}]))
        self.assertEqual((ficha['comprados_juntos'], ficha['tambien_compraron'], ficha['del_autor']),
                         (['842337050X'], ['8491291733'], ['8491292187']))
        self.assertNotIn('campos_nuevos', ficha)
        libro = {'id': 'yo'}
        audit.apply_ficha_completa(libro, {'asin': 'X', 'fecha': HOY}, ficha, {'842337050X': 'lote', '8491291733': 'otro'})
        self.assertEqual(libro['tambien_compraron'], ['lote', 'otro'])

    def test_otros_idiomas_de_la_obra(self):
        obra = [{'idioma': i, 'asin': a} for i, a in (('Español', '8411076008'), ('Inglés', '0571135390'), ('Chino', '7532789888'),
                                                     ('Chino mandarín', 'B004WKC9US'), ('Klingon', 'B000000000'), ('Francés', 'mal'))]
        ficha = page_ficha(documento(idiomas_obra=obra))
        self.assertEqual(ficha['otros_idiomas'], [{'idioma': 'en', 'asin': '0571135390'}, {'idioma': 'zh', 'asin': '7532789888'}])
        self.assertEqual(ficha['campos_nuevos'], ['idioma:Klingon'])
        libro = {'id': 'yo'}
        audit.apply_ficha_completa(libro, {'asin': 'X', 'fecha': HOY}, ficha, {})
        self.assertEqual(libro['otros_idiomas'], ficha['otros_idiomas'])
        audit.apply_ficha_completa(libro, {'asin': 'X', 'fecha': HOY}, {}, {})
        self.assertEqual((len(libro['otros_idiomas']), campos_invalidos(libro)), (2, []))
        self.assertTrue(campos_invalidos({'otros_idiomas': [{'idioma': 'es', 'asin': '8411076008'}]}))

    def test_kindle_unlimited_y_audible(self):
        formatos = [{'asin': 'B0DP5K257N', 'nombre': 'Versión Kindle', 'precio': '0,00€', 'texto': 'Versión Kindle 0,00€ 0,00€ o 4,99 € para comprar'},
                    {'asin': 'B0H2ZDSNZ3', 'nombre': 'Audiolibro', 'precio': '0,99€', 'socio': True, 'texto': 'Audiolibro 0,99 € 0,99€ con la suscripción'}]
        ficha = page_ficha(documento(formatos=formatos))
        self.assertEqual((ficha['en_suscripcion'], ficha['precios']['ebook']), ({'ebook': True, 'audiolibro': False}, 499))
        libro = {'id': 'yo'}
        self.assertEqual(audit.marcar_suscripcion(libro, ficha['en_suscripcion'], HOY), 'suscripcion')
        self.assertEqual((libro['formatos_en_suscripcion'], campos_invalidos(libro)), ({'ebook': HOY}, []))
        self.assertIsNone(audit.marcar_suscripcion(libro, {'audiolibro': False}, HOY))  # no vio el Kindle: se queda
        audit.marcar_suscripcion(libro, {'ebook': False}, '2026-12-24')  # una lectura más vieja no lo quita
        self.assertIn('formatos_en_suscripcion', libro)
        audit.marcar_suscripcion(libro, {'ebook': False}, '2026-12-26')
        self.assertNotIn('formatos_en_suscripcion', libro)
        self.assertTrue(campos_invalidos({'formatos_en_suscripcion': {'papel': HOY}}))

    def test_estrellas_en_la_forma_actual_de_amazon(self):
        filas = [f'{n} estrellas representan el {p}% de las valoraciones' for n, p in ((5, 70), (4, 21), (3, 5), (2, 3), (1, 1))]
        self.assertEqual(page_ficha(documento(histograma=filas))['histograma'], {'5': 70, '4': 21, '3': 5, '2': 3, '1': 1})


class Lector(unittest.TestCase):
    def test_la_pantalla_alta_se_quita_aunque_falle(self):
        lector = amazon_edge.Lector()
        with mock.patch.object(lector, 'send') as send, mock.patch.object(lector, 'evaluar', side_effect=ValueError), \
                mock.patch.object(amazon_edge.time, 'sleep'):
            with self.assertRaises(ValueError):
                lector.pintar_entera()
        self.assertIn('Emulation.clearDeviceMetricsOverride', [c.args[0] for c in send.call_args_list])

    def test_la_pestana_se_abre_con_el_foco_simulado(self):
        lector = amazon_edge.Lector()
        ws = SimpleNamespace(create_connection=mock.Mock())
        with mock.patch.dict(sys.modules, {'websocket': ws}), mock.patch.object(lector, 'send') as send, \
                mock.patch.multiple(amazon_edge, lanzar_edge=mock.DEFAULT, minimizar=mock.DEFAULT, limpiar_blancas=mock.DEFAULT,
                                    crear_pestana_fondo=mock.Mock(return_value={'id': 'prueba', 'webSocketDebuggerUrl': 'ws://x'})):
            lector.abrir()
        amazon_edge._PROPIAS.discard('prueba')
        self.assertIn(mock.call('Emulation.setFocusEmulationEnabled', {'enabled': True}), send.call_args_list)

    def test_el_bucle_da_a_los_que_faltan_uno_de_cada_dos_turnos(self):
        hechos = []

        class Falso:
            def __init__(self, nombre):
                self.nombre, self.ids, self.conocidos = nombre, [], set()

            def pendiente(self, hoy=None):
                return True

            def poner_cola(self, *_):
                return 1

            def turno(self, hoy):
                hechos.append(self.nombre)
                return 'sigue'

            def publicar(self, forzar=False):
                return False

        def sleep(_):
            if len(hechos) >= 8:
                raise StopIteration
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(audit, 'RECORD', Path(tmp) / 'r.json'), \
                mock.patch.object(audit, 'git', return_value='{"autores": []}'), \
                mock.patch.object(audit.catalogue_store, 'from_git', return_value={'libros': []}), \
                mock.patch.object(audit.time, 'sleep', side_effect=sleep):
            with self.assertRaises(StopIteration):
                audit.loop(SimpleNamespace(hours=1, publish_at=[]), lambda url: '', Falso('listado'), Falso('autor'), nuevos=Falso('nuevo'))
        self.assertEqual(hechos[:8], [*['nuevo'] * audit.NUEVOS_POR_TURNO, 'listado', *['nuevo'] * audit.NUEVOS_POR_TURNO, 'autor'])
        self.assertGreaterEqual(audit.NUEVOS_POR_TURNO, 3, 'los libros que faltan van delante (25/12: 80 por hora con 1.300 en cola)')


if __name__ == '__main__':
    unittest.main()
