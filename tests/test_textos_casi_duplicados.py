"""Detector de textos casi duplicados e intercambiables entre fichas. Solo textos sintéticos, sin red.

Contrato (plan D4, tarea 4): dos fichas con la misma plantilla y otros nombres son casi duplicadas una vez
anonimizadas; dos textos con hechos distintos no lo son. La puerta de la publicación solo avisa.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import textos_casi_duplicados as t  # noqa: E402

BASE = 'Una joven aprendiz de cartografa descubre un mapa antiguo que senala una isla que nadie ha visitado jamas'

PLANTILLA = ('En tapa blanda, {titulo} se lee con calma en {paginas} páginas y admite notas al margen junto a los '
             'pasajes de {autor} que se quieran retomar. En Kindle se lleva en el móvil para volver a una página '
             'concreta sin cargar el ejemplar de {editorial}.')
LIBRO_A = {'titulo': 'El faro de Brumaria', 'autores': ['Lucía Ferrándiz Olmo'], 'editorial': 'Ediciones Vela'}
LIBRO_B = {'titulo': 'Cuentos del páramo: Antología', 'autores': ['Tomás Iriarte Sanz'], 'editorial': 'Sello Nube'}
TEXTO_A = PLANTILLA.format(titulo='El faro de Brumaria', paginas=312, autor='Lucía Ferrándiz Olmo',
                           editorial='Ediciones Vela')
TEXTO_B = PLANTILLA.format(titulo='Cuentos del páramo', paginas=96, autor='Iriarte', editorial='Sello Nube')
HECHOS_C = ('Reúne cuarenta recetas de cocina vegetal de temporada ordenadas por estaciones, con tiempos de '
            'preparación, listas de compra semanales y un apéndice sobre conservas caseras y fermentados seguros.')
HECHOS_D = ('Narra la huida de una familia de pescadores durante una tormenta que dura tres días, contada desde la '
            'hija menor, y alterna el diario del padre con cartas que nunca llegaron a enviarse.')


def anonimo(texto, libro):
    return t.anonimizar(texto, t.nombres_de(libro))


class ShinglesTests(unittest.TestCase):
    def test_ignora_signos_y_mayusculas(self):
        self.assertEqual(t.shingles('¡Hola, Mundo! Es un test.', 3), t.shingles('hola mundo es un TEST', 3))

    def test_vacio_y_corto(self):
        self.assertEqual(t.shingles('', 5), set())
        self.assertEqual(len(t.shingles('dos palabras', 5)), 1)


class ParejasTests(unittest.TestCase):
    def test_copia_exacta_es_pareja_con_jaccard_1(self):
        pares, n = t.parejas_parecidas([('a', BASE), ('b', BASE)])
        self.assertEqual(n, 2)
        self.assertEqual(pares, [('a', 'b', 1.0)])

    def test_cambio_pequeno_sigue_siendo_pareja(self):
        otro = BASE + ' en el mar'
        pares, _ = t.parejas_parecidas([('a', BASE), ('b', otro)], umbral=0.5)
        self.assertEqual([(p[0], p[1]) for p in pares], [('a', 'b')])

    def test_textos_distintos_no_son_pareja(self):
        pares, _ = t.parejas_parecidas([('a', BASE), ('b', 'Manual de jardineria urbana para balcones pequenos con poca luz solar directa')])
        self.assertEqual(pares, [])

    def test_ignora_vacios(self):
        pares, n = t.parejas_parecidas([('a', ''), ('b', None), ('c', BASE)])
        self.assertEqual((pares, n), ([], 1))

    def test_umbral_alto_descarta(self):
        pares, _ = t.parejas_parecidas([('a', BASE), ('b', BASE + ' en el mar')], umbral=0.99)
        self.assertEqual(pares, [])


class AnonimizarTests(unittest.TestCase):
    def test_misma_plantilla_con_otros_nombres_queda_igual(self):
        self.assertEqual(anonimo(TEXTO_A, LIBRO_A), anonimo(TEXTO_B, LIBRO_B))

    def test_sin_anonimizar_la_plantilla_no_parece_copia(self):
        """Por eso se anonimiza: el Jaccard literal no ve la plantilla repetida."""
        self.assertLess(t.jaccard(t.shingles(TEXTO_A, 5), t.shingles(TEXTO_B, 5)), 0.6)

    def test_quita_titulo_autor_editorial_cifras_y_nombres(self):
        a = anonimo(TEXTO_A, LIBRO_A)
        for propio in ('faro', 'brumaria', 'lucia', 'ferrandiz', 'vela', '312', 'kindle'):
            self.assertNotIn(propio, a.split())
        self.assertIn(t.MARCA, a.split())
        self.assertIn(t.CIFRA, a.split())

    def test_nombre_sin_catalogo_y_cita_se_anonimizan(self):
        a = t.anonimizar('Se compara con «La isla quieta», de Marta Ruiz, por su tono.')
        b = t.anonimizar('Se compara con «Otra cosa distinta», de Pere Vidal i Soler, por su tono.')
        self.assertEqual(a, b)

    def test_la_palabra_que_abre_frase_no_es_nombre(self):
        self.assertTrue(t.anonimizar('Encaja con lectores pacientes.').startswith('encaja con'))

    def test_nombre_como_palabra_entera(self):
        self.assertEqual(t._sustituir('Vela y velada, vela.', 'Vela', '#'), '# y velada, #.')


class FirmasTests(unittest.TestCase):
    def test_firma_estable_y_estimacion_razonable(self):
        a = t.shingles_anonimos(anonimo(TEXTO_A, LIBRO_A))
        c = t.shingles_anonimos(t.anonimizar(HECHOS_C))
        f1, f2 = t.firmas([a, c]), t.firmas([a, c])
        self.assertTrue((f1 == f2).all())
        self.assertEqual(float(t.similitud_firmas(f1[0], f1[0])), 1.0)
        self.assertLess(float(t.similitud_firmas(f1[0], f1[1])), 0.2)

    def test_iguales_son_candidatas_y_distintas_no(self):
        conj = [t.shingles_anonimos(x) for x in
                (anonimo(TEXTO_A, LIBRO_A), anonimo(TEXTO_B, LIBRO_B), t.anonimizar(HECHOS_C), t.anonimizar(HECHOS_D))]
        self.assertEqual(t.candidatas(t.firmas(conj)), {(0, 1)})


class AnalisisTests(unittest.TestCase):
    def filas(self):
        return [('isbn-a', TEXTO_A, anonimo(TEXTO_A, LIBRO_A)), ('isbn-b', TEXTO_B, anonimo(TEXTO_B, LIBRO_B)),
                ('isbn-c', HECHOS_C, t.anonimizar(HECHOS_C)), ('isbn-d', HECHOS_D, t.anonimizar(HECHOS_D))]

    def test_plantilla_repetida_es_el_par_mas_parecido(self):
        r = t.analizar_modulo(self.filas(), azar=20)
        self.assertEqual([(p['a'], p['b'], p['jaccard_anonimo']) for p in r['top']], [(0, 1, 1.0)])
        self.assertLess(r['top'][0]['jaccard_literal'], 0.6)
        self.assertEqual(r['vecino_tramos']['>=0.9'], 2)
        self.assertEqual(r['vecino_tramos']['<0.3'], 2)

    def test_muestra_sin_repetir_bloques(self):
        r = t.analizar_modulo(self.filas(), azar=0)
        muestra = t.muestra_estratificada({'modulo': r}, n=200)
        self.assertEqual([(m, i, j) for m, i, j, _e in muestra], [('modulo', 0, 1)])


class AvisoPublicacionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        (self.tmp / 'data/reading-texts').mkdir(parents=True)
        (self.tmp / 'data/reading-catalogue/libros').mkdir(parents=True)
        libros = [{'id': 'isbn-a', **LIBRO_A}, {'id': 'isbn-b', **LIBRO_B}, {'id': 'isbn-c', 'titulo': 'Huerto'},
                  {'id': 'isbn-d', 'titulo': 'Tormenta'}]
        (self.tmp / 'data/reading-catalogue/libros/00.json').write_text(json.dumps(libros), encoding='utf-8')
        for ident, texto in (('isbn-a', TEXTO_A), ('isbn-b', TEXTO_B), ('isbn-c', HECHOS_C), ('isbn-d', HECHOS_D)):
            registro = {'id': ident, 'bloques': [{'modulo': 'que_formato_elegir', 'texto': texto}]}
            (self.tmp / f'data/reading-texts/{ident}.json').write_text(json.dumps(registro), encoding='utf-8')

    def test_avisa_de_la_plantilla_y_no_de_los_hechos_distintos(self):
        salida = []
        hallados = t.aviso_publicacion(self.tmp, {'isbn-b', 'isbn-d'}, imprimir=lambda *a, **k: salida.append(a[0]))
        self.assertEqual(hallados, [('que_formato_elegir', 'isbn-b', 'isbn-a', 1.0)])
        self.assertTrue(salida[0].startswith('AVISO textos intercambiables (no bloquea)'))

    def test_sin_fichas_nuevas_no_mide_ni_avisa(self):
        self.assertEqual(t.aviso_publicacion(self.tmp, set(), imprimir=self.fail), [])

    def test_hechos_distintos_no_avisan(self):
        self.assertEqual(t.aviso_publicacion(self.tmp, {'isbn-c'}, imprimir=self.fail), [])


if __name__ == '__main__':
    unittest.main()
