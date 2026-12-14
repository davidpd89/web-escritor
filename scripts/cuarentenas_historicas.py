"""Resume las cuarentenas de las últimas N cargas (PR automation/reading-catalogue-*): causas y libros.

    python scripts/cuarentenas_historicas.py [N] [--json salida.json  (se escribe en el directorio actual)]

Baja data/reading-quarantine.json de la cabeza de cada PR con `gh api` (sin clonar nada) y agrupa por causa. Sirve
para el paso «cada caso real de cuarentena pasa a ser un test que el reparador arregla» (reparar_en_origen)."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
from collections import defaultdict

from gh_listas import ultimas


def gh(*args):
    return subprocess.run(['gh', *args], capture_output=True, text=True, check=True, encoding='utf-8').stdout


def cuarentena_de(sha):
    try:
        bruto = gh('api', f'repos/{{owner}}/{{repo}}/contents/data/reading-quarantine.json?ref={sha}', '-q', '.content')
        return json.loads(base64.b64decode(bruto))['libros']
    except (subprocess.CalledProcessError, ValueError, KeyError):
        return None  # sin fichero (o más grande que el límite de la API de contenidos)


def main(argv):
    n = int(next((a for a in argv if a.isdigit()), 10))
    prs = ultimas(lambda *a: gh(*a), 'pr', 'list', '--state', 'all', '--search', 'head:automation/reading-catalogue-',
                  '--json', 'number,headRefName,headRefOid,createdAt', n=n)
    causas = defaultdict(dict)
    for pr in prs:
        libros = cuarentena_de(pr['headRefOid'])
        print(f"#{pr['number']} {pr['createdAt'][:10]}: " + ('sin dato' if libros is None else f'{len(libros)} apartados'))
        for h in libros or []:
            causas[h.get('causa', '?')][h['libro']['id']] = {'pr': pr['number'], 'motivo': h.get('motivo', '')[:240],
                                                              'libro': h['libro']}
    for causa, ids in sorted(causas.items(), key=lambda kv: -len(kv[1])):
        print(f'{len(ids)} × {causa[:150]}')
    if '--json' in argv:
        # Solo el nombre del fichero: se escribe siempre en el directorio actual (sin recorrer rutas).
        ruta = os.path.join(os.getcwd(), os.path.basename(argv[argv.index('--json') + 1]))
        with open(ruta, 'w', encoding='utf-8') as fh:
            json.dump(causas, fh, ensure_ascii=False, indent=1)


if __name__ == '__main__':
    main(sys.argv[1:])
