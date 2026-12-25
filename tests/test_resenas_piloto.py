"""Contrato del piloto de textos de lectores (docs/resenas-seo-metodo.md): sin literales de la sinopsis, sin juicios
negativos, sin firma, sin frases comodín, similitud anonimizada bajo el umbral, y el JSON del piloto no se publica."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import resenas_piloto as rp  # noqa: E402

LIBRO = {
    'id': 'isbn-0000000000001', 'titulo': 'El faro del norte (Serie Costa 1)', 'autores': ['Ana Ruiz'],
    'editorial': 'Sello Prueba',
    'sinopsis_completa': 'Una farera solitaria descubre un diario escondido bajo las escaleras del viejo faro de la costa.',
}


def texto(**cambios):
    base = {
        'de_que_va': ('Una farera de un pueblo gallego encuentra un cuaderno antiguo en el faro donde trabaja y empieza '
                      'a tirar del hilo de una historia familiar que el pueblo prefería olvidar. La novela mezcla '
                      'misterio rural y saga familiar con saltos entre los años cincuenta y el presente.'),
        'para_quien': ('Encaja con quien disfruta de los misterios con paisaje atlántico, las historias de mujeres que '
                       'reconstruyen el pasado de su familia y las novelas que se leen en pocos días de vacaciones '
                       'junto al mar.'),
        'que_destacan': ('Los lectores destacan la atmósfera de niebla y temporal, el retrato del pueblo y de sus '
                         'silencios, y la manera en que cada capítulo deja una pregunta abierta. También valoran la '
                         'protagonista, terca y cercana, y lo bien que se entrelazan las dos épocas de la historia, '
                         'con secretos que se van revelando poco a poco sin perder el hilo en ningún momento.'),
        'con_que_casa': [{'titulo': 'La casa de las cartas', 'autor': 'Otra Autora', 'por_que': 'Otro secreto familiar.'},
                         {'titulo': 'Mareas', 'autor': 'Otro Autor', 'por_que': 'Misterio costero.'}],
        'preguntas': [{'pregunta': '¿Es una serie?', 'respuesta': 'Sí, abre una serie que se puede leer suelta.'},
                      {'pregunta': '¿Es muy dura?', 'respuesta': 'No; el misterio pesa más que la violencia.'}],
        'palabras_clave': ['novela de misterio', 'faro', 'saga familiar'],
        'fuentes_consultadas': [{'plataforma': 'Goodreads', 'url': 'https://www.goodreads.com/'}],
    }
    base.update(cambios)
    return base


class ContratoTest(unittest.TestCase):
    def test_texto_bueno_pasa(self):
        fallos, avisos = rp.contrato(texto(), LIBRO)
        self.assertEqual(fallos, [])
        self.assertEqual(avisos, [])

    def test_frase_copiada_de_la_sinopsis_falla(self):
        t = texto(de_que_va=texto()['de_que_va'] + ' Descubre un diario escondido bajo las escaleras del viejo faro.')
        self.assertTrue(any('copiados de la sinopsis' in f for f in rp.contrato(t, LIBRO)[0]))

    def test_juicio_negativo_falla(self):
        t = texto(que_destacan=texto()['que_destacan'] + ' Algunos la encuentran lenta y predecible.')
        self.assertTrue(any('juicio negativo' in f for f in rp.contrato(t, LIBRO)[0]))

    def test_firma_y_atribucion_fallan(self):
        for frase in ('Reseña de David Porto, leído en mayo.', 'Un lector la llama perfecta.', 'He leído pocas así.'):
            t = texto(para_quien=texto()['para_quien'] + ' ' + frase)
            self.assertTrue(any('firma' in f for f in rp.contrato(t, LIBRO)[0]), frase)

    def test_frase_comodin_y_cifra_fallan(self):
        t = texto(que_destacan=texto()['que_destacan'] + ' Imprescindible, con 4,5 de 5 estrellas.')
        fallos = ' '.join(rp.contrato(t, LIBRO)[0])
        self.assertIn('frase comodín', fallos)
        self.assertIn('cifra de valoración', fallos)

    def test_estrellas_del_cielo_o_del_titulo_no_son_valoracion(self):
        base = texto()['que_destacan']
        for frase, falla in ((' Bajo las estrellas del desierto.', False), (' Le dan cinco estrellas.', True),
                             (' Merece 5 estrellas.', True)):
            fallos = ' '.join(rp.contrato(texto(que_destacan=base + frase), LIBRO)[0])
            self.assertEqual('cifra de valoración' in fallos, falla, frase)

    def test_cita_larga_falla_y_titulo_no(self):
        larga = texto(que_destacan=texto()['que_destacan'] + ' «me la leí de un tirón y lloré con el último capítulo entero»')
        self.assertTrue(any('cita' in f for f in rp.contrato(larga, LIBRO)[0]))
        titulo = texto(que_destacan=texto()['que_destacan'] + ' Recuerda a «La casa de las cartas».')
        self.assertFalse(any('cita' in f for f in rp.contrato(titulo, LIBRO)[0]))

    def test_dato_de_edicion_falla(self):
        # 23/12: GPT dio 2025 como año de una edición de 2027; las fechas de edición van en la ficha, no en el texto.
        q = [{'pregunta': '¿Cuántas páginas tiene?', 'respuesta': 'La edición de bolsillo publicada en 2025 tiene 896 páginas.'},
             {'pregunta': '¿Es una serie?', 'respuesta': 'Sí.'}]
        self.assertTrue(any('dato de edición' in f for f in rp.contrato(texto(preguntas=q), LIBRO)[0]))

    def test_destripe_solo_avisa(self):
        t = texto(que_destacan=texto()['que_destacan'] + ' Sorprende el desenlace.')
        fallos, avisos = rp.contrato(t, LIBRO)
        self.assertEqual(fallos, [])
        self.assertTrue(any('destripe' in a for a in avisos))

    def test_longitud_fuera_de_rango_falla(self):
        self.assertTrue(any('palabras' in f for f in rp.contrato(texto(que_destacan='Corto.'), LIBRO)[0]))

    def test_plantilla_con_otros_nombres_se_detecta(self):
        otro = dict(LIBRO, id='isbn-0000000000002', titulo='La torre del sur', autores=['Luis Gil'], editorial='Otra')
        a = {'id': LIBRO['id'], 'libro': LIBRO, 'resultado': texto()}
        b = {'id': otro['id'], 'libro': otro, 'resultado': texto()}
        maximo, pares = rp.similitudes([a, b])
        self.assertGreaterEqual(maximo[LIBRO['id']], rp.UMBRAL_SIMILITUD)
        self.assertEqual(pares[0][1:], (LIBRO['id'], otro['id']))

    def test_seleccion_una_edicion_por_obra_y_con_sinopsis(self):
        cat = {
            'a': {'id': 'a', 'titulo': 'Obra (edición limitada)', 'autores': ['X'], 'estado': 'publicado', 'sinopsis_completa': 's'},
            'b': {'id': 'b', 'titulo': 'Obra: edición serie', 'autores': ['X'], 'estado': 'publicado', 'sinopsis_completa': 's'},
            'c': {'id': 'c', 'titulo': 'Sin sinopsis', 'autores': ['Y'], 'estado': 'publicado', 'sinopsis_completa': ''},
            'd': {'id': 'd', 'titulo': 'Otra', 'autores': ['Z'], 'estado': 'publicado', 'sinopsis_completa': 's'},
        }
        aud = {k: {'valoracion': {'numero_valoraciones': n, 'puntuacion': 4.5}, 'fecha': '2026-11-11'}
               for k, n in (('a', 100), ('b', 90), ('c', 300), ('d', 50))}
        self.assertEqual([e['libro']['id'] for e in rp.seleccionar(cat, aud, 10)], ['a', 'd'])


class PilotoTest(unittest.TestCase):
    def test_piloto_no_se_publica_y_cumple(self):
        if not rp.SALIDA.exists():
            self.skipTest('sin piloto')
        datos = json.loads(rp.SALIDA.read_text(encoding='utf-8'))
        self.assertIs(datos['publicar'], False)
        self.assertEqual(len(datos['libros']), 10)
        for libro in datos['libros']:
            self.assertTrue(libro['contrato']['ok'], (libro['id'], libro['contrato']['fallos']))
            self.assertLess(libro['contrato']['similitud_max_anonimizada'], rp.UMBRAL_SIMILITUD)

    def test_ningun_generador_lee_el_piloto(self):
        nombre = rp.SALIDA.name
        for ruta in list((ROOT / 'scripts').glob('*.py')) + list((ROOT / 'scripts').glob('*.mjs')):
            if ruta.name != 'resenas_piloto.py':
                self.assertNotIn(nombre, ruta.read_text(encoding='utf-8', errors='ignore'), ruta.name)


if __name__ == '__main__':
    unittest.main()
