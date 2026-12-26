"""Mayúscula tras el punto que cierra frase en el título: se repara al entrar y en lo publicado (19/12/2026).

Causa (~30 fichas publicadas): la fuente trae «Dc premiere. amanecer de dc. titanes 04» o «Solo. pisar sin levantar
polvo» ya en minúscula; la mayúscula tras punto solo se aplicaba a los títulos gritados. El detector es uno
(reading_titles.mayuscula_tras_punto) y lo comparten tidy_title, la regla mayuscula_tras_punto de reparar_en_origen y
este control. Las abreviaturas («vol.», «ed.», «vs.», «Ediz.») no cierran frase y se respetan.
"""
import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reading_catalogue_store as store  # noqa: E402
import reparar_en_origen as origen  # noqa: E402
from reading_titles import mayuscula_tras_punto, tidy_title  # noqa: E402

CASOS = (  # títulos reales del catálogo publicado el 19/12/2026
    ('Dc premiere. amanecer de dc. titanes 04. resentimientos', 'Dc premiere. Amanecer de dc. titanes 04. Resentimientos'),
    ('Dc elseworlds. jsa. la edad de oro', 'Dc elseworlds. Jsa. La edad de oro'),
    ('Persona 5 - mementos mission. vol.02', 'Persona 5 - mementos mission. Vol.02'),
    ('Solo. pisar sin levantar polvo', 'Solo. Pisar sin levantar polvo'),
    ('Leviathan. aguas profundas. vol.05', 'Leviathan. Aguas profundas. Vol.05'),
    ('Batman/santa claus. silent knight returns', 'Batman/santa claus. Silent knight returns'),
)
INTACTOS = (
    'Atlas de islas remotas (ed. actualizada)', 'Judaísmo vs. sionismo: Por qué Israel no es un Estado judío',
    'Biforcazioni-Bifurcaciones. Ediz. bilingue (Liberamens)', 'Madrid, ¡qué aventura! Ediz. per la scuola',
    'Ediciones de dc. titanes', 'Tomo 3. Las líneas de gravedad', 'Cuentos de A. de Saint-Exupéry',
)


class MayusculaTrasPunto(unittest.TestCase):
    def test_corrige_solo_la_inicial_tras_punto(self):
        for titulo, limpio in CASOS:
            self.assertEqual(mayuscula_tras_punto(titulo), limpio)
            self.assertEqual(mayuscula_tras_punto(limpio), limpio, 'idempotente')

    def test_abreviaturas_y_lo_ya_correcto_no_se_tocan(self):
        for titulo in INTACTOS:
            self.assertEqual(mayuscula_tras_punto(titulo), titulo)

    def test_la_entrada_ya_la_corrige(self):
        self.assertEqual(tidy_title('Solo. pisar sin levantar polvo'), 'Solo. Pisar sin levantar polvo')

    def test_dc_es_la_editorial_y_el_punto_lleva_espacio(self):
        for titulo, limpio in (
                ('Dc premiere. Amanecer de dc. titanes 04. Resentimientos', 'DC premiere. Amanecer de DC. Titanes 04. Resentimientos'),
                ('Marvel premiere.el asombroso spiderman 06.lengua muerta', 'Marvel premiere. El asombroso spiderman 06. Lengua muerta'),
                ('Hispania en el siglo II dc', 'Hispania en el siglo II dc'),
                ('El libro de sinAzucar.org', 'El libro de sinAzucar.org')):
            self.assertEqual(tidy_title(titulo), limpio)
            self.assertEqual(tidy_title(limpio), limpio, 'idempotente')

    def test_el_reparador_la_corrige_con_su_descripcion(self):
        libro = {'id': 'x', 'titulo': CASOS[1][0], 'descripcion_breve': CASOS[1][0] + ', de Alguien.'}
        self.assertIn('minúscula', origen.REGLAS['mayuscula_tras_punto'].detecta(libro))
        origen.reparar([libro])
        self.assertEqual(libro['titulo'], CASOS[1][1])
        self.assertTrue(libro['descripcion_breve'].startswith(CASOS[1][1] + ', de Alguien'))
        antes = copy.deepcopy(libro)
        origen.reparar([libro])
        self.assertEqual(libro, antes, 'idempotente')

    def test_tras_reparar_ningun_titulo_publicado_sigue_en_minuscula_tras_punto(self):
        """Control de la CLASE sobre el catálogo real tras el repaso de entrada de cada carga."""
        publicados = [dict(b) for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        origen.reparar(publicados)
        malos = [f'{b["id"]}: {b["titulo"]}' for b in publicados if mayuscula_tras_punto(b['titulo']) != b['titulo']]
        self.assertEqual(malos[:5], [], f'{len(malos)} títulos siguen en minúscula tras punto tras el reparador')


if __name__ == '__main__':
    unittest.main()
