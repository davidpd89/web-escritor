"""El puesto en nuestro catálogo no es el número en la saga (ADR 0014).

29/12/2026: con solo los tomos 21 y 22 de un manga, la web decía que el 21 era el primero y mandaba empezar por él.
Contrato: el número de cada tomo es el real o no se dice; nadie recomienda un tomo intermedio como inicio; los huecos se
declaran; y lo que hoy falta se corrige solo cuando entra el tomo. Libros sintéticos (nada del catálogo).
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('reading_author_texts_coherencia', ROOT / 'scripts/reading-author-texts.py')
rat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rat)
builder = rat.catalogue
import coherencia_sagas  # noqa: E402

HOY = '2026-12-20'
AUTORA = {'nombre': 'Autora Sintética', 'slug': 'autora-sintetica'}


def ficha(n, titulo, saga=None):
    isbn = f'979109998{n:04d}'
    b = {'id': 'isbn-' + isbn, 'slug': builder.slugify(titulo) + '-' + isbn, 'titulo': titulo, 'autores': ['Autora Sintética'],
         'estado': 'publicado', 'edicion': 'Tapa blanda · Sello Sintético', 'editorial': 'Sello Sintético',
         'formato_edicion': 'tapa-blanda', 'fecha_publicacion': '2020-03-01', 'fecha_actualizacion': HOY, 'idioma': 'es',
         'isbn13': isbn, 'descripcion_breve': 'Descripción sintética. ' * 4,
         'portada_local': f'/assets/reading-covers/{isbn}.webp', 'portada_ancho': 120, 'portada_alto': 180, 'numero_paginas': 200}
    if saga:
        b['saga_amazon'] = {'nombre': saga[0], 'numero': saga[1]}
    return b


def manga(*numeros):
    return [ficha(n, f'Bruja de guardia, vol. {n}', ('Bruja de guardia', n)) for n in numeros]


def texto(inicio, sagas=(), obras=(), faq=()):
    return {'slug': AUTORA['slug'], 'identificado': True, 'intro': 'Autora Sintética dibuja manga.', 'biografia': 'Autora Sintética dibuja manga.',
            'por_donde_empezar': [{'titulo': t, 'motivo': m} for t, m in inicio], 'sagas': [{'nombre': n, 'libros': list(x)} for n, x in sagas],
            'obras': [{'titulo': t, 'anio': a} for t, a in obras], 'faq': list(faq), 'parecidos': [], 'fuentes': []}


DOS_TOMOS = texto([('Bruja de guardia, vol. 21', 'Es el primer tomo de la serie que se puede encontrar.')],
                  [('Bruja de guardia', ['Bruja de guardia, vol. 21', 'Bruja de guardia, vol. 22'])],
                  [('Bruja de guardia', 2021), ('Bruja de guardia, vol. 21', 2021), ('Bruja de guardia, vol. 22', 2021)])


class Base(unittest.TestCase):
    def setUp(self):
        for memo in (builder.WORK_EDITIONS, builder.WORK_OF, builder.AUTHOR_TEXTS):
            memo.clear()

    tearDown = setUp

    def datos(self, libros, propio=None, categoria='comic-y-novela-grafica'):
        if propio:
            builder.AUTHOR_TEXTS[AUTORA['slug']] = propio
        return {'libros': libros, 'categorias': [{'id': categoria, 'nombre': categoria, 'slug': categoria, 'activa': True, 'orden': 1}],
                'libro_categorias': [{'libro_id': b['id'], 'categoria_id': categoria} for b in libros]}

    def bloque(self, data, b):
        with mock.patch.object(builder, 'HOY', HOY), mock.patch.object(builder, 'audit_ratings', lambda root=None: {}):
            return builder.start_reading(data, b, [AUTORA])


class FichaDeLibro(Base):
    def test_un_tomo_suelto_lleva_su_numero_real_y_dice_que_falta_el_primero(self):
        libros = manga(21, 22)
        html = self.bloque(self.datos(libros, DOS_TOMOS), libros[1])
        self.assertIn('Libro 1 de la saga «Bruja de guardia»', html)
        self.assertIn('este es el libro 22', html)
        self.assertNotIn('2.º', html)
        self.assertNotIn(builder.url(libros[0]), html)

    def test_si_consta_el_titulo_del_primero_se_dice_aunque_no_haya_ficha(self):
        libros = [ficha(2, 'Segunda luz', ('Faro', 2)), ficha(3, 'La niebla baja', ('Faro', 3))]
        propio = texto([('Segunda luz', 'Historia breve.')], [('Faro', ['Primera luz', 'Segunda luz'])])
        html = self.bloque(self.datos(libros, propio, 'misterio'), libros[1])
        self.assertIn('<strong>Primera luz</strong>', html)
        self.assertIn('todavía no tiene ficha en este catálogo; este es el libro 3', html)

    def test_al_entrar_el_primero_se_enlaza_sin_tocar_el_texto_guardado(self):
        libros = manga(1, 21, 22)
        html = self.bloque(self.datos(libros, DOS_TOMOS), libros[2])
        self.assertIn('href="' + builder.url(libros[0]) + '"', html)
        self.assertNotIn('todavía no tiene ficha', html)

    def test_jsonld_con_el_numero_real(self):
        libros = manga(21, 22)
        data = self.datos(libros, DOS_TOMOS)
        saga = builder.book_saga(libros[1], [AUTORA], data)
        self.assertEqual(builder.numero_en_saga(data, libros[1], saga), 22)
        lista = json.loads(json.dumps(builder.saga_order_schema(libros[1], saga, 'https://ejemplo.es/x')))[0]
        self.assertEqual([x['position'] for x in lista['itemListElement']], [21, 22])
        self.assertNotIn('numberOfItems', lista)

    def test_sin_numero_conocido_no_se_inventa(self):
        libros = [ficha(1, 'La niebla'), ficha(2, 'El río')]
        data = self.datos(libros, texto([('El río', 'Historia breve.')], [('Lara Sanz', ['La niebla', 'El río'])]), 'misterio')
        saga = builder.book_saga(libros[1], [AUTORA], data)
        # Lista completa desde el principio según el texto, o número callado: nunca uno contado desde nuestra estantería.
        self.assertIn(builder.numero_en_saga(data, libros[1], saga), (None, 2))


class TextoDeAutor(Base):
    def obras(self, libros, grupo='novela'):
        return coherencia_sagas.Obras(libros, builder.edition_key, frozenset(), lambda b: grupo)

    def test_nadie_recomienda_un_tomo_intermedio(self):
        limpio = coherencia_sagas.normaliza(DOS_TOMOS, self.obras(manga(21, 22), 'comic'))
        self.assertEqual([x['titulo'] for x in limpio['por_donde_empezar']], ['Bruja de guardia 1'])
        self.assertTrue(limpio['por_donde_empezar'][0]['sin_ficha'])
        self.assertEqual(limpio['sagas'][0]['numeros'], [21, 22])
        self.assertEqual([w['titulo'] for w in limpio['obras']], ['Bruja de guardia'])
        self.assertEqual(coherencia_sagas.inicios_intermedios(limpio, self.obras(manga(21, 22), 'comic')), [])

    def test_la_novela_independiente_se_puede_recomendar(self):
        libros = [ficha(3, 'Sombras (Lara Sanz 3)', ('Lara Sanz', 3)), ficha(4, 'Nieve (Lara Sanz 4)', ('Lara Sanz', 4))]
        suelto = texto([('Sombras', 'Es autoconclusiva: se entiende sin haber leído las anteriores.')])
        self.assertEqual(coherencia_sagas.inicios_intermedios(suelto, self.obras(libros)), [])
        seguido = texto([('Sombras', 'Es la más premiada de la autora.')])
        self.assertEqual([n for *_, n in coherencia_sagas.inicios_intermedios(seguido, self.obras(libros))], [3])
        # No se sabe cómo se titula el primero: se avisa del número, sin inventar el título.
        self.assertTrue(coherencia_sagas.normaliza(seguido, self.obras(libros))['por_donde_empezar'][0]['sin_primero'])

    def test_una_guia_numerada_no_es_una_saga_de_lectura(self):
        guias = [ficha(n, f'Ciudad de cerca {n}', ('Ciudad de cerca', n)) for n in (7, 8)]
        self.assertEqual(coherencia_sagas.inicios_intermedios(texto([('Ciudad de cerca 8', 'La guía más nueva.')]), self.obras(guias, 'viajes')), [])

    def test_los_huecos_se_dicen_y_lo_desconocido_no(self):
        self.assertEqual(coherencia_sagas.faltan([1, 2, 5]), [3, 4])
        self.assertEqual(coherencia_sagas.faltan([1, None, 5]), [])
        self.assertEqual(coherencia_sagas.faltan([]), [])

    def test_la_edicion_ilustrada_no_es_otra_saga(self):
        obras = self.obras([ficha(1, 'La llave (Magos 1)', ('Magos', 1)), ficha(2, 'El pozo (Magos 2)', ('Magos', 2)),
                            ficha(3, 'El pozo. Edición ilustrada', ('Magos (edición ilustrada)', 2))])
        self.assertEqual(coherencia_sagas.primera_obra('Magos (edición ilustrada)', obras), 'La llave (Magos 1)')
        self.assertIsNone(coherencia_sagas.primera_obra('Brujas', obras))

    def test_si_el_titulo_y_la_tienda_dan_otro_numero_se_nota(self):
        self.assertTrue(coherencia_sagas.contradice('Los cuerpos: Serie Ruiz y Sanz: 7 (Crimen)', 'Ruiz y Sanz', 8))
        self.assertFalse(coherencia_sagas.contradice('Los cuerpos: Serie Ruiz y Sanz: 7 (Crimen)', 'Ruiz y Sanz', 7))
        self.assertFalse(coherencia_sagas.contradice('Los cuerpos', 'Ruiz y Sanz', 8))

    def test_normalizar_dos_veces_no_cambia_nada(self):
        obras = self.obras(manga(21, 22), 'comic')
        una = coherencia_sagas.normaliza(DOS_TOMOS, obras)
        self.assertEqual(coherencia_sagas.normaliza(una, obras), una)


class PreguntaDeLaFicha(unittest.TestCase):
    def pregunta(self, numeros, mio):
        tomos = [ficha(n, f'Obra {n}') for n in numeros]
        with mock.patch.object(builder, 'saga_of', lambda d, b: ('Serie', [(n, [x]) for n, x in zip(numeros, tomos)], mio)):
            return builder.saga_faq(tomos[mio], {'libros': tomos})[1]

    def test_el_vecino_del_catalogo_no_es_el_de_la_saga_si_falta_uno_en_medio(self):
        self.assertEqual(self.pregunta([8, 10, 12], 1), 'Obra 10 es el libro 10 de la saga «Serie». El anterior que tenemos en este catálogo es '
                         'Obra 8 (libro 8). El siguiente que tenemos en este catálogo es Obra 12 (libro 12).')

    def test_un_tomo_no_se_llama_solo_como_la_saga(self):
        for titulo, visto in (('Tom Gates: Festival de genialidades', 'Tom Gates: Festival de genialidades'), ('Tom Gates (Tom Gates 1)', 'Tom Gates'),
                              ('El mundo: una historia (Otra 1)', 'El mundo')):
            self.assertEqual(builder.titulo_en_saga({'titulo': titulo}, 'Tom Gates'), visto)

    def test_si_son_seguidos_se_dice_antes_y_despues(self):
        self.assertEqual(self.pregunta([8, 9, 10], 1),
                         'Obra 9 es el libro 9 de la saga «Serie». Antes va Obra 8 (libro 8). Después, Obra 10 (libro 10).')


class Redaccion(Base):
    def encargo(self, *libros):
        with mock.patch.object(builder, 'similar_authors', lambda *a, **k: []):
            data = self.datos(list(libros))
            return rat.payload(AUTORA, data, data['libros'], [AUTORA])

    def test_el_encargo_lleva_el_numero_real(self):
        filas = self.encargo(*manga(21, 22))['libros_en_la_web']
        self.assertEqual({(x['saga'], x['numero_en_la_saga']) for x in filas}, {('Bruja de guardia', 21), ('Bruja de guardia', 22)})
        self.assertNotIn('saga', self.encargo(ficha(1, 'Novela suelta'))['libros_en_la_web'][0])

    def test_se_pide_otra_version_si_empieza_por_un_tomo_intermedio(self):
        p = self.encargo(*manga(21, 22))
        aviso = [x for x in rat.weak_parts(p, DOS_TOMOS) if 'libro 21 de la saga' in x]
        self.assertEqual(len(aviso), 1)
        bien = texto([('Bruja de guardia 1', 'Es el principio de la historia.')])
        self.assertFalse([x for x in rat.weak_parts(p, bien) if 'de la saga' in x])

    def test_el_control_quita_los_tomos_de_las_obras_y_no_guarda_numeros(self):
        limpio, _ = rat.validate(self.encargo(*manga(21, 22)), DOS_TOMOS)
        self.assertEqual([w['titulo'] for w in limpio['obras']], ['Bruja de guardia'])
        self.assertEqual(set(limpio['sagas'][0]), {'nombre', 'libros'})


if __name__ == '__main__':
    unittest.main()
