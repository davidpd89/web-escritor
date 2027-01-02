"""Sellos del directorio: el grupo es el grupo, no la ruta «Sello · Grupo» (auditoría como lector, 25/12)."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('brc_grupo_directorio', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class GrupoDelDirectorio(unittest.TestCase):
    def registros(self, *publishers):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'data').mkdir()
            (Path(tmp) / 'data/editoriales.json').write_text(json.dumps({'publishers': list(publishers)}), encoding='utf-8')
            return {r['slug']: r for r in builder.directory_publisher_records(Path(tmp))}

    def test_ruta_sello_grupo_se_queda_en_el_grupo(self):
        rows = self.registros(
            {'slug': 'alfaguara', 'name': 'Alfaguara', 'group': 'Alfaguara · Penguin Random House Grupo Editorial', 'publish': True},
            {'slug': 'runas', 'name': 'Runas', 'group': 'Alianza Editorial · Grupo Anaya', 'publish': True},
            {'slug': 'acantilado', 'name': 'Acantilado', 'group': 'Independiente', 'publish': True},
            {'slug': 'sin-grupo', 'name': 'Sin Grupo', 'publish': True})
        self.assertEqual(rows['alfaguara']['grupo'], 'Penguin Random House Grupo Editorial')
        self.assertEqual(rows['runas']['grupo'], 'Grupo Anaya')
        self.assertFalse(builder.publisher_is_independent(rows['alfaguara']))
        self.assertTrue(builder.publisher_is_independent(rows['acantilado']))
        self.assertTrue(builder.publisher_is_independent(rows['sin-grupo']))


class GrupoDelTexto(unittest.TestCase):
    """28/12: la ficha de Harlequin decía «Sello independiente» sobre un texto que decía «forma parte de HarperCollins»."""

    def grupo(self, nombre, intro, dato=None):
        builder.PUBLISHER_TEXTS['x'] = {'intro': intro}
        self.addCleanup(builder.PUBLISHER_TEXTS.clear)
        return builder.con_grupo_del_texto({'slug': 'x', 'nombre': nombre, 'grupo': dato or nombre})['grupo']

    def test_lo_toma_de_la_presentacion(self):
        for nombre, intro, grupo in (
                ('Harlequin Ibérica', 'Harlequin Ibérica es un sello de novela romántica que forma parte de HarperCollins Ibérica.', 'HarperCollins'),
                ('Plick Books', 'Plick Books es un sello integrado en el Grupo Anaya, perteneciente a Hachette Livre.', 'Grupo Anaya'),
                ('Salvat', 'Salvat es un sello integrado en el grupo francés Hachette Livre.', 'Hachette Livre'),
                ('Origen', 'Origen es un sello editorial de Penguin Random House Grupo Editorial.', 'Penguin Random House Grupo Editorial')):
            with self.subTest(nombre):
                self.assertEqual(self.grupo(nombre, intro), grupo)

    def test_un_sello_que_se_llama_como_su_grupo(self):
        """02/01: Edebé y Urano salían como «Sello independiente» sobre un texto que nombraba su grupo."""
        for nombre, intro, grupo in (
                ('Edebé', 'Edebé es un sello infantil que forma parte del Grupo Edebé.', 'Grupo Edebé'),
                ('Urano', 'Urano es un sello que forma parte de Urano World.', 'Urano World'),
                ('Urano', 'Urano es un sello.', 'Urano')):
            with self.subTest(intro):
                self.assertEqual(self.grupo(nombre, intro), grupo)

    def test_no_lo_inventa(self):
        for nombre, intro in (
                ('Acantilado', 'Acantilado es una editorial independiente que no pertenece a Grupo Planeta.'),
                ('Libre', 'Libre es un sello que hasta 2010 estuvo integrado en Grupo Planeta. Es independiente.'),
                ('Rival', 'Rival es un sello de cuentos. Compite con Penguin Random House.'),
                ('HarperCollins', 'HarperCollins es el sello generalista de HarperCollins Publishers.'),
                ('Sin texto', '')):
            with self.subTest(nombre):
                self.assertEqual(self.grupo(nombre, intro), nombre)

    def test_manda_el_dato_del_catalogo(self):
        self.assertEqual(self.grupo('DK', 'DK es un sello integrado en Penguin Random House.', 'Grupo Real'), 'Grupo Real')

    def test_descarta_lo_que_no_es_un_grupo(self):
        """01/01: la ficha de Síntesis decía «Pertenece a Datos de contacto GPSR»."""
        for nombre, dato in (
                ('Sintesis', 'Datos de contacto GPSR'), ('Ediciones Passer', 'Contacto'), ('Edice Ed.', 'Desconocido'),
                ('Editorial Carbrame', 'Reglamento sobre seguridad general de los productos'), ('Codex', 'Iman Comunicacion Ag.hiperactiva'),
                ('Editorial Camiño Do Faro', 'þÿEditorial Camiño do Faro'), ('Ediciones Jera', 'Ed. Jera'),
                ('Museo del Prado', 'Museo Nacional del Prado'), ('Editorial Casals', 'Editorial Bambú')):
            with self.subTest(nombre):
                self.assertEqual(self.grupo(nombre, '', dato), nombre)

    def test_si_el_dato_no_vale_lee_la_presentacion(self):
        self.assertEqual(self.grupo('Bosch', 'Bosch es un sello jurídico integrado en Aranzadi LA LEY.', 'Contacto'), 'Aranzadi LA LEY')

    def test_un_grupo_se_escribe_de_una_sola_forma(self):
        for nombre, dato, grupo in (
                ('Kepler', 'Urano World Spain', 'Urano World'), ('Integral', 'RBA Libros', 'Grupo RBA'),
                ('HQÑ', 'Harlequin Ibérica', 'HarperCollins'), ('Anaya', 'Grupo Anaya', 'Grupo Anaya'),
                ('Angels Fortune Editions', 'GPSR - Grupo Editorial Angels Fortune', 'Grupo Editorial Angels Fortune')):
            with self.subTest(nombre):
                self.assertEqual(self.grupo(nombre, '', dato), grupo)


if __name__ == '__main__':
    unittest.main()
