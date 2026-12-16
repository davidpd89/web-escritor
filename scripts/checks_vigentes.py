"""Quita los checks no verdes que un run más nuevo del mismo workflow ya ha sustituido.

15/12, #2323: tras `gh pr ready` (o un relanzamiento) el workflow corre otra vez sobre la misma cabeza, pero su job
agregador (Required merge gate, reflow-sitewide, pa11y…) no existe hasta el final del run nuevo. Mientras tanto el
último check visible con ese nombre es el rojo del run viejo, y `esperar_requeridos.py` daba la PR por roja (el
controlador de fusión la habría apartado). Regla: un check rojo/cancelado cuyo run es más viejo que el último run
de su workflow en la PR ya no cuenta; el obligatorio queda ausente, es decir pendiente, hasta que el run nuevo lo
publique. Los verdes viejos se conservan (pasaron sobre la misma cabeza) para no dejar nada pendiente para siempre
si el run nuevo no repite ese job.

Sirve para el rollup de `gh pr view --json statusCheckRollup` (detailsUrl, workflowName) y para
`gh pr checks --json link,workflow`.
"""
import re

_RUN = re.compile(r'/actions/runs/(\d+)')
VERDES = frozenset({'SUCCESS', 'SKIPPED', 'NEUTRAL', 'PASS', 'SKIPPING'})


def run_id(enlace):
    m = _RUN.search(enlace or '')
    return int(m.group(1)) if m else None


def vigentes(checks, enlace='detailsUrl', flujo='workflowName', resultado=('conclusion', 'state', 'bucket')):
    """Los checks sin los no verdes de runs sustituidos. Lo que no trae run ni workflow se deja tal cual."""
    ultimo = {}
    for c in checks:
        r, w = run_id(c.get(enlace)), c.get(flujo)
        if r is not None and w:
            ultimo[w] = max(ultimo.get(w, r), r)

    def sustituido(c):
        r, w = run_id(c.get(enlace)), c.get(flujo)
        if r is None or not w or r >= ultimo[w]:
            return False
        valor = next((str(c[k]).upper() for k in resultado if c.get(k)), '')
        return valor not in VERDES

    return [c for c in checks if not sustituido(c)]
