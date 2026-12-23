"""La ficha completa de Amazon llega a las IA que escriben «Antes de elegir este libro» (docs/amazon-campos.md §8.0).

Libros sintéticos: la regla es por libro y no depende del catálogo vivo.
"""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_texts_amazon', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)


def libro(i, titulo, autores, **extra):
    return {'id': i, 'titulo': titulo, 'autores': autores, 'estado': 'publicado',
            'sinopsis_completa': f'Sinopsis de {titulo}, con lo bastante para saber de qué va.', **extra}


class AmazonEvidenceTest(unittest.TestCase):
    def test_cada_campo_nuevo_llega_como_evidencia_en_texto(self):
        b = libro('a', 'Uno', ['Ana'], traductores=['Luis Pérez'],
                  otros_papeles=[{'papel': 'ilustrador', 'nombre': 'Marta Ruiz'}],
                  dimensiones_cm=[14.0, 2.5, 21.5], peso_g=320,
                  mas_vendidos_amazon={'fecha': '2026-12-20', 'puestos': [
                      {'puesto': 1200, 'categoria': 'Libros'}, {'puesto': 3, 'categoria': 'Novela negra'}]})
        ev = texts.amazon_evidence({'libros': [b]}, b)
        self.assertEqual(ev['traduccion'], 'Traducción de Luis Pérez')
        self.assertEqual(ev['otros_papeles'], ['ilustrador: Marta Ruiz'])
        self.assertEqual(ev['medidas_y_peso'], '14 × 2.5 × 21.5 cm, 320 g')
        # «Libros» a secas no dice nada: solo los departamentos concretos.
        self.assertEqual(ev['mas_vendidos_amazon'], ['nº 3 en Novela negra (2026-12-20)'])

    def test_sin_datos_no_hay_claves_vacias(self):
        b = libro('a', 'Uno', ['Ana'])
        self.assertEqual(texts.amazon_evidence({'libros': [b]}, b), {})

    def test_los_campos_nuevos_no_invalidan_textos_ya_escritos(self):
        p = {'id': 'a', 'familia': 'narrativa', 'modulos_permitidos': [], 'clasificacion_actual': None, 'afines_ids': {},
             'evidencias': {'titulo': 'Uno', 'sinopsis_editorial': 'x'}}
        con = {**p, 'evidencias': {**p['evidencias'], 'traduccion': 'Traducción de L', 'medidas_y_peso': '320 g',
                                   'otros_papeles': ['ilustrador: M'], 'mas_vendidos_amazon': ['nº 3 en X (2026-12-20)']}}
        self.assertEqual(texts.source_hash(p), texts.source_hash(con))


class BoughtTogetherTest(unittest.TestCase):
    def setUp(self):
        self.b = libro('a', 'Uno', ['Ana'], tambien_compraron=['c', 'd', 'e', 'f'])
        self.afin = libro('x', 'Afín por etiquetas', ['Xavi'])
        self.data = {'libros': [self.b, self.afin,
                                libro('c', 'Comprado uno', ['Carla']),
                                libro('d', 'Uno. Edición coleccionista', ['Ana']),  # otra edición del propio libro
                                libro('e', 'Comprado dos', ['Eva'], estado='pendiente'),
                                libro('f', 'Comprado tres', ['Fran'])]}

    def test_los_comprados_juntos_van_delante_y_solo_publicados_y_de_otra_obra(self):
        out = texts.bought_together(self.data, self.b, [(self.afin, ['Thriller'])])
        self.assertEqual([x['id'] for x, _ in out], ['c', 'f', 'x'])
        self.assertEqual(out[0][1], ['comprado junto en Amazon'])

    def test_sin_carrusel_los_afines_quedan_igual(self):
        b = libro('a', 'Uno', ['Ana'])
        afines = [(self.afin, ['Thriller'])]
        self.assertIs(texts.bought_together(self.data, b, afines), afines)

    def test_no_pasa_del_total_de_afines(self):
        muchos = [(libro(f'z{i}', f'Afín {i}', [f'Autor {i}']), ['x']) for i in range(texts.AFFINES)]
        self.assertEqual(len(texts.bought_together(self.data, self.b, muchos)), texts.AFFINES)


if __name__ == '__main__':
    unittest.main()
