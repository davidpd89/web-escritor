"""Contrato de datos previo a la PR (ADR 0013): ninguna categoría contradice lo que ya se sabe del libro. Nombra los libros
para que la carga aparte solo esos."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'tests')]
import amazon_rutas_catalogo as rutas_amazon  # noqa: E402
import coherencia_clasificacion as m  # noqa: E402
import reading_catalogue_store as store  # noqa: E402
import reading_taxonomy as taxonomy  # noqa: E402
from contrato_libros import incumplen  # noqa: E402


class CoherenciaDelCatalogo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location('reading_catalogue_coherencia_smoke', ROOT / 'scripts/build-reading-catalogue.py')
        cls.b = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.b)
        cls.data = store.load(ROOT / store.LEGACY)
        cls.b.index_categories(cls.data, reparto=False)
        cls.titulos = {b['id']: b.get('titulo') or '' for b in cls.data['libros']}
        cls.datos = m.datos_del_catalogo(cls.data['libros'], cls.data['libro_categorias'])

    def test_ninguna_ruta_contradice_un_veredicto(self):
        veredictos, malos = taxonomy.load_verdicts(), {}
        for bid, titulo in self.titulos.items():
            gen, fuente = m.criterio(titulo, veredictos.get(bid))
            rutas = [self.datos['rutas'][i] for i in self.datos['libros'].get(bid, ())]
            if fuente != 'veredicto' or not rutas:
                continue
            if m.es_comic(gen):
                if not any(map(m._ruta_comic, rutas)):
                    malos[bid] = 'cómic sin categoría de cómic'
                elif any(m.comic_desmentido(r, gen, titulo) for r in rutas):
                    malos[bid] = 'cómic de ficción en no ficción'
                continue
            fuera = {r for r in rutas if any(m.desmentido(g, gen) for g in m._generos(r))}
            if gen[0] in taxonomy.FICTION_GENRES and fuera and fuera != set(rutas):
                malos[bid] = 'fantasía o ciencia ficción desmentida'
        incumplen('categoría coherente con el veredicto', malos)

    def test_corregir_no_quita_la_categoria_a_nadie(self):
        antes = json.loads(rutas_amazon.SALIDA.read_text(encoding='utf-8'))['libros']
        incumplen('el libro conserva alguna categoría', {
            i: 'se queda sin categoría de Amazon' for i in self.titulos if antes.get(i) and not self.datos['libros'].get(i)})

    def test_no_se_recomienda_un_libro_ajeno_sin_genero_comun(self):
        """Compartir un tema o una categoría comercial no basta: con otro autor hace falta un género común y el formato."""
        pool = self.b.related_pool(self.data)
        malos, vistos = {}, 0
        # Una muestra y todos los que tratan de cómics sin serlo (formato_real), que son los delicados.
        sobre_comic = [b for b in pool['books'] if pool['genres'][b['id']] != pool['cats'][b['id']] & pool['genre_ids']]
        for libro in pool['books'][::400] + sobre_comic:
            mios = set(libro['autores'])
            for otro in self.b._related_base(self.data, libro)[0]:
                vistos += 1
                if not mios & set(otro['autores']) and not self.b.related_fit(pool['genres'][libro['id']], pool['genres'][otro['id']]):
                    malos[libro['id']] = f"recomienda {otro['id']}, de otro género o formato"
        self.assertGreater(vistos, 0)
        incumplen('relacionados del mismo género y formato', malos)


if __name__ == '__main__':
    unittest.main()
