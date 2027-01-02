"""El recorte de las imágenes para compartir no corta caras, y los títulos no cuentan como texto copiado."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import entrevista_duplicados as duplicados  # noqa: E402
import tarjeta_entrevista as tarjeta  # noqa: E402


class Recorte(unittest.TestCase):
    def test_la_cara_de_arriba_queda_entera(self):
        """02/01: la imagen de publicación de Cristian le cortó la cara."""
        ancho, alto, hueco = 800, 1000, (960, 640)
        ventana = round(ancho * hueco[1] / hueco[0])
        for cara in ((40, 240), (100, 380), (600, 800)):
            corte = tarjeta.centrado(cara, ancho, alto, *hueco) * (alto - ventana)
            self.assertLessEqual(corte, cara[0])
            self.assertGreaterEqual(corte + ventana, cara[1])

    def test_un_titulo_no_es_un_texto_copiado(self):
        texto = 'Mi recomendación es «Las cinco personas que encontrarás en el cielo», de Mitch Albom.'
        self.assertNotIn('cinco personas', duplicados.frase(texto))


if __name__ == '__main__':
    unittest.main()
