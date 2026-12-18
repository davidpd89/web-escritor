#!/usr/bin/env python3
"""Pendientes de `.ci/`: una entrada = un fichero; `.ci/PENDIENTES.md` es un índice GENERADO que no se versiona.

Por qué (17/12/2026, #2401): `.ci/PENDIENTES.md` era un fichero único que casi toda PR editaba (10 abiertas a la vez);
cada fusión dejaba DIRTY a las demás y `merge=union` en .gitattributes no ayuda en GitHub, que no ejecuta drivers.
Con un fichero por entrada, dos PR nunca editan el mismo fichero.

Estructura (en git: `.gitignore` deja pasar solo `.ci/pendientes/`):

    .ci/pendientes/<seccion>/_seccion.md                  titulo + orden de la sección (se crea una vez)
    .ci/pendientes/<seccion>/<AAAA-MM-DD>-<slug>.md       una fila = un fichero
    .ci/PENDIENTES.md                                     índice generado, ignorado por git (no se edita)

Cada entrada lleva este frontmatter (valores entre comillas dobles, JSON) y debajo el texto libre:

    ---
    estado: "[ ]"            # "[ ]" abierta, "[x]" hecha (solo con el arreglo en main y verificado), "nota" sin casilla
    prioridad: "normal"      # alta | normal | baja
    tarea: "Frase corta"
    pr: "#2401"              # "" si no hay PR; varias separadas por coma
    ---

Uso:
    python scripts/pendientes_indice.py                       # regenera .ci/PENDIENTES.md
    python scripts/pendientes_indice.py --comprobar           # valida entradas y secciones (lo mismo que el contrato)
    python scripts/pendientes_indice.py --nuevo actions --tarea "Problema → arreglo permanente" --pr 2425
    python scripts/pendientes_indice.py --estado fusion-015 x --pr 2450 --nota "Verificado en main"
    python scripts/pendientes_indice.py --estado .ci/pendientes/actions/2026-12-17-p1.md ~
    python scripts/pendientes_indice.py --migrar [--origen origin/main:.ci/PENDIENTES.md|RUTA] [--forzar]

`--estado <id-o-fichero> [x|~| ]` edita UNA fila existente (id = nombre sin fecha ni .md, p. ej. `fusion-015`, o la ruta);
estado `x` = «[x]», `~` = «nota», `' '` = «[ ]» (también valen los literales). `--pr N` añade la PR a la fila y
`--nota "texto"` añade una línea de nota al final; ambas se pueden combinar con --estado o ir solas. Solo toca el fichero
de esa fila (dos PR con filas distintas no chocan) y regenera el índice como el resto de órdenes. Con `--nuevo`,
`--estado` sigue siendo el estado de la fila nueva.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CARPETA = RAIZ / '.ci' / 'pendientes'
INDICE = RAIZ / '.ci' / 'PENDIENTES.md'
ORIGEN_POR_DEFECTO = 'origin/main:.ci/PENDIENTES.md'
FECHA_MIGRACION = '2026-12-17'
# Nombre de carpeta de cada sección del PENDIENTES.md de 17/12 (por el principio del título); el resto, slug del título.
NOMBRES_MIGRACION = (
    ('16/12 (jefe13)', 'redirecciones-404'), ('15/12 mañana (jefe)', 'jefe-15-12'), ('David 15/12', 'david-15-12'),
    ('Formatos Kindle/Audible', 'formatos-kindle-audible'), ('Catálogo móvil: petición', 'catalogo-movil-david'),
    ('Principio de David', 'principio-david'), ('Arrastrado', 'arrastrado'), ('14/12 mañana', 'catalogo-movil-14-12'),
    ('REVISAR 17/12', 'revisar-17-12'), ('Jefe 16/12', 'jefe-16-12'), ('Formatos y precios', 'formatos-precios'),
)

ESTADOS = ('[ ]', '[x]', 'nota')
PRIORIDADES = ('alta', 'normal', 'baja')
RE_NOMBRE = re.compile(r'^\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.md$')
RE_SECCION = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
RE_PR = re.compile(r'^#\d{2,6}(?:, #\d{2,6})*$')
RE_CASILLA = re.compile(r'^- \[( |x)\] ')
RE_INICIO_BLOQUE = re.compile(r'^(- |\d+\. )')
TITULO_INDICE = '# Pendientes (índice generado)'
AVISO_INDICE = (
    '> GENERADO por `python scripts/pendientes_indice.py` desde `.ci/pendientes/`. No se edita ni se versiona: '
    'las filas nuevas son ficheros en `.ci/pendientes/<seccion>/`.'
)


# --- lectura y validación ---------------------------------------------------------------------------------------

def _valor(texto: str) -> str:
    texto = texto.strip()
    if texto.startswith('"'):
        return json.loads(texto)
    return texto


def partir_frontmatter(texto: str) -> tuple[dict[str, str], str]:
    """Devuelve (campos, cuerpo). Lanza ValueError si no hay frontmatter bien cerrado."""
    lineas = texto.replace('\r\n', '\n').split('\n')
    if not lineas or lineas[0].strip() != '---':
        raise ValueError('falta el frontmatter (la primera línea debe ser ---)')
    try:
        fin = lineas.index('---', 1)
    except ValueError:
        raise ValueError('frontmatter sin cerrar (falta la segunda línea ---)') from None
    campos: dict[str, str] = {}
    for n, linea in enumerate(lineas[1:fin], start=2):
        if not linea.strip():
            continue
        clave, sep, valor = linea.partition(':')
        if not sep or not re.fullmatch(r'[a-z_]+', clave.strip()):
            raise ValueError(f'línea {n} del frontmatter no es «clave: valor»: {linea!r}')
        try:
            campos[clave.strip()] = _valor(valor)
        except json.JSONDecodeError as e:
            raise ValueError(f'línea {n}: valor entre comillas no válido ({e.msg})') from None
    cuerpo = '\n'.join(lineas[fin + 1:]).strip('\n')
    return campos, cuerpo


def validar_entrada(campos: dict[str, str], cuerpo: str) -> list[str]:
    errores = []
    for clave in ('estado', 'prioridad', 'tarea', 'pr'):
        if clave not in campos:
            errores.append(f'falta «{clave}»')
    if errores:
        return errores
    if campos['estado'] not in ESTADOS:
        errores.append(f'estado {campos["estado"]!r} no es uno de {ESTADOS}')
    if campos['prioridad'] not in PRIORIDADES:
        errores.append(f'prioridad {campos["prioridad"]!r} no es una de {PRIORIDADES}')
    if not campos['tarea'].strip():
        errores.append('«tarea» vacía')
    if '\n' in campos['tarea']:
        errores.append('«tarea» debe ir en una línea')
    if campos['pr'] and not RE_PR.match(campos['pr']):
        errores.append(f'pr {campos["pr"]!r}: usa «#1234» o «#1234, #1250», o vacío')
    if not cuerpo.strip():
        errores.append('sin texto debajo del frontmatter')
    desconocidas = set(campos) - {'estado', 'prioridad', 'tarea', 'pr'}
    if desconocidas:
        errores.append(f'campos desconocidos: {sorted(desconocidas)}')
    return errores


def cargar(carpeta: Path = CARPETA) -> tuple[list[dict], list[str]]:
    """(secciones ordenadas, errores). Cada sección: {nombre, titulo, orden, entradas:[{ruta, campos, cuerpo}]}."""
    errores: list[str] = []
    secciones = []
    if not carpeta.is_dir():
        return [], [f'no existe {carpeta}']
    for d in sorted(p for p in carpeta.iterdir() if p.is_dir()):
        rel = d.name
        if not RE_SECCION.match(rel):
            errores.append(f'{rel}/: nombre de sección no válido (minúsculas, números y guiones)')
            continue
        meta = d / '_seccion.md'
        titulo, orden = rel, 1000
        if not meta.is_file():
            errores.append(f'{rel}/_seccion.md: falta (titulo y orden de la sección)')
        else:
            try:
                campos, _ = partir_frontmatter(meta.read_text(encoding='utf-8'))
                titulo = campos.get('titulo', '').strip()
                if not titulo:
                    errores.append(f'{rel}/_seccion.md: falta «titulo»')
                    titulo = rel
                orden = int(campos.get('orden', ''))
            except ValueError as e:
                errores.append(f'{rel}/_seccion.md: {e}')
        entradas = []
        for f in sorted(d.iterdir()):
            if f.name == '_seccion.md' or not f.is_file():
                continue
            nombre = f'{rel}/{f.name}'
            if not RE_NOMBRE.match(f.name):
                errores.append(f'{nombre}: nombre no válido (AAAA-MM-DD-slug.md, minúsculas y guiones)')
                continue
            try:
                datetime.date.fromisoformat(f.name[:10])
                campos, cuerpo = partir_frontmatter(f.read_text(encoding='utf-8'))
            except ValueError as e:
                errores.append(f'{nombre}: {e}')
                continue
            fallos = validar_entrada(campos, cuerpo)
            if fallos:
                errores.extend(f'{nombre}: {x}' for x in fallos)
                continue
            entradas.append({'ruta': nombre, 'campos': campos, 'cuerpo': cuerpo})
        secciones.append({'nombre': rel, 'titulo': titulo, 'orden': orden, 'entradas': entradas})
    secciones.sort(key=lambda s: (s['orden'], s['nombre']))
    return secciones, errores


# --- índice generado --------------------------------------------------------------------------------------------

def renderizar_entrada(entrada: dict) -> str:
    estado, cuerpo = entrada['campos']['estado'], entrada['cuerpo']
    return cuerpo if estado == 'nota' else f'- {estado} {cuerpo}'


def renderizar(secciones: list[dict]) -> str:
    salida = [TITULO_INDICE, '', AVISO_INDICE]
    for s in secciones:
        if not s['entradas']:
            continue
        salida += ['', f'## {s["titulo"]}']
        salida += [renderizar_entrada(e) for e in s['entradas']]
    return '\n'.join(salida) + '\n'


def escribir_indice(secciones: list[dict]) -> Path:
    INDICE.parent.mkdir(parents=True, exist_ok=True)
    INDICE.write_text(renderizar(secciones), encoding='utf-8', newline='\n')
    return INDICE


def abiertas(carpeta: Path = CARPETA) -> list[tuple[str, dict]]:
    """[(seccion, entrada)] con estado «[ ]»; lo usa el arranque de sesión (scripts/agente/inicio.py)."""
    secciones, _ = cargar(carpeta)
    return [(s['nombre'], e) for s in secciones for e in s['entradas'] if e['campos']['estado'] == '[ ]']


# --- escritura de entradas --------------------------------------------------------------------------------------

def slug(texto: str, maximo: int = 40) -> str:
    base = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode('ascii').lower()
    base = re.sub(r'[^a-z0-9]+', '-', base).strip('-')
    return base[:maximo].strip('-') or 'entrada'


def contenido_entrada(estado: str, prioridad: str, tarea: str, pr: str, cuerpo: str) -> str:
    cabecera = ['---', f'estado: {json.dumps(estado, ensure_ascii=False)}',
                f'prioridad: {json.dumps(prioridad, ensure_ascii=False)}',
                f'tarea: {json.dumps(tarea, ensure_ascii=False)}', f'pr: {json.dumps(pr, ensure_ascii=False)}', '---']
    return '\n'.join(cabecera) + '\n' + cuerpo.strip('\n') + '\n'


def contenido_seccion(titulo: str, orden: int) -> str:
    return f'---\ntitulo: {json.dumps(titulo, ensure_ascii=False)}\norden: {orden}\n---\n'


def prs_en(texto: str, maximo: int = 5) -> str:
    vistas: list[str] = []
    for n in re.findall(r'#(\d{3,5})\b', texto):
        if f'#{n}' not in vistas:
            vistas.append(f'#{n}')
    return ', '.join(vistas[:maximo])


def tarea_corta(texto: str, maximo: int = 90) -> str:
    una = ' '.join(texto.split())
    return una if len(una) <= maximo else una[:maximo - 1].rstrip() + '…'


# --- migración desde el PENDIENTES.md único ---------------------------------------------------------------------

def partir_bloques(lineas: list[str]) -> list[list[str]]:
    """Una fila = un bloque: línea sin sangría (viñeta, «1.» o párrafo) más las líneas con sangría que la siguen."""
    bloques: list[list[str]] = []
    parrafo_abierto = False  # el último bloque es un párrafo suelto y no hubo línea vacía desde entonces
    for linea in lineas:
        if not linea.strip():
            parrafo_abierto = False
        elif linea[0] in ' 	' and bloques:
            bloques[-1].append(linea.rstrip())
        elif parrafo_abierto and not RE_INICIO_BLOQUE.match(linea):
            bloques[-1].append(linea.rstrip())
        else:
            bloques.append([linea.rstrip()])
            parrafo_abierto = not RE_INICIO_BLOQUE.match(linea)
    return bloques


def secciones_de_origen(texto: str) -> list[tuple[str, list[str]]]:
    """[(titulo, lineas)] por cada `## `; lo anterior al primero (el `# ` de cabecera) se descarta."""
    resultado: list[tuple[str, list[str]]] = []
    for linea in texto.replace('\r\n', '\n').split('\n'):
        if linea.startswith('## '):
            resultado.append((linea[3:].strip(), []))
        elif resultado:
            resultado[-1][1].append(linea)
    return resultado


def nombre_seccion(titulo: str) -> str:
    return next((n for prefijo, n in NOMBRES_MIGRACION if titulo.startswith(prefijo)), slug(titulo, 40))


def migrar_texto(texto: str, carpeta: Path) -> dict[str, int]:
    """Escribe los ficheros de `carpeta` desde el texto del PENDIENTES.md único. Devuelve {seccion: filas}."""
    cuentas: dict[str, int] = {}
    usados: set[str] = set()
    for orden, (titulo, lineas) in enumerate(secciones_de_origen(texto), start=1):
        nombre = nombre_seccion(titulo)
        while nombre in usados:
            nombre += '-2'
        usados.add(nombre)
        d = carpeta / nombre
        d.mkdir(parents=True, exist_ok=True)
        (d / '_seccion.md').write_text(contenido_seccion(titulo, orden * 10), encoding='utf-8', newline='\n')
        for n, bloque in enumerate(partir_bloques(lineas), start=1):
            primera = bloque[0]
            m = RE_CASILLA.match(primera)
            if m:
                estado, bloque = '[x]' if m.group(1) == 'x' else '[ ]', [primera[m.end():]] + bloque[1:]
            else:
                estado = 'nota'
            texto_bloque = '\n'.join(bloque)
            prioridad = 'alta' if re.search(r'prioridad 1|NO OLVIDAR|URGENTE', texto_bloque) else 'normal'
            tarea = tarea_corta(re.sub(r'^(- |\d+\. )', '', bloque[0]) if not m else bloque[0])
            fichero = d / f'{FECHA_MIGRACION}-{n:03d}-{slug(tarea)}.md'
            fichero.write_text(contenido_entrada(estado, prioridad, tarea, prs_en(texto_bloque), texto_bloque),
                               encoding='utf-8', newline='\n')
            cuentas[nombre] = cuentas.get(nombre, 0) + 1
    return cuentas


def normalizado(texto: str) -> list[str]:
    return [l.rstrip() for l in texto.replace('\r\n', '\n').split('\n') if l.strip()]


# Ref de git seguro (`rama:ruta`, `HEAD~1:ruta`...): sin '-' inicial ni caracteres de shell/opción.
RE_REF_SEGURA = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_./~^@:+,=-]*$')


def leer_origen(origen: str) -> str:
    """Lee el origen: un fichero DENTRO de la raíz del repo, o un objeto de git (`ref:ruta`)."""
    if not origen or origen.startswith('-'):
        raise SystemExit(f'origen no válido (no puede estar vacío ni empezar por "-"): {origen!r}')
    raiz = RAIZ.resolve()
    ruta = (raiz / origen).resolve()  # una ruta absoluta sustituye a la raíz; se valida abajo
    if ruta.is_relative_to(raiz):
        if ruta.is_file():
            return ruta.read_text(encoding='utf-8')
    elif ruta.exists():
        raise SystemExit(f'ruta fuera de la raíz del repo ({raiz}): {origen}')
    if not RE_REF_SEGURA.match(origen) or '..' in origen:
        raise SystemExit(f'ref de git no válida: {origen!r}')
    r = subprocess.run(['git', 'show', '--end-of-options', origen], cwd=raiz, capture_output=True, check=False)
    if r.returncode != 0:
        raise SystemExit(f'no se pudo leer {origen}: {r.stderr.decode("utf-8", "replace").strip()}')
    return r.stdout.decode('utf-8')


def migrar(origen: str, forzar: bool, carpeta: Path = CARPETA) -> int:
    existentes = [p for p in carpeta.rglob('*.md')] if carpeta.is_dir() else []
    if existentes and not forzar:
        print(f'{carpeta} ya tiene {len(existentes)} ficheros: la migración es de una sola vez. '
              'Con --forzar se rehace desde cero (borra solo las secciones migradas con el mismo nombre).')
        return 1
    texto = leer_origen(origen)
    esperado = normalizado('\n'.join(l for _, ls in secciones_de_origen(texto) for l in ls))
    if forzar and carpeta.is_dir():
        for titulo, _ in secciones_de_origen(texto):
            for f in (carpeta / nombre_seccion(titulo)).glob('*.md'):
                f.unlink()
    cuentas = migrar_texto(texto, carpeta)
    secciones, errores = cargar(carpeta)
    if errores:
        print('Migración con errores:\n' + '\n'.join(errores))
        return 1
    # Comprobación de ida y vuelta: el índice regenerado tiene las mismas líneas (sin vacías) que el origen.
    migradas = [s for s in secciones if s['nombre'] in cuentas]
    obtenido = normalizado('\n'.join(l for s in migradas for l in
                                     [renderizar_entrada(e) for e in s['entradas']]))
    if obtenido != esperado:
        print('La migración NO conserva el texto: no es idéntico al origen (revisar partir_bloques).')
        return 1
    print(f'Migradas {sum(cuentas.values())} filas en {len(cuentas)} secciones; ida y vuelta idéntica '
          f'({len(esperado)} líneas no vacías).')
    return 0


# --- línea de órdenes -------------------------------------------------------------------------------------------

def nuevo(seccion: str, tarea: str, pr: str, prioridad: str, estado: str, texto: str) -> int:
    d = CARPETA / seccion
    if not (d / '_seccion.md').is_file():
        print(f'La sección {seccion!r} no existe: crea {d}/_seccion.md (titulo y orden) o usa una de '
              f'{sorted(p.name for p in CARPETA.iterdir() if p.is_dir())}')
        return 1
    pr = ', '.join(f'#{n.strip("# ")}' for n in pr.split(',') if n.strip("# ")) if pr else ''
    fichero = d / f'{datetime.date.today().isoformat()}-{slug(tarea)}.md'
    if fichero.exists():
        print(f'Ya existe {fichero.name}: edítalo en lugar de duplicarlo.')
        return 1
    contenido = contenido_entrada(estado, prioridad, tarea, pr, texto or tarea)
    campos, cuerpo = partir_frontmatter(contenido)
    fallos = validar_entrada(campos, cuerpo)
    if fallos:
        print('\n'.join(fallos))
        return 1
    d.mkdir(parents=True, exist_ok=True)
    fichero.write_text(contenido, encoding='utf-8', newline='\n')
    print(fichero.relative_to(RAIZ).as_posix())
    return 0


ALIAS_ESTADO = {'x': '[x]', 'X': '[x]', '~': 'nota', ' ': '[ ]', '': '[ ]', '[ ]': '[ ]', '[x]': '[x]', 'nota': 'nota'}


def normalizar_estado(valor: str) -> str | None:
    return ALIAS_ESTADO.get(valor)


def ruta_dentro(base: Path, ruta: Path) -> Path:
    """Resuelve `ruta` y exige que quede dentro de `base`; si no, aborta con error claro."""
    base_r, ruta_r = base.resolve(), ruta.resolve()
    if not ruta_r.is_relative_to(base_r):
        raise SystemExit(f'ruta fuera de {base_r}: {ruta}')
    return ruta_r


def buscar_fila(ref: str, carpeta: Path | None = None) -> tuple[Path | None, str]:
    """(fichero, error). `ref` = ruta (absoluta, relativa al repo o `seccion/fichero`) o id (nombre sin fecha ni .md)."""
    carpeta = CARPETA if carpeta is None else carpeta
    ref = ref.strip()
    # El fichero devuelto sale SIEMPRE del listado de la carpeta, nunca de la ruta recibida por CLI.
    todos = [f for f in sorted(carpeta.glob('*/*.md')) if f.name != '_seccion.md']
    for c in (Path(ref), RAIZ / ref, carpeta / ref):
        try:
            resuelta = c.resolve()
        except (OSError, ValueError):
            continue
        for f in todos:
            if f.resolve() == resuelta:
                return ruta_dentro(carpeta, f), ''
    clave = ref[:-3] if ref.endswith('.md') else ref
    exactos = [f for f in todos if f.stem == clave or f.stem[11:] == clave]
    if len(exactos) == 1:
        return exactos[0], ''
    if len(exactos) > 1:
        return None, f'«{ref}» es ambiguo: ' + ', '.join(f.relative_to(carpeta).as_posix() for f in exactos)
    return None, f'no hay ninguna fila con id o ruta «{ref}» en {carpeta.name}/'


def cambiar_estado(ref: str, estado: str | None, pr: str, nota: str, carpeta: Path | None = None) -> int:
    fichero, error = buscar_fila(ref, carpeta)
    if fichero is None:
        print(error)
        return 1
    if estado is None and not pr and not nota:
        print('--estado sin cambios: indica un estado (x, ~, " ") y/o --pr N y/o --nota "texto"')
        return 1
    fichero = ruta_dentro((CARPETA if carpeta is None else carpeta), fichero)
    campos, cuerpo = partir_frontmatter(fichero.read_text(encoding='utf-8'))
    if estado is not None:
        campos['estado'] = estado
    if pr:
        nuevas = [f'#{n.strip("# ")}' for n in pr.split(',') if n.strip('# ')]
        previas = [x.strip() for x in campos['pr'].split(',') if x.strip()]
        campos['pr'] = ', '.join(previas + [n for n in nuevas if n not in previas])
    if nota:
        cuerpo = cuerpo.rstrip('\n') + '\n  - ' + ' '.join(nota.split())
    fallos = validar_entrada(campos, cuerpo)
    if fallos:
        print('\n'.join(fallos))
        return 1
    fichero.write_text(contenido_entrada(campos['estado'], campos['prioridad'], campos['tarea'], campos['pr'], cuerpo),
                       encoding='utf-8', newline='\n')
    secciones, errores = cargar(fichero.parent.parent)
    if not errores and carpeta is None:
        escribir_indice(secciones)
    print(f'{fichero.parent.name}/{fichero.name}: estado {campos["estado"]}, pr {campos["pr"] or "-"}')
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--comprobar', action='store_true', help='solo validar entradas y secciones')
    ap.add_argument('--migrar', action='store_true', help='importar el PENDIENTES.md único (una sola vez)')
    ap.add_argument('--origen', default=ORIGEN_POR_DEFECTO, help=f'REF:ruta de git o fichero (def. {ORIGEN_POR_DEFECTO})')
    ap.add_argument('--forzar', action='store_true', help='con --migrar: rehacer aunque ya haya ficheros')
    ap.add_argument('--nuevo', metavar='SECCION', help='crear una entrada nueva en .ci/pendientes/SECCION/')
    ap.add_argument('--tarea', default='')
    ap.add_argument('--pr', default='', help='PR de la fila (con --estado ID se AÑADE a las que ya tiene)')
    ap.add_argument('--nota', default='', help='con --estado ID: línea de nota que se añade al final de la fila')
    ap.add_argument('--prioridad', default='normal', choices=PRIORIDADES)
    ap.add_argument('--estado', nargs='+', metavar='ID_O_FICHERO [x|~| ]',
                    help='con --nuevo: estado de la fila nueva; solo: cambia la fila ID_O_FICHERO a [x] (x), nota (~) o [ ] (" ")')
    ap.add_argument('--texto', default='', help='cuerpo de la entrada (por defecto, la tarea)')
    a = ap.parse_args(argv)
    if a.migrar:
        return migrar(a.origen, a.forzar)
    if a.nuevo:
        if not a.tarea:
            ap.error('--nuevo necesita --tarea')
        estado = normalizar_estado(' '.join(a.estado)) if a.estado else '[ ]'
        if estado is None:
            ap.error(f'estado {a.estado!r} no válido: {ESTADOS}')
        return nuevo(a.nuevo, a.tarea, a.pr, a.prioridad, estado, a.texto)
    if a.estado:
        if len(a.estado) > 2:
            ap.error('--estado admite ID_O_FICHERO y un estado (x, ~, " ")')
        estado = normalizar_estado(a.estado[1]) if len(a.estado) == 2 else None
        if len(a.estado) == 2 and estado is None:
            ap.error(f'estado {a.estado[1]!r} no válido: usa x, ~, " " o {ESTADOS}')
        return cambiar_estado(a.estado[0], estado, a.pr, a.nota)
    if a.pr or a.nota:
        ap.error('--pr y --nota solo con --nuevo o --estado ID')
    secciones, errores = cargar()
    if errores:
        print('Entradas no válidas:\n' + '\n'.join(f'  - {e}' for e in errores))
        return 1
    if a.comprobar:
        print(f'{sum(len(s["entradas"]) for s in secciones)} entradas en {len(secciones)} secciones: válidas')
        return 0
    ruta = escribir_indice(secciones)
    print(f'{ruta.relative_to(RAIZ).as_posix()}: {sum(len(s["entradas"]) for s in secciones)} entradas')
    return 0


if __name__ == '__main__':
    sys.exit(main())
