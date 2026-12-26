"""Sinopsis documentada: solo libros ya publicados, solo con hechos de páginas comprobadas, y sin fuente a revisión."""
import json
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sinopsis_almacen as sa
import sinopsis_documentada as sd

HOY = date(2026, 12, 26)
MIRADO = {'hasta': '2027-01-25', 'mirado': '2026-12-26', 'miradas': list(sa.FUENTES)}
A, B, C, D = '9791399305302', '9788496513723', '9791399129885', '9788419797551'
EDITORIAL = ('Desde la creación de la Oficina para las Causas de los Santos, hace 25 años, se ha desarrollado el trabajo '
             'en las diócesis. Estas líneas marco recogen las dos perspectivas que vertebran la Delegación diocesana.')


def libro(isbn, titulo, autor, fecha='2026-11-20'):
    return {'id': 'isbn-' + isbn, 'isbn13': isbn, 'estado': 'publicado', 'fecha_publicacion': fecha, 'titulo': titulo,
            'autores': [autor], 'editorial': 'Puerta Granada'}


LIBROS = [libro(A, 'Pasan vencejos: Antología poética de Granada (1964-2026)', 'Jenaro Talens Carmona'),
          libro(B, 'Navarros en Argentina: Exilio y emigración', 'José Luis Lizarbe Osés'),
          libro(C, 'Libro de entrada de los abades del Sacro Monte', 'Varios autores'),
          libro(D, 'La delegación diocesana para las causas de los santos', 'Varios autores')]
PAGINAS = {
    'https://libreria.es/vencejos': ('<html><nav>Pasan vencejos menú</nav><main>' + 'x ' * 300 + 'Pasan vencejos. Antología '
                                     'poética de Jenaro Talens Carmona vinculada a Granada entre 1964 y 2026, compilada por '
                                     'Tomás Hernández Molina. ISBN 979-13-99305-30-2</main></html>'),
    'https://libreria.es/navarros': ('<html><main>Navarros en Argentina, de José Luis Lizarbe Osés. La obra estudia la '
                                     'presencia navarra en Argentina a través de la emigración y del exilio a lo largo del '
                                     'siglo XX, con testimonios de familias y documentos de archivo.</main></html>'),
    'https://otra.es/libro': '<html><main>Otro libro que no tiene nada que ver con este.</main></html>',
    'https://sacro.es/libro': ('<html><main>Libro de entrada de los abades del Sacro Monte, edición de la abadía con la '
                               'relación de abades y canónigos desde la fundación. ' + 'Datos del registro. ' * 10 + '</main></html>'),
    'https://editorial.es/delegacion': ('<script type="application/ld+json">' + json.dumps(
        {'@type': 'Book', 'isbn': D, 'description': EDITORIAL}) + '</script>'),
}
REDACCION = {
    A: ('Antología de la poesía de Jenaro Talens Carmona vinculada a Granada entre 1964 y 2026. La selección la compiló '
        'Tomás Hernández Molina y recorre seis décadas de escritura ligada a la ciudad y a su paisaje.'),
    B: ('José Luis Lizarbe Osés estudia la presencia navarra en Argentina a través de la emigración y del exilio. El libro '
        'reúne testimonios de familias y documentos de archivo del siglo XX, con 300 cartas inéditas.'),  # cifra inventada
    C: ('Edición del registro de abades y canónigos de la abadía del Sacromonte desde su fundación, con la relación '
        'completa de sus miembros y los datos de su entrada en la institución durante siglos.'),  # nombre que no sale
}


def enviar(registro):
    def responder(pregunta):
        registro.append(pregunta)
        if pregunta.startswith(sd.PROMPT_BUSCAR[:40]):
            return 'ChatGPT dijo:\n' + json.dumps([
                {'isbn': A, 'paginas': ['https://otra.es/libro', 'https://libreria.es/vencejos']},
                {'isbn': B, 'paginas': ['https://libreria.es/navarros']},
                {'isbn': C, 'paginas': ['https://sacro.es/libro']},
                {'isbn': D, 'paginas': ['https://editorial.es/delegacion', 'https://libreria.es/navarros']}])
        pedido = json.loads(pregunta[len(sd.PROMPT_REDACTAR):])
        return json.dumps([{'isbn': p['isbn'], 'sinopsis': REDACCION[p['isbn']]} for p in pedido])
    return responder


def pedir(url):
    return (url, PAGINAS[url]) if url in PAGINAS else ('', '')


class Lote(unittest.TestCase):
    def setUp(self):
        self.preguntas = []
        self.res = sd.documentar_lote(LIBROS, enviar(self.preguntas), pedir, HOY)

    def test_literal_de_la_ficha_que_declara_el_isbn(self):
        s = self.res[D]['sinopsis']
        self.assertEqual((s['url'], s['completa']), ('https://editorial.es/delegacion', EDITORIAL))
        self.assertNotIn('tipo', s, 'literal: extracto editorial')

    def test_documentada_con_sus_fuentes_comprobadas(self):
        s = self.res[A]['sinopsis']
        self.assertEqual((s['tipo'], s['fuentes'], s['url']), (sa.TIPO_DOCUMENTADO, ['https://libreria.es/vencejos'],
                                                               'https://libreria.es/vencejos'), 'la página de otro libro no cuenta')
        self.assertTrue(sa.valida(LIBROS[0], s))
        redaccion = self.preguntas[-1]
        self.assertNotIn('menú', redaccion, 'el extracto sale del cuerpo, no del menú')
        self.assertNotIn(D, redaccion, 'la que ya tiene literal no se redacta')

    def test_nombres_y_cifras_sin_fuente_van_a_revision(self):
        self.assertEqual(self.res[B]['motivo'], 'sin fuente: 300')
        self.assertEqual(self.res[C]['motivo'], 'sin fuente: Sacromonte')
        self.assertEqual(self.res[B]['urls'], ['https://libreria.es/navarros'])


class Comprobar(unittest.TestCase):
    def test_mayusculas_de_principio_de_frase_no_cuentan_y_los_nombres_si(self):
        fuentes = sd.plano('obra de Ana Pérez sobre Granada en 1964')
        self.assertEqual(sd._sin_comprobar('Ambientada en Granada. Recorre 1964 con Ana Pérez.', fuentes), [])
        self.assertEqual(sd._sin_comprobar('Ana Pérez viaja a Sevilla en 1.964.', fuentes), ['Sevilla'])
        self.assertEqual(sd._sin_comprobar('Marta Ruiz escribe.', fuentes), ['Marta', 'Ruiz'])

    def test_pagina_del_libro(self):
        b = LIBROS[1]
        self.assertTrue(sd.del_libro('ISBN 978-84-96513-72-3', b))
        self.assertTrue(sd.del_libro('NAVARROS EN ARGENTINA de Jose Luis LIZARBE', b))
        self.assertFalse(sd.del_libro('Navarros en Argentina (sin autor)', b))


class Cola(unittest.TestCase):
    def test_solo_publicados_ya_mirados_y_sin_fecha_a_revision(self):
        manana = (HOY + timedelta(days=1)).isoformat()
        catalogo = {'libros': [libro(A, 'Pasan vencejos', 'Jenaro Talens'),
                               libro(B, 'Navarros en Argentina', 'Lizarbe', fecha=manana),
                               libro(C, 'Libro de entrada', 'Varios', fecha=''),
                               libro(D, 'La delegación', 'Varios')]}
        almacen = {A: dict(MIRADO), B: dict(MIRADO), C: dict(MIRADO),
                   D: {**MIRADO, 'ia': {'motivo': 'sin_paginas', 'hasta': '2027-01-20'}}}
        toca, sin_fecha = sd.cola(catalogo, almacen, HOY)
        self.assertEqual([b['isbn13'] for b in toca], [A], 'ni el futuro, ni el sin fecha, ni el que ya se intentó')
        self.assertEqual([b['isbn13'] for b in sin_fecha], [C])
        lista = sd.revision(catalogo, almacen, sin_fecha, HOY)['libros']
        self.assertEqual({i: v['motivo'] for i, v in lista.items()}, {C: 'sin_fecha', D: 'sin_paginas'})

    def test_franja_guarda_cada_lote_y_un_fallo_la_acaba(self):
        catalogo = {'libros': [libro(str(9788400000000 + i), f'Libro número {i}', 'Autor') for i in range(sd.LOTE + 2)]}
        almacen = {b['isbn13']: dict(MIRADO) for b in catalogo['libros']}
        guardados, llamadas = [], []

        def falla(pregunta):
            llamadas.append(1)
            if len(llamadas) > 1:
                raise RuntimeError('SinCupo')
            return '[]'
        cuenta, _ = sd.documentar(catalogo, almacen, HOY, enviar=falla, pedir=pedir, segundos=999,
                                  guardar=lambda a, c: guardados.append(c['revision']))
        self.assertEqual((cuenta['revision'], guardados), (sd.LOTE, [sd.LOTE]))
        self.assertEqual(almacen[catalogo['libros'][0]['isbn13']]['ia']['motivo'], 'sin_respuesta')
        self.assertEqual(almacen[catalogo['libros'][0]['isbn13']]['miradas'], list(sa.FUENTES), 'la marca se conserva')
        self.assertEqual(almacen[catalogo['libros'][0]['isbn13']]['ia']['hasta'], (HOY + timedelta(days=1)).isoformat(),
                         'una respuesta rota de ChatGPT no aparta el libro 30 días')


if __name__ == '__main__':
    unittest.main()
