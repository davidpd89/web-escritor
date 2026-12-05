"""Contrato del catálogo troceado con su consumidor externo (RRSS_DavidPorto).

5/12/2026: la novedad diaria de Pinterest (repo rrss-davidporto-CODE) leía `data/reading-catalogue.json` desde raw GitHub
y cayó con 404 al trocear el catálogo (#1702): ese día no hubo novedad ni redes. RRSS ahora reconstruye el catálogo con
`SISTEMA_DIARIO_PINTEREST/plan/prototipos/catalogo_web.py` y depende de ESTOS puntos, que no pueden cambiar sin tocarlo:

- carpeta `data/reading-catalogue/` con `meta.json`, `libro-categorias.json` y `libros/NN.json`;
- `meta.json['troceado']` con `formato`, `claves` y `orden`;
- 64 trozos, trozo = int(sha1(str(id))[:8], 16) % 64, nombre `%02d.json`.

Si este test falla porque cambias el formato, actualiza TAMBIÉN `catalogo_web.py` en RRSS (y su test_catalogo_web.py)
y deja el aviso en el PR. Si no, la novedad del día vuelve a caer.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as store  # noqa: E402


class ContratoRRSS(unittest.TestCase):
    def test_formato_que_lee_rrss(self):
        self.assertEqual(store.SHARDS, 'data/reading-catalogue')
        self.assertEqual((store.META, store.RELATIONS, store.BOOKS), ('meta.json', 'libro-categorias.json', 'libros'))
        self.assertEqual(store.SHARD_COUNT, 64)
        self.assertEqual(store.FORMAT, 'troceado-v1')

    def test_reparto_en_trozos_igual_que_rrss(self):
        # Valores calculados con la fórmula que copia catalogo_web._shard de RRSS.
        for book_id, esperado in (('1', '43.json'), ('9788401234567', '03.json'), ('abc', '54.json')):
            self.assertEqual(store.shard_name(book_id), esperado, 'cambió el reparto: revisa RRSS catalogo_web.py')


if __name__ == '__main__':
    unittest.main()
