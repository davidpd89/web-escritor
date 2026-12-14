#!/usr/bin/env python3
"""Resumen de la última carga nocturna en 10 líneas (14/12/2026).

Responde sin abrir logs: libros nuevos, cuarentena por motivo, reparados en origen por motivo, PR de datos y su
estado, y si el fallo fue de datos o de código.

Uso:
    python scripts/resumen_carga.py                 # último run de reading-catalogue-sync.yml con artefacto
    python scripts/resumen_carga.py --run ID        # un run concreto
    python scripts/resumen_carga.py --local         # solo data/reading-quarantine.json (sin red)

Fuentes: `gh run view` (estado), el artefacto `reading-intake-review` (pr-body.md, publisher-report.json,
carga-*.json), la PR de datos (`gh pr list --head`) y data/reading-quarantine.json. Sin secretos.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = 'reading-catalogue-sync.yml'
# Fallos de CÓDIGO del propio flujo (no del dato): trazas de Python o de los pasos de QA/CI.
HUELLAS_CODIGO = re.compile(r'Traceback|RuntimeError|failed \(\d+\); PR left open|AssertionError: .*(?:parity|paridad)|'
                            r'consultas sin paridad|recorrido de sellos|TypeError|KeyError|AttributeError', re.I)
MOTIVO_CUARENTENA = re.compile(r'^- En cuarentena \((\d+)\): (.+?) — ', re.M)


def motivo_corto(texto: str) -> str:
    """Agrupa lo que solo cambia en el dato: títulos, ISBN y números."""
    texto = re.sub(r'isbn-\d{13}|\b\d{3,}\b', '#', texto or '')
    texto = re.sub(r"contrato de datos ", '', texto)
    texto = re.sub(r"(título repetido|price=|book=).*", r'\1', texto)
    return texto.split(':')[0].strip()[:60] if texto.startswith('test_') else texto.strip()[:60]


def cuarentena_del_cuerpo(cuerpo: str) -> Counter:
    cuenta = Counter()
    for n, causa in MOTIVO_CUARENTENA.findall(cuerpo or ''):
        cuenta[motivo_corto(causa)] += int(n)
    return cuenta


def cuarentena_local(path: Path | None = None) -> Counter:
    path = path or ROOT / 'data/reading-quarantine.json'
    try:
        libros = json.loads(path.read_text(encoding='utf8')).get('libros', [])
    except (OSError, ValueError):
        return Counter()
    return Counter(motivo_corto(str(b.get('causa') or b.get('motivo') or 'sin causa')) for b in libros if isinstance(b, dict))


def cifras_autores(root: Path | None = None) -> dict:
    """Autores con ficha, con foto libre, con descripción y con texto propio (data/reading-author-texts/)."""
    root = root or ROOT
    try:
        fichas = json.loads((root / 'data/reading-authors.json').read_text(encoding='utf8')).get('autores', [])
    except (OSError, ValueError):
        fichas = []
    fichas = [a for a in fichas if isinstance(a, dict)]
    textos = list((root / 'data/reading-author-texts').glob('*.json'))
    return {'fichas': len(fichas),
            'con_foto': sum(1 for a in fichas if (a.get('foto') or {}).get('url')),
            'con_descripcion': sum(1 for a in fichas if str(a.get('descripcion') or '').strip()),
            'con_texto_propio': len(textos)}


def clase_del_fallo(log_fallo: str, conclusion: str) -> str:
    """'ninguno' si la carga acabó bien; 'código' si el log trae una traza o un paso de QA/CI rojo; 'datos' si no."""
    if conclusion == 'success':
        return 'ninguno'
    if not log_fallo:
        return 'desconocido (sin log del fallo)'
    return 'código (QA/CI de la PR o traza del flujo)' if HUELLAS_CODIGO.search(log_fallo) else 'datos (cuarentena/contrato)'


def resumir(run: dict, cuerpo: str, informe: dict, pr: dict | None, cuarentena_total: Counter, log_fallo: str = '') -> list[str]:
    """Hasta 10 líneas. `run`: {id, conclusion, status, createdAt}; `informe`: publisher-report.json."""
    stats = informe.get('stats') or {}
    nuevos = stats.get('accepted', len(informe.get('new_books') or []))
    en_pr = cuarentena_del_cuerpo(cuerpo)
    reparados = informe.get('reparados') or stats.get('reparados') or {}
    lineas = [
        f"Run {run.get('id')}: {run.get('status')}/{run.get('conclusion') or '—'} ({run.get('createdAt', '')[:16]})",
        f"Libros nuevos: {nuevos} (pendientes de consulta: {stats.get('consulta_pendiente', 0)}, "
        f"checkpoints restantes: {stats.get('checkpoints_restantes', 0)})",
        'Cuarentena de esta carga: ' + (', '.join(f'{m} ×{n}' for m, n in en_pr.most_common(4)) or 'ninguna en la PR'),
        'Cuarentena acumulada en main: ' + (', '.join(f'{m} ×{n}' for m, n in cuarentena_total.most_common(4)) or 'vacía')
        + f' (total {sum(cuarentena_total.values())})',
        'Reparados en origen: ' + (', '.join(f'{m} ×{n}' for m, n in sorted(reparados.items())) or 'no consta en el informe'),
    ]
    if pr:
        lineas.append(f"PR de datos #{pr.get('number')}: {pr.get('state')}, {pr.get('mergeStateStatus')}"
                      f" ({pr.get('headRefName')})")
    else:
        lineas.append('PR de datos: ninguna abierta para este run')
    lineas.append('Fallo de ' + clase_del_fallo(log_fallo, run.get('conclusion') or ''))
    return lineas[:10]


def gh(*args: str, binario: bool = False):
    proc = subprocess.run(['gh', *args], capture_output=True, check=False)
    if proc.returncode:
        return None
    return proc.stdout if binario else proc.stdout.decode('utf8', 'replace')


def run_con_artefacto(run_id: str | None):
    if run_id:
        return run_id
    for r in gh_listas.ultimas(gh, 'run', 'list', '-w', WORKFLOW, '--json', 'databaseId,status,conclusion', n=8):
        if r['status'] == 'completed':
            return str(r['databaseId'])
    return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--run')
    ap.add_argument('--local', action='store_true')
    ap.add_argument('--autores', action='store_true', help='solo las cifras de autores (foto, descripción, texto propio)')
    args = ap.parse_args(argv)
    if args.autores:
        print(json.dumps(cifras_autores(), ensure_ascii=False))
        return 0
    total = cuarentena_local()
    if args.local:
        print('Cuarentena en main: ' + (', '.join(f'{m} ×{n}' for m, n in total.most_common()) or 'vacía'))
        return 0
    run_id = run_con_artefacto(args.run)
    if not run_id:
        print('Sin runs completados de la carga')
        return 1
    run = json.loads(gh('run', 'view', run_id, '--json', 'databaseId,status,conclusion,createdAt') or '{}')
    run['id'] = run.pop('databaseId', run_id)
    cuerpo, informe = '', {}
    arts = json.loads(gh('api', f'repos/{{owner}}/{{repo}}/actions/runs/{run_id}/artifacts') or '{}').get('artifacts', [])
    for art in arts:
        if art['name'] == 'reading-intake-review' and not art['expired']:
            datos = gh('api', f"repos/{{owner}}/{{repo}}/actions/artifacts/{art['id']}/zip", binario=True)
            if datos:
                with zipfile.ZipFile(io.BytesIO(datos)) as z:
                    nombres = z.namelist()
                    cuerpo = z.read('pr-body.md').decode('utf8') if 'pr-body.md' in nombres else ''
                    informe = json.loads(z.read('publisher-report.json')) if 'publisher-report.json' in nombres else {}
    pr = None
    rama = informe.get('trasladada_de') or f'automation/reading-catalogue-%-{run_id}'
    prs = gh_listas.ultimas(gh, 'pr', 'list', '--state', 'all', '--json', 'number,state,mergeStateStatus,headRefName', n=30)
    for p in prs:
        if p['headRefName'].startswith('automation/reading-catalogue-') and (p['headRefName'].endswith(run_id) or p['headRefName'] == rama):
            pr = p
            break
    log = ''
    if run.get('conclusion') not in ('success', None, ''):
        log = (gh('run', 'view', run_id, '--log-failed') or '')[-6000:]
    print('\n'.join(resumir(run, cuerpo, informe, pr, total, log)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
