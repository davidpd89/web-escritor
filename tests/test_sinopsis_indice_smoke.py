"""Sinopsis que es el índice del libro (02/01/2027).

Casos reales de data/reading-catalogue/libros: «Sinopsis de la editorial» pintaba la tabla de contenidos que
todostuslibros o Amazon dan como descripción. Las sinopsis con el índice detrás se quedan.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import reading_sinopsis_indice as indice  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
import sinopsis_google_books as gb  # noqa: E402

INDICES = {
    'isbn-9781836472674': 'Prólogo Fragmento de una novela Capítulo 1 Capítulo 2 Capítulo 3 Capítulo 4 Capítulo 5',
    'isbn-9786316521590': 'Prólogo Introducción Capítulo 1: Conceptos fundamentales de la psicología aplicada al dinero '
                          'Capítulo 2: Dinero y emociones: un espejo del psiquismo Capítulo 3: Historia Psíquica del Dinero',
    'isbn-9791387546625': 'Introducción Capítulo 1. El príncipe nuevo: Moisés y la cuestión del comienzo Conclusión '
                          'Capítulo 2. Una revisión del realismo maquiaveliano Capítulo 3. La religión en el origen de Roma',
    'isbn-9788476803394': 'La mujer del porvenir\n\nConcepción Arenal Índice\n\nCapítulo I - Capítulo II - Capítulo III - '
                          'Capítulo IV',
}
SINOPSIS = {
    'isbn-9788411922418': 'Marketing internacional: Estrategias para internacionalizar una marca ofrece una visión clara. '
                          'Capítulo 1. El entorno. Capítulo 2. La marca. Capítulo 3. Los mercados.',
    'sintetico-introduccion': 'Introducción a la historia de Roma para quien empieza: de la monarquía al Imperio, con mapas.',
    'sintetico-un-capitulo': 'Prólogo de una autora invitada. El capítulo 3 recoge las cartas que nunca se publicaron.',
}


def libro(texto, tipo='extracto_editorial'):
    return {'id': 'isbn-x', 'estado': 'publicado', 'sinopsis_completa': texto, 'sinopsis_breve': texto[:130],
            'sinopsis_fuente_url': 'https://www.todostuslibros.com/libros/x', 'sinopsis_tipo': tipo}


class SinopsisIndice(unittest.TestCase):
    def test_los_indices_reales_se_quitan_y_el_libro_sigue_publicado(self):
        for ident, texto in INDICES.items():
            b = libro(texto)
            self.assertEqual(origen.reparar([b]).get('sinopsis_indice'), 1, ident)
            for campo in indice.CAMPOS_SINOPSIS:
                self.assertNotIn(campo, b, ident)
            self.assertEqual(b['estado'], 'publicado')
            self.assertIsNone(origen.reparar([b]).get('sinopsis_indice'), ident)

    def test_una_sinopsis_de_verdad_se_queda(self):
        for ident, texto in SINOPSIS.items():
            self.assertIsNone(indice.detecta_sinopsis_indice(libro(texto)), ident)

    def test_la_puerta_comun_no_lo_acepta(self):
        for ident, texto in INDICES.items():
            self.assertIsNone(gb.sinopsis_de(texto), ident)
            self.assertIsNone(gb.sinopsis_de(f'<p>{texto}</p>'), ident)  # Google Books la da en HTML

    def test_el_resumen_propio_no_se_toca(self):
        b = libro(INDICES['isbn-9786316521590'], tipo='resumen_propio')
        self.assertEqual(indice.repara_sinopsis_indice(b), 0)

    def test_el_catalogo_no_tiene_ninguno(self):
        malos = [b['id'] for f in sorted((ROOT / 'data/reading-catalogue/libros').glob('*.json'))
                 for b in json.loads(f.read_bytes()) if indice.detecta_sinopsis_indice(b)]
        self.assertEqual(malos, [], f'sinopsis que son el índice del libro: {malos}')


if __name__ == '__main__':
    unittest.main()
