"""Tarea Gemini 9267 + Meta 9239 + Copilot 9264 (un carril) con código fijado en un worktree operativo propio.

Al arrancar deja el árbol en origin/main (meta_bucle.refrescar_arbol, 24/12: el árbol operativo seguía sin #2811 y
los carriles habrían escrito con el prompt viejo); después no cambia checkout ni actualiza código mientras los hijos
están vivos. --base conserva los
perfiles, estados, salida y bloqueo del servicio anterior. Agrupación optativa por CLI.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from meta_control import file_lock
import meta_bucle

ROOT = Path(__file__).resolve().parents[1]
# 22/12 (David): el 9229 es del Edge de Vinted/RRSS (segunda mano); el Gemini de las fichas pasa al 9267.
CARRILES = [('gemini', 'gemini-web', 9267, False), ('meta', 'meta', 9239, True),
            ('copilot', 'copilot-web', 9264, False)]
# 22/12 (David): un solo carril de Copilot (9264, una pestaña) enviando al doble de ritmo (copilot_web.ESPACIO_ENVIOS_S
# 60 -> 30 s). Los dos carriles compartían ese espaciado: el 20/12 enviaron 1.381 mensajes de un tope de 1.440, así que
# el segundo Edge (9266, ~1 GB de RAM) no sumaba velocidad; ahora el ritmo lo marca el espaciado de un único carril.
# Copilot usa el perfil con la sesión Business que abre el lanzador de Edge (9264): una sola sesión que renovar.
# Las reservas de la carpeta out compartida reparten los libros (y con --agrupar-autor, los autores) entre carriles.
PERFILES = {'copilot': Path.home() / '.edge-copilot-9264'}
# 18/12: los carriles escribían en <base>/out, que nadie publica, con reservas propias: 4.144 fichas sin subir y
# 13.837 repetidas con GPT/Meta 9265. Por defecto usan la salida que publica la tarea web-escritor-textos a las 21 h.
SALIDA_PUBLICADA = Path(r'C:\GIT\wt-textos-bucle\.local\reading-texts\out')
# Tope de lote por carril, medido el 18/12 con lote 20: Copilot corta la respuesta tras unas 2 fichas (0 guardadas en
# 9 h) y Gemini agota el plazo del turno (17 de 151 guardadas). Meta 9239 guarda 20/20. Con lote 5, GPT y Meta 9265
# guardan más del 95 %.
# 18/12 tarde: con el lector que no pierde respuestas fuera de las 3 visibles, Copilot (cuenta 2, 9266) guardó 5 de 6 por
# lote; el tope 2 venía de la medición anterior.
LOTE_MAX = {'copilot': 6, 'gemini': 5}
# 22/12: los cuatro carriles arrancaban a la vez y, como cada uno se reinicia solo al cumplir su hora, seguían
# sincronizados: cuatro cargas del catálogo y cuatro cálculos de la cola a la misma hora dejaron el equipo sin RAM
# (626 MB libres, lectores Amazon paginando). Escalonados al arrancar, el desfase se mantiene en los reinicios.
ESCALON_S = 180
# Misma actualización del árbol que textos-meta: los textos salen siempre del reading-texts.py de origin/main.
ACTUALIZAR_ARBOL = meta_bucle.refrescar_arbol


def lote(args, name):
    tope = LOTE_MAX.get(name)
    if args.batch is None:
        return tope
    return min(args.batch, tope) if tope else args.batch


def salida(args):
    return getattr(args, 'out', None) or args.base / 'out'


def orden(args, name, provider, port, reverse):
    base = args.base
    result = [sys.executable.replace('pythonw.exe', 'python.exe'), '-u',
              str(ROOT / 'scripts/textos_web_bucle.py'), '--proveedor', provider,
              '--puerto', str(port), '--perfil', str(PERFILES.get(name, base / ('perfil-' + name))),
              '--estado', str(base / (name + '-state.json')), '--out', str(salida(args))]
    if reverse:
        result.append('--desde-final')
    if args.agrupar_autor:
        result.append('--agrupar-autor')
    size = lote(args, name)
    if size is not None:
        result += ['--batch', str(size)]
    return result


def servir(args):
    children, streams = [], []
    args.base.mkdir(parents=True, exist_ok=True)
    with file_lock(args.base / 'servicio.lock', blocking=False):
        # Se pueden actualizar informes mientras corre; el código debe corresponder al commit fijado.
        def git(*flags):
            return subprocess.check_output(['git', *flags], cwd=ROOT, text=True, encoding='utf-8',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), timeout=60).strip()
        ACTUALIZAR_ARBOL(ROOT)
        if git('status', '--porcelain', '--untracked-files=no', '--', 'scripts/'):
            raise RuntimeError('Worktree con cambios de código sin commit')
        commit, started = git('rev-parse', 'HEAD'), time.time()
        try:
            for i, (name, provider, port, reverse) in enumerate(CARRILES):
                if i:
                    time.sleep(ESCALON_S)
                stream = (args.base / (name + '-servicio.log')).open('a', encoding='utf-8', buffering=1)
                streams.append(stream)
                stream.write(f'=== codigo {commit} inicio_epoch {started} '
                             f'agrupar_autor={args.agrupar_autor} batch={args.batch}\n')
                child = subprocess.Popen(orden(args, name, provider, port, reverse), cwd=ROOT,
                    stdin=subprocess.DEVNULL, stdout=stream, stderr=stream,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                children.append((name, child))
            (args.base / 'servicios.json').write_text(json.dumps({
                'inicio_epoch': started, 'commit_codigo': commit, 'worktree': str(ROOT),
                'supervisor': os.getpid(), 'hijos': {name: child.pid for name, child in children},
                'salida': str(salida(args)), 'publicacion': salida(args) == SALIDA_PUBLICADA,
                'agrupar_autor': args.agrupar_autor, 'batch': args.batch,
            }, indent=2), encoding='utf-8')
            while all(child.poll() is None for _, child in children):
                time.sleep(30)
            return 1
        finally:
            for _, child in children:
                if child.poll() is None:
                    subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'],
                                   capture_output=True, timeout=30)
            for stream in streams:
                stream.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', required=True, type=Path)
    parser.add_argument('--agrupar-autor', action='store_true')
    parser.add_argument('--batch', type=int)
    parser.add_argument('--out', type=Path, default=SALIDA_PUBLICADA,
                        help='salida compartida con los demás bucles de textos (por defecto, la que se publica)')
    args = parser.parse_args(argv)
    if args.batch is not None and args.batch < 1:
        parser.error('--batch debe ser positivo')
    args.base = args.base.resolve()
    try:
        return servir(args)
    except BlockingIOError:
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
