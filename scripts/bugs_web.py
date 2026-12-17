#!/usr/bin/env python3
"""Bucle cerrado de bugs de la web (jefe16, 16/12/2026): hallazgos de los recorridos de QA -> issues `bug-web`.

    python scripts/bugs_web.py sincronizar --fuente lector=qa-artifacts/lector/resultados.json [--fuente ...] [--seco]
    python scripts/bugs_web.py metricas [--repo OWNER/REPO]

Cada hallazgo se agrupa por causa (fuente + clase + detalle sin números ni URLs) y la agrupación lleva una huella
estable `<!-- bug-web:huella=... -->` en el cuerpo de la issue: misma huella = una sola issue, no una por URL.
Una huella nueva abre issue; una que sigue aparece actualiza la issue; una que desaparece de una fuente que SÍ se
ha ejecutado la cierra; una cerrada que vuelve a salir se reabre (regresión). Una fuente que no se ha ejecutado
nunca cierra nada.

Los hallazgos de diseño visual (`DISENO_TIPOS`) llevan la etiqueta `diseño-david` y los trabajadores no los arreglan.
Las issues las toma `cola.ps1` (etiqueta `en-cola` = ya hay una tarea para ella).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gh_listas  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
METRICAS_DIR = ROOT / '.ci' / 'metricas'
ETIQUETA = 'bug-web'
ETIQUETA_DISENO = 'diseño-david'
ETIQUETAS = {
    ETIQUETA: ('B60205', 'Bug de la web detectado por los recorridos de QA'),
    'en-cola': ('FBCA04', 'Ya hay una tarea en la cola de trabajadores para esta issue'),
    ETIQUETA_DISENO: ('C5DEF5', 'Diseño o estética: lo decide David, los trabajadores no lo arreglan'),
    'bug-web-atascado': ('D93F0B', 'Varios intentos automáticos sin cerrarla: requiere una persona'),
}
# tipos de hallazgo que son de diseño visual, no de funcionamiento (un desbordamiento horizontal sí es un bug)
DISENO_TIPOS = {('lector', 'fuera-de-pantalla'), ('interacciones', 'fuera-de-pantalla')}
MARCA = re.compile(r'<!--\s*bug-web:huella=([0-9a-f]{12})\s+fuente=([\w-]+)\s*-->')
MAX_EJEMPLOS = 15
MAX_NUEVAS = 20  # causas nuevas por pasada; el resto entra en la siguiente (las que persisten siguen apareciendo)


# ---------------------------------------------------------------- lectura y agrupación de hallazgos
def normalizar(texto: str) -> str:
    """Quita lo que cambia de un día a otro (URLs, números, espacios) para que la misma causa dé la misma huella."""
    t = re.sub(r'https?://\S+', 'URL', str(texto))
    t = re.sub(r'(?<![\w.])/([\w-]+)(?:/[^\s;,]*)?', r'/\1/*', t)  # una ruta cuenta por su primera sección
    t = re.sub(r'\d+', 'N', t)
    return re.sub(r'\s+', ' ', t).strip()[:100]


def huella(fuente: str, clase: str, detalle: str = '') -> str:
    return hashlib.sha1(f'{fuente}|{clase}|{normalizar(detalle)}'.encode('utf-8')).hexdigest()[:12]


def _hallazgos_lector(datos: dict) -> list[dict]:
    return [dict(clase=h['tipo'], detalle=h.get('detalle', ''), donde=h.get('ruta') or h.get('recorrido') or '?')
            for h in datos.get('hallazgos', [])]


def _hallazgos_enlaces(datos: dict) -> list[dict]:
    # una issue por clase: el detalle de cada enlace roto es el ejemplo, no la causa
    return [dict(clase=h['clase'], detalle='', donde=h.get('url') or h.get('origen') or h.get('detalle') or '?')
            for h in datos.get('hallazgos', [])]


def _hallazgos_seo(datos: dict) -> list[dict]:
    salida = []
    for clase, ejemplos in (datos.get('ejemplos') or {}).items():
        for e in ejemplos:
            salida.append(dict(clase=clase, detalle='', donde=e[0] if isinstance(e, list) and e else str(e)))
    return salida


def _hallazgos_escritorio(datos: dict) -> list[dict]:
    # qa/recorrido-clics-escritorio.mjs: {base, hallazgos:[{tipo, detalle, ruta}]}; sin informe o sin hallazgos = nada
    return [dict(clase=h['tipo'], detalle=h.get('detalle', ''), donde=h.get('ruta') or '?')
            for h in (datos or {}).get('hallazgos', [])]


LECTORES = {'lector': _hallazgos_lector, 'interacciones': _hallazgos_lector, 'escritorio': _hallazgos_escritorio,
            'enlaces': _hallazgos_enlaces, 'seo': _hallazgos_seo}
COMANDOS = {
    'lector': 'python qa/recorrido_lector.py --salida lector',
    'interacciones': 'python qa/recorrido_lector_interacciones.py --salida interacciones',
    'escritorio': 'node qa/recorrido-clics-escritorio.mjs publicada escritorio.json',
    'enlaces': 'python qa/enlaces_internos_recorrido.py --base publicada --out enlaces.json',
    'seo': 'python qa/seo_tecnico_recorrido.py --base publicada --out seo.json',
}


def agrupar(fuente: str, datos: dict) -> list[dict]:
    """Agrupa por causa: una entrada por huella con su recuento y ejemplos."""
    grupos: dict[str, dict] = {}
    for h in LECTORES[fuente](datos):
        hu = huella(fuente, h['clase'], h['detalle'])
        g = grupos.setdefault(hu, dict(huella=hu, fuente=fuente, clase=h['clase'], detalle=normalizar(h['detalle']),
                                       ejemplo_detalle=str(h['detalle'])[:200], donde=[], total=0,
                                       diseno=(fuente, h['clase']) in DISENO_TIPOS))
        g['total'] += 1
        if h['donde'] not in g['donde'] and len(g['donde']) < MAX_EJEMPLOS:
            g['donde'].append(h['donde'])
    return sorted(grupos.values(), key=lambda g: g['huella'])


def titulo(g: dict) -> str:
    resto = f": {g['detalle']}" if g['detalle'] else ''
    return f"[bug-web] {g['fuente']} · {g['clase']}{resto}"[:110]


def cuerpo(g: dict) -> str:
    lineas = [
        f"<!-- bug-web:huella={g['huella']} fuente={g['fuente']} -->",
        f"Detectado por el recorrido **{g['fuente']}**: clase `{g['clase']}`, {g['total']} caso(s) en la última pasada.",
        '',
    ]
    if g['ejemplo_detalle']:
        lineas += [f"Detalle (ejemplo): `{g['ejemplo_detalle']}`", '']
    lineas += ['Dónde (primeros ejemplos):', *[f'- `{d}`' for d in g['donde']]]
    if g['total'] > len(g['donde']):
        lineas.append(f"- … y {g['total'] - len(g['donde'])} más")
    lineas += ['', f"Reproducir: `{COMANDOS[g['fuente']]}`", '',
               'Arreglo: causa raíz (skill `causa-raiz`), arreglo general y el caso de regresión en ese mismo recorrido.',
               'Esta issue la mantiene `scripts/bugs_web.py`: se actualiza sola y se cierra cuando el hallazgo desaparece.']
    return '\n'.join(lineas)


# ---------------------------------------------------------------- GitHub
def gh(*args: str) -> str:
    r = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', errors='replace', check=False)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args[:3])}: {r.stderr.strip()[:300]}")
    return r.stdout


def issues_existentes(ejecutar=gh, repo: str | None = None) -> list[dict]:
    r = ['-R', repo] if repo else []
    return gh_listas.lista(ejecutar, 'issue', 'list', *r, '--label', ETIQUETA, '--state', 'all', '--json',
                           'number,state,title,body,labels,createdAt,closedAt,assignees', tope=2000)


def asegurar_etiquetas(ejecutar=gh, repo: str | None = None) -> None:
    r = ['-R', repo] if repo else []
    for nombre, (color, desc) in ETIQUETAS.items():
        try:
            ejecutar('label', 'create', nombre, *r, '--color', color, '--description', desc)
        except RuntimeError:
            pass  # ya existe


def decidir(grupos: list[dict], existentes: list[dict], fuentes_ejecutadas: set[str]) -> list[tuple]:
    """Acciones (puras, testeables): ('crear', g) ('actualizar', n, g) ('reabrir', n, g) ('cerrar', n, huella)."""
    por_huella = {}
    for i in sorted(existentes, key=lambda i: i['number']):
        m = MARCA.search(i.get('body') or '')
        if m:
            por_huella[m.group(1)] = (i, m.group(2))
    acciones, vistas, nuevas = [], set(), 0
    for g in grupos:
        vistas.add(g['huella'])
        previa = por_huella.get(g['huella'])
        if previa is None:
            nuevas += 1
            if nuevas <= MAX_NUEVAS:  # una tormenta de causas nuevas es casi siempre un falso positivo del recorrido
                acciones.append(('crear', g))
        elif previa[0]['state'].upper() == 'CLOSED':
            acciones.append(('reabrir', previa[0]['number'], g))
        elif (previa[0].get('body') or '').strip() != cuerpo(g).strip():
            acciones.append(('actualizar', previa[0]['number'], g))
    for hu, (i, fuente) in por_huella.items():
        if hu not in vistas and i['state'].upper() == 'OPEN' and fuente in fuentes_ejecutadas:
            acciones.append(('cerrar', i['number'], hu))
    return acciones


def aplicar(acciones: list[tuple], ejecutar=gh, repo: str | None = None) -> None:
    r = ['-R', repo] if repo else []
    for a in acciones:
        if a[0] == 'crear':
            g = a[1]
            etiquetas = [ETIQUETA] + ([ETIQUETA_DISENO] if g['diseno'] else [])
            ejecutar('issue', 'create', *r, '--title', titulo(g), '--body', cuerpo(g),
                     *[x for e in etiquetas for x in ('--label', e)])
        elif a[0] in ('actualizar', 'reabrir'):
            _, n, g = a
            ejecutar('issue', 'edit', str(n), *r, '--title', titulo(g), '--body', cuerpo(g))
            if a[0] == 'reabrir':
                ejecutar('issue', 'reopen', str(n), *r, '--comment',
                         'El hallazgo ha vuelto a aparecer en el recorrido nocturno: se reabre (regresión).')
        elif a[0] == 'cerrar':
            ejecutar('issue', 'close', str(a[1]), *r, '--comment',
                     'El hallazgo ya no aparece en el recorrido nocturno: se cierra solo.')


def cmd_sincronizar(args) -> int:
    grupos, ejecutadas = [], set()
    for par in args.fuente:
        fuente, _, ruta = par.partition('=')
        if fuente not in LECTORES:
            print(f'fuente desconocida: {fuente}', file=sys.stderr)
            return 2
        p = Path(ruta)
        if not p.is_file():
            print(f'AVISO: {fuente} no ha producido {p}: no se cierra nada de esa fuente', file=sys.stderr)
            continue
        grupos += agrupar(fuente, json.loads(p.read_text(encoding='utf-8')))
        ejecutadas.add(fuente)
    if not args.seco:
        asegurar_etiquetas(repo=args.repo)
    acciones = decidir(grupos, issues_existentes(repo=args.repo), ejecutadas)
    resumen = {k: sum(1 for a in acciones if a[0] == k) for k in ('crear', 'actualizar', 'reabrir', 'cerrar')}
    print(json.dumps(dict(fuentes=sorted(ejecutadas), causas=len(grupos), **resumen), ensure_ascii=False))
    if args.seco:
        for a in acciones:
            print('  -', a[0], titulo(a[-1]) if isinstance(a[-1], dict) else a[1:])
        return 0
    aplicar(acciones, repo=args.repo)
    return 0


# ---------------------------------------------------------------- métrica diaria
def _fecha(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


def calcular_metricas(issues: list[dict], ahora: datetime) -> dict:
    abiertas = [i for i in issues if i['state'].upper() == 'OPEN']
    edades = [(ahora - _fecha(i['createdAt'])).total_seconds() / 86400 for i in abiertas]
    etiqueta = lambda i, n: any(l['name'] == n for l in i.get('labels', []))  # noqa: E731
    return dict(abiertos=len(abiertas), cerrados=len(issues) - len(abiertas),
                edad_media_dias=round(sum(edades) / len(edades), 1) if edades else 0.0,
                en_cola=sum(1 for i in abiertas if etiqueta(i, 'en-cola')),
                diseno_david=sum(1 for i in abiertas if etiqueta(i, ETIQUETA_DISENO)))


def cmd_metricas(args) -> int:
    ahora = datetime.now(timezone.utc)
    m = calcular_metricas(issues_existentes(repo=args.repo), ahora)
    destino = METRICAS_DIR / 'bugs-web.json'   # ruta fija: ya no viene de argv (Sonar S8707)
    destino.parent.mkdir(parents=True, exist_ok=True)
    historia = json.loads(destino.read_text(encoding='utf-8')) if destino.is_file() else {}
    historia[date.today().isoformat()] = m
    destino.write_text(json.dumps(dict(sorted(historia.items())), ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(m, ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='orden', required=True)
    s = sub.add_parser('sincronizar')
    s.add_argument('--fuente', action='append', default=[], metavar='NOMBRE=RUTA')
    s.add_argument('--seco', action='store_true', help='solo muestra lo que haría')
    s.add_argument('--repo')
    m = sub.add_parser('metricas')
    m.add_argument('--repo')
    a = ap.parse_args(argv)
    return cmd_sincronizar(a) if a.orden == 'sincronizar' else cmd_metricas(a)


if __name__ == '__main__':
    sys.exit(main())
