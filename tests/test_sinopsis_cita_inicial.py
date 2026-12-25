"""Sinopsis que empieza con una cita (t20, 24/12/2026).

La descripción de Amazon (y de algunas editoriales) es a menudo un solo párrafo que abre con una cita del libro:
«Una vez leí que…». A Jordi Cruz… `editorial_excerpt` descartaba todo párrafo que empieza con comillas (para no
tomar una cita de prensa), se quedaba sin extracto y `sinopsis_de` tiraba la sinopsis entera: 41 fichas leídas por
el lector local seguían sin sinopsis en la web (isbn-9788498297522, isbn-9791387690649, isbn-9788467983807…).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from reading_editorial_sources import editorial_excerpt  # noqa: E402
from sinopsis_google_books import sinopsis_de  # noqa: E402

CITA_Y_FRASE = ('«Una vez leí que, si persigues mariposas, fracasarás. Pero si construyes un bonito jardín, es posible '
                'que las mariposas vengan a ti». A Jordi Cruz Gómez le diagnosticaron párkinson a los treinta y nueve '
                'años. Llevaba media vida escalando y, de pronto, tuvo que aprender otra vez a moverse por la pared.')
TITULO_ENTRE_COMILLAS = ('«Memorias de un somier» de Joaquín Belda representa una de las cumbres de la novela erótica '
                         'española de principios del siglo veinte, con humor y una crítica feroz de la sociedad.')
COMILLAS_RECTAS = ('"Hay lugares a los que llegamos para escondernos y terminan convirtiéndose en casa". Así empieza '
                   'la historia de Lucía, que vuelve al pueblo de su abuela para cerrar la casa familiar y venderla.')


class SinopsisConCitaInicial(unittest.TestCase):
    def test_de_amazon_ya_no_se_pierde(self):
        for texto in (CITA_Y_FRASE, TITULO_ENTRE_COMILLAS, COMILLAS_RECTAS):
            self.assertIsNotNone(sinopsis_de(texto), texto[:40])

    def test_extracto_salta_la_cita_si_sigue_una_frase(self):
        self.assertTrue(editorial_excerpt(CITA_Y_FRASE).startswith('A Jordi Cruz Gómez le diagnosticaron'))
        self.assertTrue(editorial_excerpt(COMILLAS_RECTAS).startswith('Así empieza la historia de Lucía'))

    def test_extracto_entero_si_la_cita_es_el_titulo(self):
        self.assertTrue(editorial_excerpt(TITULO_ENTRE_COMILLAS).startswith('«Memorias de un somier» de Joaquín'))

    def test_extracto_del_primer_parrafo_y_no_del_mas_largo(self):
        primero = 'Las Parcas cohabitan entre las sombras del mundo terrenal con el único propósito de guiar a las almas.'
        largo = 'Una de ellas, con una grieta en la costilla, ' + 'comienza a sentir emociones humanas y a dudar ' * 8
        self.assertTrue(editorial_excerpt(f'<p>{primero}</p><p>{largo}</p>').startswith('Las Parcas'))

    def test_extracto_salta_el_reclamo_comercial_y_la_pregunta(self):
        trama = 'Clara regresa al faro donde desapareció su hermana y encuentra un cuaderno que nadie quiso leer antes.'
        for reclamo in ('El fenómeno editorial del año, un bestseller que ha conquistado a millones de lectores en todo el mundo.',
                        '¿Qué harías si un día despertaras en una casa que no es la tuya y todos te llamaran por tu nombre?'):
            self.assertTrue(editorial_excerpt(f'<p>{reclamo}</p><p>{trama}</p>').startswith('Clara regresa'), reclamo)

    def test_cita_de_prensa_junto_a_la_sinopsis_sigue_fuera(self):
        texto = ('<p>«Una novela extraordinaria que no podrás soltar hasta la última página», dice la crítica.</p>'
                 '<p>Lucía vuelve al pueblo de su abuela para cerrar la casa familiar y descubre un secreto enterrado.</p>')
        self.assertTrue(editorial_excerpt(texto).startswith('Lucía vuelve al pueblo'))


if __name__ == '__main__':
    unittest.main()
