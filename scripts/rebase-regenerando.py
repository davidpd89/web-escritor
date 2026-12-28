"""Rebasa la rama actual sobre main y regenera lo generado, sin resolver conflictos de HTML a mano.

El HTML del catálogo, Pagefind, el sitemap y el orden de páginas se versionan en git y salen de los builders. Dos ramas
que reconstruyen el catálogo chocan siempre en esos ficheros, aunque el código no choque. Este script:

1. rebasa sobre `--onto` (origin/main por defecto);
2. en cada conflicto, si TODOS los ficheros en conflicto son generados, toma la versión de main y sigue; si alguno es
   código o datos de verdad, aborta el rebase y lo dice (eso sí necesita una persona);
3. al terminar, ejecuta los builders en el mismo orden que la carga nocturna y hace un commit «Regenerar artefactos»
   si cambió algo;
4. comprueba con los `--check` de los builders de lo versionado y `check-asset-versions.py`.

Con `--rederivar-catalogo` el catálogo (`data/reading-catalogue.json`) también se trata como derivado: la rama declara
que su cambio en él es solo lo que produce el código de clasificación (`reading_taxonomy.repair_classification`, que la
carga nocturna aplica cada noche). Un conflicto en él toma la versión de main y, tras el rebase, se vuelve a derivar
sobre ella. Sin la opción, un conflicto en el catálogo sigue siendo real y aborta.

Uso: python scripts/rebase-regenerando.py [--onto origin/main] [--sin-fetch] [--rederivar-catalogo]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
from pathlib import Path

# regenerar-pr.yml ejecuta este script desde la revisión de main (una rama antigua no tendría sus arreglos, #1859)
# sobre el checkout de la rama: REBASE_REGENERANDO_RAIZ apunta a ese checkout.
ROOT = Path(os.environ.get('REBASE_REGENERANDO_RAIZ') or Path(__file__).resolve().parents[1]).resolve()
CATALOGO = 'data/reading-catalogue.json'

sys.path.insert(0, str(ROOT / 'scripts'))
# Primero los módulos que acompañan a este script (en Actions, los de main copiados junto a él): una rama antigua
# no tiene, p. ej., git_estado.en_indice.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci import proceso  # noqa: E402  (git de red con plazo y árbol entero)
import git_estado  # noqa: E402
import materializar_generados as materializar  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from reading_catalogue_publishers import publisher_key  # noqa: E402

generado = materializar.regenerable


def derivado(ruta: str, derivados) -> bool:
    """Una ruta declarada derivada, o un fichero dentro de una carpeta declarada (el catálogo troceado)."""
    return any(ruta == d or ruta.startswith(d + '/') for d in derivados)


def clasificar(estado) -> tuple[list[str], list[str]]:
    """Separa las entradas (XY, ruta) de `git_estado.entradas` en (a versionar, sueltos).

    Un fichero nuevo solo entra si es generado: informes sueltos (reports/…) que deja un builder no se versionan.
    """
    cambios = [p for xy, p in estado if xy != '??' or generado(p)]
    sueltos = [p for xy, p in estado if xy == '??' and not generado(p)]
    return cambios, sueltos


def git(*args, check=True) -> subprocess.CompletedProcess:
    return proceso.git(['git', *args], cwd=ROOT, text=True, capture_output=True, check=check, encoding='utf-8')


def git_paths(args, paths):
    """Rutas por stdin: admite borrados y evita el límite de argv de Windows."""
    return subprocess.run(['git', *args, '--pathspec-from-file=-', '--pathspec-file-nul'],
                          cwd=ROOT, input=('\0'.join(paths) + '\0').encode('utf-8'),
                          capture_output=True, check=True)


VERSION = re.compile(r'([\w./-]+)\?v=(\d+)(?![\w.-])')


def etapa(ruta: str, n: int) -> str | None:
    """Contenido de la etapa `n` del índice en conflicto (1 base, 2 main, 3 la rama); None si no existe."""
    r = subprocess.run(['git', 'show', f':{n}:{ruta}'], cwd=ROOT, capture_output=True, check=False)  # bytes: sin traducir 

    if r.returncode != 0:
        return None
    try:
        return r.stdout.decode('utf-8')
    except UnicodeDecodeError:   # binario: no es un conflicto de versiones
        return None


def solo_versiones(base: str | None, main: str | None, rama: str | None) -> str | None:
    """Si lo único que la rama cambió frente a la base son `asset?v=N`, devuelve main con las versiones de la rama.

    06/12 (#1844): subir `?v=` del CSS toca miles de páginas; cualquiera que main cambiara a la vez (el atlas, que
    reescribe su bot) chocaba y regenerar-pr abortaba con «Conflictos que no son generados». Esa clase de conflicto
    no necesita a una persona: el contenido es el de main y las versiones, las de la rama.
    """
    if base is None or main is None or rama is None or rama == base:
        return None
    if VERSION.sub(r'\1?v=', base) != VERSION.sub(r'\1?v=', rama):
        return None
    nuevas = {a: v for a, v in VERSION.findall(rama)}
    return VERSION.sub(lambda m: f'{m.group(1)}?v={nuevas.get(m.group(1), m.group(2))}', main)


# Cachés JSON {clave: entrada} que la carga y las PR de textos rellenan a la vez. 07/12 (#1902): la caché de
# enlaces de autor cambió en main (carga #1915) y en la rama de textos, y regenerar-pr abortaba con «Conflictos
# que no son generados». Cada lado añade o renueva URL distintas: se unen por clave y, si los dos tocan la misma,
# gana la `fecha` más reciente (la comprobación más nueva).
CACHES_POR_CLAVE = frozenset({'data/reading-author-links.json'})


def unir_cache(base: str | None, main: str | None, rama: str | None) -> str | None:
    """Fusión a tres bandas por clave de una caché; None si alguno de los lados no es un objeto JSON."""
    try:
        b, m, r = (json.loads(x) if x is not None else {} for x in (base, main, rama))
    except ValueError:
        return None
    if not all(isinstance(x, dict) for x in (b, m, r)) or main is None or rama is None:
        return None
    out = {}
    for k in set(m) | set(r):
        if k not in r:
            if k in b and b[k] == m[k]:
                continue  # la rama la quitó
            out[k] = m[k]
        elif k not in m:
            if k in b and b[k] == r[k]:
                continue  # main la quitó
            out[k] = r[k]
        elif m[k] == r[k] or r[k] == b.get(k):
            out[k] = m[k]
        elif m[k] == b.get(k):
            out[k] = r[k]
        else:
            fm = str(m[k].get('fecha', '')) if isinstance(m[k], dict) else ''
            fr = str(r[k].get('fecha', '')) if isinstance(r[k], dict) else ''
            out[k] = r[k] if fr > fm else m[k]
    return json.dumps(out, ensure_ascii=False, indent=2, sort_keys=True) + '\n'


# Fichas de texto (una por libro, autor o sello) y segunda opinión de clasificación. 24/12 (PR #2975): la tanda
# anterior (#2955) se fusionó con la siguiente ya creada; las dos traían 96 fichas en común y regenerar-pr abortaba
# con «Conflictos que no son generados» en cada pasada. Cada ficha es una unidad que se escribe entera, y publicar
# otra vez sobre main ya pone la de la tanda: en una rama de textos gana la suya. En cualquier otra rama, chocar con
# una ficha sigue siendo cosa de una persona.
RAMA_DE_TEXTOS = 'automation/reading-catalogue-textos-'
FICHAS_DE_TEXTO = ('data/reading-texts/', 'data/reading-author-texts/', 'data/reading-publisher-texts/', 'data/reading-screen-texts/')
OPINIONES = 'data/reading-classification-gpt.json'


def rama_actual() -> str:
    """Nombre de la rama, también a mitad de un rebase (HEAD suelta)."""
    for carpeta in ('rebase-merge', 'rebase-apply'):
        ruta = ROOT / git('rev-parse', '--git-path', f'{carpeta}/head-name').stdout.strip()
        if ruta.is_file():
            return ruta.read_text(encoding='utf-8').strip().removeprefix('refs/heads/')
    return git('symbolic-ref', '--quiet', '--short', 'HEAD', check=False).stdout.strip()


def unir_textos(ruta: str, base: str | None, main: str | None, rama: str | None) -> str | None:
    """Ficha de una tanda de textos: la de la rama. Opiniones: unión por clave; si chocan, la de la rama."""
    if main is None or rama is None:
        return None  # borrada en un lado: lo decide una persona
    try:
        b, m, r = (json.loads(x) if x is not None else {} for x in (base, main, rama))
    except ValueError:
        return None
    if not all(isinstance(x, dict) for x in (b, m, r)):
        return None
    if ruta != OPINIONES:
        return rama
    quitadas = {k for k in b if (k not in r and m.get(k) == b[k]) or (k not in m and r.get(k) == b[k])}
    # La rama solo gana en lo que ella cambió: lo demás es de main.
    unidas = {**r, **m, **{k: v for k, v in r.items() if v != b.get(k)}}
    return json.dumps({k: unidas[k] for k in sorted(unidas) if k not in quitadas}, ensure_ascii=False, indent=2) + '\n'


# Tablas de relaciones (listas de filas): las de dos ramas se unen como conjuntos. 18/12 (PR #2479, run de
# regenerar-pr del 18/12 10:51): la carga añadió 1.101 filas de libros nuevos y #2450 reclasificó otros en
# `libro-categorias.json`, y regenerar-pr abortaba con «Conflictos que no son generados» sin conflicto real.
NO_ESTA = object()
RELACIONES = frozenset({'data/reading-catalogue/libro-categorias.json'})


def unir_relaciones(base: str | None, main: str | None, rama: str | None) -> str | None:
    """Fusión a tres bandas de una lista de filas: el orden de main, sin las filas que quitó la rama y con las
    que añadió al final. None si algún lado no es una lista JSON de objetos."""
    if base is None or main is None or rama is None:
        return None
    try:
        b, m, r = json.loads(base), json.loads(main), json.loads(rama)
    except ValueError:
        return None
    if not all(isinstance(x, list) and all(isinstance(f, dict) for f in x) for x in (b, m, r)):
        return None

    def clave(fila):
        return json.dumps(fila, sort_keys=True, ensure_ascii=False)

    en_base, en_rama = {clave(f) for f in b}, {clave(f) for f in r}
    quitadas = en_base - en_rama
    out, vistas = [], set()
    for fila in m + [f for f in r if clave(f) not in en_base]:
        k = clave(fila)
        if k in quitadas or k in vistas:
            continue
        vistas.add(k)
        out.append(fila)
    texto = catalogue_store.dumps(out)
    return texto.replace('\n', '\r\n') if '\r\n' in main else texto


def es_trozo_de_libros(ruta: str) -> bool:
    return re.fullmatch(re.escape(f'{catalogue_store.SHARDS}/{catalogue_store.BOOKS}') + r'/\d+\.json', ruta) is not None


def _unir_lista(base, main, rama, por=None):
    """Tres bandas de una lista: la de main, sin lo que quitó la rama y con lo que añadió. De las filas con
    `formato` (dónde se compra) solo cabe una por formato: vale la lectura más reciente, aunque cambie el enlace."""
    def clave(x):
        if isinstance(x, dict) and por and por in x:
            return x[por]
        return x['formato'] if isinstance(x, dict) and 'formato' in x else json.dumps(x, sort_keys=True, ensure_ascii=False)

    b, m, r = ({clave(x): x for x in lado or []} for lado in (base, main, rama))
    out = []
    for k, x in m.items():
        if k not in r:
            if b.get(k) == x:
                continue  # la rama la quitó y main no la había tocado
        elif isinstance(x, dict) and str(r[k].get('fecha_verificacion') or '') > str(x.get('fecha_verificacion') or ''):
            x = r[k]
        out.append(x)
    return out + [x for k, x in r.items() if k not in m and b.get(k) != x]


# Lugares comprobados de los libros (reading-places.copy_valid): cada publicación añade libros y conserva lo que ya
# estaba. 28/12 (#3340, run 52245373558): la tanda de textos y el atlas de #3345 añadieron libros distintos y
# regenerar-pr abortaba con «Conflictos que no son generados: data/atlas/libros-lugares.json».
LUGARES = 'data/atlas/libros-lugares.json'


def unir_lugares(base: str | None, main: str | None, rama: str | None) -> str | None:
    """Unión por libro: la rama gana en los libros que ella cambió; lo demás, de main. None si no tiene esa forma."""
    if main is None or rama is None:
        return None
    try:
        b, m, r = (json.loads(x) if x is not None else {} for x in (base, main, rama))
    except ValueError:
        return None
    if not all(isinstance(x, dict) and isinstance(x.get('libros', {}), dict) for x in (b, m, r)):
        return None
    lb, lm, lr = (x.get('libros', {}) for x in (b, m, r))
    quitados = {k for k in lb if (k not in lr and lm.get(k) == lb[k]) or (k not in lm and lr.get(k) == lb[k])}
    unidos = {**lr, **lm, **{k: v for k, v in lr.items() if v != lb.get(k)}}
    salida = {**r, **m, 'libros': {k: unidos[k] for k in sorted(unidos) if k not in quitados}}
    texto = json.dumps(salida, ensure_ascii=False, indent=2) + '\n'
    return texto.replace('\n', '\r\n') if '\r\n' in main else texto


def revision_al_dia(libro: dict) -> dict:
    """La revisión de precios del libro no puede ser anterior a ningún precio que enseña (contrato
    test_market_published_offer_chronology). 28/12 (#3337, main rojo desde el 27/12): al unir campo a campo, la oferta
    leída el 27 venía de la rama y `precios_amazon_revision` chocaba y quedaba la de main (26). Se sube a la fecha
    del precio más reciente, como hace el barrido de Amazon al poner uno."""
    revision = libro.get('precios_amazon_revision')
    if not isinstance(revision, str):
        return libro
    fechas = [str(o.get('fecha_verificacion'))[:10] for o in libro.get('formatos_compra') or ()
              if isinstance(o, dict) and 'precio_centimos' in o and o.get('fecha_verificacion')]
    if fechas and max(fechas) > revision:
        libro['precios_amazon_revision'] = max(fechas)
    return libro


def unir_libros(base: str | None, main: str | None, rama: str | None) -> str | None:
    """Un trozo del catálogo tocado por los dos lados: se une libro a libro y campo a campo.

    27/12 (#3260): la carga (4.125 altas) tardó 90 minutos y mientras se fusionó una tanda de datos (#3256). 64 trozos en
    conflicto que «resolvía una persona» y de 380 libros tocados por los dos solo chocaban 200 campos, 198 de ellos la misma
    oferta leída otro día. Lo que cambió un solo lado se toma de él; si chocan, las listas se unen y en lo demás vale main,
    que ya está publicado. None si no son listas de libros."""
    if base is None or main is None or rama is None:
        return None
    try:
        lados = [json.loads(x) for x in (base, main, rama)]
    except ValueError:
        return None
    if not all(isinstance(x, list) and all(isinstance(f, dict) and f.get('id') for f in x) for x in lados):
        return None
    b, m, r = ({f['id']: f for f in x} for x in lados)
    out = []
    for i in [*r, *(k for k in m if k not in r)]:  # el orden de la rama y detrás las altas de main
        if i not in m or i not in r:
            unico = m.get(i) or r[i]
            if i in b and unico == b[i]:
                continue  # baja en un lado, sin tocar en el otro
            out.append(unico)
            continue
        antes, libro = b.get(i, {}), dict(m[i])
        for campo in antes.keys() | m[i].keys() | r[i].keys():
            vb, vm, vr = (x.get(campo, NO_ESTA) for x in (antes, m[i], r[i]))
            if vr == vb or vr == vm:
                continue
            if vm == vb:
                libro[campo] = vr
            elif isinstance(vm, list) and isinstance(vr, list):
                libro[campo] = _unir_lista(vb if isinstance(vb, list) else [], vm, vr)
            if libro.get(campo) is NO_ESTA:
                libro.pop(campo)
        out.append(revision_al_dia(libro))
    texto = catalogue_store.dumps(out)
    return texto.replace('\n', '\r\n') if '\r\n' in main else texto


# Recuentos que cada tanda de textos rehace enteros a partir de lo que había en main al empezar. 28/12 (#3384, run
# 52380633268): #3357 entró mientras se montaba la tanda siguiente y regenerar-pr abortaba con «Conflictos que no son
# generados» en los cuatro, teniendo la rama todo lo de main y más.
VEREDICTOS = 'data/reading-classification-verdicts.json'
RECUENTOS = {
    'data/atlas/ciudades-libros.json', 'data/atlas/ciudades-wikidata.json', 'data/atlas/ciudades.json', VEREDICTOS,
}
_SENAS = ('slug',), ('id',), ('qid',), ('ciudad', 'libro', 'regla'), ('ciudad', 'libro'), ('url',)


def _senas(listas: list[list]) -> tuple | None:
    """Campos que identifican a cada fila en todas las listas, sin repetirse en ninguna."""
    if not all(isinstance(x, dict) for lista in listas for x in lista):
        return None
    for campos in _SENAS:
        claves = [[tuple(x.get(c) for c in campos) for x in lista] for lista in listas]
        if all(None not in k for lado in claves for k in lado) and all(len(set(lado)) == len(lado) for lado in claves):
            return campos
    return None


def _tres_bandas(base, main, rama, enteros=False):
    """Une dos lecturas del mismo dato: lo que cambió un solo lado, de él; si chocan, por dentro y, al final, la rama.

    Con `enteros`, cada valor de primer nivel es de un lado o del otro: el género y la huella de un veredicto van juntos."""
    if rama == main or rama == base:
        return main
    if main == base:
        return rama
    if isinstance(main, dict) and isinstance(rama, dict):
        b = base if isinstance(base, dict) else {}
        out = {}
        for k in [*rama, *(k for k in main if k not in rama)]:
            vb, vm, vr = (x.get(k, NO_ESTA) for x in (b, main, rama))
            v = (vm if vr == vb or vr is NO_ESTA else vr) if enteros else _tres_bandas(vb, vm, vr)
            if v is not NO_ESTA:
                out[k] = v
        return out
    if isinstance(main, list) and isinstance(rama, list):
        b = base if isinstance(base, list) else []
        campos = _senas([b, main, rama])
        if campos is None:
            return rama
        por = [{tuple(x[c] for c in campos): x for x in lado} for lado in (b, main, rama)]
        unida = _tres_bandas(*por)
        return list(unida.values())
    return main if rama is NO_ESTA or rama is None else rama  # un vacío no gana a un dato


def unir_recuento(base: str | None, main: str | None, rama: str | None, ruta: str = '') -> str | None:
    """Recuento del atlas o veredictos: la unión de los dos, escrita como la escribe main. None si no se puede."""
    if base is None or main is None or rama is None:
        return None
    try:
        b, m, r = (json.loads(x) for x in (base, main, rama))
    except ValueError:
        return None
    if not all(isinstance(x, dict) for x in (b, m, r)):
        return None
    lf = main.replace('\r\n', '\n')
    escribir = next((e for e in (*_escritores(), _una_linea_por_clave, _sangria_uno) if e(m) == lf), None)
    if escribir is None:
        return None
    texto = escribir(_tres_bandas(b, m, r, enteros=ruta == VEREDICTOS))
    return texto.replace('\n', '\r\n') if '\r\n' in main else texto


def _una_linea_por_clave(valor: dict) -> str:
    filas = (f' {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False, sort_keys=True)}'
             for k, v in sorted(valor.items()))
    return '{\n' + ',\n'.join(filas) + '\n}\n'


def _sangria_uno(valor) -> str:
    return json.dumps(valor, ensure_ascii=False, indent=1, sort_keys=True) + '\n'


# Listas de fichas dentro de un JSON: ruta -> (clave de la lista, campo que identifica cada ficha). 28/12 (#3376, run
# 52365196293): el barrido de precios tardó cuatro horas, mientras entró la tanda de datos de Amazon (#3371) y
# regenerar-pr abortaba con «Conflictos que no son generados: data/reading-authors.json» teniendo cada lado autores
# distintos.
FICHAS_EN_LISTA = {
    'data/reading-authors.json': ('autores', 'slug'),
    'data/reading-publishers.json': ('editoriales', 'slug'),
    'data/reading-author-retirements.json': ('retiradas', 'url'),
}


# Campos de un autor que solo valen juntos: mezclar los de dos lecturas da una ficha que el catálogo rechaza (el libro
# más popular es el primero de `amazon_libros`; un país sin su QID) o la vida de otra persona.
_PAREJAS = ('nacimiento', 'fallecimiento'), ('pais', 'pais_wikidata')
_BIOGRAFIA = 'biografia_breve', 'biografia_fuente_url', 'biografia_fuente_nombre', 'biografia_fecha_revision'
_IDENTIDAD = ('wikidata', 'wikidata_descripcion', 'identificadores', 'foto', 'lugar_nacimiento', *_PAREJAS[0],
              *_PAREJAS[1], *_BIOGRAFIA)


def _bloques(antes: dict, main: dict, rama: dict) -> list[list[str]]:
    """Campos de la ficha agrupados por lo que se decide junto: la lectura de Amazon entera; la identidad entera si los
    lados no hablan de la misma persona de Wikidata y, si es la misma, cada pareja y la biografía."""
    campos = sorted(antes.keys() | main.keys() | rama.keys())
    grupos = [[x for x in campos if x.startswith('amazon_')],
              *([_IDENTIDAD] if main.get('wikidata') != rama.get('wikidata') else [*_PAREJAS, _BIOGRAFIA])]
    juntos = [[x for x in campos if x in grupo] for grupo in grupos]
    sueltos = set(campos).difference(*juntos)
    return [grupo for grupo in juntos if grupo] + [[x] for x in campos if x in sueltos]


def unir_fichas(ruta: str, base: str | None, main: str | None, rama: str | None) -> str | None:
    """Autores, sellos y perfiles retirados tocados por los dos lados: ficha a ficha y campo a campo.

    Lo que cambió un solo lado se toma de él. Si chocan, vale main; las listas se unen (las fuentes, una por enlace), la
    fecha de verificación es la más reciente y lo que solo vale junto (`_bloques`) sale entero de un lado. Una ficha retirada en un
    lado no vuelve aunque el otro la tocara: su página ya redirige a otra. None si no tiene esa forma."""
    lista, clave = FICHAS_EN_LISTA[ruta]
    if base is None or main is None or rama is None:
        return None
    try:
        lados = [json.loads(x) for x in (base, main, rama)]
    except ValueError:
        return None
    if not all(isinstance(x, dict) for x in lados) or (out := _unir_registros([x.get(lista) for x in lados], clave)) is None:
        return None
    salida = {**lados[1], lista: out}
    if lista == 'editoriales':
        if _sellos_repetidos(out) - _sellos_repetidos(lados[1][lista]) - _sellos_repetidos(lados[2][lista]):
            return None  # el mismo sello dado de alta con dos grafías: unirlas toca también sus libros
        if any('retiradas' in x for x in lados):  # las direcciones viejas de los sellos unidos
            if (bajas := _unir_registros([x.get('retiradas', []) for x in lados], 'url')) is None:
                return None
            salida['retiradas'] = bajas
    escribir = next((e for e in _escritores() if e(lados[1]) == main.replace('\r\n', '\n')), catalogue_store.dumps)
    texto = escribir(salida)
    return texto.replace('\n', '\r\n') if '\r\n' in main else texto


def _sellos_repetidos(sellos: list[dict]) -> set[str]:
    """Claves de sello que comparten dos fichas («Editorial Prueba» y «Prueba Ediciones»): el build las rechaza."""
    cuenta = collections.Counter(publisher_key(x.get('nombre') or '') for x in sellos)
    return {k for k, n in cuenta.items() if k and n > 1}


def _unir_registros(lados: list, clave: str) -> list[dict] | None:
    """Tres bandas (base, main, rama) de una lista de registros con `clave` única. None si alguno no tiene esa forma."""
    if not all(isinstance(x, list) and all(isinstance(f, dict) and f.get(clave) for f in x) for x in lados):
        return None
    b, m, r = ({f[clave]: f for f in x} for x in lados)
    if any(len(x) != len(lado) for x, lado in zip((b, m, r), lados)):
        return None  # una clave repetida perdería una ficha
    out = []
    for i in [*m, *(k for k in r if k not in m)]:
        if i not in m or i not in r:
            if i not in b:
                out.append(m.get(i) or r[i])
            continue
        antes, ficha = b.get(i, {}), dict(m[i])
        for bloque in _bloques(antes, m[i], r[i]):
            vb, vm, vr = ([x.get(campo, NO_ESTA) for campo in bloque] for x in (antes, m[i], r[i]))
            if vr == vb or vr == vm:
                continue
            nuevo = vm
            if vm == vb:
                nuevo = vr
            elif 'amazon_leido' in bloque:
                nuevo = vr if str(r[i].get('amazon_leido', '')) > str(m[i].get('amazon_leido', '')) else vm
            elif len(bloque) == 1 and isinstance(vm[0], list) and isinstance(vr[0], list):
                nuevo = [_unir_lista(vb[0] if isinstance(vb[0], list) else [], vm[0], vr[0], por='url')]
            elif bloque == ['fecha_verificacion'] and isinstance(vm[0], str) and isinstance(vr[0], str):
                nuevo = [max(vm[0], vr[0])]
            ficha.update(zip(bloque, nuevo))
        ficha = {campo: v for campo, v in ficha.items() if v is not NO_ESTA}
        out.append(ficha)
    return out


def _escritores():
    """Escritores JSON candidatos, el canónico de main (`catalogue_store.dumps`, #2375) primero."""
    yield catalogue_store.dumps
    for orden in (True, False):
        for ascii_ in (False, True):
            for fin in ('\n', ''):
                yield lambda v, o=orden, a=ascii_, f=fin: json.dumps(v, ensure_ascii=a, indent=2, sort_keys=o) + f


def solo_formato(base: str | None, main: str | None, rama: str | None) -> str | None:
    """Si un lado solo cambió el FORMATO de un JSON de datos frente a la base, devuelve el contenido del otro lado.

    18/12 (PR #2450, run 50218510449): #2375 reescribió `libro-categorias.json` en forma canónica (claves ordenadas,
    0 altas/0 bajas) y cada PR de datos abierta chocaba en él con «Conflictos que no son generados» sin conflicto
    real. Cada lado se compara con la base tras normalizarlo con el escritor canónico (`catalogue_store.dumps`):
    - la rama igual a la base: el cambio es solo de main, se toma main tal cual;
    - main igual a la base (migración de formato): se toma el contenido de la rama escrito en el formato de main
      (el escritor que reproduce main byte a byte; si ninguno lo reproduce, sigue siendo de una persona);
    - los dos cambian contenido: None, conflicto real.
    """
    if base is None or main is None or rama is None:
        return None
    try:
        b, m, r = json.loads(base), json.loads(main), json.loads(rama)
    except ValueError:
        return None
    canon = catalogue_store.dumps
    if canon(r) == canon(b) or canon(r) == canon(m):
        return main
    if canon(m) != canon(b):
        return None
    crlf = '\r\n' in main
    lf = main.replace('\r\n', '\n')
    for escribir in _escritores():
        if escribir(m) == lf:
            texto = escribir(r)
            return texto.replace('\n', '\r\n') if crlf else texto
    return None


def json_de_datos(ruta: str) -> bool:
    return ruta.startswith('data/') and ruta.endswith('.json')


def resolver_versiones(rutas: list[str], main_n: int = 2, rama_n: int = 3) -> list[str]:
    """Resuelve los conflictos de solo-versiones (los deja preparados) y devuelve los que quedan.

    `main_n`/`rama_n`: etapa del índice de cada lado (rebase: 2 main, 3 rama; merge: al revés)."""
    quedan = []
    de_textos = bool(rutas) and rama_actual().startswith(RAMA_DE_TEXTOS)
    for ruta in rutas:
        lados = etapa(ruta, 1), etapa(ruta, main_n), etapa(ruta, rama_n)
        if ruta in CACHES_POR_CLAVE and (texto := unir_cache(*lados)) is not None:
            como = 'caché unida por clave (la fecha más reciente si chocan)'
        elif ruta in RELACIONES and (texto := unir_relaciones(*lados)) is not None:
            como = 'relaciones unidas como conjunto (altas de los dos lados, bajas de cada uno)'
        elif es_trozo_de_libros(ruta) and (texto := unir_libros(*lados)) is not None:
            como = 'libros unidos campo a campo'
        elif ruta in FICHAS_EN_LISTA and (texto := unir_fichas(ruta, *lados)) is not None:
            como = 'fichas unidas campo a campo'
        elif ruta == LUGARES and (texto := unir_lugares(*lados)) is not None:
            como = 'lugares unidos por libro (los que cambió la rama, de la rama)'
        elif ruta in RECUENTOS and (texto := unir_recuento(*lados, ruta)) is not None:
            como = 'recuento unido (lo que cambió un solo lado, de él; si chocan, la rama)'
        elif (de_textos and (ruta == OPINIONES or ruta.startswith(FICHAS_DE_TEXTO))
              and (texto := unir_textos(ruta, *lados)) is not None):
            como = 'tanda de textos: gana la ficha de la rama'
        elif (texto := solo_versiones(*lados)) is not None:
            como = 'solo versiones ?v= en la rama; contenido de main con esas versiones'
        elif json_de_datos(ruta) and (texto := solo_formato(*lados)) is not None:
            como = 'un lado solo cambió el formato JSON; contenido del otro en el formato canónico de main'
        else:
            quedan.append(ruta)
            continue
        (ROOT / ruta).write_text(texto, encoding='utf-8', newline='')
        git('add', '--', ruta)
        print(f'  {ruta}: {como}')
    return quedan


def en_conflicto() -> list[str]:
    return git_estado.nombres(ROOT, 'diff', '--name-only', '--diff-filter=U')


def rebase_en_curso() -> bool:
    gitdir = Path(git('rev-parse', '--git-dir').stdout.strip())
    gitdir = gitdir if gitdir.is_absolute() else ROOT / gitdir
    return (gitdir / 'rebase-merge').exists() or (gitdir / 'rebase-apply').exists()


def remoto_parcial() -> str | None:
    """El remoto del que un clon parcial (--filter=blob:none) descarga los blobs a demanda; None si el clon es completo."""
    r = git('config', '--get-regexp', r'^remote\..*\.promisor$', check=False)
    for linea in r.stdout.splitlines():
        clave, _, valor = linea.partition(' ')
        nombre = clave[len('remote.'):-len('.promisor')]
        if valor.strip().lower() == 'true' and re.fullmatch(r'\w[\w.-]*', nombre):
            return nombre
    return None


def blobs_del_rebase(onto: str) -> list[str]:
    """Blobs que el rebase puede leer: los de cada commit de la rama (antes y después) y los de `onto` en esas rutas."""
    onto = git('rev-parse', '--verify', '--quiet', '--end-of-options', f'{onto}^{{commit}}', check=False).stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{40,64}', onto):
        return []  # solo un commit resuelto llega a git como argumento, nunca texto de la línea de órdenes
    base = git('merge-base', onto, 'HEAD', check=False).stdout.strip()
    if not base:
        return []
    oids, rutas = set(), set()
    salida = git('log', '--format=', '--raw', '-z', '--no-renames', '--no-abbrev', f'{base}..HEAD').stdout
    campos = salida.split('\0')
    i = 0
    while i < len(campos) - 1:
        meta = campos[i].split()
        if len(meta) >= 5 and meta[0].startswith(':'):
            rutas.add(campos[i + 1])
            oids.update(o for o in meta[2:4] if set(o) != {'0'})
            i += 2
        else:
            i += 1
    if rutas:
        r = subprocess.run(['git', 'ls-tree', '-r', '-z', '--full-tree', onto], cwd=ROOT, capture_output=True,
                           check=False)
        for fila in r.stdout.decode('utf-8', 'replace').split('\0'):
            meta, _, ruta = fila.partition('\t')
            partes = meta.split()
            if ruta in rutas and len(partes) == 3 and partes[1] == 'blob':
                oids.add(partes[2])
    return sorted(oids)


def precargar(onto: str) -> int:
    """En un clon parcial, descarga de una vez los blobs del rebase antes de empezarlo.

    06/12 (#1859): la descarga diferida que hace git a mitad de rebase (un blob cada vez, negociando con los commits
    nuevos que el propio rebase va creando) acababa en «upload-pack: not our ref» y regenerar-pr moría con
    «El rebase falló sin conflicto». Pedidos todos juntos, sin negociación, ya están en local cuando el rebase los lee.
    """
    remoto = remoto_parcial()
    if not remoto:
        return 0
    oids = blobs_del_rebase(onto)
    if oids:
        r = proceso.red(['git', '-c', 'fetch.negotiationAlgorithm=noop', 'fetch', remoto, '--no-tags',
                            '--no-write-fetch-head', '--recurse-submodules=no', '--filter=blob:none', '--stdin'],
                           cwd=ROOT, input=''.join(o + '\n' for o in oids).encode('ascii'), capture_output=True,
                           check=False)
        if r.returncode != 0:
            print('Aviso: la precarga de blobs falló; el rebase los pedirá uno a uno:\n'
                  + r.stderr.decode('utf-8', 'replace')[-800:])
    return len(oids)


def rebasar(onto: str, derivados: frozenset[str] = frozenset()) -> None:
    """`derivados`: ficheros de datos que esta rama declara derivados del código (se toman de main y se rederivan)."""
    n = precargar(onto)
    if n:
        print(f'  {n} blob(s) precargados del clon parcial')
    r = git('rebase', onto, check=False)
    while r.returncode != 0:
        if not rebase_en_curso():
            sys.exit(f'El rebase falló sin conflicto:\n{r.stdout}{r.stderr}')
        conflictos = en_conflicto()
        reales = resolver_versiones([p for p in conflictos if not generado(p) and not derivado(p, derivados)])
        resueltos = bool(conflictos) and not reales
        conflictos = en_conflicto()
        if reales or not (conflictos or resueltos):
            git('rebase', '--abort', check=False)
            if not conflictos:  # 04/12 (#1793) salía «Conflictos…: ?» sin decir por qué se había parado git
                sys.exit(f'El rebase se paró sin conflictos:\n{r.stdout}{r.stderr}')
            sys.exit('Conflictos que no son generados (los resuelve una persona): ' + ', '.join(reales))
        if not conflictos:   # solo había conflictos de versiones, ya resueltos
            r = subprocess.run(['git', '-c', 'core.editor=true', 'rebase', '--continue'], cwd=ROOT, text=True,
                               capture_output=True, encoding='utf-8')
            continue
        # En un rebase, «ours» es la base (main): lo generado se reconstruye al final desde las fuentes resultantes.
        presentes = set(git('ls-tree', '-r', '--name-only', '-z', 'HEAD').stdout.split('\0'))
        if any(derivado(p, derivados) for p in conflictos if p.startswith(catalogue_store.SHARDS + '/')):
            # Un trozo del catálogo en conflicto: se toma de main el catálogo entero, no trozo a trozo (meta.json
            # lleva el orden de todos los libros y un catálogo mezclado no se podría leer). Se rederiva al final.
            conflictos = sorted(set(conflictos) | {p for p in presentes if p.startswith(catalogue_store.SHARDS + '/')})
        conservar = [p for p in conflictos if p in presentes]
        borrados = [p for p in conflictos if p not in presentes]
        if conservar:
            git_paths(['restore', '--source=HEAD', '--staged', '--worktree'], conservar)
        if borrados:
            git_paths(['rm', '-f', '--ignore-unmatch'], borrados)
        print(f'  {len(conflictos)} generado(s)/derivado(s) en conflicto: versión de main, se regeneran al final')
        r = subprocess.run(['git', '-c', 'core.editor=true', 'rebase', '--continue'], cwd=ROOT, text=True,
                           capture_output=True, encoding='utf-8')


def integrar(onto: str, derivados: frozenset[str] = frozenset()) -> str:
    """Lleva `onto` a la rama por el camino que no repite conflictos ya resueltos; devuelve cuál tomó.

    06/12 (#1873): una rama que ya traía «Merge origin/main» resuelto a mano se aplanaba en el rebase, que
    reaplicaba commit a commit y volvía a chocar en lo que el merge había resuelto («Conflictos que no son
    generados»). Con main ya dentro no hay nada que integrar; con merges en la rama se mezcla, no se rebasa.
    """
    if git('merge-base', '--is-ancestor', onto, 'HEAD', check=False).returncode == 0:
        print(f'  la rama ya contiene {onto}: sin rebase')
        return 'nada'
    if git('rev-list', '--merges', '--count', f'{onto}..HEAD').stdout.strip() != '0':
        mezclar(onto, derivados)
        return 'merge'
    rebasar(onto, derivados)
    return 'rebase'


def mezclar(onto: str, derivados: frozenset[str] = frozenset()) -> None:
    """Merge de `onto` con la misma política que `rebasar`: generado/derivado de main, versiones ?v= de la rama.

    En un merge las etapas van al revés que en un rebase: 2 es la rama y 3 es main.
    """
    n = precargar(onto)
    if n:
        print(f'  {n} blob(s) precargados del clon parcial')
    r = git('merge', '--no-edit', onto, check=False)
    if r.returncode == 0:
        return
    conflictos = en_conflicto()
    if not conflictos:
        git('merge', '--abort', check=False)
        sys.exit(f'El merge se paró sin conflictos:\n{r.stdout}{r.stderr}')
    reales = resolver_versiones([p for p in conflictos if not generado(p) and not derivado(p, derivados)],
                                main_n=3, rama_n=2)
    if reales:
        git('merge', '--abort', check=False)
        sys.exit('Conflictos que no son generados (los resuelve una persona): ' + ', '.join(reales))
    conflictos = en_conflicto()
    if any(derivado(p, derivados) for p in conflictos if p.startswith(catalogue_store.SHARDS + '/')):
        conflictos = sorted(set(conflictos) | set(git_estado.en_indice(ROOT, catalogue_store.SHARDS + '/')))
    en_main = set(git('ls-tree', '-r', '--name-only', '-z', onto).stdout.split('\0'))
    conservar = [p for p in conflictos if p in en_main]
    borrados = [p for p in conflictos if p not in en_main]
    if conservar:
        git_paths(['restore', f'--source={onto}', '--staged', '--worktree'], conservar)
    if borrados:
        git_paths(['rm', '-f', '--ignore-unmatch'], borrados)
    if conflictos:
        print(f'  {len(conflictos)} generado(s)/derivado(s) en conflicto: versión de main, se regeneran al final')
    git('-c', 'core.editor=true', 'commit', '--no-edit', '-q')


def rederivar_catalogo(root: Path = ROOT) -> bool:
    """Vuelve a aplicar la clasificación (veredictos incluidos) al catálogo de la rama; True si cambió."""
    import json
    from datetime import date
    from reading_ratings_refresh import write_changed
    from reading_taxonomy import repair_classification
    path = root / CATALOGO
    data = catalogue_store.load(path)
    repair_classification(data, today=date.today().isoformat())
    return catalogue_store.save(path, data)


# Builders de páginas versionadas que la CI comprueba con `--check` y la carga nocturna no ejecuta (06/12, #1733 y
# #1873: el atlas se quedó con la navegación y el ?v= de main y la PR regenerada seguía roja en content-indexes).
# Van antes de materializar: el shell, el sitemap y Pagefind indexan lo que escriben.
# tests/test_rebase_regenerando.py exige que todo `build-*.py --check` de los workflows esté aquí, en materializar o
# en SIN_REGENERAR con su motivo.
SECUNDARIOS = (
    ('build-atlas-pages.py', '--data', 'data/atlas/catalogue.json', '--root', '.'),
    ('build-topic-collections.py', '--data', 'data/topic-collections.json', '--root', '.'),
    ('build-feed.py',),
    ('build-event-calendars.py',),
    ('build-article-tools.py',),
    ('build-tools-hub.py', 'data/tools-hub.json', 'herramientas/index.html'),
    ('build-public-editorial-facts.py',),
)
SIN_REGENERAR = {
    'build-radar-opportunities.py': 'depende del reloj (plazos abiertos/cerrados); lo refresca radar-clock-refresh.yml',
    'build-public-dist.py': 'no escribe en el repo: comprueba el artefacto de despliegue',
    'build-reading-pinterest-rss.py': 'depende de la fecha (--today); lo publica su propio workflow',
    'build-image-format-ladder.py': 'el AVIF depende del encoder instalado (SHA-256 en el manifest); lo rehace su workflow',
}
# Cuentan las páginas ya construidas: van después de materializar.
POSTERIORES = (
    ('build-human-site-stats.py', '--root', '.', '--output', 'data/site-human-stats.generated.html',
     '--json-output', 'data/site-human-stats.generated.json', '--inject-into', 'autor.html'),
    ('build-surprise-content.py', 'data/surprise-content.json', 'assets/surprise-content.generated.js', '--root', '.'),
)


# Lo que publican los bots de textos y de Amazon: datos de lectura y sus portadas.
DATOS_DE_LECTURA = re.compile(r'data/reading-[^/]+(?:/.*)?|assets/reading-(?:covers|audio)/.+|assets/reading-market\.json')
RAMA_DE_DATOS = 'automation/reading-catalogue-'


def solo_datos(onto: str) -> bool:
    """La rama del bot solo trae datos de lectura y lo generado no está en git: construir la web no aporta nada.

    26/12 (#3186, #3188): regenerar tardaba 18-25 min y del resultado solo se subían el registro de contenido y el mapa
    del sitio, que la CI y el despliegue vuelven a construir. Y al ir en cada PR, dos publicaciones seguidas chocaban
    siempre en esa línea del mapa y la segunda tenía que regenerarse otra vez."""
    if not rama_actual().startswith(RAMA_DE_DATOS) or materializar.versionado(ROOT):
        return False
    rutas = git_estado.nombres(ROOT, 'diff', '--name-only', onto, 'HEAD')  # con los dos extremos de un renombrado
    return all(DATOS_DE_LECTURA.fullmatch(r) or r in materializar.REGENERADOS_VERSIONADOS for r in rutas)


def dejar_como_en_main(onto: str) -> None:
    """Los versionados que rehace la construcción, con el contenido de main: así no chocan con la siguiente PR."""
    git_paths(['restore', f'--source={onto}', '--staged', '--worktree'], list(materializar.REGENERADOS_VERSIONADOS))


def regenerar() -> None:
    # Páginas escritas a mano que ningún builder reescribe y que una subida de versión desde worktree ligero
    # dejó en el ?v= anterior (#1859): se llevan a la versión declarada antes de construir, porque Pagefind
    # indexa el HTML entero y sincronizar después invalidaría su índice.
    materializar._py(ROOT, 'check-asset-versions.py', '--sync-refs')
    for script, *args in SECUNDARIOS:
        materializar._py(ROOT, script, *args)
    # Fuera de git (tras el corte del HTML), Pagefind no llega a ningún commit y lo construido solo sirve para lo
    # versionado que sale de ello (registro, mapa del sitio, estadísticas). El --check del final volvía a construir
    # el catálogo entero para comparar algo que nadie sube: 45-56 min por PR (#2789, #2891). Lo comprueba su puerta.
    en_git = materializar.versionado(ROOT)
    indexan = materializar.INDEXAN if en_git else tuple(
        b for b in materializar.INDEXAN if b[0] != 'build-pagefind-index.py')
    materializar.construir(ROOT, indexan=indexan)
    for script, *args in POSTERIORES:
        materializar._py(ROOT, script, *args)
    # Los posteriores reescriben páginas ya indexadas (las estadísticas van dentro de autor.html) y necesitan el
    # sitio ya montado, así que no pueden ir antes: se repite lo que indexa (shell, sitemap, Pagefind), que es
    # idempotente. Sin esto, cada cambio de recuentos dejaba Pagefind desfasado y el --check abortaba (06/12, #1873).
    for script, *args in indexan:
        materializar._py(ROOT, script, *args)
    for script, *args in SECUNDARIOS + POSTERIORES:
        materializar._py(ROOT, script, *args, '--check')
    if en_git:
        materializar.comprobar(ROOT)
    else:
        materializar._py(ROOT, 'check-asset-versions.py')


CIUDADES = 'data/atlas/ciudades.json'


def recontar_atlas(onto: str) -> bool:
    """Las ciudades salen de los otros recuentos y del catálogo: si la rama trae las suyas, se rehacen con el código de main.

    28/12 (#3384): la tanda se contó con el código anterior a #3379 y 63 libros no llevaban la fuente que exige el
    contrato del atlas; unir los datos no lo arregla. Si no se puede (Wikidata sin responder) queda lo unido."""
    if not git('diff', '--name-only', '-z', '--no-renames', onto, 'HEAD', '--', CIUDADES).stdout.strip():
        return False
    try:
        materializar._py(ROOT, 'atlas_ciudades.py', 'construir')
    except (SystemExit, subprocess.CalledProcessError) as error:
        print(f'  Aviso: el atlas no se ha podido recontar ({error}); queda el recuento unido')
        git('checkout', '--', 'data/atlas')
        return False
    return True


def resolver_commit(ref: str) -> str:
    """`--onto` del usuario a SHA completo: lo que llega a git después es siempre un commit, nunca una opción."""
    sha = git('rev-parse', '--verify', '--quiet', '--end-of-options', f'{ref}^{{commit}}', check=False).stdout.strip()
    if not re.fullmatch(r'[0-9a-f]{40,64}', sha):
        sys.exit(f'--onto no es un commit: {ref!r}')
    return sha


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--onto', default='origin/main')
    ap.add_argument('--sin-fetch', action='store_true')
    ap.add_argument('--rederivar-catalogo', action='store_true',
                    help='el cambio de la rama en el catálogo sale solo de repair_classification: se rederiva sobre main')
    a = ap.parse_args()
    if git('status', '--porcelain', '--untracked-files=no').stdout.strip():
        sys.exit('Hay cambios sin commit: confírmalos antes de rebasar.')
    if not a.sin_fetch:
        git('fetch', '-q', 'origin')
    a.onto = resolver_commit(a.onto)
    print(f'Integrar {a.onto}')
    integrar(a.onto,frozenset(catalogue_store.PATHSPECS) if a.rederivar_catalogo else frozenset())
    if a.rederivar_catalogo:
        print('Catálogo rederivado' if rederivar_catalogo() else 'Catálogo ya derivado')
    if recontar_atlas(a.onto):
        print('Ciudades del atlas recontadas con el código de main')
    if solo_datos(a.onto):
        print('Solo datos de lectura: la CI y el despliegue construyen la web; aquí no se regenera')
        dejar_como_en_main(a.onto)
    else:
        print('Regenerando artefactos')
        regenerar()
    cambios, sueltos = clasificar(git_estado.entradas(ROOT))
    fuera = [p for p in cambios if not generado(p) and not p.startswith(('data/', 'assets/'))]
    if fuera:
        print('Aviso: los builders tocaron ficheros fuera de lo generado: ' + ', '.join(fuera[:8]))
    if sueltos:
        print('Sin versionar (no son generados): ' + ', '.join(sueltos[:8]))
    if cambios:
        git_estado.preparar(ROOT, cambios)  # un borrado ya en el índice no tumba el commit (#1318)
        git('commit', '-q', '-m', f'Regenerar artefactos sobre {git("rev-parse", "--short", a.onto).stdout.strip()}')
        print(f'Commit de regeneración con {len(cambios)} fichero(s)')
    else:
        print('Nada que regenerar')
    return 0


if __name__ == '__main__':
    sys.exit(main())
