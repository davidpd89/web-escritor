"""Borra las ramas `automation/*` cuyas PR llevan cerradas o fusionadas más de N días.

05/12: había 94 ramas de bots sin PR abierta (cargas, relojes del radar, atlas) y nada las caducaba. El borrado
automático de GitHub solo cubre las fusionadas desde la interfaz o con --delete-branch; las cerradas quedan.

Nunca se borran:
- las ramas con una PR abierta;
- las ramas sin ninguna PR: puntos de guardado (`reading-datos-*`, `reading-atascado-*`) y ramas de estado
  (`telegram-delivery-state`, `qa-gpt`), que viven fuera de una PR;
- las de los prefijos protegidos, aunque alguna vez tuvieran PR.

    python scripts/limpiar_ramas_automation.py [--dias 14] [--borrar]   # sin --borrar solo lista
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

PREFIJO = 'automation/'
PROTEGIDAS = ('automation/reading-datos-', 'automation/reading-atascado-', 'automation/telegram-delivery-state',
              'automation/qa-gpt')


def caducadas(ramas: list[str], prs: list[dict], ahora: datetime, dias: int) -> list[str]:
    """Ramas que borrar: con PR, ninguna abierta, y la última cerrada hace más de `dias`."""
    limite = ahora - timedelta(days=dias)
    por_rama: dict[str, list[dict]] = {}
    for pr in prs:
        por_rama.setdefault(pr['headRefName'], []).append(pr)
    salida = []
    for rama in ramas:
        if not rama.startswith(PREFIJO) or rama.startswith(PROTEGIDAS):
            continue
        suyas = por_rama.get(rama)
        if not suyas or any(p['state'] == 'OPEN' for p in suyas):
            continue
        cierres = [p.get('closedAt') for p in suyas]
        if any(not c for c in cierres):
            continue
        ultimo = max(datetime.fromisoformat(c.replace('Z', '+00:00')) for c in cierres)
        if ultimo < limite:
            salida.append(rama)
    return sorted(salida)


def _gh(*args: str) -> str:
    return subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=True).stdout


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dias', type=int, default=14)
    parser.add_argument('--borrar', action='store_true')
    args = parser.parse_args(argv)
    ramas = [r.removeprefix('refs/heads/') for r in _gh(
        'api', '--paginate', 'repos/{owner}/{repo}/git/matching-refs/heads/automation/', '-q', '.[].ref').split()]
    # Tope alto y Truncada si se llega: con la lista cortada, una rama con PR fuera de ella parecería huérfana.
    prs = gh_listas.lista(_gh, 'pr', 'list', '--state', 'all', '--search', 'head:automation/',
                          '--json', 'headRefName,state,closedAt', tope=5000)
    borrar = caducadas(ramas, prs, datetime.now(timezone.utc), args.dias)
    print(f'{len(ramas)} ramas automation/*; {len(borrar)} caducadas (PR cerrada hace más de {args.dias} días)')
    for rama in borrar:
        print(('borrada ' if args.borrar else 'caducada ') + rama, flush=True)
        if args.borrar:
            subprocess.run(['gh', 'api', '-X', 'DELETE', f'repos/{{owner}}/{{repo}}/git/refs/heads/{rama}'], check=False)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
