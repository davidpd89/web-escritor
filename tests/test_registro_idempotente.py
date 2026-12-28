"""El registro que escribe build-reading-catalogue es idempotente: dos pasadas dan lo mismo.

Con el filtro por prefijo, un id generado fuera de esos prefijos (reading-autores-creditos-fotos) se arrastraba de la
pasada anterior y se añadía otra vez: regenerar-pr de #1793 caía con «Catálogo desactualizado: content-registry».
"""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('registro_builder', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def _e(id_, **extra):
    return {'id': id_, 'url': '/' + id_ + '/', **extra}


class RegistroIdempotente(unittest.TestCase):
    def test_dos_pasadas_dan_lo_mismo_con_ids_fuera_de_los_prefijos(self):
        generadas = [_e('reading-book-a'), _e('reading-autores-creditos-fotos'), _e('reading-page-autores-2')]
        previo = [_e('home'), _e('reading-book-viejo')]
        una = builder.merge_registry(previo, generadas)
        dos = builder.merge_registry(una, generadas)
        self.assertEqual(una, dos)
        self.assertEqual([e['id'] for e in dos].count('reading-autores-creditos-fotos'), 1)

    def test_conserva_ajenas_y_retira_las_que_ya_no_se_generan(self):
        previo = [_e('home'), _e('reading-book-viejo'), _e('reading-book-a', label='antes')]
        merged = builder.merge_registry(previo, [_e('reading-book-a', label='ahora')])
        por_id = {e['id']: e for e in merged}
        self.assertEqual(por_id['home'], _e('home'))
        self.assertEqual(por_id['reading-book-a']['label'], 'ahora')
        self.assertEqual(por_id['reading-book-viejo']['status'], 'deprecated')
        self.assertEqual(len(merged), 3)

    def test_lo_que_deja_de_generarse_no_se_arrastra(self):
        # Sagas, categorías y «parecidos» que salen: declaradas como retiradas, sin página ni sitemap.
        ids = ['reading-saga-x', 'reading-category-x', 'reading-parecidos-x', 'reading-pantalla-x']
        for e in builder.merge_registry([_e(i, sourceFile='recomendaciones/x/index.html') for i in ids], []):
            self.assertEqual((e['status'], e['sourceFile'], e['sitemap']), ('deprecated', '', False), e['id'])

    def test_todo_lo_generado_del_registro_tiene_prefijo(self):
        # Una familia nueva de páginas sin su prefijo pasa meses en verde y tumba la carga el día que pierde la primera.
        entradas = json.loads((ROOT / 'data/content-registry.json').read_text(encoding='utf-8'))['entries']
        fijas = {'reading-autores-creditos-fotos', 'reading-policy'}  # siempre existen
        sueltas = [e['id'] for e in entradas if e['id'].startswith('reading-') and e['id'] not in fijas
                   and not e['id'].startswith(builder.GENERATED_ID_PREFIXES)]
        self.assertEqual(sueltas, [])

    def test_la_descripcion_no_se_queda_en_una_frase_minima(self):
        # 28/12: «Haikyu. …» dejaba la descripción de la página en «Haikyu.».
        texto = 'Haikyu. El manga de Haruichi Furudate sobre voleibol tiene serie y películas. ' + 'Otra frase más. ' * 12
        self.assertEqual(builder.first_sentence(texto), 'Haikyu. El manga de Haruichi Furudate sobre voleibol tiene serie y películas.')
        self.assertEqual(builder.first_sentence('Corta.'), 'Corta.')
        larga = 'Una primera frase con todo lo que hace falta para entender la página. Y otra.'
        self.assertEqual(builder.first_sentence(larga), larga[:-7].strip())
        self.assertLessEqual(len(builder.first_sentence('Haikyu. ' + 'palabra ' * 60)), 160)

    def test_ningun_id_repetido(self):
        generadas = [_e('reading-book-a'), _e('reading-autores-creditos-fotos')]
        merged = builder.merge_registry(builder.merge_registry([], generadas), generadas)
        ids = [e['id'] for e in merged]
        self.assertEqual(len(ids), len(set(ids)))


if __name__ == '__main__':
    unittest.main()
