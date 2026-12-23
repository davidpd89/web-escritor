#!/usr/bin/env python3
"""The full link scan must fit its job limit: bound lychee's per-URL retry cost.

Each unreachable URL costs --timeout x (1 + --max-retries) seconds of a worker.
With 5 retries the weekly scan's ~32 timeouts alone took ~18 min of the
8 workers and full scans hit the 40 min limit. Transient failures are
rechecked by scripts/recheck-link-timeouts.py, so lychee need not retry much.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
wf = (ROOT / '.github/workflows/broken-links.yml').read_text(encoding='utf-8')


def flag(name):
    m = re.search(rf'--{name}\s+(\d+)', wf)
    assert m, f'--{name} missing from broken-links.yml'
    return int(m.group(1))


timeout, retries, workers = flag('timeout'), flag('max-retries'), flag('max-concurrency')
# El límite corto (el de las PR) es el que aprieta; la auditoría completa tiene más (26/11).
job_limit = min(int(n) for n in re.findall(r'\d+', re.search(r'timeout-minutes:([^\n]*)', wf).group(1)))
per_url = timeout * (1 + retries)
assert per_url <= 150, f'one dead URL costs {per_url}s (timeout {timeout} x {1 + retries} attempts)'
# 32 timeouts in the 2026-11-02 weekly scan; leave most of the job for real checks.
assert 32 * per_url / workers <= job_limit * 60 / 3, 'timeout retries alone would use over a third of the job'
assert 'recheck-link-timeouts.py' in wf and "steps.lychee.outcome == 'failure'" in wf, \
    'fewer lychee retries rely on the independent curl recheck step'
print(f'PASS link check budget: {per_url}s per dead URL, recheck step present, job limit {job_limit} min')

# 18/11: en main solo es fatal un enlace que trae el propio cambio; se compara con lo ya probado. Desde el 23/12
# (ADR 0004) la lanza main-qa tras desplegar y la base llega en inputs.base_sha (antes, github.event.before).
assert "github.event_name == 'workflow_dispatch' && inputs.base_sha" in wf, 'main sin base: hosts ajenos tumban la CI'
assert 'git cat-file -e "$PUSH_BASE^{commit}"' in wf, 'la base del push debe existir antes de usarla'
