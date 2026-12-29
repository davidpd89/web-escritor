"""Coherencia entre la categoría de Amazon y lo que ya se sabe del libro (ADR 0013). Un test por clase de fallo con
libros sintéticos y el contrato sobre el catálogo real: ninguna excepción por título ni por ISBN."""
import importlib.util
import json
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import amazon_rutas_catalogo as rutas_amazon  # noqa: E402
import canales_comunidad  # noqa: E402
import coherencia_clasificacion as m  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
import reading_taxonomy as taxonomy  # noqa: E402

COMIC, MODA = '|||comic-y-manga', 'arte-y-fotografia|diseno-y-moda||historia-y-ensayo'
FANTASIA, LITERARIA = 'fantasia|paranormal-y-urbana||novela', 'contemporanea-y-literaria|literaria||novela'
HISTORIA, INFANTIL = 'historia|mundial||historia-y-ensayo', 'infantil|humor||infantil-y-juvenil'


def modulo(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b


def datos(*rutas):
    return {'rutas': list(rutas), 'libros': {'x': list(range(len(rutas)))}, 'heredadas': [],
            'nombres': {k: {} for k in ('tipo', 'gen', 'sub', 'grande')}}


def corrige(rutas, titulo='Un libro', gen=None, gpt=None, coincide=False, motivo='Lo dice la sinopsis'):
    out = m.aplicar(datos(*rutas), {'x': titulo}, {'x': {'gen': gen}} if gen else {},
                    {'x': {'genero_gpt': gpt, 'coincide': coincide, 'motivo': motivo}} if gpt else {})
    return [out['rutas'][i] for i in out['libros']['x']], out


class Metodos(unittest.TestCase):
    def test_manga_en_un_estante_de_arte_pasa_a_comic(self):
        for caso in ({'gen': ['comic-y-novela-grafica', 'fantasia']}, {'titulo': 'Serie, vol 3 (Manga Shonen)'},
                     {'gpt': 'Cómic y novela gráfica'}):
            rutas, out = corrige([MODA], **caso)
            self.assertEqual(rutas, [COMIC], caso)
            self.assertEqual(out['coherencia']['x']['retiradas'], [MODA])
            self.assertEqual(out['principal']['x'], 'comic-y-manga')

    def test_ensayo_sobre_comic_no_es_comic(self):
        self.assertEqual(corrige([MODA], gen=['arte-y-diseno', 'comic-y-novela-grafica'])[0], [MODA])

    def test_novela_realista_sale_de_fantasia_y_conserva_lo_demas(self):
        for caso in ({'gen': ['novela-historica']}, {'gpt': 'Novela histórica'}):
            self.assertEqual(corrige([FANTASIA, LITERARIA], **caso)[0], [LITERARIA], caso)

    def test_generos_vecinos_y_formas_no_se_tocan(self):
        for gen in (['fantasia'], ['terror'], ['romantasy'], ['relatos'], ['clasicos'], ['infantil']):
            self.assertEqual(corrige([FANTASIA, LITERARIA], gen=gen)[0], [FANTASIA, LITERARIA], gen)
        self.assertEqual(corrige([FANTASIA], gpt='Romance')[0], [FANTASIA])

    def test_novela_en_no_ficcion_y_al_reves(self):
        self.assertEqual(corrige([HISTORIA, LITERARIA], gen=['novela-historica'])[0], [LITERARIA])
        self.assertEqual(corrige([HISTORIA, LITERARIA], gen=['historia'])[0], [HISTORIA])

    def test_una_sola_opinion_no_saca_un_libro_de_novela_pero_lo_manda_a_la_cola(self):
        rutas, out = corrige([LITERARIA], gpt='Historia')
        self.assertEqual(rutas, [LITERARIA])
        opinion = {'x': {'genero_gpt': 'Historia', 'coincide': False, 'motivo': 'Lo dice la sinopsis'}}
        self.assertEqual(m.dudosos(out, {'x': ''}, {}, opinion), {'x'})
        self.assertEqual(m.dudosos(out, {'x': ''}, {'x': {'gen': ['narrativa']}}, opinion), set())  # ya revisado

    def test_contradiccion_de_amazon_sin_mas_datos_va_a_la_cola_sin_tocarse(self):
        rutas, out = corrige([HISTORIA, LITERARIA])
        self.assertEqual(rutas, [HISTORIA, LITERARIA])
        self.assertEqual(m.dudosos(out, {'x': ''}, {}, {}), {'x'})

    def test_sin_criterio_o_sin_motivo_manda_amazon(self):
        self.assertEqual(corrige([MODA])[0], [MODA])
        self.assertEqual(corrige([MODA], gpt='Cómic y novela gráfica', motivo='')[0], [MODA])

    def test_manda_el_veredicto_sobre_la_opinion(self):
        self.assertEqual(corrige([FANTASIA, LITERARIA], gen=['fantasia'], gpt='Novela histórica')[0], [FANTASIA, LITERARIA])

    def test_nunca_deja_un_libro_sin_ruta_ni_borra_infantil(self):
        self.assertTrue(corrige([FANTASIA], gen=['narrativa'])[0])
        self.assertIn(INFANTIL, corrige([INFANTIL, HISTORIA], gen=['narrativa'])[0])

    def test_idempotente_y_no_toca_la_entrada(self):
        entrada = datos(MODA)
        copia, veredicto = json.dumps(entrada), {'x': {'gen': ['comic-y-novela-grafica']}}
        una = m.aplicar(entrada, {'x': 't'}, veredicto, {})
        self.assertEqual(json.dumps(entrada), copia)
        dos = m.aplicar(una, {'x': 't'}, veredicto, {})
        self.assertEqual({k: una[k] for k in ('rutas', 'libros', 'principal', 'coherencia')},
                         {k: dos[k] for k in ('rutas', 'libros', 'principal', 'coherencia')})


class Derivados(unittest.TestCase):
    """Cada pieza que enseña o usa la categoría parte de la corregida."""

    def test_los_canales_reciben_la_categoria_corregida(self):
        libros = [{'id': 'x', 'titulo': 'Serie, vol 3'}]
        web = canales_comunidad.rutas_por_libro(datos(MODA), libros, [], {'x': {'gen': ['comic-y-novela-grafica']}}, {})
        self.assertTrue(web['x'] and all(c[0] == 'comic-y-manga' for c in web['x']), web)

    def test_un_genero_de_gpt_se_resuelve_igual_sin_el_catalogo_al_lado(self):
        """El publicador de Telegram baja solo scripts/ y config/."""
        pares = taxonomy.asked_genres()
        self.assertGreater(len(pares), len(taxonomy.LEGACY_GPT_NAMES), 'hace falta el catálogo para comparar')
        try:
            taxonomy.gpt_genre_id.cache_clear()
            with mock.patch.object(taxonomy, 'asked_genres',
                                   return_value=tuple((i, n) for n, i in taxonomy.LEGACY_GPT_NAMES.items())):
                sueltos = {n: taxonomy.gpt_genre_id(n) for _, n in pares}
        finally:
            taxonomy.gpt_genre_id.cache_clear()
        self.assertEqual(sueltos, {n: i for i, n in pares})

    def test_la_segunda_opinion_retira_la_fantasia_que_solo_venia_de_amazon(self):
        catalogo = {'categorias': [{'id': i, 'nombre': i, 'tipo': 'genero'} for i in ('fantasia', 'novela-historica')],
                    'libros': [{'id': 'x', 'titulo': 'El general', 'categorias_amazon': ['Literatura y ficción > Fantasía']}],
                    'libro_categorias': [{'libro_id': 'x', 'categoria_id': 'fantasia'}]}
        taxonomy.apply_second_opinion(catalogo, {'x': {'fantasia'}}, {
            'x': {'genero_gpt': 'Novela histórica', 'publico_gpt': '', 'coincide': False, 'motivo': 'Los últimos días de Bolívar'}})
        self.assertEqual({r['categoria_id'] for r in catalogo['libro_categorias']}, {'novela-historica'})

    def test_los_temas_de_estante_se_van_de_la_ficcion_y_se_quedan_en_la_no_ficcion(self):
        self.assertIn('tema-arte-y-diseno', taxonomy.shelf_themes({'comic-y-novela-grafica', 'fantasia'}))
        self.assertEqual(taxonomy.shelf_themes({'arte-y-diseno'}), set())
        self.assertEqual(taxonomy.shelf_themes({'comic-y-novela-grafica', 'historia'}), set())
        self.assertFalse({'tema-religion', 'tema-poder-y-politica'} & taxonomy.SHELF_THEMES)

    def test_la_cola_de_veredictos_empieza_por_los_contradictorios(self):
        cola = modulo('veredictos_coherencia', 'reading-classification-verdicts.py')
        libros = {i: {'id': i} for i in 'abc'}
        self.assertEqual(cola.prioridad(['a', 'b', 'c'], libros, date(2026, 12, 29), {'a'}, {'a', 'c'}), ['c', 'b', 'a'])
        with mock.patch.object(m, 'datos_del_catalogo', side_effect=ValueError('roto')):
            self.assertEqual(cola.contradictorios({'libros': [], 'libro_categorias': []}), set())  # la cola sigue


class Catalogo(unittest.TestCase):
    """Contrato sobre el catálogo real y sobre los relacionados que salen de él."""

    @classmethod
    def setUpClass(cls):
        cls.b = modulo('reading_catalogue_coherencia', 'build-reading-catalogue.py')
        cls.data = store.load(ROOT / store.LEGACY)
        cls.b.index_categories(cls.data, reparto=False)
        cls.titulos = {b['id']: b.get('titulo') or '' for b in cls.data['libros']}
        cls.datos = m.datos_del_catalogo(cls.data['libros'], cls.data['libro_categorias'])

    def test_ninguna_ruta_contradice_un_veredicto(self):
        veredictos, malos = taxonomy.load_verdicts(), []
        for bid in self.titulos:
            gen = tuple(g for g in (veredictos.get(bid) or {}).get('gen') or () if g != 'infantil')
            rutas = [self.datos['rutas'][i] for i in self.datos['libros'].get(bid, ())]
            if not gen or not rutas:
                continue
            if m.es_comic(gen) and not any(map(m._ruta_comic, rutas)):
                malos.append((bid, 'cómic sin categoría de cómic'))
            retiradas = {r for r in rutas if any(m.desmentido(g, gen) for g in m._generos(r))}
            if gen[0] in taxonomy.FICTION_GENRES and not m.es_comic(gen) and retiradas and retiradas != set(rutas):
                malos.append((bid, 'fantasía o ciencia ficción desmentida'))
        self.assertEqual(malos[:10], [])

    def test_corregir_no_quita_la_categoria_a_nadie(self):
        antes = json.loads(rutas_amazon.SALIDA.read_text(encoding='utf-8'))['libros']
        self.assertEqual([i for i in self.titulos if antes.get(i) and not self.datos['libros'].get(i)], [])

    def test_no_se_recomienda_un_libro_ajeno_sin_genero_comun(self):
        """Compartir un tema o una categoría comercial no basta: con otro autor hace falta un género común y el formato."""
        pool = self.b.related_pool(self.data)
        malos, vistos = [], 0
        for libro in pool['books'][::400]:
            mios = set(libro['autores'])
            for otro in self.b._related_base(self.data, libro)[0]:
                vistos += 1
                if not mios & set(otro['autores']) and not self.b.related_fit(pool['genres'][libro['id']], pool['genres'][otro['id']]):
                    malos.append((libro['id'], otro['id']))
        self.assertGreater(vistos, 0)
        self.assertEqual(malos[:10], [])

    def test_related_fit(self):
        fit, comic = self.b.related_fit, m.COMIC
        self.assertTrue(fit({'romance'}, {'romance', 'humor'}))
        self.assertFalse(fit({'romance'}, {'historia'}))
        self.assertFalse(fit({comic, 'fantasia'}, {'fantasia'}))  # un manga y una novela
        self.assertTrue(fit(set(), {'historia'}))  # sin dato no se descarta


if __name__ == '__main__':
    unittest.main()
