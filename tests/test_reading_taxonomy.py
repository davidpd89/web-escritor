"""Categorías adicionales y PVP a partir de la ficha oficial; sin red."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reading_editorial_sources import _pvp_centimos
from reading_taxonomy import extra_categories, keyword_list


class TaxonomyTests(unittest.TestCase):
    def ids(self, **record):
        return [c[0] for c in extra_categories(record)]

    def test_keywords_map_to_genre_and_themes(self):
        ids = self.ids(palabras_clave=keyword_list('novela,thriller politico,corrupcion,familia'), titulo='X')
        self.assertIn('misterio-y-thriller', ids)
        self.assertIn('tema-poder-y-politica', ids)
        self.assertIn('tema-familia', ids)

    def test_seasonal_words_never_create_seasonal_tags(self):
        for ident in ('navidad', 'halloween', 'verano'):
            self.assertNotIn(ident, self.ids(palabras_clave=['libros para regalar en navidad', 'halloween'], titulo='Cuento de Navidad en verano'))

    def test_plant_based_theme_needs_cooking_context(self):
        self.assertNotIn('tema-cocina-vegetal', self.ids(palabras_clave=['vegetal'], titulo='Poemas'))
        self.assertIn('tema-cocina-vegetal', self.ids(palabras_clave=['recetas', 'vegetal'], titulo='Verde'))

    def test_habits_in_title_alone_is_not_self_help(self):
        # «Los extraños hábitos de Tsumiki Ogami 05» (manga de Ivrea) salía como desarrollo personal (24/12).
        self.assertNotIn('desarrollo-personal', self.ids(palabras_clave=[], titulo='Los extraños habitos de tsumiki ogami 05'))
        self.assertIn('desarrollo-personal', self.ids(palabras_clave=['autoayuda'], titulo='El poder de los hábitos'))

    def test_weak_title_word_does_not_keep_amazon_genre_without_subject(self):
        from reading_taxonomy import rule_supported
        book = {'fuente_bibliografica_url': 'https://www.amazon.es/dp/B0HWDTG63Q',
                'titulo': 'Los extraños habitos de tsumiki ogami 05', 'descripcion_breve': 'Edición de Ivrea.'}
        self.assertFalse(rule_supported(book, 'desarrollo-personal'))
        self.assertTrue(rule_supported(dict(book, titulo='Crecimiento personal'), 'desarrollo-personal'))
        self.assertTrue(rule_supported(dict(book, titulo='Sin pistas'), 'desarrollo-personal'))  # género del nodo

    def test_no_signal_means_no_extra_category_and_cap_applies(self):
        self.assertEqual(self.ids(palabras_clave=['otros'], titulo='Algo'), [])
        many = keyword_list('thriller,fantasia,romance,terror,aventura,humor,poesia,familia,amistad,venganza')
        self.assertLessEqual(len(extra_categories({'palabras_clave': many, 'titulo': ''})), 6)

    def test_keywords_about_other_books_do_not_classify(self):
        # Penguin promociona obras vecinas en las palabras clave: «virginia woolf una biografia» en La señora Dalloway
        # o el título truncado de otro tebeo en Ibáñez Mítico 2.
        dalloway = self.ids(titulo='La señora Dalloway', autores=['Virginia Woolf'],
                            palabras_clave=['virginia woolf una biografia', 'novela'])
        self.assertNotIn('biografias-y-memorias', dalloway)
        ibanez = self.ids(titulo='Ibáñez Mítico 2', autores=['Francisco Ibáñez'],
                          palabras_clave=['hachís... ¡qué malo para la salud!'])
        self.assertNotIn('nutricion-y-bienestar', ibanez)
        self.assertIn('biografias-y-memorias', self.ids(titulo='Virginia Woolf. Una biografía', autores=['Quentin Bell'],
                                                        palabras_clave=['virginia woolf una biografia', 'biografia']))

    def test_pvp_is_the_fixed_price_not_the_store_discount(self):
        self.assertEqual(_pvp_centimos({'price_without_reduction': '22.89976', 'has_discount': 'True', 'price_amount': '21.75'}), 2290)
        self.assertEqual(_pvp_centimos({'price_amount': '18.9', 'has_discount': 'False'}), 1890)
        self.assertIsNone(_pvp_centimos({'price_amount': 'abc'}))
        self.assertIsNone(_pvp_centimos({'price_amount': '0.5'}))


if __name__ == '__main__':
    unittest.main()
