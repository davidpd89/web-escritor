"""14/12/2026: una sola identidad de autor para la carga, el builder y las páginas de autor.

La clase de fallo: el mismo autor escrito de varias formas («Geoff Johns» / «Johns, Geoff», «Gastón Leroux» /
«Gaston Leroux», «H.P. Lovecraft» / «H. P. Lovecraft») creaba fichas duplicadas, dejaba libros sin enlace a la ficha
existente o partía las ediciones de una obra en grupos distintos, porque cada sitio comparaba a su manera. Medido el
14/12 sobre datos reales: 112 personas con varias firmas.
"""
import importlib.util
import json
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import author_names as names  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
from reading_intake_core import author_index, canonical_authors, split_authors  # noqa: E402
from reading_intake_pipeline import alta_autores  # noqa: E402


def libro(n, autores, titulo=None, estado='publicado'):
    return {'id': f'b{n}', 'titulo': titulo or f'Libro {n}', 'autores': autores, 'estado': estado,
            'fuente_bibliografica_url': f'https://www.amazon.es/dp/84{n:08d}'}


class ClaveDeAutor(unittest.TestCase):
    def test_misma_persona_misma_clave(self):
        for grupo in (['Gabriel García Márquez', 'García Márquez, Gabriel', 'GABRIEL GARCIA MARQUEZ'],
                      ['H.P. Lovecraft', 'H. P. Lovecraft', 'HP Lovecraft'],
                      ["Caroline Dall'Ava", 'Caroline Dall’Ava'],
                      ['Santa Teresa de Jesús', 'Santa Teresa De Jesus']):
            with self.subTest(grupo=grupo):
                self.assertEqual(1, len({names.author_key(n) for n in grupo}))

    def test_personas_distintas_no_comparten_clave(self):
        self.assertNotEqual(names.author_key('Juan Carlos'), names.author_key('Carlos Juan'))
        self.assertNotEqual(names.author_key('Ana Pérez'), names.author_key('Ana Pérez López'))
        # «Lucía Ruiz Lafita, Delirium» son dos firmas, no «Apellidos, Nombre»
        self.assertNotEqual(names.author_key('Lucía Ruiz Lafita, Delirium'), names.author_key('Delirium Lucía Ruiz Lafita X'))

    def test_clave_idempotente(self):
        for n in ('García Márquez, Gabriel', 'H. P. Lovecraft', 'Quino'):
            self.assertEqual(names.author_key(n), names.author_key(names.author_key(n)))

    def test_colectivos_y_entidades_sin_ficha(self):
        for n in ('Varios autores', 'AA.VV.', 'Anónimo', '', 'Departamento de Documentación Iberley', 'Lefebvre',
                  'Euroinnova Editorial S.L.', 'Playformación SL', 'Enrique Rubio Polo Sl', 'Fleurus Éditions',
                  'Éditions Larousse', 'Edizioni EL'):
            self.assertFalse(names.may_have_card(n), n)
        for n in ('Quino', 'Eduardo Mendoza', 'Gabriel García Márquez', 'Mário de Sá-Carneiro', 'Slavoj Žižek'):
            self.assertTrue(names.may_have_card(n), n)

    def test_grafia_preferida_es_determinista(self):
        self.assertEqual('Geoff Johns', names.preferred_name({'Johns, Geoff': 9, 'Geoff Johns': 1}))
        self.assertEqual('Gastón Leroux', names.preferred_name({'Gaston Leroux': 5, 'Gastón Leroux': 1}))
        self.assertEqual('Éléonore Thuillier', names.preferred_name({'Éléonore THUILLIER': 5, 'Éléonore Thuillier': 1}))
        self.assertEqual('Francisco de Quevedo', names.preferred_name({'Francisco De Quevedo': 5, 'Francisco de Quevedo': 1}))
        self.assertEqual('Luis NCT', names.preferred_name({'Luis NCT': 1}))

    def test_canonical_map_manda_la_ficha_y_sin_ficha_la_preferida(self):
        cuenta = Counter({'Johns, Geoff': 2, 'Geoff Johns': 1, 'Kirkman, Robert': 1, 'Robert Kirkman': 3, 'Varios autores': 4,
                          'Solo': 1})
        m = names.canonical_map(['Johns, Geoff'], cuenta)   # ficha con la grafía «mala»: manda la ficha
        self.assertEqual({'Geoff Johns': 'Johns, Geoff', 'Kirkman, Robert': 'Robert Kirkman'}, m)
        self.assertEqual({}, names.canonical_map([], Counter({'Ana Gil': 1, 'Luis Paz': 1})))


class CargaYBuilderUsanLaMismaClave(unittest.TestCase):
    def test_indice_de_la_carga_resuelve_apellido_nombre(self):
        index = author_index(['Geoff Johns', 'H. P. Lovecraft'])
        self.assertEqual(['Geoff Johns', 'H. P. Lovecraft'], canonical_authors(['Johns, Geoff', 'H.P. Lovecraft'], index))

    def test_dos_fichas_con_la_misma_clave_no_se_elige(self):
        index = author_index(['Ana Gil', 'ANA GIL'])
        self.assertEqual(['ana gil'], canonical_authors(['ana gil'], index))

    def test_coautores_con_ampersand_y_and(self):
        self.assertEqual(['Ana Gómez', 'Luis Pérez'], split_authors(['Ana Gómez & Luis Pérez']))
        self.assertEqual(['Ana Gómez', 'Luis Pérez'], split_authors(['Ana Gómez and Luis Pérez']))
        self.assertEqual(['Simon & Schuster'], split_authors(['Simon & Schuster']))
        self.assertEqual(['Santiago Ramón y Cajal'], split_authors(['Santiago Ramón y Cajal']))

    def test_ningun_sitio_compara_autores_con_otra_normalizacion(self):
        """El priorizador de la carga identificaba autores con `normalize_text` y el aviso de «autor pendiente» por
        nombre exacto: hoy los dos usan `author_key`."""
        source = (ROOT / 'scripts/catalogo_amazon.py').read_text(encoding='utf-8')
        prio = source[source.index('def priorizar'):source.index('def ', source.index('def priorizar') + 10)]
        self.assertNotIn('normalize_text', prio)
        self.assertIn('author_key(author) not in known_author_keys', source)

    def test_edition_key_del_builder_es_la_compartida(self):
        spec = importlib.util.spec_from_file_location('builder_author_names', ROOT / 'scripts/build-reading-catalogue.py')
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        for t in ('1984 (Ediciones Icónicas)', 'Dracula (Bolsillo)', 'Dune: Mesías', 'As the Gods Will 3'):
            self.assertEqual(names.work_key(t, subtitle=False), builder.edition_key(t))


class AltasPorPersona(unittest.TestCase):
    def test_variantes_de_una_persona_suman_en_una_sola_ficha(self):
        payload = {'autores': []}
        cat = {'libros': [libro(1, ['Geoff Johns']), libro(2, ['Johns, Geoff']), libro(3, ['Gaston Leroux']),
                          libro(4, ['Gastón Leroux']), libro(5, ['Gastón Leroux'])]}
        stats = alta_autores(payload, cat, '2026-12-14')
        self.assertEqual(2, stats['altas'])
        nombres = sorted(a['nombre'] for a in payload['autores'])
        self.assertEqual(['Gastón Leroux', 'Geoff Johns'], nombres)
        self.assertEqual(2, len({a['slug'] for a in payload['autores']}))

    def test_no_duplica_una_ficha_existente_con_otra_grafia(self):
        payload = {'autores': [{'slug': 'geoff-johns', 'nombre': 'Geoff Johns', 'tipo': 'bibliografico',
                                'descripcion': 'x', 'fuentes': [], 'fecha_verificacion': '2026-12-01'}]}
        cat = {'libros': [libro(1, ['Johns, Geoff']), libro(2, ['Johns, Geoff']), libro(3, ['Geoff Johns'])]}
        stats = alta_autores(payload, cat, '2026-12-14')
        self.assertEqual(0, stats['altas'])
        self.assertEqual(1, len(payload['autores']))
        self.assertEqual(1, stats['actualizados'])   # la ficha cuenta los tres libros

    def test_ficha_manual_no_se_toca_ni_se_duplica(self):
        manual = {'slug': 'quino', 'nombre': 'Quino', 'descripcion': 'Biografía escrita a mano', 'fuentes': []}
        payload = {'autores': [manual]}
        cat = {'libros': [libro(1, ['QUINO']), libro(2, ['Quino'])]}
        self.assertEqual(0, alta_autores(payload, cat, '2026-12-14')['altas'])
        self.assertEqual('Biografía escrita a mano', payload['autores'][0]['descripcion'])

    def test_sin_ficha_para_colectivos_ni_entidades(self):
        payload = {'autores': []}
        cat = {'libros': [libro(1, ['Varios autores']), libro(2, ['AA.VV.']), libro(3, ['Lefebvre']), libro(4, ['Lefebvre']),
                          libro(5, ['Un Autor Solo'])]}
        self.assertEqual(1, alta_autores(payload, cat, '2026-12-14')['altas'])


class EdicionesDeLaMismaObra(unittest.TestCase):
    def test_marcas_de_edicion_no_separan_la_obra(self):
        k = lambda t: names.work_key(t, subtitle=False)  # noqa: E731
        base = k('1984')
        for t in ('1984 (Ediciones Icónicas)', '1984 [Bolsillo]', '1984. Basado en la obra de George Orwell'):
            self.assertEqual(base, k(t), t)
        self.assertEqual(k('Orgullo y prejuicio'), k('Orgullo y prejuicio con prólogo de Dolly Alderton'))

    def test_titulo_bilingue_es_la_misma_obra(self):
        k = lambda t: names.work_key(t, subtitle=False)  # noqa: E731
        self.assertEqual(k('Las Pruebas del Tarot'),
                         k('Las Pruebas del Tarot (Edición Limitada) / The Tarot Trials (Limited Edition)'))
        self.assertEqual(k('La chica del lago'), k('La chica del lago / The Girl From The Lake'))
        self.assertEqual(k("El secreto de Eva"), k("El secreto de Eva / Eve's Secret"))

    def test_barra_que_no_es_traduccion_no_se_quita(self):
        k = lambda t: names.work_key(t, subtitle=False)  # noqa: E731
        self.assertNotEqual(k('Trafalgar: Episodios Nacionales, 1'), k('Trafalgar: Episodios Nacionales, 1 / Primera serie'))
        self.assertNotEqual(k('La muerte de Ivan Ilich'), k('La muerte de Ivan Ilich /Historia de un caballo'))
        self.assertNotEqual(k('Los tipos iconográficos'), k('Los tipos iconográficos / 11 Antigua Alianza'))
        self.assertNotEqual(k('No-cosas'), k('No-cosas / Infocracia / Vida Contemplativa'))
        self.assertEqual(k('Será por dinero'), k('Será por dinero (Nuevos Tiempos / Policiaca)'))

    def test_el_premio_del_titulo_no_hace_otra_obra(self):
        k = lambda t: names.work_key(t, subtitle=False)  # noqa: E731
        for obra, con_premio in (('La bestia', 'La Bestia: Premio Planeta 2021'),
                                 ('Aquitania', 'Aquitania. Premio Planeta 2020'),
                                 ('La añoranza', 'La añoranza: Finalista Premio Planeta 2026'),
                                 ('Paraíso', 'Paraíso. Premio Nobel de Literatura 2021')):
            self.assertEqual(k(obra), k(con_premio), con_premio)

    def test_el_premio_que_es_parte_del_titulo_se_queda(self):
        k = lambda t: names.work_key(t, subtitle=False)  # noqa: E731
        for titulo, corto in (('Marie Curie. La científica que ganó dos Premios Nobel', 'Marie Curie'),
                              ('El gran premio: una carrera', 'El gran'), ('El premio', 'El'),
                              ('La maldición del ganador: paradojas', 'La maldición del'),
                              ('Estuche Premio Planeta 2026', 'Estuche')):
            self.assertNotEqual(k(titulo), k(corto), titulo)

    def test_volumenes_y_obras_distintas_siguen_separados(self):
        k = lambda t: names.work_key(t, subtitle=False)  # noqa: E731
        self.assertNotEqual(k('As the Gods Will 1'), k('As the Gods Will 2'))
        self.assertNotEqual(k('Dune'), k('Dune: Mesías'))

    def test_el_registro_de_obras_agrupa_por_persona_no_por_grafia(self):
        spec = importlib.util.spec_from_file_location('reading_works_names', ROOT / 'scripts/reading-works.py')
        works = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(works)
        builder = works.load_builder()
        libros = [dict(libro(1, ['Robert Kirkman'], 'Invencible'), idioma='es', anio_publicacion=2020),
                  dict(libro(2, ['Kirkman, Robert'], 'Invencible (Bolsillo)'), idioma='es', anio_publicacion=2021)]
        grupos = works.groups(libros, builder)
        self.assertEqual([2], [len(g) for g in grupos])


@unittest.skipUnless(store.exists(ROOT / 'data/reading-catalogue.json'), 'sin catálogo')
class DatosReales(unittest.TestCase):
    """El contrato sobre los datos publicados: si vuelve la clase de fallo, la carga lo deja a la vista."""

    @classmethod
    def setUpClass(cls):
        cls.books = [b for b in store.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        cls.cards = json.loads((ROOT / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']

    def test_una_ficha_por_persona(self):
        claves = Counter(names.author_key(a['nombre']) for a in self.cards if not names.is_collective(a['nombre']))
        self.assertEqual([], [k for k, n in claves.items() if n > 1])

    def test_cada_persona_tiene_una_sola_grafia_en_los_libros_publicados(self):
        """Una persona con dos firmas solo se admite si unificarlas dejaría dos libros con el mismo título y autores
        (dos ISBN de la misma obra: el contrato exige reunirlos en una ficha, `normalize-reading-authors` los deja)."""
        firmas = {}
        for b in self.books:
            for n in b['autores']:
                if not names.is_collective(n):
                    firmas.setdefault(names.author_key(n), {}).setdefault(n, set()).add(b['titulo'].strip().casefold())
        sueltas = {k: v for k, v in firmas.items() if len(v) > 1 and not any(
            len(set.intersection(*[v[a], v[b]])) for a in v for b in v if a < b)}
        self.assertEqual({}, dict(list(sueltas.items())[:10]), 'ejecutar scripts/normalize-reading-authors.py')

    def test_ningun_libro_publicado_sin_autor(self):
        self.assertEqual([], [b['id'] for b in self.books if not b['autores']][:10])

    def test_autores_con_dos_libros_o_mas_tienen_ficha(self):
        claves = {names.author_key(a['nombre']) for a in self.cards}
        libros, firma = {}, {}
        for b in self.books:
            for n in b['autores']:
                libros.setdefault(names.author_key(n), set()).add(b['titulo'].strip().casefold())  # dos ISBN de una obra = 1
                firma[names.author_key(n)] = n
        sin_ficha = sorted(firma[k] for k, ids in libros.items()
                           if len(ids) >= 2 and k not in claves and names.may_have_card(firma[k]))
        self.assertEqual([], sin_ficha[:10], 'ejecutar scripts/enrich-reading-authors.py (altas) o revisar names.may_have_card')


if __name__ == '__main__':
    unittest.main()
