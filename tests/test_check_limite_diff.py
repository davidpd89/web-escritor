"""Contrato de scripts/check_limite_diff.py (CI-031): el límite de 3.000 ficheros no salta QA en silencio."""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_limite_diff', ROOT / 'scripts' / 'check_limite_diff.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

FICHA = 'data/reading-catalogue/libros/l{:05d}.json'
PAGINA = 'recomendaciones/libros/l{:05d}/index.html'
FILTROS = {
    'datos.yml': ['data/**', '!data/reading-catalogue/libros/*.json', 'scripts/check-reading-data.py'],
    'paginas.yml': ['recomendaciones/**'],
    'scripts.yml': ['scripts/**'],
    'carcasa.yml': ['.github/workflows/carcasa-publica-qa.yml', 'assets/*.css'],
}


def carga(n: int) -> list[str]:
    """Una carga nocturna: n fichas y n páginas, en el orden de git (data/ antes que recomendaciones/)."""
    return [FICHA.format(i) for i in range(n)] + [PAGINA.format(i) for i in range(n)]


def nunca():
    raise AssertionError('por debajo del límite no hace falta el diff ni los workflows')


def decidir(files, total=None):
    return mod.decidir(len(files) if total is None else total, lambda: files, lambda: FILTROS)


def test_hasta_3000_no_calcula_nada():
    for n in (1, 2999, 3000):
        ok, _ = mod.decidir(n, nunca, nunca)
        assert ok, n


def test_carga_nocturna_grande_pasa():
    # 8.000 ficheros: GitHub no ejecutaría paginas.yml (las páginas quedan tras el corte), pero las páginas son
    # contenido generado y las cubre la auditoría nocturna; las fichas ya disparan datos.yml en los primeros 3.000.
    ok, motivo = decidir(carga(4000))
    assert ok, motivo


def test_codigo_que_solo_cuenta_el_tramo_saltado():
    # Una página tras el corte no basta para exigir paginas.yml; un .js de assets/ (no es contenido) sí.
    files = carga(4000) + ['recomendaciones/tema.js']
    ok, motivo = mod.decidir(len(files), lambda: files, lambda: {'paginas.yml': ['recomendaciones/**']})
    assert not ok and 'paginas.yml' in motivo


def test_carga_cuyos_workflows_encajan_al_principio_pasa():
    files = carga(4000) + ['recomendaciones/index.html']
    files = sorted(files)
    files.insert(0, 'assets/x.css')  # carcasa.yml encaja al principio
    ok, motivo = mod.decidir(len(files), lambda: files, lambda: {'carcasa.yml': FILTROS['carcasa.yml'],
                                                                   'datos.yml': ['data/**']})
    assert ok, motivo


def test_script_al_final_falla_con_el_nombre_del_workflow():
    files = [FICHA.format(i) for i in range(3000)] + ['scripts/build-reading-pages.py']
    ok, motivo = decidir(files)
    assert not ok
    assert 'scripts.yml' in motivo and 'datos.yml' not in motivo


def test_herramienta_tardia_entre_mucho_contenido():
    files = carga(4000)
    files.insert(7999, '.github/workflows/carcasa-publica-qa.yml')
    ok, motivo = decidir(files)
    assert not ok and 'carcasa.yml' in motivo


def test_negacion_excluye_y_el_ultimo_patron_decide():
    pats = ['data/**', '!data/reading-catalogue/libros/*.json']
    assert not mod.encaja(pats, [FICHA.format(1)])
    assert mod.encaja(pats, ['data/reading-authors.json'])
    assert mod.encaja(pats + ['data/reading-catalogue/libros/l00001.json'], [FICHA.format(1)])


def test_glob_de_github():
    assert mod.glob_regex('assets/*.css').match('assets/a.css')
    assert not mod.glob_regex('assets/*.css').match('assets/sub/a.css')
    assert mod.glob_regex('assets/**/*.css').match('assets/a.css')
    assert mod.glob_regex('assets/**/*.css').match('assets/x/y/a.css')
    assert mod.glob_regex('**.py').match('scripts/a.py')
    assert mod.glob_regex('l?.json').match('l1.json') and not mod.glob_regex('l?.json').match('l12.json')
    assert mod.glob_regex('[ab].txt').match('b.txt')


def test_renombrados_recortan_lo_visto():
    # 3.001 entradas por --no-renames pero GitHub cuenta 2.999 (dos renombrados): GitHub ve todo, pero se recorta
    # lo visto en 2 para no suponer de más; el script tardío sigue contando como visto si cae antes del corte.
    files = [FICHA.format(i) for i in range(3000)] + ['scripts/x.py']
    ok, _ = mod.decidir(3001, lambda: files, lambda: FILTROS)
    assert not ok
    ok, _ = mod.decidir(2999, lambda: files, lambda: FILTROS)
    assert ok  # ≤3.000 según GitHub: no hay corte


def test_diff_o_workflows_ilegibles_fallan():
    def roto():
        raise subprocess.CalledProcessError(128, 'git')
    assert not mod.decidir(5000, roto, lambda: FILTROS)[0]
    assert not mod.decidir(5000, lambda: ['a'], roto)[0]
    assert not mod.decidir(5000, list, lambda: FILTROS)[0]


def test_filtros_reales_se_leen():
    reglas = mod.filtros_pr()
    assert len(reglas) > 20
    assert all(isinstance(p, str) for pats in reglas.values() for p in pats)
    assert 'required-merge-gate.yml' not in reglas


def test_main_sin_pr_no_hace_nada(monkeypatch):
    monkeypatch.delenv('MERGE_SHA', raising=False)
    assert mod.main() == 0


def test_main_sin_recuento_calcula_el_diff(monkeypatch):
    monkeypatch.setenv('MERGE_SHA', 'abc')
    monkeypatch.delenv('CHANGED_FILES', raising=False)
    monkeypatch.delenv('GITHUB_STEP_SUMMARY', raising=False)
    vistos = []
    monkeypatch.setattr(mod, 'ficheros_diff', lambda merge: vistos.append(merge) or ['scripts/x.py'])
    monkeypatch.setattr(mod, 'filtros_pr', lambda: {'s.yml': ['scripts/**']})
    assert mod.main() == 0 and vistos == ['abc']  # 1 fichero: GitHub lo ve; nada saltado


def test_la_puerta_obligatoria_lo_ejecuta():
    wf = (ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8')
    assert 'python3 scripts/check_limite_diff.py' in wf
    assert 'MERGE_SHA: ${{ github.sha }}' in wf
    assert 'CHANGED_FILES: ${{ github.event.pull_request.changed_files }}' in wf
    assert '/.github/workflows/' in wf  # el checkout sparse trae los filtros que se evalúan
    # La puerta no puede llevar filtro de rutas: dejaría de evaluarse justo en estas PR.
    assert 'paths' not in wf.split('\njobs:', 1)[0]


def test_diff_real_con_git(tmp_path):
    """Con un repo de verdad: merge^1..merge da lo que aporta la PR, renombrados por los dos lados."""
    def g(*a):
        return subprocess.run(['git', *a], cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()
    g('init', '-q', '-b', 'main')
    g('config', 'user.email', 'ci@example.invalid')
    g('config', 'user.name', 'ci')
    (tmp_path / 'a.js').write_text('1')
    g('add', '.')
    g('commit', '-qm', 'base')
    g('checkout', '-qb', 'pr')
    g('mv', 'a.js', 'b.js')
    g('commit', '-qm', 'pr')
    g('checkout', '-q', 'main')
    g('merge', '-q', '--no-ff', '-m', 'merge', 'pr')
    merge = g('rev-parse', 'HEAD')
    salida = subprocess.run(['git', 'diff', '--name-only', '--no-renames', f'{merge}^1', merge], cwd=tmp_path,
                            check=True, capture_output=True, text=True).stdout.split()
    assert sorted(salida) == ['a.js', 'b.js']
