#!/usr/bin/env python3
"""Hook PreToolUse de Claude Code: bloquea las órdenes que ya rompieron algo y tienen lección registrada.

El agente no tiene que acordarse: el hook lee la orden (Bash o PowerShell) antes de ejecutarla y, si choca con
una lección de config/lecciones.json, sale con código 2 y el motivo en stderr (Claude Code lo bloquea y se lo
enseña al agente). Cualquier error interno deja pasar la orden: el hook no puede convertirse en un bloqueo nuevo.

ADR: docs/decisiones/0001-metodo-de-trabajo.md. Configuración: .claude/settings.json.

    echo '{"tool_name":"Bash","tool_input":{"command":"gh pr ready 12"}}' | python scripts/agente/guarda.py
"""
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CONFIG = RAIZ / 'config' / 'agente.json'

MARCADORES = re.compile(r'\[(skip ci|ci skip|no ci|skip actions|actions skip)\]|skip-checks:\s*true', re.I)


def config():
    try:
        return json.loads(CONFIG.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def palabras(orden):
    try:
        return shlex.split(orden, posix=True)
    except ValueError:
        return orden.split()


def tramos(orden):
    """Cada orden de una cadena (`a && b; c | d`) por separado: la regla mira la que toca, no la línea entera."""
    return [t.strip() for t in re.split(r'&&|\|\||;|\|(?!\|)|\n', orden) if t.strip()]


def es(p, *prefijo):
    """¿La orden empieza (tras `cd …` o variables) por estas palabras? Acepta `gh.exe` y rutas."""
    p = [x for x in p if not re.match(r'^[A-Z_][A-Z0-9_]*=', x)]
    if not p:
        return False
    cabeza = Path(p[0]).name.lower().removesuffix('.exe')
    return [cabeza, *p[1:len(prefijo)]] == list(prefijo)


def carga_en_curso():
    """Código de scripts/carga_en_curso.py (0 libre, 1 en curso, 2 no se pudo mirar); None si no existe."""
    script = RAIZ / 'scripts' / 'carga_en_curso.py'
    if not script.exists():
        return None, ''
    try:
        r = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, encoding='utf-8',
                           timeout=60, cwd=RAIZ)
    except (subprocess.SubprocessError, OSError):
        return 2, 'no se pudo consultar'
    return r.returncode, (r.stdout + r.stderr).strip()


def numero_pr(p):
    for x in p[3:]:
        m = re.search(r'(?:^|/pull/)(\d+)$', x)
        if m:
            return int(m.group(1))
    return None


def texto_de_ficheros(p):
    """Contenido de `-F fichero` / `--file fichero` / `--body-file fichero` para buscar marcadores dentro."""
    out = []
    for i, x in enumerate(p[:-1]):
        if x in ('-F', '--file', '--body-file'):
            try:
                out.append(Path(p[i + 1]).read_text(encoding='utf-8', errors='replace'))
            except OSError:
                pass
    return '\n'.join(out)


def motivo(orden, cfg, consultar_carga=carga_en_curso):
    """Primer motivo de bloqueo de la orden, o None si puede ejecutarse."""
    for t in tramos(orden):
        p = palabras(t)
        if es(p, 'gh', 'pr', 'create') and ('--draft' in p or '-d' in p):
            return ('PR en borrador: no se fusiona sola y el bot repite el fallo (lección pr-borrador). '
                    'Ábrela sin --draft.')
        if es(p, 'gh', 'pr', 'ready'):
            return ('gh pr ready a mano está prohibido: un borrador puede estar congelado por la carga '
                    '(lección borrador-congelado). Si es tuya, ábrela de nuevo sin --draft.')
        if es(p, 'gh', 'workflow', 'run') and 'reading-catalogue-sync' in t and re.search(r'dry_run\s*=\s*true', t):
            return ('Ensayo dry_run de la carga: 75 min que tumban «Espera a la carga» en todas las PR '
                    '(lección canario-bloquea-prs).')
        if (es(p, 'git', 'commit') or es(p, 'git', 'push')) and '--no-verify' in p:
            return 'Saltar hooks (--no-verify) está prohibido: arregla lo que el hook señala.'
        if es(p, 'git', 'push') and any(x in ('--force', '-f') or x.startswith('--force') for x in p) and \
                any(re.search(r'(^|:)main$', x) for x in p[2:]):
            return 'Push forzado a main prohibido.'
        if (es(p, 'git', 'commit') or es(p, 'gh', 'pr', 'create') or es(p, 'gh', 'pr', 'edit')) and \
                (MARCADORES.search(orden) or MARCADORES.search(texto_de_ficheros(p))):
            return ('Marcador de salto de CI en el mensaje o cuerpo: la PR queda sin checks '
                    '(lección marcadores-skip-ci). Quítalo.')
        if es(p, 'git', 'stash') and (len(p) < 3 or p[2] in ('push', 'save', '-q', '--quiet', '-u', '-k', '-m')):
            return ('git stash prohibido (lección stash-compartido): la pila es común a todos los worktrees y '
                    'sesiones, y un stash suelto al final de una cadena esconde el trabajo sin avisar. '
                    'Usa un commit en la rama o un worktree aparte; list/show/pop/apply siguen permitidos.')
        if es(p, 'gh', 'pr', 'merge'):
            n = numero_pr(p)
            if n is not None and n in set(cfg.get('no_fusionar', [])):
                return f'#{n} está en config/agente.json «no_fusionar» (decisión de David): no se fusiona.'
            rc, salida = consultar_carga()
            if rc in (1, 2):
                return ('Carga en curso o no comprobable: no fusionar (lección fusionar-durante-carga). Para que '
                        'entre sola al acabar: `gh pr edit N --add-label congelada-con-auto-merge` en una PR '
                        'congelada (descongelar activa su auto-merge).\n' + salida)
    return None


def main():
    sys.stderr.reconfigure(encoding='utf-8')  # Windows escribe en cp1252 por defecto; Claude Code lee UTF-8
    try:
        datos = json.loads(sys.stdin.buffer.read().decode('utf-8'))
        orden = (datos.get('tool_input') or {}).get('command') or ''
        razon = motivo(orden, config()) if orden else None
    except Exception as exc:  # noqa: BLE001 - el hook nunca debe bloquear por un fallo propio
        print(f'guarda.py: error interno ({type(exc).__name__}), se deja pasar', file=sys.stderr)
        return 0
    if razon:
        print('Bloqueado por scripts/agente/guarda.py: ' + razon, file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
