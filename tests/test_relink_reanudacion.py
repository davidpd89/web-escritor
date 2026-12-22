"""Los datos recuperados reciben los mismos reparadores offline que las altas."""
import importlib.util
import json
import sys
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('refresh_relink', ROOT / 'scripts/refresh-reading-catalogue.py')
refresh = importlib.util.module_from_spec(spec)
spec.loader.exec_module(refresh)


class MontajeAlcanzado(Exception):
    pass


@pytest.mark.parametrize('origen', ['pr', 'checkpoint'])
def test_reanudar_sin_consulta_enlaza_sello(tmp_path, origen):
    data = tmp_path / 'data'
    data.mkdir()
    catalogue = {'schema_version': 1, 'categorias': [], 'libro_categorias': [],
                 'libros': [{'id': 'isbn-9788412345674', 'estado': 'publicado',
                             'titulo': 'Un libro', 'editorial': 'Amarante'}]}
    for name, value in {
        'reading-catalogue.json': catalogue,
        'reading-publishers.json': {'editoriales': [{'nombre': 'Amarante', 'slug': 'amarante'}]},
        'editoriales.json': {'editoriales': []},
        'reading-intake-config.json': {'autopublish': True},
    }.items():
        (data / name).write_text(json.dumps(value), encoding='utf-8')
    branch = 'automation/reading-catalogue-pendiente'
    with ExitStack() as stack:
        def mock(obj, name, **kwargs):
            return stack.enter_context(patch.object(obj, name, **kwargs))
        mock(refresh, 'ROOT', new=tmp_path)
        mock(refresh.subprocess, 'check_output', return_value='')
        mock(refresh, 'reconcile_deploy')
        mock(refresh.gh_listas, 'lista', return_value=[])
        mock(refresh, 'pending_batches', return_value=[branch] if origen == 'pr' else [])
        mock(refresh, 'reconcile_pending', return_value=branch)
        mock(refresh.publisher, 'resume_pending', return_value='carry')
        mock(refresh.publisher.publication, 'gh', return_value='{"number": 1}')
        mock(refresh, 'sin_tiempo_para_trasladar', return_value=False)
        mock(refresh, 'checkpoints', return_value=['automation/reading-datos-pendiente'])
        mock(refresh, 'carry', return_value=[])
        mock(refresh, 'motivo_para_consultar', return_value=None)  # mismo día, con altas y barrido al día: sin consultar
        mock(refresh, 'report_skipped')
        mock(refresh, 'chain_report')
        mock(refresh, 'exigir_tiempo')
        mock(refresh.cover_store, 'reconcile_local')
        mock(refresh, 'conservar_publicados')
        mock(refresh, 'fichas_de_autor_y_sello', return_value=[])  # sus fases: test_carga_recuperada_autores_sellos
        mock(refresh.reading_quarantine, 'apply', side_effect=MontajeAlcanzado)
        amazon = mock(refresh, 'amazon_intake', side_effect=AssertionError('No consultar Amazon'))
        with pytest.raises(MontajeAlcanzado):
            refresh.refresh(publish=True)
        amazon.assert_not_called()
    result = refresh.catalogue_store.load(data / 'reading-catalogue.json')
    assert result['libros'][0].get('editorial_catalogo_slug') == 'amarante'
    assert result['categorias']  # También corre el reparador de clasificación derivada.
    import catalogo_amazon
    before = json.dumps(result, sort_keys=True)
    assert catalogo_amazon.reparar_local(result, tmp_path) == {'sellos_reenlazados': 0}
    assert json.dumps(result, sort_keys=True) == before
