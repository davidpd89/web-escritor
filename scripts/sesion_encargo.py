"""Atribuye una sesión a un encargo sin guardar órdenes, prompts ni credenciales.

python scripts/sesion_encargo.py encargo20 --sesion ID
python scripts/sesion_encargo.py encargo21 --sesion ID -- codex exec ...

Acepta CODEX_THREAD_ID o CLAUDE_SESSION_ID si no se da --sesion. Con una orden,
exporta ENCARGO_ID al hijo y registra también su código de salida.
"""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def registrar(encargo, sesion, *, destino=None, evento='inicio', salida=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', encargo):
        raise ValueError('Identificador de encargo no válido')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}', sesion):
        raise ValueError('Identificador de sesión no válido')
    path = destino or ROOT / '.local/encargos' / (encargo + '.jsonl')
    row = {'encargo': encargo, 'sesion': sesion, 'evento': evento,
           'fecha_utc': datetime.now(timezone.utc).isoformat()}
    if salida is not None:
        row['salida'] = salida
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as out:
        out.write(json.dumps(row, ensure_ascii=False) + '\n')
    return path


def ejecutar(encargo, sesion, orden, *, destino=None):
    path = registrar(encargo, sesion, destino=destino)
    if not orden:
        return 0
    result = subprocess.run(orden, env={**os.environ, 'ENCARGO_ID': encargo})
    registrar(encargo, sesion, destino=path, evento='fin', salida=result.returncode)
    return result.returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('encargo')
    parser.add_argument('--sesion', default=os.environ.get('CODEX_THREAD_ID') or os.environ.get('CLAUDE_SESSION_ID'))
    args, orden = parser.parse_known_args(argv)
    if orden[:1] == ['--']:
        orden = orden[1:]
    elif orden:
        parser.error('La orden debe ir después de --')
    if not args.sesion:
        parser.error('Falta --sesion o CODEX_THREAD_ID/CLAUDE_SESSION_ID; no se inventa una atribución')
    try:
        return ejecutar(args.encargo, args.sesion, orden)
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
