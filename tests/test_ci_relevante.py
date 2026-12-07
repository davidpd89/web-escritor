"""El selector «¿toca la PR lo que mide esta prueba?» falla abierto (P0 del plan de CI por bloques, 06/12)."""
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import ci_relevante  # noqa: E402


def falso(returncode=0, salida=b'', err=b''):
    def run(args, **_):
        assert args[:4] == ['git', 'diff', '--no-renames', '--name-only']   # CI-027: un renombrado trae los dos extremos
        return SimpleNamespace(returncode=returncode, stdout=salida, stderr=err)
    return run


def test_coincide_y_no_coincide():
    run = falso(salida=b'scripts/x.py\0index.html\0')
    assert ci_relevante.relevante('a', 'b', r'\.html$', run=run)[0] is True
    assert ci_relevante.relevante('a', 'b', r'^assets/', run=run)[0] is False


def test_diff_fallido_da_relevante():
    es, motivo = ci_relevante.relevante('a', 'b', r'^assets/', run=falso(128, err=b'fatal: bad object a'))
    assert es is True and '128' in motivo


def test_sin_sha_regex_mala_o_git_ausente_dan_relevante():
    assert ci_relevante.relevante('', 'b', 'x')[0] is True
    assert ci_relevante.relevante('a', 'b', '(', run=falso())[0] is True

    def explota(*_, **__):
        raise FileNotFoundError('git')
    assert ci_relevante.relevante('a', 'b', 'x', run=explota)[0] is True


def test_escribe_en_github_output(tmp_path, monkeypatch):
    salida = tmp_path / 'out'
    monkeypatch.setenv('GITHUB_OUTPUT', str(salida))
    monkeypatch.setattr(ci_relevante, 'relevante', lambda *a: (False, 'nada'))
    assert ci_relevante.main(['a', 'b', 'pa11y']) == 0
    assert salida.read_text(encoding='utf-8') == 'relevant=false\n'
    salida.write_text('', encoding='utf-8')
    assert ci_relevante.main(['a', 'b']) == 0          # argumentos incompletos: se audita
    assert salida.read_text(encoding='utf-8') == 'relevant=true\n'


def test_el_patron_sale_del_plan_y_suite_desconocida_audita(tmp_path, monkeypatch):
    import ci_plan
    assert ci_relevante.patron_de('pa11y') == ci_plan.RELEVANT['pa11y'].pattern
    vistos = []
    monkeypatch.setattr(ci_relevante, 'relevante', lambda b, h, p: vistos.append(p) or (False, 'nada'))
    salida = tmp_path / 'out'
    monkeypatch.setenv('GITHUB_OUTPUT', str(salida))
    ci_relevante.main(['a', 'b', 'visual'])
    assert vistos == [ci_plan.RELEVANT['visual'].pattern]
    salida.write_text('', encoding='utf-8')
    ci_relevante.main(['a', 'b', 'no-existe'])
    assert salida.read_text(encoding='utf-8') == 'relevant=true\n' and len(vistos) == 1


def test_repo_real_sha_inexistente(tmp_path):
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    r = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'ci_relevante.py'), '0' * 40, 'HEAD', 'pa11y'],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.startswith('relevant=true')


def test_ningun_workflow_decide_relevancia_con_git_diff_y_grep():
    """`git diff ... | grep -q` sin pipefail convierte un diff fallido en «no toca nada» y salta la prueba."""
    tuberia = re.compile(r'git\s+diff\b[^\n]*(?:\\\s*\n\s*)?\|\s*grep\s+-q')
    culpables = [p.name for p in sorted((ROOT / '.github' / 'workflows').glob('*.y*ml'))
                 if tuberia.search(p.read_text(encoding='utf-8'))]
    assert culpables == [], f'usar scripts/ci_relevante.py (falla abierto): {culpables}'
