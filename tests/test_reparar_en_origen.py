"""Control de clase de «reparar en origen» (scripts/reparar_en_origen.py).

1. Cada contrato de DATA_CONTRACTS está clasificado (reparable por una regla o irreparable con motivo) y toda regla
   reparable tiene reparador: añadir un contrato sin decidirlo falla aquí.
2. Los casos reales (los dos ISBN de la carga 49194337627 y los de config/lecciones/ de datos) pasan por el
   reparador y el contrato, con la MISMA función de detección, ya no los marca.
3. Lo que no se repara sigue a cuarentena y queda registrado como regla nueva por reparar.
"""
import importlib.util
import itertools
import json
import sys
import tempfile
import unittest
from unittest import mock
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reparar_en_origen as origen  # noqa: E402
import reading_quarantine  # noqa: E402
build_catalogo = reading_quarantine.build  # el módulo build-reading-catalogue.py ya cargado por la cuarentena
from reading_titles import SHOUT_INICIO, grita_al_inicio, tidy_title, titulo_legible  # noqa: E402


def _puerta():
    spec = importlib.util.spec_from_file_location('check_reading_data', ROOT / 'scripts/check-reading-data.py')
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _libro_gritado():  # isbn-9791387639624, carga 49194337627 (14/12/2026)
    titulo = 'FEMINISMOS ENEMIGOS: TERFs, policías y jefas contra la liberación (Serie General Universitaria)'
    return {'id': 'isbn-9791387639624', 'isbn13': '9791387639624', 'titulo': titulo, 'autores': ['Sophie Lewis'],
            'descripcion_breve': f'{titulo}, de Sophie Lewis. Edición de Bellaterra Edicions en castellano, en tapa blanda.'}


def _libro_vacio():  # isbn-9781329655430, misma carga: la fuente trajo «A», de «a»
    return {'id': 'isbn-9781329655430', 'isbn13': '9781329655430', 'titulo': 'A', 'autores': ['a'],
            'descripcion_breve': 'A, de a. Edición de Lulu Press en castellano, en tapa blanda. Consta de 102 páginas.'}


class ClasificacionDelContrato(unittest.TestCase):
    def test_todo_contrato_esta_clasificado(self):
        sin_decidir = [c for c in _puerta().DATA_CONTRACTS if c not in origen.CONTRATOS]
        self.assertEqual(sin_decidir, [], 'contrato nuevo sin decidir si es reparable en origen: añádelo a '
                                         'reparar_en_origen.CONTRATOS (regla que lo repara, o None)')

    def test_no_hay_clasificaciones_huerfanas(self):
        huerfanas = [c for c in origen.CONTRATOS if c not in _puerta().DATA_CONTRACTS]
        self.assertEqual(huerfanas, [], 'contrato clasificado que ya no está en la puerta')

    def test_toda_regla_reparable_tiene_reparador(self):
        for contrato, regla in {**origen.CONTRATOS, **origen.FAMILIAS, **origen.FAMILIAS_ESPECIFICAS}.items():
            if regla is None:
                continue
            self.assertTrue(regla in origen.REGLAS or regla in origen.REGLAS_DE_LOTE, contrato)
            if regla in origen.REGLAS:
                self.assertIsNotNone(origen.REGLAS[regla].repara, f'{contrato}: regla reparable sin reparador')

    def test_toda_regla_sin_reparador_dice_por_que(self):
        for regla in origen.REGLAS.values():
            if regla.repara is None:
                self.assertTrue(regla.motivo_sin_reparar, regla.id)

    def test_las_familias_de_la_puerta_estan_clasificadas(self):
        for familia in _puerta().DATA_FAMILIES:
            self.assertIn(familia, origen.FAMILIAS)


    def test_contratos_sueltos_de_familia_existen_y_las_reglas_de_lote_dicen_donde_estan(self):
        for contrato in origen.FAMILIAS_ESPECIFICAS:
            self.assertTrue((ROOT / 'tests' / f'{contrato}.py').is_file(), contrato)
        for regla, donde in origen.REGLAS_DE_LOTE.items():
            self.assertTrue((ROOT / donde.split(':')[0]).is_file(), regla)


def _libro_ebook_99():  # isbn-9791370093549: oferta real del Kindle, de 4,33 € a 0,99 €
    return {'id': 'isbn-9791370093549', 'estado': 'publicado', 'precios_amazon_revision': '2026-12-12',
            'formatos_compra': [
                {'fecha_verificacion': '2026-12-12', 'formato': 'tapa-dura', 'precio_centimos': 1515, 'precio_referencia_centimos': 1595},
                {'fecha_verificacion': '2026-12-12', 'formato': 'ebook', 'precio_centimos': 99, 'precio_referencia_centimos': 433},
                {'fecha_verificacion': '2026-12-12', 'formato': 'audiolibro', 'precio_centimos': 503}]}


# Cuarentenas reales de las cargas 09–14/12/2026 (PR automation/reading-catalogue-*): firmas distintas, mismo primer autor.
_TITULOS_REALES = [  # (autores, título) tal como estaban en la cuarentena
    (['Ubaldo Cuesta', 'Almudena Barrientos-Báez', 'Victoria CUESTA DIAZ'],
     'Neurocomunicación y neuromarketing: nuevos escenarios y tendencias.: 3 (Comunicación, Neurocomunicación y Salud)'),
    (['Ubaldo Cuesta', 'Almudena Barrientos-Báez'],
     'Neurocomunicación y neuromarketing: nuevos desarrollos y avances en el siglo XXI: 5 (Comunicación, Neurocomunicación y Salud)'),
    (['Francisco Alejo Fernández', 'Alberto del Campo Tejedor', 'Josefina Prado Aragonés', 'Mª del Valle Ojeda Calvo', 'Mª Jesús Bajo Martínez'],
     'Cuerpo de Profesores de Enseñanza Secundaria. Lengua Castellana y Literatura. Temario. Volumen 2. MASTER-D'),
    (['Francisco Alejo Fernández', 'Alberto del Campo Tejedor', 'Josefina Prado Aragones', 'Mª del Valle Ojeda Calvo', 'Mª Jesús Bajo Martínez'],
     'Cuerpo de Profesores de Enseñanza Secundaria. Lengua Castellana y Literatura. Temario. Volumen 3'),
    (['Francisco Alejo Fernández', 'José Manuel Camacho Delgado', 'Alberto del Campo Tejedor', 'Victoria Estevez Mejias', 'José Jurado Morales',
      'Catalina Quesada Gómez', 'Mª del Valle Ojeda Calvo', 'Mª Jesús Bajo Martínez'],
     'Cuerpo de Profesores de Enseñanza Secundaria. Lengua Castellana y Literatura. Temario Volumen 4'),
    (['Agurtzane Paz Moro', 'Igor Santos Salazar', 'Lucía Lahoz Gutiérrez', 'Emiliana Ramos', 'Consuelo Villacorta Macho', 'Ana Galdós Monfort', 'José Ramón Díaz de Durana'],
     '«Libros de Cámara del Concejo». Actas Municipales de Vitoria (1481-1482): 19 (Inéditos de Historia)'),
]


def _libros_titulo_repetido():
    return [{'id': f'isbn-97800000000{i}', 'estado': 'publicado', 'titulo': titulo, 'autores': autores}
            for i, (autores, titulo) in enumerate(_TITULOS_REALES)]


class CasosRealesDeCuarentena(unittest.TestCase):
    """Cada causa de las cuarentenas de las últimas 10+ cargas (scripts/cuarentenas_historicas.py) es un caso aquí."""

    def test_un_kindle_a_99_centimos_conserva_su_precio(self):
        # Hasta el 02/01/2027 el contrato pedía 1 € de mínimo y la entrada admitía 0,50 € en digital: la oferta real
        # (0,99 € con referencia de 4,33 €) se borraba en cada carga.
        libro = _libro_ebook_99()
        self.assertIsNone(origen.detecta_precios(libro, date(2026, 12, 14)))
        self.assertIsNone(origen.reparar([libro]).get('precios'))
        ebook = next(o for o in libro['formatos_compra'] if o['formato'] == 'ebook')
        self.assertEqual((ebook['precio_centimos'], ebook['precio_referencia_centimos']), (99, 433))

    def test_el_minimo_depende_del_formato(self):
        def libro(formato, precio):
            return {'id': 'x', 'precios_amazon_revision': '2026-12-13',
                    'formatos_compra': [{'formato': formato, 'fecha_verificacion': '2026-12-13', 'precio_centimos': precio}]}
        # 0,99 € de audiolibro es el alta en Audible; en papel, una lectura rota.
        for formato, precio in (('ebook', 49), ('audiolibro', 99), ('tapa-blanda', 99), ('bolsillo', 99), ('tapa-dura', 99)):
            with self.subTest(formato=formato):
                malo = libro(formato, precio)
                self.assertIn('precio sospechoso', origen.detecta_precios(malo, date(2026, 12, 15)))
                self.assertEqual(origen.reparar([malo]).get('precios'), 1)
                self.assertNotIn('precio_centimos', malo['formatos_compra'][0])
        for formato, precio in (('ebook', 50), ('audiolibro', 100), ('tapa-blanda', 100)):
            self.assertIsNone(origen.detecta_precios(libro(formato, precio), date(2026, 12, 15)), (formato, precio))

    def test_precio_de_vendedor_externo_se_retira_y_un_libro_caro_de_verdad_no(self):
        # 15/12/2026: «Culpa la tienes tú» a 531,00 € y «Magritte» (tapa blanda) a 1000,00 € en la ficha; los 700 € de
        # un fotolibro en tapa dura son reales.
        def libro(formato, precio):
            return {'id': 'x', 'precios_amazon_revision': '2026-12-13',
                    'formatos_compra': [{'formato': formato, 'fecha_verificacion': '2026-12-13', 'precio_centimos': precio,
                                         'precio_referencia_centimos': precio + 100}]}
        for formato, precio in (('tapa-blanda', 53100), ('tapa-blanda', 100000), ('ebook', 60000), ('tapa-dura', 120000)):
            malo = libro(formato, precio)
            self.assertIn('precio sospechoso', origen.detecta_precios(malo, date(2026, 12, 15)), (formato, precio))
            self.assertEqual(origen.reparar([malo]).get('precios'), 1)
            self.assertNotIn('precio_centimos', malo['formatos_compra'][0])
            self.assertNotIn('precio_referencia_centimos', malo['formatos_compra'][0])
            self.assertIsNone(origen.detecta_precios(malo))
        for formato, precio in (('tapa-blanda', 49499), ('tapa-dura', 70000), ('ebook', 24898)):
            bueno = libro(formato, precio)
            copia = json.loads(json.dumps(bueno))
            self.assertIsNone(origen.detecta_precios(bueno, date(2026, 12, 15)), (formato, precio))
            self.assertEqual(origen.reparar([bueno]), {})
            self.assertEqual(bueno, copia)

    def test_fechas_de_precio_se_acotan_y_un_precio_no_entero_se_retira(self):
        libro = {'id': 'x', 'precios_amazon_revision': '2099-01-01',
                 'formatos_compra': [{'formato': 'ebook', 'fecha_verificacion': '2099-02-01', 'precio_centimos': '5,99'},
                                     {'formato': 'tapa-blanda', 'fecha_verificacion': '2099-02-01', 'precio_centimos': 1200}]}
        self.assertEqual(origen.reparar([libro]), {'precios': 1})
        self.assertIsNone(origen.detecta_precios(libro))
        self.assertLessEqual(libro['precios_amazon_revision'], date.today().isoformat())
        self.assertNotIn('precio_centimos', libro['formatos_compra'][0])
        self.assertEqual(libro['formatos_compra'][1]['precio_centimos'], 1200)

    def test_espacio_antes_de_dos_puntos_se_repara_con_el_mismo_detector_del_contrato(self):
        libro = {'id': 'x', 'titulo': 'A bordo de sí misma :los relatos', 'descripcion_breve': 'A bordo de sí misma :los relatos, de Ana. Edición.'}
        self.assertTrue(origen.detecta_dos_puntos(libro))
        origen.reparar([libro])  # (normalizar ya lo pega; la regla garantiza el mismo detector que el contrato)
        self.assertEqual(libro['titulo'], 'A bordo de sí misma: los relatos')
        self.assertTrue(libro['descripcion_breve'].startswith(libro['titulo']))
        self.assertIsNone(origen.detecta_dos_puntos(libro))

    def test_precio_limpio_no_se_toca(self):
        libro = {'id': 'x', 'precios_amazon_revision': '2026-12-12',
                 'formatos_compra': [{'formato': 'ebook', 'fecha_verificacion': '2026-12-12', 'precio_centimos': 100}]}
        copia = json.loads(json.dumps(libro))
        self.assertEqual(origen.reparar([libro]), {})
        self.assertEqual(libro, copia)

    def test_titulos_repetidos_de_las_cuarentenas_reales_ya_no_se_repiten(self):
        libros = _libros_titulo_repetido()
        # Con el generador de antes (hermanos solo de la misma firma exacta) chocaban; con el de ahora no.
        antes = origen.titulos_repetidos({b['id']: build_catalogo.book_title(b, [x for x in libros if x['autores'] == b['autores']]) for b in libros})
        self.assertTrue(antes, 'el caso real ya no reproduce el fallo original: revisa el fixture')
        titulos = origen.titulos_de(libros, build_catalogo.book_title)
        self.assertEqual(origen.titulos_repetidos(titulos), {})
        for b in libros:
            self.assertLessEqual(len(titulos[b['id']]), 75)
            self.assertTrue(build_catalogo.author_in_title(b, titulos[b['id']]), titulos[b['id']])


class CasosReales(unittest.TestCase):
    def test_titulo_gritado_de_la_carga_49194337627_se_repara_y_el_contrato_ya_no_lo_marca(self):
        libro = _libro_gritado()
        self.assertTrue(grita_al_inicio(libro['titulo']))  # el contrato lo rechazaba…
        self.assertEqual(origen.reparar([libro]).get('gritos'), 1)  # …y ahora se repara al entrar
        self.assertFalse(SHOUT_INICIO.match(libro['titulo']))
        self.assertFalse(SHOUT_INICIO.match(libro['descripcion_breve']))
        self.assertTrue(libro['descripcion_breve'].startswith(libro['titulo']))
        self.assertEqual(libro['titulo'][:30], 'Feminismos enemigos: TERFs, po')
        self.assertEqual(origen.sin_reparar(libro), [])

    def test_titulo_vacio_se_recupera_de_la_ficha_previa_o_de_otra_fuente(self):
        previo = {'isbn13': '9781329655430', 'titulo': 'Aire', 'autores': ['Ana Pérez']}
        libro = _libro_vacio()
        origen.reparar([libro], previos={'9781329655430': previo})
        self.assertEqual((libro['titulo'], libro['autores']), ('Aire', ['Ana Pérez']))
        self.assertTrue(libro['descripcion_breve'].startswith('Aire, de Ana Pérez. Edición de Lulu Press'))
        self.assertEqual(origen.sin_reparar(libro), [])
        otro = _libro_vacio()
        origen.reparar([otro], recuperadores=[lambda b: {'titulo': 'Mar', 'autores': ['Luis Gil']}])
        self.assertEqual(otro['titulo'], 'Mar')

    def test_la_cuarentena_pasa_la_fuente_por_isbn_al_reparador(self):
        """16/12: isbn-9781329655430 («A», autor «a») volvía a cuarentena cada noche porque repair_normalizar no pasaba
        ningún recuperador a reparar(): la fuente por ISBN existía pero nadie la usaba."""
        llamadas = []

        def fuente(book):
            llamadas.append(book['isbn13'])
            return {'titulo': 'Aire de otoño', 'autores': ['Ana Pérez']}
        libro = _libro_vacio()
        anterior = reading_quarantine.RECUPERADORES
        reading_quarantine.RECUPERADORES = (fuente,)
        try:
            reading_quarantine.repair_normalizar([libro], ROOT, '2026-12-16')
        finally:
            reading_quarantine.RECUPERADORES = anterior
        self.assertEqual(llamadas, ['9781329655430'])
        self.assertEqual((libro['titulo'], libro['autores']), ('Aire de otoño', ['Ana Pérez']))
        self.assertEqual(origen.sin_reparar(libro), [])

    def test_titulo_vacio_sin_fuente_sigue_a_cuarentena_y_la_fuente_caida_no_tumba(self):
        def caida(book):
            raise OSError('sin red')
        libro = _libro_vacio()
        self.assertEqual(origen.reparar([libro], recuperadores=[caida]), {})
        self.assertEqual([r for r, _ in origen.sin_reparar(libro)], ['titulo_vacio'])

    def test_lecciones_de_datos_gritos_titulos(self):
        lecciones = json.loads((ROOT / 'config/lecciones/gritos-titulos.json').read_text(encoding='utf-8'))
        lecciones = [lecciones]
        leccion = next(l for l in lecciones if l['id'] == 'gritos-titulos')
        self.assertIn('tests/test_reparar_en_origen.py', leccion['control'])
        for crudo in ('dERMATOLOGÍA GENERAL BÁSICA', 'DERMATOLOGÍA GENERAL BÁSICA', 'hISTORIA DE LA FILOSOFÍA'):
            libro = {'titulo': crudo, 'descripcion_breve': f'{crudo}, de Juan Ferrando Barberá. Edición de Grupo Aula Médica.'}
            origen.reparar([libro])
            self.assertEqual(origen.sin_reparar(libro), [], crudo)
            self.assertFalse(SHOUT_INICIO.match(libro['descripcion_breve']), crudo)

    def test_ningun_titulo_sale_gritando_sea_cual_sea_la_entrada(self):
        fichas = ('FILOSOFÍA&CO', 'L\'ESPRIT', 'ESPECIAL', 'FOUCAULT:', '2024', 'Y', 'GRAN', 'NOVELA', 'TERFs,', 'dERMATOLOGÍA')
        colas = ('', 'policías y jefas', '(Serie General)')
        for n in (3, 4):
            for combo in itertools.permutations(fichas, n):
                for cola in colas:
                    titulo = tidy_title((' '.join(combo) + ' ' + cola).strip())
                    self.assertFalse(SHOUT_INICIO.match(titulo + ' x'), titulo)

    def test_idempotente_y_un_libro_limpio_sale_igual(self):
        libro = {'id': 'x', 'titulo': 'Cien años de soledad', 'autores': ['Gabriel García Márquez'],
                 'descripcion_breve': 'Cien años de soledad, de Gabriel García Márquez. Edición en castellano.'}
        copia = json.loads(json.dumps(libro))
        self.assertEqual(origen.reparar([libro]), {})
        self.assertEqual(libro, copia)
        gritado = _libro_gritado()
        origen.reparar([gritado])
        despues = json.loads(json.dumps(gritado))
        self.assertEqual(origen.reparar([gritado]), {})
        self.assertEqual(gritado, despues)

    def test_titulo_legible(self):
        for malo in (None, '', ' ', 'A', '.', '-'):
            self.assertFalse(titulo_legible(malo), malo)
        self.assertTrue(titulo_legible('It'))
        self.assertTrue(titulo_legible('76'))


def _libro_fecha(fecha, anio, texto):
    return {'id': 'isbn-9788416534128', 'isbn13': '9788416534128', 'titulo': 'Drenaje biliar percutaneo', 'autores': ['a'],
            'fecha_publicacion': fecha, 'anio_publicacion': anio, 'fuente_publicacion_url': 'https://x.es/',
            'descripcion_breve': f'Drenaje biliar, de a. Consta de 49 páginas. La editorial la incluye en ciencia. {texto}'}


class FechaImposible(unittest.TestCase):
    """15/12/2026: 15 libros con fecha ≥ 2028 (2105-07-17 Diego Marín, 2107-12-15 ICM, 2030-01-01 Jonglez, 2028-01-01
    de relleno de Grijalbo…) y la frase «Publicación editorial: …» repetida en la descripción."""
    HOY = date(2026, 12, 15)

    def test_umbral_un_ano_por_delante(self):
        limite = '2027-12-15'
        self.assertIsNone(origen.fecha_publicacion_imposible({'fecha_publicacion': limite}, self.HOY))
        self.assertIsNone(origen.fecha_publicacion_imposible({'fecha_publicacion': '2027-11-16', 'anio_publicacion': 2027}, self.HOY))
        for malo in ({'fecha_publicacion': '2027-12-16'}, {'fecha_publicacion': '2105-07-17'}, {'fecha_publicacion_parcial': '2028-01'},
                     {'anio_publicacion': 2028}):
            self.assertTrue(origen.fecha_publicacion_imposible(malo, self.HOY), malo)

    def test_fecha_imposible_se_retira_con_su_frase_y_el_contrato_ya_no_la_marca(self):
        for fecha, texto in (('2105-07-17', 'Publicación editorial: 2105-07-17.'), ('2028-11-23', 'Publicación editorial: 23 de noviembre de 2028.')):
            libro = _libro_fecha(fecha, int(fecha[:4]), texto)
            self.assertTrue(origen.detecta_fecha_imposible(libro))
            self.assertEqual(origen.reparar([libro]).get('fecha_imposible'), 1)
            for clave in ('fecha_publicacion', 'anio_publicacion', 'fecha_publicacion_parcial'):
                self.assertNotIn(clave, libro)
            self.assertNotIn('Publicación editorial', libro['descripcion_breve'])
            self.assertTrue(libro['descripcion_breve'].endswith('en ciencia.'), libro['descripcion_breve'])
            self.assertIsNone(origen.detecta_fecha_imposible(libro))
            self.assertEqual(origen.reparar([libro]), {})  # idempotente

    def test_la_ficha_previa_con_fecha_posible_se_restaura_y_una_fecha_posible_no_se_toca(self):
        libro = _libro_fecha('2105-07-17', 2105, 'Publicación editorial: 2105-07-17.')
        previo = {'fecha_publicacion': '2026-03-01', 'anio_publicacion': 2026}
        origen.reparar([libro], previos={libro['isbn13']: previo})
        self.assertEqual((libro['fecha_publicacion'], libro['anio_publicacion']), ('2026-03-01', 2026))
        bueno = _libro_fecha('2027-07-08', 2027, 'Publicación editorial: 2027-07-08.')
        copia = json.loads(json.dumps(bueno))
        self.assertEqual(origen.reparar([bueno]), {})
        self.assertEqual(bueno, copia)


class BasuraDeLaFuente(unittest.TestCase):
    """15/12/2026, lector real: «Sin Prestar Atención: null» (h1 y <title>), «Seguros de responsabilidad Civil:
    #¡REF! (Estudios…)» y autoras «Bach NULL» / «María del Rosario Acosta López NULL»."""
    CASOS = (
        ({'titulo': 'Sin Prestar Atención: null', 'autores': ['Rick Arellano'],
          'descripcion_breve': 'Sin Prestar Atención: null, de Rick Arellano. Edición de X.'},
         'Sin Prestar Atención', ['Rick Arellano'], 'Sin Prestar Atención, de Rick Arellano. Edición de X.'),
        ({'titulo': 'Seguros de responsabilidad Civil: #¡REF! (Estudios y Comentario)', 'autores': ['Abel B. Veiga Copo'],
          'descripcion_breve': 'Seguros de responsabilidad Civil: #¡REF! (Estudios y Comentario), de Abel B. Veiga Copo. Edición de X.'},
         'Seguros de responsabilidad Civil (Estudios y Comentario)', ['Abel B. Veiga Copo'],
         'Seguros de responsabilidad Civil (Estudios y Comentario), de Abel B. Veiga Copo. Edición de X.'),
        ({'titulo': 'Cerrar sesión (La otra h)', 'autores': ['Bach NULL'],
          'descripcion_breve': 'Cerrar sesión (La otra h), de Bach NULL. Edición de La Otra H.'},
         'Cerrar sesión (La otra h)', ['Bach'], 'Cerrar sesión (La otra h), de Bach. Edición de La Otra H.'),
    )

    def test_una_edicion_nueva_o_un_titulo_con_isbn_en_medio_no_se_tocan(self):
        for titulo in ('Poemas (Nueva edición)', 'La carta 9788490660690 del tiempo'):
            libro = {'titulo': titulo, 'autores': ['Ana Pérez'], 'descripcion_breve': f'{titulo}, de Ana Pérez. Edición de X.'}
            self.assertIsNone(origen.REGLAS['etiqueta_de_tienda'].detecta(libro), titulo)

    def test_se_quita_la_basura_con_el_mismo_detector_del_contrato(self):
        for libro, titulo, autores, breve in self.CASOS:
            self.assertTrue(origen.detecta_basura_fuente(libro), libro['titulo'])
            self.assertEqual(origen.reparar([libro]).get('basura_fuente'), 1)
            self.assertEqual((libro['titulo'], libro['autores'], libro['descripcion_breve']), (titulo, autores, breve))
            self.assertIsNone(origen.detecta_basura_fuente(libro))
            self.assertNotIn('basura_fuente', origen.reparar([libro]))  # idempotente

    def test_lo_que_parece_basura_pero_es_del_libro_no_se_toca(self):
        for titulo, autor in (('Nulo y vacío: la nada', 'Dr. Null'), ('El número null en medio', 'Ana Pérez')):
            libro = {'titulo': titulo, 'autores': [autor], 'descripcion_breve': f'{titulo}, de {autor}. Edición de X.'}
            copia = json.loads(json.dumps(libro))
            self.assertIsNone(origen.detecta_basura_fuente(libro), titulo)
            origen.reparar([libro])
            self.assertEqual(libro, copia)

    def test_nunca_deja_un_titulo_en_blanco(self):
        self.assertEqual(origen.sin_basura_de_fuente('#REF!'), '#REF!')


class SinopsisRepetidaEntreAutores(unittest.TestCase):
    """Regla de lote (16/12/2026): la fuente sirvió la sinopsis de otra obra bajo el ISBN de un libro."""
    HIRAYASUMI = ('Hiroto es un hombre de unos treinta años y Natsumi, estudiante de Bellas Artes, es su prima. La vida en la casa '
                  'unifamiliar entra en un invierno de decisiones. Hiroto anuncia que antes de que termine el año encontrará aquello '
                  'que realmente quiere hacer. Sin embargo, llega noviembre y sigue sin dar ningún paso. Décimo tomo en el que, '
                  'mientras luchan contra el frío del invierno, cada uno va encontrando su respuesta. SEINEN')
    PERSONA = ('Los Ladrones fantasma de corazones son una banda envuelta en misterio que se dedica a despertar a los adultos malvados '
               'y que llama la atención de toda la capital. ¿Quiénes serán en realidad?... Pues alumnos de instituto normales y '
               'corrientes que van acompañados por un gato negro, ni más ni menos! El líder de los Ladrones fantasma, Ren Amamiya, '
               'recurre al detective de instituto Goro Akechi y forman una alianza para esclarecer la verdad tras el caso.')
    PROPIA = ('Una novela larga y distinta sobre un faro, su guardián y la tormenta que lo cambia todo para siempre. ' * 3).strip()

    @staticmethod
    def libro(isbn, titulo, autores, texto, fuente, estado='publicado'):
        return {'id': f'isbn-{isbn}', 'isbn13': isbn, 'estado': estado, 'titulo': titulo, 'autores': autores,
                'sinopsis_completa': texto, 'sinopsis_breve': texto if len(texto) <= 130 else texto[:130] + '…', 'sinopsis_tipo': 'extracto_editorial',
                'sinopsis_fuente_url': f'https://www.todostuslibros.com/libros/{fuente}_979-13-88495-38-0'}

    def lote_real(self):
        return [self.libro('9791388495380', 'La nobleza de las flores, vol. 21', ['Saka Mikami'], self.HIRAYASUMI, 'hirayasumi-vol-10'),
                self.libro('9791388495304', 'Hirayasumi, vol.10', ['Keigo Shinzo'], self.HIRAYASUMI, 'hirayasumi-vol-10'),
                self.libro('9791387593391', 'Old knight, new post: la nueva espada de la reina vol.01',
                           ['Akemi Mikoto', 'Han2go Hisago', 'AMAZAKE-NO'], self.PERSONA, 'old-knight-new-post-la-nueva-espada-de-la-reina-vol-01'),
                self.libro('9791387593414', 'Persona 5 - mementos mission. vol.02', ['Atlus Rokuro Saito'], self.PERSONA,
                           'persona-5-mementos-mission-02')]

    def test_el_detector_acusa_al_que_no_es_dueno_y_a_ambos_si_no_hay_dueno_demostrable(self):
        acusados = origen.sinopsis_repetida_entre_autores(self.lote_real())
        # Hirayasumi firma su sinopsis (su URL nombra el título): se acusa solo a «La nobleza de las flores».
        self.assertNotIn('isbn-9791388495304', acusados)
        self.assertIn('isbn-9791388495380', acusados)
        self.assertIn('isbn-9791388495304', acusados['isbn-9791388495380'])
        # Old knight y Persona 5 llevan una URL coherente con su título: ningún dueño demostrable, van las dos.
        self.assertEqual({'isbn-9791387593391', 'isbn-9791387593414'} & set(acusados), {'isbn-9791387593391', 'isbn-9791387593414'})

    def test_el_reparador_retira_los_cuatro_campos_de_los_acusados_y_deja_el_resto_del_lote(self):
        libros = self.lote_real() + [self.libro('9780000000001', 'El faro', ['Ana Faro'], self.PROPIA, 'el-faro')]
        propio = json.loads(json.dumps(libros[1]))
        cuenta = origen.reparar(libros)
        self.assertEqual(cuenta.get('sinopsis_repetida'), 3)
        for i in (0, 2, 3):
            self.assertFalse(set(origen.CAMPOS_DE_SINOPSIS) & set(libros[i]), libros[i]['id'])
            self.assertEqual(libros[i]['estado'], 'publicado')  # nunca tumba el lote ni al libro: sale sin sinopsis
        self.assertEqual(libros[1], propio)  # el dueño conserva su texto
        self.assertIn('sinopsis_completa', libros[4])
        self.assertEqual(origen.sinopsis_repetida_entre_autores(libros), {})  # el contrato ya no acusa a nadie
        self.assertEqual(origen.reparar(libros).get('sinopsis_repetida'), None)  # idempotente

    def test_lo_legitimo_no_se_toca(self):
        mismo_autor = [self.libro('9780000000010', 'El faro 1', ['Ana Faro'], self.PROPIA, 'el-faro-1'),
                       self.libro('9780000000027', 'El faro 2', ['Ana Faro'], self.PROPIA, 'el-faro-1')]   # edición o serie
        firmas_con_variantes = [self.libro('9780000000034', 'Fuego', ['Nekokurage Hyuganatsu'], self.PROPIA, 'fuego'),
                                self.libro('9780000000041', 'Fuego 2', ['Hyuganatsu'], self.PROPIA, 'fuego-2')]
        corta = [self.libro('9780000000058', 'A', ['Uno Dos'], 'Novela breve.', 'a'),
                 self.libro('9780000000065', 'B', ['Tres Cuatro'], 'Novela breve.', 'b')]   # rótulo corto: no prueba nada
        borrador = [self.libro('9780000000072', 'C', ['Uno Dos'], self.PROPIA, 'c'),
                    self.libro('9780000000089', 'D', ['Tres Cuatro'], self.PROPIA, 'd', estado='borrador')]
        for lote in (mismo_autor, firmas_con_variantes, corta, borrador):
            copia = json.loads(json.dumps(lote))
            self.assertEqual(origen.sinopsis_repetida_entre_autores(lote), {})
            self.assertEqual(origen.reparar(lote).get('sinopsis_repetida'), None)
            self.assertEqual(lote, copia)


class Aprendizaje(unittest.TestCase):
    def test_lo_que_ninguna_regla_explica_queda_como_regla_nueva(self):
        raro = {'id': 'isbn-1', 'titulo': 'Un título normal', 'autores': ['Ana Pérez']}
        apartado = {'libro': raro, 'causa': 'contrato de datos test_regla_inventada: AssertionError', 'motivo': 'isbn-1: algo raro'}
        irreparable = {'libro': _libro_vacio(), 'causa': 'contrato de datos test_published_commercial_cards_have_real_copy', 'motivo': 'x'}
        with tempfile.TemporaryDirectory() as tmp:
            salida = origen.registrar_reglas_nuevas(tmp, [apartado, irreparable], '2026-12-14')
            self.assertEqual([e['regla'] for e in salida], ['test_regla_inventada'])  # la irreparable ya tiene regla
            self.assertIn('regla nueva por reparar', origen.informe_reglas_nuevas(tmp))
            guardado = json.loads((Path(tmp) / origen.REGISTRO).read_text(encoding='utf-8'))
            self.assertEqual(guardado['reglas'][0]['desde'], '2026-12-14')
            origen.registrar_reglas_nuevas(tmp, [apartado], '2026-12-20')  # sigue: conserva «desde»
            self.assertEqual(json.loads((Path(tmp) / origen.REGISTRO).read_text(encoding='utf-8'))['reglas'][0]['desde'], '2026-12-14')
            origen.registrar_reglas_nuevas(tmp, [], '2026-12-21')  # ya no se aparta: sale del registro
            self.assertEqual(origen.informe_reglas_nuevas(tmp), '')




class PaginasDeEstuche(unittest.TestCase):
    """25/12/2026: 28 fichas publicadas decían «Consta de 1 página» (tarots, estuches, bolsas, packs)."""

    @staticmethod
    def libro(paginas):
        return {'id': 'isbn-9788445000000', 'isbn13': '9788445000000', 'titulo': 'Tarot X', 'autores': ['a'], 'numero_paginas': paginas,
                'descripcion_breve': f'Tarot X, de a. Edición de Minotauro en castellano. Consta de {paginas} página. Publicación editorial: 2026-01-01.'}

    def test_una_o_dos_paginas_se_retiran_con_la_frase_que_las_repite(self):
        for paginas in (1, 2):
            libro = self.libro(paginas)
            self.assertTrue(origen.REGLAS['paginas_de_estuche'].detecta(libro))
            self.assertEqual(origen.reparar_uno_a_uno([libro]).get('paginas_de_estuche'), 1)
            self.assertNotIn('numero_paginas', libro)
            self.assertNotIn('Consta de', libro['descripcion_breve'])
            self.assertIn('Publicación editorial', libro['descripcion_breve'])
            self.assertNotIn('paginas_de_estuche', origen.reparar_uno_a_uno([libro]))
            self.assertEqual(origen.reparar([self.libro(paginas)]), {})

    def test_un_libro_de_tela_de_tres_paginas_o_uno_normal_no_se_tocan(self):
        for paginas in (3, 320, None):
            libro = self.libro(paginas)
            copia = json.loads(json.dumps(libro))
            self.assertIsNone(origen.REGLAS['paginas_de_estuche'].detecta(libro))
            origen.reparar([libro])
            self.assertEqual(libro, copia)


class EtiquetaDeTienda(unittest.TestCase):
    """25/12/2026: 72 fichas publicadas con «(Nuevo pvp)», «(Nuevo isbn)» o « - ISBN» en el título."""
    CASOS = (
        ({'titulo': 'Death note historias cortas (Nuevo pvp): 1', 'autores': ['Tsugumi Ohba'],
          'descripcion_breve': 'Death note historias cortas (Nuevo pvp): 1, de Tsugumi Ohba. Edición de Norma.'},
         'Death note historias cortas: 1', ['Tsugumi Ohba'], 'Death note historias cortas: 1, de Tsugumi Ohba. Edición de Norma.'),
        ({'titulo': 'Gachiakuta 12 (Nuevo isbn)', 'autores': ['Kei Urana'],
          'descripcion_breve': 'Gachiakuta 12 (Nuevo isbn), de Kei Urana. Edición de Norma.'},
         'Gachiakuta 12', ['Kei Urana'], 'Gachiakuta 12, de Kei Urana. Edición de Norma.'),
        ({'titulo': 'Gödel, Escher, Bach: Un eterno y grácil bucle (Divulgación) - 9788490660690', 'autores': ['Douglas R. Hofstadter'],
          'descripcion_breve': 'Gödel, Escher, Bach: Un eterno y grácil bucle (Divulgación) - 9788490660690, de Douglas R. Hofstadter. Edición de Tusquets.'},
         'Gödel, Escher, Bach: Un eterno y grácil bucle (Divulgación)', ['Douglas R. Hofstadter'],
         'Gödel, Escher, Bach: Un eterno y grácil bucle (Divulgación), de Douglas R. Hofstadter. Edición de Tusquets.'),
    )

    def test_se_quita_la_etiqueta_y_la_descripcion_que_la_repite(self):
        for libro, titulo, autores, breve in self.CASOS:
            self.assertTrue(origen.REGLAS['etiqueta_de_tienda'].detecta(libro), libro['titulo'])
            self.assertEqual(origen.reparar([libro]).get('etiqueta_de_tienda'), 1)
            self.assertEqual((libro['titulo'], libro['descripcion_breve']), (titulo, breve))
            self.assertNotIn('etiqueta_de_tienda', origen.reparar([libro]))



class UnaReglaQueFalla(unittest.TestCase):
    """Una ficha que una regla no sabe leer no para el lote ni se queda a medias: las demás siguen."""

    def test_la_regla_se_salta_y_el_resto_del_lote_se_repara(self):
        def rompe(libro, _ctx):
            libro['titulo'] = 'A medias'
            raise TypeError('tipo inesperado')
        mala, buena = {'id': 'isbn-9788466355513', 'titulo': 'Malo'}, {'id': 'isbn-9788433966742', 'titulo': 'Bueno'}
        reglas = {'rota': origen.Regla('rota', lambda b: b['titulo'] == 'Malo', rompe),
                  'sana': origen.Regla('sana', lambda b: 'visto' not in b, lambda b, _ctx: b.update(visto=1) or 1),
                  'ciega': origen.Regla('ciega', lambda b: b['no_existe'], None)}
        with mock.patch.object(origen, 'REGLAS', reglas):
            self.assertEqual(origen.reparar_uno_a_uno([mala, buena]), {'sana': 2})
            self.assertEqual(origen.sin_reparar(mala), [('rota', True)])
        self.assertEqual(mala['titulo'], 'Malo')


if __name__ == '__main__':
    unittest.main()
