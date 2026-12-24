"""t16 (24/12): la auditoría semanal de enlaces cabe en su job y sigue comprobando el almacén de portadas.

broken-links.yml pedía a lychee las ~64.700 portadas del almacén de una en una (host-concurrency 1, 750 ms): más de
13 h, cancelado a los 120 min en 5 de 6 semanas (run 50757658398). Ahora lychee excluye el almacén siempre y
scripts/check_store_covers.py lo audita con la lista del repositorio y una muestra servida por Pages.
"""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_store_covers as csc  # noqa: E402

spec = importlib.util.spec_from_file_location('selector', ROOT / 'scripts/select-link-check-inputs.py')
selector = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selector)

SHA = 'a' * 64


def _manifiesto(root, archivos, almacen=None):
    data = {'base_url': 'https://u.github.io/portadas', 'archivos': archivos, 'sha256': {n: SHA for n in archivos}}
    if almacen:
        data.update(almacenes=['https://u.github.io/portadas-2'], almacen=almacen)
    (root / 'data').mkdir(exist_ok=True)
    (root / 'data/reading-covers-store.json').write_text(json.dumps(data), encoding='utf-8')


def test_repo_de_pages():
    assert csc.repo_de('https://davidpd89.github.io/web-escritor-portadas-2/') == 'davidpd89/web-escritor-portadas-2'


def test_ausentes_en_el_repo_y_mal_servidas_fallan(tmp_path):
    _manifiesto(tmp_path, ['a-v1.webp', 'b-v1.webp', 'c-v1.webp'], almacen={'c-v1.webp': 1})
    repos = {'u/portadas': {'a-v1.webp', 'README.md'}, 'u/portadas-2': {'c-v1.webp'}}
    pedidas = []

    def probe(url, sha):
        pedidas.append(url)
        return not url.endswith('/c-v1.webp')

    problemas = csc.auditar(tmp_path, listar=repos.__getitem__, probe=probe, semilla='x')
    assert problemas == ['https://u.github.io/portadas/b-v1.webp: no está en el repositorio del almacén',
                         'https://u.github.io/portadas-2/c-v1.webp: Pages no la sirve con los bytes registrados']
    assert sorted(pedidas) == ['https://u.github.io/portadas-2/c-v1.webp', 'https://u.github.io/portadas/a-v1.webp']


def test_la_muestra_acota_las_peticiones_http(tmp_path):
    nombres = [f'p{i}-v1.webp' for i in range(5000)]
    _manifiesto(tmp_path, nombres)
    pedidas = []
    problemas = csc.auditar(tmp_path, listar=lambda repo: set(nombres), probe=lambda u, s: pedidas.append(u) or True)
    assert problemas == [] and len(pedidas) == csc.MUESTRA
    assert csc.muestra(nombres, 5, 'd1') != csc.muestra(nombres, 5, 'd2')


def test_lychee_no_pide_el_almacen_ni_en_la_auditoria_completa(tmp_path):
    _manifiesto(tmp_path, ['a-v1.webp'])
    assert selector.store_excludes(tmp_path, 'full-site') == ["--exclude '^https://u\.github\.io/portadas/'"]
    workflow = (ROOT / '.github/workflows/broken-links.yml').read_text(encoding='utf-8')
    assert "if: steps.scope.outputs.scope == 'full-site'" in workflow
    assert 'scripts/check_store_covers.py' in workflow
    assert "steps.store.outcome == 'failure'" in workflow
