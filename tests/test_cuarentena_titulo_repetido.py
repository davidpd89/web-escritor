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
        firmantes = {b['autores'][0] for b in repetidas}
        lote = [b for b in publicados if b['autores'] and b['autores'][0] in firmantes and b['id'] not in ids]
        lote += [{**b, 'estado': 'publicado'} for b in repetidas]
        repetidos = origen.titulos_repetidos(origen.titulos_de(lote, build_catalogo.book_title))
        self.assertEqual({i: m for i, m in repetidos.items() if i in ids}, {}, 'sigue repitiendo con el código actual')
    # Fuera de la puerta de datos a propósito: lee el catálogo entero una vez y no atribuye fallo a un libro.


if __name__ == '__main__':
    unittest.main()