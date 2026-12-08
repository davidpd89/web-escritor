"""ADR 0003, fases 1c y 2a: un QA que falla la caché de generados espera a que su productor la guarde.

En push a main el productor es «Generados en main»; en una PR, el job `construir` de «Required merge gate» (2a: los
QA obligatorios de la PR construían cada uno su copia a la vez que la puerta).

08/12: tras una fusión que cambia las fuentes (o la primera del día: la huella lleva el día de Madrid), todos los QA
que dispara arrancaban a la vez, fallaban la caché `generados-v3-<huella>` y construían cada uno 6-7 min. La caché de
una PR no sirve en main (ámbito por ref). generados-main.yml la construye una vez y la guarda en main: esperar a que acabe sale
más barato que repetir la construcción.

No espera si nadie la está construyendo (el productor no corre en este commit), si vence el plazo o si la API
falla (sin `actions: read`, por ejemplo): entonces el job construye por su cuenta, como antes.

Uso (lo llama .github/actions/materializar): CLAVE, SHA, GITHUB_REPOSITORY y GH_TOKEN en el entorno; PRODUCTOR
(fichero del workflow) y REF (ámbito de la caché) opcionales, por defecto los de main.
Escribe `hay=true|false` en GITHUB_OUTPUT.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

PRODUCTOR = 'generados-main.yml'
REF = 'refs/heads/main'
PLAZO_S = 15 * 60   # el productor tarda 6-7 min en construir; un margen holgado sigue saliendo más barato
CADA_S = 20


def gh_api(ruta: str) -> dict:
    r = subprocess.run(['gh', 'api', ruta], capture_output=True, text=True, encoding='utf-8', check=True, timeout=60)
    return json.loads(r.stdout or '{}')


def hay_cache(api, repo: str, clave: str, ref: str = REF) -> bool:
    datos = api(f'repos/{repo}/actions/caches?key={clave}&ref={ref}')
    return any(c.get('key') == clave for c in datos.get('actions_caches') or [])


def productor_en_marcha(api, repo: str, sha: str, productor: str = PRODUCTOR) -> bool:
    datos = api(f'repos/{repo}/actions/workflows/{productor}/runs?head_sha={sha}')
    return any(r.get('status') != 'completed' for r in datos.get('workflow_runs') or [])


def esperar(api, repo, clave, sha, plazo=PLAZO_S, cada=CADA_S, dormir=time.sleep, reloj=time.monotonic,
            productor=PRODUCTOR, ref=REF) -> str:
    """'hay' si la caché llegó; si no, el motivo por el que se deja de esperar."""
    fin = reloj() + plazo
    try:
        while True:
            if hay_cache(api, repo, clave, ref):
                return 'hay'
            if not productor_en_marcha(api, repo, sha, productor):
                # Pudo guardarla entre las dos consultas.
                return 'hay' if hay_cache(api, repo, clave, ref) else 'sin-productor'
            if reloj() >= fin:
                return 'plazo'
            dormir(cada)
    except (subprocess.SubprocessError, OSError, ValueError) as exc:
        return f'error: {type(exc).__name__}'


def main() -> int:
    clave, sha, repo = os.environ['CLAVE'], os.environ['SHA'], os.environ['GITHUB_REPOSITORY']
    productor, ref = os.environ.get('PRODUCTOR') or PRODUCTOR, os.environ.get('REF') or REF
    t0 = time.monotonic()
    motivo = esperar(gh_api, repo, clave, sha, productor=productor, ref=ref)
    print(f'{clave} ({productor}, {ref}): {motivo} tras {time.monotonic() - t0:.0f} s'
          + ('' if motivo == 'hay' else '; construyo aquí'), flush=True)
    salida = os.environ.get('GITHUB_OUTPUT')
    if salida:
        with open(salida, 'a', encoding='utf-8') as f:
            f.write(f"hay={'true' if motivo == 'hay' else 'false'}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
