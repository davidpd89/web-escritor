"""Convierte las líneas «BUG <gravedad> <id>: ...» de la última ejecución de recorrido.log en un único aviso ntfy.

Lo llama scripts/recorrido-bugs-movil.cmd al terminar el recorrido. Reutiliza el envío de scripts/pulso.py (mismo tema
y misma función `ntfy`; sin tema solo queda en el registro). Con 0 BUG no envía nada.
  python scripts/recorrido_aviso.py <recorrido.log> [--seco]
"""
import importlib.util
import re
import sys
from pathlib import Path

ORDEN = {'alta': 0, 'media-alta': 1, 'media': 2, 'baja-media': 3, 'baja': 4}
LINEA_BUG = re.compile(r'^\s*BUG\s+(\S+)\s+(\S+?):')


def ultima_ejecucion(texto):
    """Líneas posteriores al último separador «==== fecha» (la ejecución que acaba de terminar)."""
    lineas = texto.splitlines()
    for i in range(len(lineas) - 1, -1, -1):
        if lineas[i].startswith('===='):
            return lineas[i + 1:]
    return lineas


def bugs_de(lineas):
    """[(gravedad, id)] sin repetir (el mismo bug sale una vez por dispositivo), ordenado por gravedad."""
    vistos = {}
    for linea in lineas:
        m = LINEA_BUG.match(linea)
        if m:
            vistos.setdefault((m.group(1), m.group(2)), None)
    return sorted(vistos, key=lambda b: (ORDEN.get(b[0], 9), b[1]))


def resumen(bugs):
    """(titulo, texto) del aviso único, o None si no hay bugs."""
    if not bugs:
        return None
    return (f'Recorrido móvil: {len(bugs)} bug(s)', '\n'.join(f'• {g} {i}' for g, i in bugs))


def cargar_pulso():
    spec = importlib.util.spec_from_file_location('pulso', Path(__file__).with_name('pulso.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv):
    seco = '--seco' in argv
    args = [a for a in argv if a != '--seco']
    if not args:
        print(__doc__)
        return 2
    log = Path(args[0])
    try:
        texto = log.read_text(encoding='utf-8', errors='replace')
    except OSError as e:
        print(f'no se puede leer {log}: {e}', file=sys.stderr)
        return 1
    aviso = resumen(bugs_de(ultima_ejecucion(texto)))
    if aviso is None:
        print('0 BUG: sin aviso')
        return 0
    titulo, cuerpo = aviso
    if seco:
        print(f'[seco] {titulo}\n{cuerpo}')
        return 0
    enviado = cargar_pulso().ntfy(titulo, cuerpo, prioridad='default')
    print(f'aviso {"enviado" if enviado else "NO enviado (ver arriba)"}: {titulo}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
