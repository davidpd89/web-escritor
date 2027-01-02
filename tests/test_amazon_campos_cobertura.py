import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import amazon_campos_cobertura as cob  # noqa: E402


def test_counts_fields_from_saved_records_and_flags_broken_ones():
    registros = cob.filas({'a': {'asin': 'X', 'ficha': {'paginas': 200, 'saga': None}, 'estado': 'ok',
                                 'sinopsis_amazon': 'Informar de un problema con este producto', 'sinopsis_v': 2},
                           'b': {'asin': 'Y', 'ficha': {}, 'valoracion': {'puntuacion': 7}}})
    cuenta = cob.campos(registros)
    assert cuenta['asin'] == 2 and cuenta['ficha'] == 1 and cuenta['ficha.paginas'] == 1
    assert 'ficha.saga' not in cuenta  # vacío no cuenta como capturado
    malos = cob.rotos(registros)
    assert malos['sinopsis_amazon: carrusel de detalles en vez de descripción'] == 1
    assert malos['valoracion: nota fuera de 1-5'] == 1


def test_listing_rating_is_text():
    # El barredor de listados guarda la nota como la pinta Amazon («4,7»), no como dict.
    malos = cob.rotos(cob.filas({'a': {'valoracion': '4,7'}, 'b': {'valoracion': '9,0'}, 'c': {'valoracion': None}}))
    assert malos['valoracion: nota fuera de 1-5'] == 1


def test_doc_block_is_replaced_between_markers():
    with tempfile.TemporaryDirectory() as carpeta:
        _bloque_en(Path(carpeta))


def _bloque_en(tmp_path):
    doc = tmp_path / 'd.md'
    doc.write_text(f'antes\n{cob.INICIO}\nviejo\n{cob.FIN}\ndespués\n', encoding='utf-8')
    cob.escribir_doc('nuevo\n', doc)
    assert doc.read_text(encoding='utf-8') == f'antes\n{cob.INICIO}\nnuevo\n{cob.FIN}\ndespués\n'
    assert 'sin datos' in cob.informe(tmp_path)


def test_mide_las_fichas_enteras_y_todo_el_fondo():
    import gzip
    import json
    with tempfile.TemporaryDirectory() as carpeta:
        raiz = Path(carpeta)
        completas = raiz / '.local/reading-amazon-audit/completas'
        completas.mkdir(parents=True)
        (completas / 'A.json.gz').write_bytes(gzip.compress(json.dumps({'bloque': {'titulo': 'T'}}).encode()))
        fondo = raiz / '.local/amazon-listados/fondo.jsonl'
        fondo.parent.mkdir(parents=True)
        fondo.write_text('["9", {"asin": "A"}]\n["9", {"asin": "A", "titulo": "T"}]\n["8", {"asin": "B"}]\n{roto', encoding='utf-8')
        total, fichas = cob.muestra_fichas(completas)
        assert total == 1 and fichas == [{'titulo': 'T'}]
        assert cob.campos(cob.filas_fondo(fondo))['asin'] == 2
