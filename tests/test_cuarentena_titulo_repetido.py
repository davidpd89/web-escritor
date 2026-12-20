"""Control de la clase «cuarentena por título repetido» sobre el dato real (16/12/2026, jefe19).

isbn-9788470749919 e isbn-9788413197845 seguían apartadas porque la carga del 14/12 corrió con código anterior a #2269.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reparar_en_origen as origen  # noqa: E402
import reading_quarantine  # noqa: E402
import reading_catalogue_store as almacen  # noqa: E402
build_catalogo = reading_quarantine.build


class CuarentenaPorTituloRepetido(unittest.TestCase):
    def test_las_cuarentenas_por_titulo_repetido_del_dato_real_se_liberan_con_el_codigo_actual(self):
        # 16/12: isbn-9788470749919 e isbn-9788413197845 seguían en data/reading-quarantine.json porque la carga del
        # 14/12 corrió con código anterior a #2269 (los apartados solo se reprueban cuando cambia el código). Control
        # de la clase: ninguna ficha apartada POR TÍTULO REPETIDO puede seguir repitiéndolo con el generador de ahora,
        # junto a las publicadas con su mismo primer firmante; si alguna lo hiciera, el reparador está en deuda.
        apartadas = json.loads((ROOT / 'data/reading-quarantine.json').read_text(encoding='utf-8'))['libros']
        repetidas = [h['libro'] for h in apartadas if 'título repetido' in h.get('motivo', '')]
        if not repetidas:
            self.skipTest('ninguna ficha apartada por título repetido: nada que liberar')
        publicados = [b for b in almacen.load(ROOT / 'data/reading-catalogue.json')['libros'] if b.get('estado') == 'publicado']
        ids = {b['id'] for b in repetidas}
        # Por la forma corta del primer firmante: firmas distintas que se abrevian igual también chocan (20/12).
        corta = build_catalogo.author_stub
        firmantes = {corta(b['autores'][0]) for b in repetidas}
        lote = [b for b in publicados if b['autores'] and corta(b['autores'][0]) in firmantes and b['id'] not in ids]
        lote += [{**b, 'estado': 'publicado'} for b in repetidas]
        repetidos = origen.titulos_repetidos(origen.titulos_de(lote, build_catalogo.book_title))
        self.assertEqual({i: m for i, m in repetidos.items() if i in ids}, {}, 'sigue repitiendo con el código actual')
    # Fuera de la puerta de datos a propósito: lee el catálogo entero una vez y no atribuye fallo a un libro.

    def test_firmas_distintas_con_la_misma_forma_corta_no_repiten_titulo(self):
        # 20/12, carga 50567045622: «Departamento de Documentación Iberley» y «… de Iberley» se abrevian las dos a
        # «Departamento de…» y los dos «Supuestos prácticos…» acababan con el mismo <title>; se apartaban ambos.
        lote = [
            {'id': 'isbn-9791370117559', 'isbn13': '9791370117559', 'estado': 'publicado',
             'autores': ['Departamento de Documentación Iberley'],
             'titulo': 'Supuestos prácticos: Casos reales y soluciones - Cómo aplicar las reducciones en IRPF por rentas '
                       'del trabajo irregulares: Todas las claves para ... 18 de la LIRPF a través de casos prácticos'},
            {'id': 'isbn-9791370116712', 'isbn13': '9791370116712', 'estado': 'publicado',
             'autores': ['Departamento de Documentación de Iberley'],
             'titulo': 'Supuestos prácticos: Casos reales y soluciones - Cómo extinguir un contrato en el servicio del '
                       'hogar familiar: Casos prácticos sobre el despido o la extinción del contrato de empleados de hogar'},
        ]
        titulos = origen.titulos_de(lote, build_catalogo.book_title)
        self.assertEqual(origen.titulos_repetidos(titulos), {}, titulos)
        for b in lote:  # El autor no se pierde: va entero o en su forma corta.
            self.assertTrue(build_catalogo.author_in_title(b, titulos[b['id']]), titulos[b['id']])
        # title_siblings (la generación real) agrupa igual que titulos_de.
        data = {'libros': lote}
        self.assertEqual({x['id'] for x in build_catalogo.title_siblings(data, lote[0])}, {b['id'] for b in lote})


if __name__ == '__main__':
    unittest.main()