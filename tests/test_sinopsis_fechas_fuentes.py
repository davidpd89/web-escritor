"""Sinopsis: regla de fechas (David, 26/12), librerías con ficha por ISBN y guardado que no pisa al carril."""
import io
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sinopsis_almacen as sa
from test_sinopsis_ttl import ficha

HOY = date(2026, 12, 26)
ISBN = '9791370650162'
TEXTO = ('Guía práctica para afrontar una inspección de trabajo, responder a actas de infracción y formular alegaciones, '
         'recursos y defensa judicial con modelos y ejemplos reales.')


def libro(fecha, isbn=ISBN):
    return {'isbn13': isbn, 'estado': 'publicado', 'fecha_publicacion': fecha, 'titulo': 'Cómo actuar', 'autores': ['Iberley']}


def dia(n):
    return (HOY + timedelta(days=n)).isoformat()


def pasada(catalogo, almacen, hoy, respuesta=''):
    """Una pasada de las fuentes de siempre en la que ninguna la tiene (o todostuslibros da `respuesta`)."""
    sin = {f: (lambda b: '') for f in sa.LIBRERIAS}
    return sa.recoger(catalogo, almacen, hoy, consulta=lambda i: respuesta, guardar=lambda a, c: None, segundos=60,
                      librerias=sin)


class Fechas(unittest.TestCase):
    def test_reintento_por_fecha(self):
        self.assertEqual(sa.reintento(libro(dia(3)), HOY), dia(3), 'aún no ha salido: el día de su salida')
        self.assertEqual(sa.reintento(libro(dia(90)), HOY), dia(30), 'nunca más tarde que REINTENTO_DIAS')
        self.assertEqual(sa.reintento(libro(dia(-3)), HOY), dia(2), 'salió esta semana: a los 2 días, no a los 30')
        self.assertEqual(sa.reintento(libro(dia(-40)), HOY), dia(30))
        self.assertEqual(sa.reintento(libro(''), HOY), dia(30))

    def test_vispera_no_dia_de_salida_si_tras_volver_a_preguntar(self):
        b = libro(dia(1))
        catalogo, almacen = {'libros': [b]}, {}
        pasada(catalogo, almacen, HOY)
        self.assertEqual(sa.para_ia(b, almacen[ISBN], HOY), 'futuro', 'víspera: no se genera')
        manana = HOY + timedelta(days=1)
        self.assertEqual(sa.por_mirar(almacen[ISBN], manana.isoformat(), b), sa.FUENTES, 'el día de salida se vuelve a mirar')
        self.assertEqual(sa.para_ia(b, almacen[ISBN], manana), 'esperando', 'antes de volver a preguntar, tampoco')
        pasada(catalogo, almacen, manana)
        self.assertEqual(almacen[ISBN]['mirado'], manana.isoformat())
        self.assertEqual(sa.para_ia(b, almacen[ISBN], manana), 'si', 'día de salida, ya preguntado a los de siempre: sí')

    def test_marca_anterior_a_la_salida_vence_ese_dia(self):
        b = libro(dia(-2))
        viejo = dia(25)  # formato anterior: mirado hace 5 días, antes de que saliera
        self.assertEqual(sa.vence(viejo, b), dia(-2))
        self.assertEqual(sa.por_mirar(viejo, HOY.isoformat(), b), sa.FUENTES)
        self.assertEqual(sa.para_ia(b, viejo, HOY), 'esperando')

    def test_sin_fecha_y_fuentes_nuevas_sin_mirar(self):
        self.assertEqual(sa.para_ia(libro(''), {'hasta': dia(30), 'mirado': dia(0), 'miradas': list(sa.FUENTES)}, HOY), 'sin_fecha')
        solo_ttl = {'hasta': dia(30), 'mirado': dia(0), 'miradas': ['todostuslibros']}
        self.assertEqual(sa.por_mirar(solo_ttl, HOY.isoformat(), libro(dia(-60))), tuple(sa.LIBRERIAS))
        self.assertEqual(sa.para_ia(libro(dia(-60)), solo_ttl, HOY), 'esperando', 'faltan las librerías')

    def test_la_marca_conserva_el_intento_del_carril(self):
        b = libro(dia(-60))
        almacen = {ISBN: {'hasta': dia(-1), 'mirado': dia(-31), 'miradas': list(sa.FUENTES), 'ia': {'motivo': 'sin_paginas'}}}
        pasada({'libros': [b]}, almacen, HOY)
        self.assertEqual(almacen[ISBN]['ia'], {'motivo': 'sin_paginas'})
        self.assertEqual(almacen[ISBN]['hasta'], dia(30))

    def test_una_libreria_que_frena_no_para_las_demas(self):
        b = libro(dia(-60))
        almacen = {ISBN: {'hasta': dia(30), 'mirado': dia(0), 'miradas': ['todostuslibros']}}

        def frena(_):
            raise HTTPError('https://x', 429, 'x', {}, None)
        cuenta = sa.recoger({'libros': [b]}, almacen, HOY, consulta=lambda i: '', guardar=lambda a, c: None, segundos=60,
                            librerias={'marcialpons': frena, 'popularlibros': lambda x: {'url': 'https://p', 'breve': TEXTO, 'completa': TEXTO}})
        self.assertEqual((cuenta['frenadas'], cuenta['por_fuente']['popularlibros']), (['marcialpons'], 1))
        self.assertEqual(almacen[ISBN]['url'], 'https://p')


def pagina_mp(descripcion_ld, resumen, isbn='979-13-7065-016-2'):
    ld = json.dumps({'@context': 'https://schema.org', '@type': 'Book', 'isbn': isbn, 'description': descripcion_ld})
    return (f'<html><script type="application/ld+json">{ld}</script><div role="tabpanel" id="tab_resumen">'
            f'<p>{resumen}</p></div></html>')


class Librerias(unittest.TestCase):
    def test_marcial_pons_toma_la_pestana_entera_y_comprueba_el_isbn(self):
        cortado = TEXTO[:80] + ' de la realidad...'
        pedir = lambda url: (url, pagina_mp(cortado, TEXTO))  # noqa: E731
        texto = sa.marcialpons(pedir)(libro(dia(-60)))
        self.assertEqual(texto['completa'], TEXTO)
        self.assertEqual(texto['url'], f'https://www.marcialpons.es/libros/x/{ISBN}/')
        otro = lambda url: (url, pagina_mp(TEXTO, TEXTO, isbn='9788400000000'))  # noqa: E731
        self.assertEqual(sa.marcialpons(otro)(libro(dia(-60))), '', 'otra ficha: nada')
        self.assertEqual(sa.marcialpons(lambda url: ('', ''))(libro(dia(-60))), '')
        self.assertIsNone(sa.marcialpons(lambda url: None)(libro(dia(-60))), 'fallo pasajero')

    def test_un_avance_recortado_no_vale(self):
        self.assertEqual(sa._texto('https://x', TEXTO[:120] + ' Con humor,...'), '')
        recortado = {'url': 'https://x', 'breve': TEXTO + ' Con humor,...', 'completa': TEXTO + ' Con humor,...'}
        self.assertFalse(sa.valida(libro(dia(-60)), recortado))
        self.assertTrue(sa.valida(libro(dia(-60)), {'url': 'https://x', 'breve': TEXTO, 'completa': TEXTO}))

    def test_popular_libros_isbn_con_guiones(self):
        ld = json.dumps({'@type': 'Book', 'workExample': [{'@type': ['Product', 'Book'], 'isbn': '979-13-7065-016-2'}],
                         'description': TEXTO})
        paginas = {'lista': '<a href="/libro/como-actuar_1754344">x</a>',
                   'ficha': f'<script type="application/ld+json">{ld}</script>'}
        pedir = lambda url: (url, paginas['lista' if 'busqueda' in url else 'ficha'])  # noqa: E731
        self.assertEqual(sa.popularlibros(pedir)(libro(dia(-60)))['completa'], TEXTO)


class Respuesta(io.BytesIO):
    def __init__(self, cuerpo, url, tipo='text/html'):
        super().__init__(cuerpo.encode())
        self.headers, self._url = {'Content-Type': tipo}, url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Pedidor(unittest.TestCase):
    def web(self, robots):
        self.pedidas = []

        def abrir(req, timeout):
            self.pedidas.append(req.full_url)
            return Respuesta(robots if req.full_url.endswith('/robots.txt') else '<html>ok</html>', req.full_url)
        return abrir

    def test_respeta_robots_y_content_signal(self):
        abrir = self.web('User-agent: *\nDisallow: /buscador\n')
        pedir = sa.pedidor(abrir_url=abrir, dormir=lambda s: None)
        self.assertEqual(pedir('https://web.es/buscador?q=1'), ('', ''))
        self.assertEqual(pedir('https://web.es/libro/1')[1], '<html>ok</html>')
        self.assertEqual(self.pedidas, ['https://web.es/robots.txt', 'https://web.es/libro/1'])
        senal = 'User-agent: *\nContent-Signal: search=yes, ai-input=no\nAllow: /\n'
        self.assertEqual(sa.pedidor(abrir_url=self.web(senal), dormir=lambda s: None, ia=True)('https://web.es/libro/1'), ('', ''))
        self.assertEqual(sa.pedidor(abrir_url=self.web(senal), dormir=lambda s: None)('https://web.es/libro/1')[1], '<html>ok</html>')
        self.assertEqual(sa.pedidor(abrir_url=self.web(''), dormir=lambda s: None)('http://web.es/x'), ('', ''), 'solo https')

    def test_destino_retirado_solo_si_consta(self):
        def abrir(req, timeout):
            url = req.full_url
            if url.endswith('/robots.txt'):
                return Respuesta('', url)
            self.assertEqual(req.get_method(), 'HEAD')
            caso = url.rsplit('/', 1)[1]
            if caso.isdigit():
                raise HTTPError(url, int(caso), 'x', {}, None)
            if caso == 'corte':
                raise OSError('sin red')
            return Respuesta('', 'https://web.es/' if caso == 'portada' else url)
        retirado = sa.pedidor(abrir_url=abrir, dormir=lambda s: None).retirado
        casos = ('404', '410', 'portada', '403', '429', '503', 'corte', 'bien')
        self.assertEqual([c for c in casos if retirado('https://web.es/x/' + c)], ['404', '410', 'portada'])

    def test_una_peticion_por_segundo_por_web(self):
        esperas, reloj = [], [0.0]
        pedir = sa.pedidor(abrir_url=self.web(''), dormir=esperas.append, reloj=lambda: reloj[0])
        pedir('https://web.es/a')
        pedir('https://web.es/b')
        self.assertTrue(esperas and all(0 < e <= 1.0 for e in esperas))


class Guardar(unittest.TestCase):
    def test_fusiona_sobre_lo_remoto_sin_pisar_al_carril(self):
        original = {'1': 'x', '2': {'hasta': 'a'}}
        local = {'2': {'url': 'https://u', 'breve': 'b', 'completa': 'c'}, '3': {'hasta': 'z'}}  # 1 podado, 2 hallado, 3 nuevo
        remoto = json.dumps({'1': 'x', '2': {'hasta': 'a'}, '9': {'url': 'https://doc', 'tipo': sa.TIPO_DOCUMENTADO}})
        self.assertEqual(json.loads(sa.fusionar(remoto.encode(), local, original)),
                         {'2': local['2'], '3': {'hasta': 'z'}, '9': {'url': 'https://doc', 'tipo': sa.TIPO_DOCUMENTADO}})

    def test_guardador_usa_compare_and_swap(self):
        visto = {}
        sa.guardador({}, escribir=lambda n, d, m, rehacer: visto.update(n=n, r=rehacer(b'{"9": "y"}')))({'1': 'x'}, {})
        self.assertEqual((visto['n'], json.loads(visto['r'])), (sa.NOMBRE, {'1': 'x', '9': 'y'}))


class Aplicar(unittest.TestCase):
    def test_la_documentada_lleva_su_tipo_y_nunca_texto_de_editorial(self):
        b = {**libro(dia(-60)), 'id': 'isbn-' + ISBN}
        doc = {'url': 'https://a', 'breve': TEXTO, 'tipo': sa.TIPO_DOCUMENTADO, 'fuentes': ['https://a', 'https://b']}
        self.assertEqual(sa.aplicar({'libros': [b]}, {ISBN: doc}), 1)
        self.assertEqual((b['sinopsis_tipo'], b['sinopsis_breve'], b['sinopsis_fuente_url']), (sa.TIPO_DOCUMENTADO, TEXTO, 'https://a'))
        self.assertNotIn('sinopsis_completa', b)

    def test_el_contrato_del_catalogo_admite_el_tipo(self):
        raiz = Path(__file__).resolve().parents[1] / 'scripts'
        self.assertIn("'resumen_documentado'}", (raiz / 'build-reading-catalogue.py').read_text(encoding='utf-8'))
        self.assertIn("'resumen_documentado'", (raiz / 'reading_intake_pipeline.py').read_text(encoding='utf-8'),
                      'la carga conserva la documentada como el resumen propio')


if __name__ == '__main__':
    unittest.main()
