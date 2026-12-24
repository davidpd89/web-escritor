"""Árbol de géneros del catálogo (David, D6, 23/12/2026; ADR 0012).

Contratos: ningún tipo de libro pasa de `max_primer_nivel` géneros de primer nivel; cada sinónimo se resuelve a un solo
nombre y no quedan nombres casi iguales; Poesía y Teatro son tipos (al nivel de Novela); Infantil y juvenil agrupa
primero por edad. Sin libros fijos: casos sintéticos y la carga real (`data/reading-amazon-rutas.json`)."""
import collections
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import generos_jerarquia as gj  # noqa: E402

RUTAS = ROOT / 'data' / 'reading-amazon-rutas.json'


def builder():
    spec = importlib.util.spec_from_file_location('reading_catalogue_generos', ROOT / 'scripts' / 'build-reading-catalogue.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


SINTETICA = {
    'max_primer_nivel': 3,
    'tipos': [
        {'slug': 'novela', 'nombre': 'Novela', 'primer_nivel': 'grupos', 'por_defecto': 'Literaria',
         'grupos': [{'nombre': 'Misterio y thriller', 'departamentos': ['Thriller y policíaca'], 'generos': ['Misterio y thriller']},
                    {'nombre': 'Romántica y erótica', 'departamentos': ['Romántica', 'Erótica'], 'departamento_como_nivel': ['Erótica']}]},
        {'slug': 'poesia', 'nombre': 'Poesía', 'primer_nivel': 'grupos', 'desde_genero': ['Poesía']},
        {'slug': 'teatro', 'nombre': 'Teatro', 'primer_nivel': 'grupos', 'desde_genero': ['Teatro']},
        {'slug': 'comic', 'nombre': 'Cómic', 'primer_nivel': 'grupos', 'transparentes': ['Literaria y ficticia'],
         'grupos': [{'nombre': 'Manga', 'generos': ['Shōnen', 'Seinen']}]},
        {'slug': 'ij', 'nombre': 'Infantil y juvenil', 'primer_nivel': 'edad'},
        {'slug': 'ensayo', 'nombre': 'Ensayo', 'primer_nivel': 'departamento', 'renombrar': {'Literatura y ficción': 'Crítica literaria'}},
    ],
    'sinonimos': {'Misterio': 'Misterio y thriller', 'Thriller y suspense': 'Misterio y thriller', 'Médico': 'Médica'},
    'distintos': [['Hermanas', 'Hermanos']],
    'edad': {'tipo': 'ij', 'bandas': [{'slug': 'e0', 'nombre': 'De 0 a 2 años', 'desde': 0},
                                      {'slug': 'e3', 'nombre': 'De 3 a 5 años', 'desde': 3},
                                      {'slug': 'e12', 'nombre': 'Juvenil', 'desde': 12},
                                      {'slug': 'esin', 'nombre': 'Infantil (sin edad)', 'desde': None}],
             'palabras': {'juvenil': 12}, 'colecciones': {'juvenil': 12, 'young adults': 12, 'adolescentes': 12},
             'colecciones_ambiguas': ['infantil'], 'por_departamento': {'Infantil': 'esin', 'Juvenil': 'e12'}},
}


class Sintetico(unittest.TestCase):
    def setUp(self):
        self.j = gj.Jerarquia(SINTETICA, ['Gótica', 'Gótico', 'Hermanas', 'Hermanos', 'Thrillers y suspense', 'Futbol', 'Fútbol'])

    def test_cada_sinonimo_y_sus_variantes_dan_un_solo_nombre(self):
        self.assertEqual({self.j.canon(n) for n in ('Misterio', 'Thriller y suspense', 'Thrillers y suspense', 'Misterio y thriller')},
                         {'Misterio y thriller'})
        self.assertEqual(self.j.canon('Médico'), 'Médica')
        self.assertEqual(self.j.canon('Gótico'), self.j.canon('Gótica'))
        self.assertEqual(self.j.canon('Futbol'), 'Fútbol')  # el representante lleva tilde
        self.assertNotEqual(self.j.canon('Hermanas'), self.j.canon('Hermanos'))  # pares de «distintos»

    def test_poesia_y_teatro_salen_de_novela_como_tipos(self):
        self.assertEqual(self.j.niveles('novela', 'Literatura y ficción', ['Poesía', 'Temas y estilos', 'Amor']),
                         ('poesia', ['Temas y estilos', 'Amor']))
        self.assertEqual(self.j.niveles('novela', 'Literatura y ficción', ['Literatura española', 'Teatro']), ('teatro', []))
        # Fuera de Novela no cambia de tipo (poesía infantil sigue en su tipo).
        self.assertEqual(self.j.niveles('ensayo', 'Sociedad', ['Poesía'])[0], 'ensayo')

    def test_grupos_absorben_el_nivel_con_su_nombre(self):
        self.assertEqual(self.j.niveles('novela', 'Thriller y policíaca', ['Misterio', 'Violento']),
                         ('novela', ['Misterio y thriller', 'Violento']))
        self.assertEqual(self.j.niveles('novela', 'Erótica', ['Literaria']), ('novela', ['Romántica y erótica', 'Erótica', 'Literaria']))
        self.assertEqual(self.j.niveles('novela', 'Literatura y ficción', ['Social']), ('novela', ['Literaria', 'Social']))
        self.assertEqual(self.j.niveles('comic', 'Cómic', ['Literaria y ficticia', 'Terror']), ('comic', ['Terror']))
        self.assertEqual(self.j.niveles('comic', 'Cómic', ['Shōnen']), ('comic', ['Manga', 'Shōnen']))
        self.assertEqual(self.j.niveles('ensayo', 'Literatura y ficción', ['Ensayos']), ('ensayo', ['Crítica literaria', 'Ensayos']))

    def test_banda_de_edad_por_texto_y_por_departamento(self):
        b = self.j.banda_edad
        self.assertEqual([b('De 0 a 3 años'), b('18 meses a 3 años'), b('A partir de 4 años'), b('De 9 a 12 años'),
                          b('Edad sugerida por los clientes: A partir de 16 años'), b('Juvenil')],
                         ['e0', 'e0', 'e3', 'e3', 'e12', 'e12'])
        self.assertEqual([b('', 'Infantil'), b('', 'Juvenil'), b('', 'Otro')], ['esin', 'e12', ''])

    def test_edad_de_texto(self):
        e = lambda titulo, sinopsis='': self.j.edad_de_texto({'titulo': titulo, 'sinopsis_completa': sinopsis})
        self.assertEqual(e('Isla Casita, 4 (Castellano - A PARTIR DE 3 AÑOS - PERSONAJES)'), 'A partir de 3 años')
        self.assertEqual(e('¡Explora, bebé! (Castellano - A PARTIR DE 0 AÑOS)'), 'A partir de 0 años')
        self.assertEqual(self.j.banda_edad(e('x (A PARTIR DE 0 AÑOS)')), 'e0')
        self.assertEqual(e('Golazos', 'Recomendado para niños y niñas de 8 a 11 años.'), 'A partir de 8 años')
        self.assertEqual(e('Pocket', 'Perfecta para lectores de +7 años'), 'A partir de 7 años')
        for no in ('Hace 10 - 12 años que se fue', 'La historia de una niña de 6 años perdida', 'A partir de los 12 años vivió en Roma',
                   'Yoga a partir de 40 años', '100 años de soledad'):
            self.assertEqual(e('Título', no), '', no)

    def test_edad_por_la_coleccion_antes_del_departamento(self):
        """Un libro de Infantil sin edad recomendada va al tramo que dice su colección (campo, paréntesis del título o
        prefijo «Colección. Título»); una colección sin tramo claro o un número suelto no son señal: «sin indicar»."""
        e = self.j.edad_de_coleccion
        juveniles = [{'titulo': 'Colección Inventada Young Adults. El chico del faro'},
                     {'titulo': 'El chico del faro (Narrativa juvenil)'},
                     {'titulo': 'El chico del faro', 'coleccion': 'Libros para adolescentes'}]
        sin_senal = [{'titulo': 'El chico del faro (Cómic infantil juvenil)'}, {'titulo': 'El chico del faro (Mundo 3D)'},
                     {'titulo': 'El chico del faro'}, {'titulo': 'Juvenilia del faro'}]
        self.assertEqual({self.j.banda_edad(e(b), 'Infantil') for b in juveniles}, {'e12'})
        self.assertEqual([e(b) for b in sin_senal], [''] * len(sin_senal))
        self.assertEqual({self.j.banda_edad(e(b), 'Infantil') for b in sin_senal}, {'esin'})

    def test_contrato_de_maximo(self):
        self.assertEqual(self.j.errores_arbol({'novela': {'a': 1, 'b': 1, 'c': 1}}), [])
        self.assertEqual(len(self.j.errores_arbol({'novela': {'a': 1, 'b': 1, 'c': 1, 'd': 1}})), 1)


def primer_nivel(raw):
    out = collections.defaultdict(set)
    for idx in raw['libros'].values():
        for i in idx:
            gen, _s, _ss, tipo = raw['rutas'][i].split('|')
            if gen:
                out[tipo].add(gen)
    return out


@unittest.skipUnless(RUTAS.exists(), 'sin rutas de Amazon')
class CargaReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads(RUTAS.read_text(encoding='utf-8'))
        cls.cfg = gj.cargar()
        cls.j = gj.Jerarquia()

    def test_ningun_tipo_pasa_del_maximo_de_generos_de_primer_nivel(self):
        self.assertEqual(self.j.errores_arbol(primer_nivel(self.raw)), [])

    def test_maximo_igual_al_limite_visible_de_la_cascada(self):
        # N = 12 porque la cascada enseña 12 hijos antes de «Ver todos»: el primer nivel cabe entero sin desplegar.
        js = (ROOT / 'assets' / 'reading-catalogue.js').read_text(encoding='utf-8')
        self.assertEqual(int(re.search(r'LIMIT = (\d+)', js).group(1)), self.cfg['max_primer_nivel'])

    def test_poesia_y_teatro_son_tipos_y_no_niveles_de_novela(self):
        tipos = [s for s, _n in self.raw['grandes']]
        self.assertLess(tipos.index('novela'), tipos.index('poesia'))
        self.assertIn('teatro', tipos)
        nombres = {k: self.raw['nombres'][k] for k in ('tipo', 'gen', 'sub')}
        for text in self.raw['rutas']:
            partes = text.split('|')
            if partes[3] != 'novela':
                continue
            niveles = [nombres['tipo'].get(partes[0]), nombres['gen'].get(partes[1])] + [nombres['sub'].get(x) for x in partes[2].split(',') if x]
            self.assertFalse({'Poesía', 'Teatro'} & set(niveles), text)

    def test_sinonimos_sin_cadenas_y_sin_nombres_casi_iguales(self):
        sin = self.cfg['sinonimos']
        self.assertFalse(set(sin.values()) & set(sin), 'un destino de sinónimo no puede ser a su vez sinónimo')
        distintos = {n for par in self.cfg['distintos'] for n in par}
        for k in ('tipo', 'gen', 'sub'):
            nombres = set(self.raw['nombres'][k].values())
            self.assertFalse(nombres & set(sin), f'{k}: sinónimo sin resolver')
            por_clave = collections.defaultdict(set)
            for n in nombres - distintos:
                por_clave[gj.clave(n)].add(n)
            self.assertEqual([v for v in por_clave.values() if len(v) > 1], [], k)

    def test_infantil_y_juvenil_agrupa_primero_por_edad(self):
        m = builder()
        m.ROUTE_AGES.clear()
        raw = m.route_ages(self.raw)
        bandas = [b['slug'] for b in self.cfg['edad']['bandas']]
        tipo_edad = self.cfg['edad']['tipo']
        primeros = primer_nivel(raw)[tipo_edad]
        self.assertTrue(primeros)
        self.assertLessEqual(primeros, set(bandas))
        self.assertEqual(raw['orden']['tipo'], bandas)
        self.assertEqual(set(raw['libros']), set(self.raw['libros']))  # ningún libro pierde sus rutas

    def test_edad_del_libro_cambia_su_tramo(self):
        m = builder()
        tipo_edad = self.cfg['edad']['tipo']
        bid = next(b for b, idx in self.raw['libros'].items() if any(self.raw['rutas'][i].endswith('|' + tipo_edad) for i in idx))
        m.ROUTE_AGES.clear()
        m.ROUTE_AGES[bid] = 'De 3 a 5 años'
        raw = m.route_ages(self.raw)
        self.assertEqual({raw['rutas'][i].split('|')[0] for i in raw['libros'][bid] if raw['rutas'][i].endswith('|' + tipo_edad)},
                         {self.j.banda_edad('De 3 a 5 años')})


class SinEdadNoEsInfantil(unittest.TestCase):
    """Contrato de la configuración real: el tramo de los libros sin señal de edad no se llama «Infantil» (23/12: los
    textos salían para «pequeños lectores» con libros juveniles sin edad recomendada)."""
    def test_el_tramo_por_defecto_no_dice_infantil(self):
        cfg = gj.cargar()
        sin = {b['slug']: b['nombre'] for b in cfg['edad']['bandas'] if b.get('desde') is None}
        self.assertTrue(sin)
        for slug in (cfg['edad'].get('por_departamento') or {}).values():
            if slug in sin:
                self.assertNotRegex(gj.plano(sin[slug]), r'infantil', f'{slug}: un libro sin edad no es infantil a ciegas')


if __name__ == '__main__':
    unittest.main()
