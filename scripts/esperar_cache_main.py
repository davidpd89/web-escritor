"""ADR 0003, fases 1c y 2a: un QA que falla la caché de generados espera a que su productor la guarde.

En push a main el productor es «Generados en main»; en una PR, el job `construir` de «Required merge gate» (2a: los
QA obligatorios de la PR construían cada uno su copia a la vez que la puerta).

08/12: tras una fusión que cambia las fuentes (o la primera del día: la huella lleva el día de Madrid), todos los QA
que dispara arrancaban a la vez, fallaban la caché `generados-v3-<huella>` y construían cada uno 6-7 min. La caché de
una PR no sirve en main (ámbito por ref). generados-main.yml la construye una vez y la guarda en main: esperar a que acabe sale
más barato que repetir la construcción.

15/12: el plazo fijo de 15 min se agotaba con el constructor aún EN COLA (Actions saturado: `construir` de la puerta
arrancó 27 min después de crearse el run 49619166433) y después el job construía otros 15 min: content-indexes
(catalogo) sumaba ~31 min de Materializar y se cancelaba a los 40 (run 49619166275 y otros cuatro ese día). Ahora la
espera sigue el estado real del job constructor:
- CONSTRUYENDO: se le espera hasta que acabe; el plazo cuenta desde su arranque, no desde que llegó este job.
- EN COLA (sin runner): como mucho PLAZO_COLA_S; después este job construye ya en vez de ocupar un runner parado.
- Sin run activo, o el constructor ya terminó en ese run: no hay nada que esperar.

No espera si la API falla (sin `actions: read`, por ejemplo): entonces el job construye por su cuenta, como antes.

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
from datetime import datetime

PRODUCTOR = 'generados-main.yml'
REF = 'refs/heads/main'
PLAZO_S = 35 * 60        # desde que el constructor ARRANCA: 18-32 min el 29/12; con 25 vencía y se construía otra vez
PLAZO_COLA_S = 4 * 60    # constructor sin runner: esperar parado más que esto cuesta más que construir aquí
CADA_S = 20
CONSTRUCTOR = 'Construir'  # prefijo del job que guarda la caché («Construir generados», «Construir y guardar…»)


def gh_api(ruta: str) -> dict:
    r = subprocess.run(['gh', 'api', ruta], capture_output=True, text=True, encoding='utf-8', check=True, timeout=60)
    return json.loads(r.stdout or '{}')


def hay_cache(api, repo: str, clave: str, ref: str = REF) -> bool:
    datos = api(f'repos/{repo}/actions/caches?key={clave}&ref={ref}')
    return any(c.get('key') == clave for c in datos.get('actions_caches') or [])


def _instante(texto) -> float | None:
    try:
        return datetime.fromisoformat(str(texto).replace('Z', '+00:00')).timestamp() if texto else None
    except ValueError:
        return None


def estado_productor(api, repo: str, sha: str, productor: str = PRODUCTOR) -> tuple[str, float | None]:
    """('construyendo', arranque) si el constructor corre; ('en-cola', None) si un run activo aún no lo ha
    terminado ni arrancado; ('nada', None) si no hay run activo o el constructor ya acabó (la caché está o no
    llegará)."""
    datos = api(f'repos/{repo}/actions/workflows/{productor}/runs?head_sha={sha}')
    activos = [r for r in datos.get('workflow_runs') or [] if r.get('status') != 'completed']
    hay_en_cola = False
    for run in activos:
        jobs = api(f'repos/{repo}/actions/runs/{run.get("id")}/jobs').get('jobs') or []
        constructores = [j for j in jobs if str(j.get('name', '')).startswith(CONSTRUCTOR)]
        for job in constructores:
            if job.get('status') == 'in_progress':
                return 'construyendo', _instante(job.get('started_at'))
        if constructores and all(j.get('status') == 'completed' for j in constructores):
            continue
        hay_en_cola = True   # run en cola, o el constructor aún sin runner (o sin crear: espera a `previa`)
    return ('en-cola', None) if hay_en_cola else ('nada', None)


def esperar(api, repo, clave, sha, plazo=PLAZO_S, cada=CADA_S, dormir=time.sleep, reloj=time.monotonic,
            productor=PRODUCTOR, ref=REF, plazo_cola=PLAZO_COLA_S, ahora=time.time) -> str:
    """'hay' si la caché llegó; si no, el motivo por el que se deja de esperar."""
    inicio = reloj()
    try:
        while True:
            if hay_cache(api, repo, clave, ref):
                return 'hay'
            estado, arranque = estado_productor(api, repo, sha, productor)
            if estado == 'nada':
                # Pudo guardarla entre las dos consultas.
                return 'hay' if hay_cache(api, repo, clave, ref) else 'sin-productor'
            if estado == 'en-cola' and reloj() - inicio >= plazo_cola:
                return 'productor-en-cola'
            if estado == 'construyendo' and arranque is not None and ahora() - arranque >= plazo:
                return 'plazo'
            if reloj() - inicio >= plazo + plazo_cola:   # tope absoluto (arranque ilegible, estados alternos)
                return 'plazo'
            dormir(cada)
    except (subprocess.SubprocessError, OSError, ValueError, AttributeError) as exc:
        return f'error: {type(exc).__name__}'


def plazo_cola_de(texto: str | None) -> int:
    """PLAZO_COLA_S del entorno (23/12): el job único «esperar» de content-index-check ocupa un runner por tres y puede
    esperar más al constructor en cola que cada grupo por su cuenta. Vacío o ilegible: el plazo por defecto."""
    try:
        valor = int(str(texto or '').strip())
    except ValueError:
        return PLAZO_COLA_S
    return valor if valor > 0 else PLAZO_COLA_S


def main() -> int:
    clave, sha, repo = os.environ['CLAVE'], os.environ['SHA'], os.environ['GITHUB_REPOSITORY']
    productor, ref = os.environ.get('PRODUCTOR') or PRODUCTOR, os.environ.get('REF') or REF
    plazo_cola = plazo_cola_de(os.environ.get('PLAZO_COLA_S'))
    t0 = time.monotonic()
    motivo = esperar(gh_api, repo, clave, sha, productor=productor, ref=ref, plazo_cola=plazo_cola)
    print(f'{clave} ({productor}, {ref}): {motivo} tras {time.monotonic() - t0:.0f} s'
          + ('' if motivo == 'hay' else '; construyo aquí'), flush=True)
    salida = os.environ.get('GITHUB_OUTPUT')
    if salida:
        with open(salida, 'a', encoding='utf-8') as f:
            f.write(f"hay={'true' if motivo == 'hay' else 'false'}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
