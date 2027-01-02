"""La campaña «a precio especial» y el «contiene: contiene» se reparan al entrar, no se publican (24/12/2026).

Causa (72 fichas de Planeta y sus sellos, revisión de las novedades del 24/12 al 15/01): la tienda trae «Cómo ser un
estoico: Edición limitada a precio especial (Colección Especial)». display_title quitaba el paréntesis y dejaba «: Edición
limitada a precio especial» en el h1, el <title> y las tarjetas. «a precio especial» es la campaña; «Edición limitada» sí
es de la ficha y la distingue de la edición normal de la misma obra. La clase es «campaña o palabra repetida en el
título». El detector es uno (reading_titles.campana_en_titulo) y lo comparten tidy_title, la regla campana_en_titulo de
reparar_en_origen y este control. La dirección (slug) no cambia.
"""
import collections
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_titles import campana_en_titulo, display_title, key, sin_campana_en_titulo, tidy_title  # noqa: E402

CASOS = (  # títulos reales del catálogo publicado el 24/12/2026
    ('Cómo ser un estoico: Edición limitada a precio especial (Colección Especial)',
     'Cómo ser un estoico: Edición limitada (Colección Especial)'),
    ('Rey de la codicia (Serie Pecados, 3): Edición limitada a precio especial (Colección Especial)',
     'Rey de la codicia (Serie Pecados, 3): Edición limitada (Colección Especial)'),
    ('La niebla y la doncella: Serie Bevilacqua y Chamorro. Edición limitada a precio especial (Colección Especial)',
     'La niebla y la doncella: Serie Bevilacqua y Chamorro. Edición limitada (Colección Especial)'),
    ('Estuche Parque Jurásico: Contiene: contiene: Parque jurásico | El mundo perdido',
     'Estuche Parque Jurásico: Contiene: Parque jurásico | El mundo perdido'),
    ('Pack Forsyth (contiene: Contiene: Odessa | La venganza de Odessa)', 'Pack Forsyth (contiene: Odessa | La venganza de Odessa)'),
    # Black Friday (02/01/2027)
    ('La Ciudad de las Bestias (Black Friday) (Memorias del Águila y del Jaguar 1)',
     'La Ciudad de las Bestias (Memorias del Águila y del Jaguar 1)'),
    ('La villa de las telas (edición Black Friday) (La villa de las telas 1)', 'La villa de las telas (La villa de las telas 1)'),
    ('Piso para dos (Campaña Black Friday): Tiffy y Leon comparten cama', 'Piso para dos: Tiffy y Leon comparten cama'),
    ('Enigma (edición limitada · Black Friday): Una historia de amor oscuro (Campaña | Black Friday)',
     'Enigma (edición limitada): Una historia de amor oscuro (Campaña | Black Friday)'),
    ('El líder que no tenía cargo (edición especial limitada Black Friday): Una fábula',
     'El líder que no tenía cargo (edición especial limitada): Una fábula'),
)

INTACTOS = (
    'Estuche Parque Jurásico: Contiene: Parque jurásico | El mundo perdido (Best Seller | Ficción)',
    'Fate Rewinder nº 01 (Precio especial): 1 (Manga Shonen)',
    'Odisea. Edición limitada con cantos decorados',
    'Ley de Contratos del Sector Público: Contiene concordancias, correlaciones con la anterior regulación',
)


class CampanaEnTitulo(unittest.TestCase):
    def test_se_quita_la_campana_y_solo_la_campana(self):
        for titulo, limpio in CASOS:
            self.assertEqual(sin_campana_en_titulo(titulo), limpio)
            self.assertIsNone(campana_en_titulo(limpio), limpio)
        self.assertEqual(display_title(CASOS[0][1]), 'Cómo ser un estoico: Edición limitada')

    def test_lo_que_no_es_campana_no_se_toca(self):
        for titulo in INTACTOS:
            self.assertIsNone(campana_en_titulo(titulo), titulo)
            self.assertEqual(sin_campana_en_titulo(titulo), titulo)

    def test_la_entrada_ya_la_quita(self):
        self.assertEqual(tidy_title('Ansia: Edición limitada a precio especial (Colección Especial)'),
                         'Ansia: Edición limitada (Colección Especial)')

    def test_el_reparador_la_quita_con_su_descripcion_y_sin_tocar_la_direccion(self):
        titulo, limpio = CASOS[0]
        slug = 'como-ser-un-estoico-edicion-limitada-a-precio-especial-coleccion-especial-9788408331582'
        libro = {'id': 'isbn-9788408331582', 'slug': slug, 'titulo': titulo, 'autores': ['Massimo Pigliucci'],
                 'descripcion_breve': f'{titulo}, de Massimo Pigliucci. Edición de Ariel en castellano.'}
        self.assertIn('campaña', origen.REGLAS['campana_en_titulo'].detecta(libro))
        origen.reparar([libro])
        self.assertEqual(libro['titulo'], limpio)
        self.assertEqual(libro['slug'], slug)
        self.assertTrue(libro['descripcion_breve'].startswith(limpio + ', de Massimo'))
        self.assertEqual([r for r, _ in origen.sin_reparar(libro)], [])
        antes = copy.deepcopy(libro)
        origen.reparar([libro])
        self.assertEqual(libro, antes, 'idempotente')

    def test_tras_reparar_ningun_titulo_publicado_lleva_campana_ni_contiene_repetido(self):
        """Control de la CLASE sobre el catálogo real tras el repaso de entrada de cada carga, y sin que dos fichas
        de la misma obra y autor acaben con el mismo título mostrado por culpa del recorte."""
        publicados = [dict(b) for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        antes = {b['id']: b['titulo'] for b in publicados}
        origen.reparar(publicados)
        malos = [f'{b["id"]}: {b["titulo"]}' for b in publicados if campana_en_titulo(b['titulo'])]
        self.assertEqual(malos[:5], [], f'{len(malos)} títulos siguen con campaña o «contiene» repetido tras el reparador')
        # Solo «a precio especial», donde queda «: Edición limitada» a la vista. Con «(… Black Friday)» la ficha ya se enseñaba
        # con el título de la obra, igual que cualquier otra edición: el formato, el ISBN y el precio la distinguen (02/01/2027).
        cambiados = {b['id'] for b in publicados if 'precio especial' in (campana_en_titulo(antes[b['id']]) or '')}
        vistos = collections.defaultdict(list)
        for b in publicados:
            vistos[(key(display_title(b['titulo'])), tuple(b.get('autores') or ()))].append(b['id'])
        choques = [ids for ids in vistos.values() if len(ids) > 1 and cambiados & set(ids)]
        self.assertEqual(choques[:5], [], 'dos fichas de la misma obra con el mismo título tras quitar la campaña')


if __name__ == '__main__':
    unittest.main()
