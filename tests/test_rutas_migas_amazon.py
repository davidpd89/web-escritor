"""Taxonomía de Amazon en todo el catálogo (David, 22/12): las migas (`categorias_amazon`) se convierten en rutas
Tipo > Género > Subgénero con una sola regla en la entrada (`amazon_rutas_catalogo.aplicar_migas`), la misma en el
generador y en el builder; lo que sale de las categorías de antes queda marcado en `heredadas`. Un test por método
con un árbol sintético (nodos reales de config/generos-jerarquia.json) y el contrato sobre la carga real."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_rutas_catalogo as m  # noqa: E402

RUTAS = ROOT / 'data' / 'reading-amazon-rutas.json'
ARBOL = {
    '902674031': ('Literatura y ficción', m.RAIZ),
    '14177618031': ('Ficción por género', '902674031'),
    'F1': ('Fantasía', '14177618031'),
    'F2': ('Épica', 'F1'),
    '902516031': ('Cómics, manga y novelas gráficas', m.RAIZ),
    '28166967031': ('Cómics y novelas gráficas', '902516031'),
    'S1': ('Superhéroes', '28166967031'),
    'K1': ('Sin tipo', m.RAIZ),
}


def builder():
    spec = importlib.util.spec_from_file_location('reading_catalogue_migas', ROOT / 'scripts' / 'build-reading-catalogue.py')
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b


def datos_base():
    """Unas rutas como las del generador: x por el barrido (Superhéroes), h heredada (de sus categorías de antes)."""
    rutas = m.Rutas(ARBOL)
    indice, nombres_migas = m.indice_migas(rutas)
    sup = rutas.texto(['902516031', '28166967031', 'S1'])
    vivos = m.valores_de([sup])
    nombres = {k: {v: n for v, n in nombres_migas[k].items() if v in vivos[k]} for k in nombres_migas}
    return rutas, {'fuente': {'libros': 4}, 'nombres': nombres, 'rutas': [sup], 'libros': {'x': [0], 'h': [0]},
                   'heredadas': ['h'], 'migas': indice, 'migas_nombres': nombres_migas}


class Metodos(unittest.TestCase):
    def setUp(self):
        self.rutas, self.datos = datos_base()
        self.indice = self.datos['migas']

    def test_niveles_contenedor_al_final_queda_en_su_tipo(self):
        self.assertEqual(self.rutas.niveles(['902516031', '28166967031']), ('comic-y-manga', []))
        self.assertEqual(self.rutas.niveles(['902674031', '14177618031']), ('novela', []))
        self.assertEqual(self.rutas.niveles(['902674031', '14177618031', 'F1'])[1][0], 'Fantasía')

    def test_indice_migas_con_nombres_largos_y_sin_nodos_repetidos(self):
        self.assertEqual(self.indice['Literatura y ficción > Ficción por género > Fantasía'], 'fantasia|||novela')
        self.assertTrue(self.indice['Literatura y ficción > Ficción por género > Fantasía > Épica'].startswith('fantasia|epica|'))
        self.assertNotIn('Sin tipo', self.indice)  # sin tipo de libro no hay ruta
        # «Ficción por género» da lo mismo que su padre: no entra, ruta_de_miga sube a «Literatura y ficción».
        self.assertNotIn('Literatura y ficción > Ficción por género', self.indice)
        self.assertEqual(self.indice['Literatura y ficción'], '|||novela')

    def test_ruta_de_miga_exacta_antecesor_libros_y_desconocida(self):
        r = lambda miga: m.ruta_de_miga(self.indice, miga)
        self.assertEqual(r('Literatura y ficción > Ficción por género > Fantasía'), 'fantasia|||novela')
        self.assertEqual(r('Libros > Literatura y ficción > Ficción por género > Fantasía'), 'fantasia|||novela')
        self.assertEqual(r('Literatura y ficción > Ficción por género > Fantasía > Nodo nuevo'), 'fantasia|||novela')
        self.assertEqual(r('Literatura y ficción > Ficción por género'), '|||novela')
        self.assertEqual(r('Tienda Kindle > eBooks'), '')
        self.assertEqual(r(''), '')

    def test_valores_de_por_faceta(self):
        self.assertEqual(m.valores_de(['a|b|c,d|novela', '|||comic']), {'tipo': {'a'}, 'gen': {'b'}, 'sub': {'c', 'd'}})

    def test_domina_y_sin_prefijos(self):
        self.assertTrue(m._domina('fantasia|||novela', 'fantasia|epica|x|novela'))
        self.assertTrue(m._domina('|||novela', 'fantasia|||novela'))
        self.assertFalse(m._domina('fantasia|||novela', 'fantasia|||comic'))
        self.assertFalse(m._domina('terror|||novela', 'fantasia|epica||novela'))
        self.assertFalse(m._domina('a|b|x|novela', 'a|b|y|novela'))
        self.assertEqual(m.sin_prefijos({'|||novela', 'fantasia|||novela', 'fantasia|epica||novela', 'terror|||novela'}),
                         ['fantasia|epica||novela', 'terror|||novela'])

    def test_aplicar_migas_heredada_se_sustituye_y_barrido_se_suma(self):
        antes = json.dumps(self.datos, sort_keys=True)
        fantasia = 'Literatura y ficción > Ficción por género > Fantasía'
        out = m.aplicar_migas(self.datos, {'h': [fantasia], 'x': [fantasia], 'n': [fantasia], 'k': ['Tienda Kindle']})
        self.assertEqual(json.dumps(self.datos, sort_keys=True), antes)  # no toca los de entrada
        textos = lambda bid: sorted(out['rutas'][i] for i in out['libros'][bid])
        self.assertEqual(textos('h'), ['fantasia|||novela'])  # la heredada se va
        self.assertEqual(len(textos('x')), 2)  # el barrido se queda y se suma la miga
        self.assertEqual(textos('n'), ['fantasia|||novela'])  # sin ruta antes: entra por la miga
        self.assertNotIn('k', out['libros'])  # miga que no casa: no se inventa
        self.assertEqual(out['heredadas'], [])
        self.assertEqual(out['nombres']['tipo'].get('fantasia'), 'Fantasía')  # nombre sacado de migas_nombres
        self.assertEqual((out['fuente']['con_migas'], out['fuente']['heredadas'], out['fuente']['sin_ruta']), (3, 0, 1))

    def test_aplicar_migas_sin_migas_conserva_y_sin_tabla_no_hace_nada(self):
        out = m.aplicar_migas(self.datos, {})
        self.assertEqual(out['heredadas'], ['h'])
        self.assertEqual(set(out['libros']), {'x', 'h'})
        sin_tabla = {k: v for k, v in self.datos.items() if k != 'migas'}
        self.assertIs(m.aplicar_migas(sin_tabla, {'h': ['Literatura y ficción']}), sin_tabla)


class Builder(unittest.TestCase):
    def test_set_route_ages_fija_migas_y_amazon_routes_las_aplica(self):
        b = builder()
        _rutas, datos = datos_base()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'rutas.json'
            path.write_text(json.dumps({**datos, 'grandes': [list(g) for g in _rutas.grandes]}, ensure_ascii=False), encoding='utf-8')
            b.AMAZON_ROUTES_PATH = path
            b.set_route_ages([{'id': 'h', 'categorias_amazon': ['Literatura y ficción > Ficción por género > Fantasía']}, {'id': 'x'}])
            self.assertEqual(b.ROUTE_MIGAS, {'h': ['Literatura y ficción > Ficción por género > Fantasía']})
            data = b.amazon_routes()
            self.assertEqual(data['heredadas'], frozenset())
            vals = [data['values'][i] for i in data['books']['h']]
            self.assertEqual([v['tipo'] for v in vals], [['fantasia']])
            b.set_route_ages([{'id': 'x'}])  # sin migas: vuelve la heredada (la caché se limpia)
            self.assertEqual(b.amazon_routes()['heredadas'], frozenset({'h'}))


@unittest.skipUnless(RUTAS.exists(), 'sin rutas de Amazon')
class ContratoCargaReal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads(RUTAS.read_text(encoding='utf-8'))

    def test_tabla_de_migas_y_heredadas_presentes(self):
        self.assertGreaterEqual(self.raw['schema_version'], 2)
        self.assertGreater(len(self.raw['migas']), 1000)
        self.assertTrue(set(self.raw['heredadas']) <= set(self.raw['libros']))

    def test_la_tabla_da_rutas_conocidas(self):
        for k, pos in (('tipo', 0), ('gen', 1), ('sub', 2)):
            conocidos = set(self.raw['nombres'][k]) | set(self.raw['migas_nombres'][k])
            usados = {v for t in self.raw['migas'].values() for v in filter(None, t.split('|')[pos].split(','))}
            self.assertEqual(usados - conocidos, set(), k)

    def test_aplicar_otra_vez_no_cambia_nada(self):
        """Regla estable: aplicarla sobre su propia salida deja las rutas igual. No se compara con el JSON guardado: el
        lector de Amazon trae migas nuevas cada día (#2883) y el builder ya las aplica sin regenerarlo."""
        libros = []
        for p in sorted((ROOT / 'data' / 'reading-catalogue' / 'libros').glob('*.json')):
            libros += json.loads(p.read_text(encoding='utf-8'))
        migas = {b['id']: b['categorias_amazon'] for b in libros if b.get('categorias_amazon')}
        una = m.aplicar_migas(self.raw, migas)
        dos = m.aplicar_migas(una, migas)
        self.assertEqual(dos['heredadas'], una['heredadas'])
        self.assertEqual(dos['libros'], una['libros'])
        self.assertEqual(dos['rutas'], una['rutas'])
        self.assertLessEqual(set(una['heredadas']), set(self.raw['heredadas']))

    def test_ningun_libro_publicado_se_queda_sin_categoria(self):
        """David, 24/12: todos los libros con la clasificación de Amazon (4.344 no tenían ninguna y no salían al filtrar)."""
        generos, publicados = {}, []
        for r in json.loads((ROOT / 'data' / 'reading-catalogue' / 'libro-categorias.json').read_text(encoding='utf-8')):
            generos.setdefault(r['libro_id'], set()).add(r['categoria_id'])
        migas = {}
        for p in sorted((ROOT / 'data' / 'reading-catalogue' / 'libros').glob('*.json')):
            for b in json.loads(p.read_text(encoding='utf-8')):
                if b.get('estado') == 'publicado':
                    publicados.append(b['id'])
                if b.get('categorias_amazon'):
                    migas[b['id']] = b['categorias_amazon']
        out = m.aplicar_equivalencias(m.aplicar_migas(self.raw, migas), generos)
        # Los libros nuevos de una carga no paran la publicación por esto: se admite un resto mínimo y visible.
        sin = [i for i in publicados if not out['libros'].get(i)]
        self.assertLess(len(sin), max(5, len(publicados) // 500), sin[:20])

    def test_las_equivalencias_usan_categorias_que_existen(self):
        tabla = json.loads(m.EQUIVALENCIAS.read_text(encoding='utf-8'))
        rutas = [r for _g, r in tabla['primero']] + [r for k in ('generos', 'genericos') for rs in tabla[k].values() for r in rs]
        tipos = {g[0] for g in self.raw['grandes']}
        for ruta in rutas:
            gen, sub, _subsub, tipo = ruta.split('|')
            self.assertIn(tipo, tipos, ruta)
            self.assertTrue(not gen or gen in self.raw['nombres']['tipo'], ruta)
            self.assertTrue(not sub or sub in self.raw['nombres']['gen'], ruta)


class Equivalencias(unittest.TestCase):
    def datos(self):
        return {'libros': {'a': [0]}, 'rutas': ['terror|||novela'], 'heredadas': [], 'fuente': {'libros': 3},
                'nombres': {'tipo': {'terror': 'Terror', 'fantasia': 'Fantasía', 'infantil': 'Infantil'}, 'gen': {}, 'sub': {}}}

    def test_solo_a_los_que_no_tienen_y_quedan_como_heredadas(self):
        out = m.aplicar_equivalencias(self.datos(), {'a': {'fantasia'}, 'b': {'fantasia', 'humor'}, 'c': {'infantil', 'fantasia'}, 'd': {'adultos'}})
        rutas = {k: [out['rutas'][i] for i in v] for k, v in out['libros'].items()}
        self.assertEqual(rutas, {'a': ['terror|||novela'], 'b': ['fantasia|||novela'], 'c': ['infantil|||infantil-y-juvenil']})
        self.assertEqual(out['heredadas'], ['b', 'c'])

    def test_la_categoria_de_amazon_sustituye_a_la_equivalente(self):
        out = m.aplicar_equivalencias(self.datos(), {'b': {'fantasia'}})
        out = m.aplicar_migas({**out, 'migas': {'Terror': 'terror|||novela'}}, {'b': ['Terror']})
        self.assertEqual([out['rutas'][i] for i in out['libros']['b']], ['terror|||novela'])
        self.assertEqual(out['heredadas'], [])


if __name__ == '__main__':
    unittest.main()
