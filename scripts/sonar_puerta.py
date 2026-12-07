#!/usr/bin/env python3
"""La puerta exige que SonarCloud no haya suspendido el commit de la PR.

SonarCloud publica su veredicto como check «SonarCloud Code Analysis», que no es obligatorio en el ruleset: una PR
con Sonar en rojo quedaba UNSTABLE y se podía fusionar (y el auto-merge nativo la fusionaba sin mirar). El 07/12
cayeron así #1920 (pip sin --only-binary) y #1924 (inyección de argumentos). Hacerlo obligatorio en el ruleset
dejaría colgada para siempre una PR en la que Sonar no analiza; aquí se mira el check del commit exacto:

- failure / cancelled / timed_out / action_required: la puerta falla, con el enlace al informe.
- success / neutral / skipped: pasa.
- sin check o sin terminar tras ESPERA_S: pasa con aviso (Sonar caído o sin análisis no para el repositorio; el
  mismo criterio que congelar_main: un servicio ajeno que no responde abre, no cierra).

    python scripts/sonar_puerta.py <sha>      # GH_TOKEN y GH_REPO del entorno
"""
import json
import os
import subprocess
import sys
import time

CHECK = 'SonarCloud Code Analysis'
MALOS = {'failure', 'cancelled', 'timed_out', 'action_required', 'stale', 'startup_failure'}
ESPERA_S = int(os.environ.get('SONAR_ESPERA_S', '600'))
CADA_S = 30


def veredicto(check_runs):
    """('pasa'|'falla'|'espera', detalle) a partir de los check runs del commit."""
    sonar = [c for c in check_runs if c.get('name') == CHECK]
    if not sonar:
        return 'espera', 'sin check de SonarCloud todavía'
    ultimo = max(sonar, key=lambda c: c.get('started_at') or '')
    if ultimo.get('status') != 'completed':
        return 'espera', f"SonarCloud {ultimo.get('status')}"
    conclusion = ultimo.get('conclusion') or ''
    detalle = f"SonarCloud {conclusion}: {ultimo.get('details_url') or ultimo.get('html_url') or ''}".strip()
    return ('falla' if conclusion in MALOS else 'pasa'), detalle


def check_runs(sha):
    salida = subprocess.run(
        ['gh', 'api', '--paginate', f"repos/{os.environ['GH_REPO']}/commits/{sha}/check-runs?per_page=100",
         '-q', '.check_runs[]'],
        check=True, capture_output=True, text=True, encoding='utf-8').stdout
    return [json.loads(linea) for linea in salida.splitlines() if linea.strip()]


def main(argv=None, leer=check_runs, dormir=time.sleep, reloj=time.monotonic):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or not argv[0].isalnum():
        print('uso: sonar_puerta.py <sha>', file=sys.stderr)
        return 2
    limite = reloj() + ESPERA_S
    while True:
        try:
            estado, detalle = veredicto(leer(argv[0]))
        except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            estado, detalle = 'espera', f'no se pudo leer los checks ({exc.__class__.__name__})'
        if estado == 'falla':
            print(f'::error::{detalle}. Arregla lo que marca Sonar (o, si es un falso positivo, márcalo allí).')
            return 1
        if estado == 'pasa':
            print(detalle)
            return 0
        if reloj() >= limite:
            print(f'::warning::{detalle} tras {ESPERA_S} s: la puerta no lo exige (servicio ajeno sin respuesta).')
            return 0
        dormir(CADA_S)


if __name__ == '__main__':
    sys.exit(main())
