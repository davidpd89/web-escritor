"""Reparto del sitio en Workers Static Assets de Cloudflare (salida al tope de 1 GB de GitHub Pages, 27/11).

Pages admite 1 GB y la carga frena a 850 MB (scripts/presupuesto_sitio.py): con ~55 KB por libro caben ~15.000.
Workers Static Assets sirve ficheros sin límite de peticiones ni de tamaño total, pero cada Worker admite 20.000
ficheros (plan Free). El sitio se reparte entre varios Workers de assets (servir un asset no cuenta como invocación,
comprobado con GraphQL el 27/11; desde el 07/12 los Workers no llevan script, ver SIN SCRIPT) bajo el mismo host:

- el «núcleo» tiene el dominio propio (Custom Domain) y recibe todo lo que no reclama una ruta;
- cada «fragmento» recibe por ruta de zona `host/<prefijo>*` las URL que empiezan por sus prefijos
  (p. ej. `recomendaciones/libros/a`). Una ruta más específica gana al dominio propio (piloto 27/11).

El plan (config/workers-reparto.json) está versionado: el despliegue no replanifica, así las rutas no bailan cada
noche. Avisa al pasar de `umbral_ficheros` en un Worker; al pasar de `maximo_ficheros` replanifica ese despliegue en
memoria (y avisa para versionar el plan con `planificar --escribir`), así crecer nunca para la publicación. Un fichero va a todo Worker que atiende alguna de sus URL (`d/index.html` también
se sirve como `d/` y `d` (307 a `d/`); `x.html` como `x` (301 a `x.html`)), así ningún listado queda en un Worker que no recibe su URL.

    python scripts/reparto_workers.py planificar --dist .preview-dist [--escribir]
    python scripts/reparto_workers.py repartir --dist .preview-dist --out $RUNNER_TEMP/workers
    python scripts/reparto_workers.py desplegar --repartido $RUNNER_TEMP/workers   # CLOUDFLARE_API_TOKEN/_ACCOUNT_ID
"""
import argparse
import difflib
import hashlib
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import oficios_libro  # noqa: E402
from rutas_publicas import CON_EXTENSION  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / 'config' / 'workers-reparto.json'
RETIRADOS = ROOT / 'config' / 'generos-retirados.json'
AUTORES_RETIRADOS = ROOT / 'data' / 'reading-author-retirements.json'
REGISTRO = ROOT / 'data' / 'content-registry.json'  # las fichas que dejaron de publicarse siguen como «deprecated»
CATALOGO = ROOT / 'data' / 'reading-catalogue.json'
SELLOS = ROOT / 'data' / 'reading-publishers.json'  # su lista `retiradas`: fichas de sello unidas a otra
API = 'https://api.cloudflare.com/client/v4'
WRANGLER = 'wrangler@4.169.0'
A_LA_VEZ = 4  # Workers que suben en paralelo
MAX_BYTES_FICHERO = 25 * 1024 * 1024  # límite de Workers Static Assets por fichero
NO_SUBIR = {'_headers', '_redirects', '_worker.js', '.assetsignore'}  # wrangler los interpreta, no los sirve

# SIN SCRIPT (07/12): un Worker con script gasta cupo en cada petición que llega al script (100.000 al día en el plan
# Free; después error 1027 en todo el host: 06/12 con 146.091 invocaciones y 07/12 camino de agotarlo a las 11:30 UTC
# por bots que piden /d sin barra). Un Worker solo de assets no tiene script: servir assets es gratis e ilimitado y no
# puede dar 1027 por diseño. Todo lo que hacía el script lo hace ahora la plataforma:
# - html_handling «auto-trailing-slash»: /d/ sirve d/index.html, /d -> 307 /d/ (conserva la query) y /d/index.html -> 307 /d/.
# - not_found_handling «404-page»: lo inexistente da la página 404 (con su noindex) y estado 404.
# - `_redirects` (se aplica antes que los assets): desde #1936 la canónica de x.html es /x (scripts/rutas_publicas.py),
#   que auto-trailing-slash ya sirve con 200; `/x.html /x 301` la hace permanente. Solo las páginas con extensión
#   (offline, embed, 404) conservan el proxy `/x.html /x 200` y `/x /x.html 301`. Ver reglas_redirects.
# Probado con wrangler dev el 07/12 (matriz en docs/workers-cupo-protocolo.md). tests/test_reparto_workers.py falla si
# un wrangler.jsonc vuelve a llevar `main`.
MAX_REGLAS_ESTATICAS = 2000  # límite de `_redirects` de Workers Static Assets
MAX_REGLAS_DINAMICAS = 100   # ídem, con comodín o marcador (`*`, `:slug`)
# Cabeceras del sitio (`_headers`). Workers sirve por defecto todo con `max-age=0, must-revalidate` y sin juego de caracteres:
# - Estilos y tipografías bloquean el pintado y cada página preguntaba por una veintena. Los estilos se piden con `?v=huella`;
#   una hora fresca (más un día sirviendo lo guardado mientras se renueva) limita lo que dura un descuadre entre despliegues.
# - El JS que se pide con `?v=huella` y no importa a otros, igual que los estilos (JS_CON_VERSION, 26/12: cada página
#   preguntaba por una decena). Los módulos NO entran: se importan sin versión y mezclar uno nuevo con otro guardado los rompe.
# - Imágenes: un día. La portada que cambia trae otro nombre (`-v<huella>`).
# - Las tarjetas del catálogo por género (/recomendaciones/tarjetas/N.json) también se piden con la versión del catálogo, y
#   el JS comprueba la de dentro: una guardada de otro despliegue se descarta y la tarjeta sale de su página.
# - `Speculation-Rules`: el navegador pide la página de un enlace al ir a tocarlo (Chrome y Edge; los demás lo ignoran).
#   Por cabecera vale para todo el sitio sin tocar el HTML ni la CSP. Servir assets no gasta cupo.
# - `/*` va la última y una sola vez: `repartir` le añade noindex, y un segundo bloque `/*` borra el primero (wrangler dev, 25/12).
# - La CSP completa va en el <meta> de cada página (lleva la huella de sus scripts). `frame-ancestors` no vale en un <meta>:
#   va aquí y el navegador aplica las dos (30/12). Si la web llega a usar cámara, micrófono o ubicación, se abre en Permissions-Policy.
# - Texto sin `charset` se lee como ISO-8859-1 en muchos clientes: llms.txt salía «David Porto DÃ­az».
JS_CON_VERSION = ('/script.js', *(f'/assets/{n}.js' for n in (
    'reading-catalogue', 'v1-shell', 'v1-editorial', 'v1-editorial-interior-v4', 'v1-portal', 'guia-web', 'newsletter-general',
    'newsletter-popup', 'email-reveal')))
REGLAS_PRECARGA = '/assets/reglas-precarga.json'
CABECERAS_SITIO = ''.join(f'''
{ruta}
  Cache-Control: public, max-age=3600, stale-while-revalidate=86400
''' for ruta in JS_CON_VERSION) + ''.join(f'''
/assets/*.{ext}
  Cache-Control: public, max-age=86400, stale-while-revalidate=604800
''' for ext in ('webp', 'png', 'jpg', 'svg')) + f'''
{REGLAS_PRECARGA}
  Content-Type: application/speculationrules+json
/assets/*.css
  Cache-Control: public, max-age=3600, stale-while-revalidate=86400

/assets/fonts/*
  Cache-Control: public, max-age=604800, stale-while-revalidate=2592000

/recomendaciones/tarjetas/*
  Cache-Control: public, max-age=3600, stale-while-revalidate=86400

/recomendaciones/menu.json
  Cache-Control: public, max-age=3600, stale-while-revalidate=86400

/*.txt
  Content-Type: text/plain; charset=utf-8

/*.md
  Content-Type: text/markdown; charset=utf-8

/*.ics
  Content-Type: text/calendar; charset=utf-8

/*
  Strict-Transport-Security: max-age=31556952
  X-Content-Type-Options: nosniff
  X-Frame-Options: SAMEORIGIN
  Content-Security-Policy: frame-ancestors 'self'
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()
  Speculation-Rules: "{REGLAS_PRECARGA}"
'''
CABECERA_REDIRECTS = '# Generado por scripts/reparto_workers.py: canonicas /x (rutas_publicas), /x.html -> /x 301 y generos retirados.\n'


def reglas_redirects(rels, todos):
    """Reglas `_redirects` del Worker, con la URL pública de scripts/rutas_publicas.py como única verdad.

    - Página indexable x.html (canónica /x desde #1936): /x la sirve auto-trailing-slash con 200 y `/x.html /x 301`
      (permanente, no el 307 por defecto). Antes era al revés (/x -> 301 /x.html) y la canónica redirigía (08/12).
    - Páginas con extensión (rutas_publicas.CON_EXTENSION): `/x.html /x 200` (sin 30x) y `/x /x.html 301`.
    - Si existe x/index.html (en cualquier Worker), /x pertenece al directorio: solo el proxy 200 de /x.html."""
    todos = set(todos)
    reglas = []
    for rel in rels:
        if not rel.endswith('.html') or rel == 'index.html' or rel.endswith('/index.html'):
            continue
        x = rel[:-len('.html')]
        if f'{x}/index.html' in todos:
            reglas.append(f'/{x}.html /{x} 200')
        elif x in CON_EXTENSION:
            reglas += [f'/{x}.html /{x} 200', f'/{x} /{x}.html 301']
        else:
            reglas.append(f'/{x}.html /{x} 301')
    return reglas


def reglas_generos(todos, retirados=None):
    """301 de las páginas de género retiradas (config/generos-retirados.json) a la página de su categoría de Amazon.

    El destino se comprueba contra lo que se publica en este despliegue: si la categoría ya no tiene página, a la de su
    tipo de libro; si tampoco, al catálogo (nunca un 301 a un 404). Su RSS va al de novedades y cualquier otra URL
    bajo /generos/ (una regla comodín, al final), al índice de categorías. `reglas_por_worker` pone cada
    regla en el Worker que atiende su URL."""
    if retirados is None:
        retirados = json.loads(RETIRADOS.read_text(encoding='utf-8'))['generos']
    todos = set(todos)
    if 'recomendaciones/index.html' not in todos:
        return []

    def destino(ruta):
        partes = [p for p in ruta.split('/') if p]
        while partes:
            d = 'recomendaciones/categorias/' + '/'.join(partes) + '/'
            if d + 'index.html' in todos:
                return '/' + d
            partes.pop()
        return '/recomendaciones/'

    reglas = []
    for slug, ruta in sorted(retirados.items()):
        base = f'/recomendaciones/generos/{slug}'
        reglas += [f'{base}/ {destino(ruta)} 301', f'{base} {destino(ruta)} 301']
        if 'recomendaciones/novedades.xml' in todos:
            reglas.append(f'{base}/feed.xml /recomendaciones/novedades.xml 301')
    indice = '/recomendaciones/categorias/' if 'recomendaciones/categorias/index.html' in todos else '/recomendaciones/'
    return reglas + [f'/recomendaciones/generos {indice} 301', f'/recomendaciones/generos/* {indice} 301']


def reglas_autores(todos, retiradas=None):
    """301 de las fichas de autor retiradas al unificar firmas (data/reading-author-retirements.json) a su ficha buena.

    Una sola heredera: esa. Varias (la firma se repartió): la de slug más parecido al antiguo, y si ninguna se publica,
    el índice de autores. Solo vale una ficha que exista en este despliegue (nunca un 301 a un 404) y una ficha viva
    nunca se redirige (las reglas van antes que los assets). `reglas_por_worker` pone cada una en el Worker de su URL."""
    if retiradas is None:
        retiradas = json.loads(AUTORES_RETIRADOS.read_text(encoding='utf-8')).get('retiradas', [])
    return reglas_retiradas(todos, retiradas, 'autores')


def reglas_sellos(todos, retiradas=None):
    """Lo mismo para las fichas de sello unidas a otra («Docecalles.com» en «Doce Calles», 27/12): daban 404."""
    if retiradas is None:
        retiradas = json.loads(SELLOS.read_text(encoding='utf-8')).get('retiradas', [])
    return reglas_retiradas(todos, retiradas, 'editoriales')


def reglas_retiradas(todos, retiradas, seccion):
    """Reglas 301 de las fichas retiradas de una sección a su heredera publicada o, si no hay, al índice de la sección."""
    todos, indice = set(todos), f'/recomendaciones/{seccion}/'
    if indice.lstrip('/') + 'index.html' not in todos:
        return []
    reglas = []
    for r in sorted(retiradas, key=lambda r: r['url']):
        origen = r['url'].rstrip('/')
        if origen.lstrip('/') + '/index.html' in todos:
            continue
        vivas = [h for h in r.get('sustituidaPor', []) if h.strip('/') + '/index.html' in todos]
        if vivas:
            viejo = origen.rsplit('/', 1)[-1]
            destino = max(vivas, key=lambda h: difflib.SequenceMatcher(None, viejo, h.strip('/').rsplit('/', 1)[-1]).ratio())
        else:
            destino = indice
        reglas += [f'{origen}/ {destino} 301', f'{origen} {destino} 301']
    return reglas


def reglas_ediciones(todos, libros=None):
    """301 de la edición retirada al reunir dos fichas de la misma obra (reading_quarantine.repair_reunir_ediciones) a la
    que queda. Quedaba en 404: 121 fichas el 30/12, con sus enlaces y lo que tuvieran ganado en buscadores.

    Sale del propio catálogo: la retirada sigue ahí como borrador. Un borrador sin otra edición publicada (otra lengua,
    cuadernos) no tiene a dónde ir y sigue en 404, que es lo correcto."""
    from reading_intake_core import clave_obra
    if libros is None:
        import reading_catalogue_store
        libros = reading_catalogue_store.load(CATALOGO)['libros']
    todos, base = set(todos), '/recomendaciones/libros/'
    vivas = {clave_obra(b): f"{base}{b['slug']}/" for b in libros
             if b.get('estado') == 'publicado' and b.get('slug') and f"{base}{b['slug']}/index.html".lstrip('/') in todos}
    reglas = []
    for b in libros:
        origen, destino = f"{base}{b.get('slug')}", vivas.get(clave_obra(b))
        # Una página que aún exista en este despliegue no se redirige: las reglas van antes que los assets.
        if b.get('slug') and b.get('estado') == 'borrador' and destino and f'{origen}/index.html'.lstrip('/') not in todos:
            reglas += [f'{origen}/ {destino} 301', f'{origen} {destino} 301']
    return sorted(reglas)


# Coletillas que no distinguen un sello de otro: «Maeva Ediciones» es «Maeva».
COLETILLAS_SELLO = {'editorial', 'ediciones', 'editores', 'editoriales', 'edicions', 'libros', 'grupo', 'publicaciones'}


def _misma_firma(slug):
    """Un nombre pasado a otra transcripción: Dostoyevski y Dostoyevsky son Dostoievski; Sophocles, Sófocles."""
    for a, b in (('sky', 'ski'), ('ph', 'f'), ('tch', 'ch'), ('y', 'i'), ('th', 't'), ('kh', 'j')):
        slug = slug.replace(a, b)
    return re.sub(r'(.)\1+', r'\1', slug)


def _mismo_sello(slug):
    return '-'.join(p for p in slug.split('-') if p not in COLETILLAS_SELLO)


def reglas_otra_grafia(todos, registro=None, apuntadas=()):
    """301 de la ficha de autor o sello que dejó de publicarse y cuyo nombre, con otra grafía, sí tiene ficha.

    Las listas `retiradas` solo apuntan las uniones hechas por el normalizador; si la firma cambió por otra vía la
    dirección daba 404 («Fiódor Dostoyevski», 379 impresiones en diciembre). Solo con una única heredera: sin ella sigue
    en 404, que es lo correcto. `apuntadas`: direcciones que ya tienen su regla."""
    if registro is None:
        registro = json.loads(REGISTRO.read_text(encoding='utf-8'))['entries']
    reglas = []
    for seccion, clave in (('autores', _misma_firma), ('editoriales', _mismo_sello)):
        base = f'/recomendaciones/{seccion}/'
        vivas = {}
        for rel in todos:
            partes = rel.split('/')
            if rel.startswith(base[1:]) and len(partes) == 4 and partes[3] == 'index.html':
                vivas.setdefault(clave(partes[2]), []).append(f'{base}{partes[2]}/')
        retiradas = []
        for e in registro:
            slug = e['url'].removeprefix(base).strip('/')
            if e['url'].startswith(base) and slug and '/' not in slug and e['url'] not in apuntadas:
                herederas = vivas.get(clave(slug), []) if clave(slug) else []
                if len(herederas) == 1:
                    retiradas.append({'url': e['url'], 'sustituidaPor': herederas})
        reglas += reglas_retiradas(todos, retiradas, seccion)
    return reglas


def reglas_continuaciones(todos, registro=None):
    """301 de …/pagina/N/ de un autor o un sello que ya no llega a tantas páginas, a su ficha. Juntar las ediciones de cada
    obra (02/01/2027) dejó a Jane Austen y a otros nueve autores con una página menos."""
    if registro is None:
        registro = json.loads(REGISTRO.read_text(encoding='utf-8'))['entries']
    todos, reglas = set(todos), []
    for seccion in ('autores', 'editoriales'):
        retiradas = []
        for e in registro:
            hit = re.fullmatch(rf'(/recomendaciones/{seccion}/[^/]+/)pagina/[0-9]+/', e['url'])
            if hit and hit[1][1:] + 'index.html' in todos:
                retiradas.append({'url': e['url'], 'sustituidaPor': [hit[1]]})
        reglas += reglas_retiradas(todos, retiradas, seccion)
    return reglas


def reglas_oficios(todos, registro=None):
    """301 de quien traduce, ilustra, narra o actúa y perdió su página: a la de su nombre completo si ahora está ahí
    («Kirsti Baggethun» → «Kirsti Baggethun Kristensen»), y si no, a la lista de su oficio.

    Basta con que el registro la conozca y este despliegue no la publique: el registro de main la marca «deprecated»
    después del despliegue que la retira, y mientras tanto daba 404 (30/12)."""
    if registro is None:
        registro = json.loads(REGISTRO.read_text(encoding='utf-8'))['entries']
    reglas = []
    for seccion, o in {**oficios_libro.OFICIOS, **oficios_libro.PANTALLA}.items():
        vivas = ['/' + rel.removesuffix('index.html') for rel in todos if rel.startswith(o['base'].lstrip('/')) and rel.endswith('/index.html')]
        retiradas = [{'url': e['url'], 'sustituidaPor': [v for v in vivas if v.startswith(e['url'].rstrip('/') + '-')]}
                     for e in registro if e['url'].startswith(o['base'])]
        reglas += reglas_retiradas(todos, retiradas, seccion)
    return reglas


def reglas_sagas(todos, pagina, registro=None, libros=None):
    """301 de la saga que perdió su página a la que tiene ahora sus libros y, si ninguna los tiene, a la lista de sagas.

    El nombre de una saga cambia al unir «Doctora Kay Scarpetta» con «Kay Scarpetta» (01/01/2027) y su dirección vieja daba
    404. Heredera: la página que enlaza más de la mitad de los libros que Amazon pone en la serie de la dirección vieja.
    `pagina`: función que da el HTML de una ruta publicada."""
    from reading_catalogue_publishers import slugify
    todos, base = set(todos), '/recomendaciones/sagas/'
    if registro is None:
        registro = json.loads(REGISTRO.read_text(encoding='utf-8'))['entries']
    perdidas = {e['url'].removeprefix(base).strip('/') for e in registro if e['url'].startswith(base)}
    perdidas = {s for s in perdidas if s and f'{base[1:]}{s}/index.html' not in todos}
    if not perdidas:
        return []
    if libros is None:
        import reading_catalogue_store
        libros = reading_catalogue_store.load(CATALOGO)['libros']
    suyos = {}
    for b in libros:
        saga = b.get('saga_amazon')
        viejo = slugify(saga.get('nombre') or '') if isinstance(saga, dict) else ''
        if viejo in perdidas and b.get('estado') == 'publicado' and b.get('slug'):
            suyos.setdefault(viejo, set()).add(b['slug'])
    estan = {}  # libro -> páginas de saga que lo enlazan
    for rel in sorted(todos) if suyos else ():
        if rel.startswith(base[1:]) and rel.endswith('/index.html') and rel.count('/') == 3:
            for slug in set(re.findall(r'/recomendaciones/libros/([a-z0-9-]+)/', pagina(rel))):
                estan.setdefault(slug, []).append('/' + rel.removesuffix('index.html'))
    retiradas = []
    for viejo in perdidas:
        veces = Counter(u for slug in suyos.get(viejo, ()) for u in estan.get(slug, ()))
        mejor = min(veces, key=lambda u: (-veces[u], u), default=None)
        retiradas.append({'url': f'{base}{viejo}/',
                          'sustituidaPor': [mejor] if mejor and 2 * veces[mejor] > len(suyos[viejo]) else []})
    return reglas_retiradas(todos, retiradas, 'sagas')


def reglas_por_worker(reglas, plan):
    """{worker: [regla]}: cada redirección va en el Worker que recibe su URL de origen. Escritas siempre en el núcleo,
    las de una carpeta que pasa a un fragmento nunca se aplicarían y la URL retirada daría 404."""
    indice, salida = indice_prefijos(plan), {}
    for regla in reglas:
        origen = regla.split()[0].lstrip('/').split('*')[0]
        salida.setdefault(worker_de_url(origen, indice, plan['nucleo']), []).append(regla)
    return salida


def es_dinamica(regla):
    """Con comodín (`*`) o marcador (`/:slug`) en el origen."""
    origen = regla.split()[0]
    return '*' in origen or '/:' in origen


def ordenar_reglas(reglas):
    """Las fijas delante y las de comodín al final: Cloudflare cuenta como dinámica toda regla que va detrás de la
    primera con comodín. El 25/12/2026 las 132 de autores iban tras `/recomendaciones/generos/*` y pasaban de 100:
    wrangler rechazó el núcleo (código 100324) y la web estuvo dos horas sin poder desplegarse."""
    return sorted(reglas, key=es_dinamica)


def errores_de_reglas(worker, reglas):
    """Los dos límites de Cloudflare, contados como él, para fallar en la PR y no al desplegar."""
    primera = next((i for i, r in enumerate(reglas) if es_dinamica(r)), len(reglas))
    errores = []
    if primera > MAX_REGLAS_ESTATICAS:
        errores.append(f'{worker}: {primera} reglas en _redirects (máximo {MAX_REGLAS_ESTATICAS})')
    if len(reglas) - primera > MAX_REGLAS_DINAMICAS:
        errores.append(f'{worker}: {len(reglas) - primera} reglas dinámicas en _redirects (máximo {MAX_REGLAS_DINAMICAS})')
    return errores


def leer_plan(path=PLAN):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def ficheros(dist):
    dist = Path(dist)
    return sorted(p.relative_to(dist).as_posix() for p in dist.rglob('*') if p.is_file())


def urls_de(rel):
    """Rutas URL (sin la barra inicial) que atiende el fichero: la suya, `d/` y `d` (301) o `x` (301)."""
    urls = [rel]
    if rel == 'index.html':
        return urls + ['']
    if rel.endswith('/index.html'):
        d = rel[:-len('index.html')]
        urls += [d, d[:-1]]
    elif rel.endswith('.html'):
        urls.append(rel[:-len('.html')])
    return urls


def indice_prefijos(plan):
    """[(prefijo, worker)] del más largo al más corto: la ruta más específica gana."""
    pares = [(p, f['worker']) for f in plan.get('fragmentos', []) for p in f['prefijos']]
    return sorted(pares, key=lambda kv: -len(kv[0]))


def worker_de_url(url, indice, nucleo):
    for prefijo, worker in indice:
        if url.startswith(prefijo):
            return worker
    return nucleo


def asignar(rels, plan):
    """{worker: [rel]} — un fichero puede ir a varios Workers si sus URL caen en varios."""
    indice, nucleo = indice_prefijos(plan), plan['nucleo']
    salida = {nucleo: []}
    for f in plan.get('fragmentos', []):
        salida[f['worker']] = []
    for rel in rels:
        if rel in NO_SUBIR:
            continue
        for w in sorted({worker_de_url(u, indice, nucleo) for u in urls_de(rel)}):
            salida[w].append(rel)
    return salida


def comprobar(plan, asignacion, dist=None):  # skipcq: PY-R1000 - lista plana de reglas del plan, cada una con test
    errores, avisos = [], []
    vistos = {}
    for f in plan.get('fragmentos', []):
        for p in f['prefijos']:
            if not p or not p.isascii() or '*' in p or p.startswith('/'):
                errores.append(f'Prefijo no válido en {f["worker"]}: {p!r}')
            if p in vistos:
                errores.append(f'Prefijo {p!r} repetido en {vistos[p]} y {f["worker"]}')
            vistos[p] = f['worker']
    for w, rels in asignacion.items():
        n = len(rels) + (1 if w != plan['nucleo'] else 0)  # 404.html propio en cada fragmento
        if n > plan['maximo_ficheros']:
            errores.append(f'{w}: {n} ficheros (> {plan["maximo_ficheros"]}); replanificar con `planificar --escribir`')
        elif n > plan['umbral_ficheros']:
            avisos.append(f'{w}: {n} ficheros (> {plan["umbral_ficheros"]}); conviene replanificar')
        if w != plan['nucleo'] and not rels:
            avisos.append(f'{w}: sin ficheros')
        for rel in rels:
            if w != plan['nucleo'] and not rel.isascii():
                errores.append(f'{w}: {rel!r} no es ASCII; las rutas comparan la URL codificada')
            if dist and (Path(dist) / rel).stat().st_size > MAX_BYTES_FICHERO:
                errores.append(f'{rel}: pasa de 25 MiB (límite de Workers Static Assets)')
    return errores, avisos


# ---------------------------------------------------------------- planificar

def _hijos(rels, carpeta):
    """{hijo directo (fichero o carpeta): nº de ficheros} bajo `carpeta` (con barra final)."""
    cuenta = {}
    for rel in rels:
        if rel.startswith(carpeta):
            hijo = rel[len(carpeta):].split('/', 1)[0]
            cuenta[hijo] = cuenta.get(hijo, 0) + 1
    return cuenta


def _unidades(cuenta, objetivo, prefijo=''):
    """Parte los nombres por prefijo hasta que cada unidad cabe en `objetivo`. [(prefijo, nº)] en orden.

    Nunca devuelve el prefijo vacío: la ruta `carpeta/*` se llevaría `carpeta/` y dejaría `carpeta` (sin barra,
    que redirige) en el núcleo sin su fichero."""
    nombres = [k for k in cuenta if k.startswith(prefijo)]
    total = sum(cuenta[k] for k in nombres)
    if not total:
        return []
    if prefijo and (total <= objetivo or prefijo in cuenta):  # un nombre exacto no se separa de sus extensiones
        return [(prefijo, total)]
    salida = []
    for c in sorted({k[len(prefijo)] for k in nombres if len(k) > len(prefijo)}):
        salida += _unidades(cuenta, objetivo, prefijo + c)
    return salida


def nombre_fragmento(plan, prefijos):
    """Nombre por contenido: replanificar crea Workers nuevos y los viejos siguen sirviendo hasta que su ruta se
    mueve (PUT); después se borran. Así un cambio de plan no deja URL sin fichero entre despliegues."""
    huella = hashlib.sha1(chr(10).join(prefijos).encode(), usedforsecurity=False).hexdigest()[:8]
    return f'{plan["prefijo_worker"]}-{huella}'


def planificar(rels, plan):
    """Fragmentos nuevos: mientras el núcleo pase de `objetivo_ficheros`, divide la carpeta con más hijos
    directos (fichas de libro, fragmentos de pagefind...) en lotes consecutivos de prefijos."""
    objetivo = plan['objetivo_ficheros']
    nuevo = dict(plan, fragmentos=[])
    divididas = set()
    while True:
        restantes = asignar(rels, nuevo)[nuevo['nucleo']]
        if len(restantes) <= objetivo:
            return nuevo
        hijos_por_carpeta = {}
        for rel in restantes:
            partes = rel.split('/')
            for i in range(1, len(partes)):
                c = '/'.join(partes[:i]) + '/'
                if c not in divididas:
                    hijos_por_carpeta.setdefault(c, set()).add(partes[i])
        if not hijos_por_carpeta:
            raise SystemExit(f'No hay carpeta que dividir y el núcleo tiene {len(restantes)} ficheros')
        carpeta = max(hijos_por_carpeta, key=lambda c: (len(hijos_por_carpeta[c]), len(c)))
        divididas.add(carpeta)
        lote, cuenta = [], 0
        for pref, n in _unidades(_hijos(restantes, carpeta), objetivo) + [(None, 0)]:
            if pref is None or (lote and cuenta + n > objetivo):
                if lote:
                    prefijos = [carpeta + p for p in lote]
                    nuevo['fragmentos'].append({'worker': nombre_fragmento(plan, prefijos), 'prefijos': prefijos})
                lote, cuenta = [], 0
            if pref is not None:
                lote.append(pref)
                cuenta += n


# ---------------------------------------------------------------- repartir

def wrangler_config(plan, worker):
    # Sin `main`: Worker solo de assets, cero invocaciones (ver SIN SCRIPT arriba).
    cfg = {'name': worker, 'compatibility_date': plan['compatibility_date'], 'workers_dev': False,
           'preview_urls': False,
           'assets': {'directory': './dist', 'html_handling': 'auto-trailing-slash',
                      'not_found_handling': '404-page'}}
    if worker == plan['nucleo']:
        cfg['routes'] = [{'pattern': plan['host'], 'custom_domain': True}]
    return cfg


def _enlazar(origen, destino):
    """Enlace duro (mismo disco: sin duplicar 500 MB en el runner); copia si no se puede."""
    try:
        os.link(origen, destino)
    except OSError:
        shutil.copyfile(origen, destino)


def _excede(plan, asignacion):
    return any(len(rels) + (1 if w != plan['nucleo'] else 0) > plan['maximo_ficheros'] for w, rels in asignacion.items())


def repartir(dist, out, plan):  # skipcq: PY-R1000 - pasos secuenciales del reparto, cubiertos por tests
    """Reparte `dist` en un directorio por Worker. Si un Worker pasa de `maximo_ficheros` (la carga creció desde el
    último plan versionado), replanifica en memoria y avisa: el despliegue no se para por crecer, y los fragmentos
    nuevos (nombre por contenido) conviven con los viejos hasta que `borrar_huerfanos` los limpia."""
    dist, out = Path(dist), Path(out)
    rels = ficheros(dist)
    asignacion = asignar(rels, plan)
    errores, avisos = comprobar(plan, asignacion, dist)
    if _excede(plan, asignacion):
        try:
            nuevo = planificar(rels, plan)
        except SystemExit as e:
            errores.append(f'No se pudo replanificar: {e}')
        else:
            asignacion2 = asignar(rels, nuevo)
            errores2, avisos2 = comprobar(nuevo, asignacion2, dist)
            if not errores2:
                plan, asignacion, errores = nuevo, asignacion2, []
                avisos = avisos2 + [f'Plan replanificado en el despliegue ({len(nuevo["fragmentos"])} fragmentos): '
                                    'versionarlo con `planificar --escribir` para fijar las rutas']
    if errores:
        return asignacion, errores, avisos
    if out.exists():
        shutil.rmtree(out)
    todos = {r for rs in asignacion.values() for r in rs}
    unidas = reglas_autores(todos) + reglas_sellos(todos)
    retiradas = reglas_por_worker(reglas_generos(todos) + unidas + reglas_oficios(todos) + reglas_ediciones(todos)
                                  + reglas_continuaciones(todos)
                                  + reglas_sagas(todos, lambda rel: (dist / rel).read_text(encoding='utf-8'))
                                  + reglas_otra_grafia(todos, apuntadas={r.split()[0] for r in unidas}), plan)
    for w, rels in asignacion.items():
        destino = out / w / 'dist'
        for rel in rels:
            (destino / rel).parent.mkdir(parents=True, exist_ok=True)
            _enlazar(dist / rel, destino / rel)
        destino.mkdir(parents=True, exist_ok=True)  # un prefijo sin ficheros también lleva su 404
        if w != plan['nucleo'] and (dist / '404.html').exists():
            shutil.copyfile(dist / '404.html', destino / '404.html')
        cabeceras = (dist / '_headers').read_text(encoding='utf-8') if (dist / '_headers').exists() else ''
        # HSTS como GitHub Pages (05/12): tras el corte el apex lo sirve el Worker y sin esto se perdía.
        cabeceras += CABECERAS_SITIO
        if plan.get('noindex'):
            cabeceras += '  X-Robots-Tag: noindex\n'
        if cabeceras.strip():
            destino.mkdir(parents=True, exist_ok=True)
            (destino / '_headers').write_text(cabeceras.lstrip('\n'), encoding='utf-8')
        reglas = ordenar_reglas(reglas_redirects(rels, todos) + retiradas.get(w, []))
        if excesos := errores_de_reglas(w, reglas):
            return asignacion, excesos, avisos
        (destino / '_redirects').write_text(CABECERA_REDIRECTS + ''.join(r + '\n' for r in reglas), encoding='utf-8')
        (out / w / 'wrangler.jsonc').write_text(json.dumps(wrangler_config(plan, w), indent=2), encoding='utf-8')
    rutas = {f'{plan["host"]}/{p}*': f['worker'] for f in plan.get('fragmentos', []) for p in f['prefijos']}
    resumen = {'host': plan['host'], 'zona': plan['zona'], 'nucleo': plan['nucleo'],
               'prefijo_worker': plan['prefijo_worker'],
               'workers': {w: len(r) for w, r in asignacion.items()}, 'rutas': rutas,
               'muestras': {w: next((r for r in rels if r.endswith('/index.html')), rels[0] if rels else None)
                            for w, rels in asignacion.items()}}
    (out / 'reparto.json').write_text(json.dumps(resumen, indent=2, ensure_ascii=False), encoding='utf-8')
    return asignacion, errores, avisos


# ---------------------------------------------------------------- desplegar

def _api(metodo, ruta, token, cuerpo=None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(API + ruta, data=datos, method=metodo,
                                 headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
    if not req.full_url.startswith('https://api.cloudflare.com/'):
        raise ValueError(f'URL de API inesperada: {req.full_url}')
    with urllib.request.urlopen(req, timeout=60) as r:  # skipcq: BAN-B310 - esquema https fijo, comprobado arriba
        return json.load(r)['result']


def sincronizar_rutas(resumen, token, api=_api, fase='todo'):
    """Deja en la zona exactamente las rutas del plan para su host. Cambiar de Worker es un PUT (sin hueco) y las
    rutas sobrantes se borran al final: si `x/a*` pasa a `x/ab*` y `x/ac*`, las nuevas ya existen al borrar la vieja.

    `fase='crear'` solo crea y mueve (va antes del núcleo: los fragmentos ya tienen sus ficheros, así una URL que
    sale del núcleo nunca queda en su 404); `fase='borrar'` solo quita las sobrantes (va después del núcleo: una URL
    que vuelve al núcleo no pierde su ruta antes de que el núcleo la tenga)."""
    zona = api('GET', f'/zones?name={resumen["zona"]}', token)[0]['id']
    actuales = api('GET', f'/zones/{zona}/workers/routes', token)
    deseadas = dict(resumen['rutas'])
    hecho, sobrantes = [], []
    for r in actuales:
        if not r['pattern'].startswith(resumen['host'] + '/'):
            continue  # rutas de otros hosts (staging de otros proyectos): no se tocan
        if r['pattern'] not in deseadas and not _del_reparto(resumen, r.get('script')):
            continue  # ruta de otro Worker en el mismo host (p. ej. medición de clics, r17): no es del reparto (r26)
        if r['pattern'] in deseadas:
            script = deseadas.pop(r['pattern'])
            if r.get('script') != script and fase != 'borrar':
                api('PUT', f'/zones/{zona}/workers/routes/{r["id"]}', token, {'pattern': r['pattern'], 'script': script})
                hecho.append(f'mover {r["pattern"]} -> {script}')
        else:
            sobrantes.append(r)
    if fase != 'borrar':
        for patron, script in deseadas.items():
            api('POST', f'/zones/{zona}/workers/routes', token, {'pattern': patron, 'script': script})
            hecho.append(f'crear {patron} -> {script}')
    if fase != 'crear':
        for r in sobrantes:
            api('DELETE', f'/zones/{zona}/workers/routes/{r["id"]}', token)
            hecho.append(f'borrar {r["pattern"]}')
    return hecho


def _del_reparto(resumen, script):
    """Worker gestionado por el reparto: el núcleo o un fragmento (por prefijo de nombre)."""
    script = script or ''
    return script == resumen.get('nucleo') or script.startswith(resumen['prefijo_worker'] + '-')


REGISTRO_DNS = 'dns-liberado.json'


def _guardar(registro, entradas):
    """Escritura atómica: un corte del proceso no deja el registro de vuelta atrás a medias."""
    registro = Path(registro)
    tmp = registro.with_suffix('.tmp')
    tmp.write_text(json.dumps(entradas, indent=2, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, registro)


def liberar_host(resumen, token, registro, api=_api):
    """Borra los registros DNS del host que no son de un Worker (p. ej. los A del apex hacia GitHub Pages).

    El dominio personalizado del núcleo no se crea si el host ya tiene registros externos: sin esto, el corte del
    apex exigía borrarlos a mano y dejaba el sitio caído hasta el despliegue. Se llama justo antes del núcleo (los
    fragmentos y sus rutas ya están) y, antes de borrar nada, deja en `registro` (disco) lo que va a borrar: si el
    proceso muere o lo cancelan, `reponer` (paso `if: failure() || cancelled()` del workflow) lo devuelve. Un fallo
    a mitad repone lo ya borrado antes de propagar el error."""
    zona = api('GET', f'/zones?name={resumen["zona"]}', token)[0]['id']
    externos = []
    for tipo in ('A', 'AAAA', 'CNAME'):
        for r in api('GET', f'/zones/{zona}/dns_records?type={tipo}&name={resumen["host"]}', token):
            if r.get('name') != resumen['host'] or (r.get('meta') or {}).get('origin_worker_id'):
                continue  # el registro que gestiona el propio Worker se queda
            externos.append(r)
    if not externos:
        return []
    entradas = [{'id': r['id'], 'borrado': False,
                 'registro': {k: r[k] for k in ('type', 'name', 'content', 'proxied', 'ttl') if k in r}}
                for r in externos]
    _guardar(registro, entradas)  # primero el registro duradero, luego el borrado
    try:
        for e in entradas:
            api('DELETE', f'/zones/{zona}/dns_records/{e["id"]}', token)
            e['borrado'] = True
            _guardar(registro, entradas)
    except BaseException:
        _reponer_seguro(resumen, token, registro, api)
        raise
    return [e['registro'] for e in entradas]


def reponer_host(resumen, token, registro, api=_api):
    """Vuelta atrás de `liberar_host` desde el registro en disco: el sitio sigue en su origen anterior si el núcleo
    no llega a desplegarse. Cada registro se intenta por separado; los que fallan se quedan en el registro para el
    siguiente intento y se devuelven como error. Sin fallos, el registro se borra."""
    registro = Path(registro)
    if not registro.exists():
        return []
    entradas = json.loads(registro.read_text(encoding='utf-8'))
    pendientes = [e for e in entradas if e.get('borrado')]
    errores, quedan = [], []
    if pendientes:
        zona = api('GET', f'/zones?name={resumen["zona"]}', token)[0]['id']
        for e in pendientes:
            try:
                api('POST', f'/zones/{zona}/dns_records', token, e['registro'])
            except Exception as exc:  # noqa: BLE001 — se intenta el resto y se informa de todos
                errores.append(f'{e["registro"].get("type")} {e["registro"].get("name")}: {exc}')
                quedan.append(e)
    if quedan:
        _guardar(registro, quedan)
    else:
        registro.unlink()
    return errores


def _reponer_seguro(resumen, token, registro, api=_api):
    """Reposición dentro de un `except`: informa de sus fallos sin tapar el error original."""
    try:
        errores = reponer_host(resumen, token, registro, api)
    except Exception as exc:  # noqa: BLE001
        errores = [str(exc)]
    for x in errores:
        print(f'::error::No se pudo reponer el DNS del host ({x}); queda en {registro} para `reponer`', flush=True)


def borrar_huerfanos(resumen, token, cuenta, api=_api):
    """Fragmentos de planes anteriores (mismo prefijo de nombre, fuera del plan y ya sin rutas)."""
    vivos = set(resumen['workers'])
    zona = api('GET', f'/zones?name={resumen["zona"]}', token)[0]['id']
    con_ruta = {r.get('script') for r in api('GET', f'/zones/{zona}/workers/routes', token)}
    borrados = []
    for script in api('GET', f'/accounts/{cuenta}/workers/scripts', token):
        nombre = script['id']
        if nombre.startswith(resumen['prefijo_worker'] + '-') and nombre not in vivos and nombre not in con_ruta:
            api('DELETE', f'/accounts/{cuenta}/workers/scripts/{nombre}', token)
            borrados.append(nombre)
    return borrados


NOMBRE_WORKER = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
NOMBRE_HOST = re.compile(r'^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$')


def validar_resumen(resumen):
    """reparto.json llega del disco: nombres y host se validan antes de usarlos en comandos o URL."""
    for w in resumen['workers']:
        if not NOMBRE_WORKER.match(w):
            raise ValueError(f'Nombre de Worker no válido: {w!r}')
    for clave in ('host', 'zona'):
        if not NOMBRE_HOST.match(resumen[clave]):
            raise ValueError(f'{clave} no válido: {resumen[clave]!r}')
    return resumen


def asegurar_https(resumen, token, api=_api):
    """Workers Static Assets sirve también por http:// sin redirigir (GitHub Pages lo forzaba): tras el corte del apex
    (#1825) solo el ajuste de zona «Always Use HTTPS» sube http a https. El 08/12 estaba apagado y la auditoría de
    normalización salía roja. Cada despliegue lo comprueba y lo enciende; sin permiso del token, aviso y sigue."""
    try:
        zona = api('GET', f'/zones?name={resumen["zona"]}', token)[0]['id']
        ruta = f'/zones/{zona}/settings/always_use_https'
        actual = api('GET', ruta, token)
        if isinstance(actual, dict) and actual.get('value') == 'on':
            return 'always_use_https: on'
        api('PATCH', ruta, token, {'value': 'on'})
        return 'always_use_https: encendido (estaba apagado)'
    except urllib.error.HTTPError as e:
        return (f'::warning::always_use_https sin comprobar (HTTP {e.code}): el token necesita «Zone Settings: Edit» '
                f'en {resumen["zona"]}; sin él http:// no sube a https')


def _a_la_vez(tarea, workers):
    """tarea(w) para cada Worker: el primero solo (npx instala wrangler) y el resto de A_LA_VEZ en A_LA_VEZ. Si uno
    falla, lo que no ha empezado no empieza y se lanza su error."""
    if not workers:
        return
    tarea(workers[0])
    with ThreadPoolExecutor(A_LA_VEZ) as grupo:
        list(grupo.map(tarea, workers[1:]))


def adelantar_ficheros(repartido, resumen, subir):
    """Sube los ficheros de todos los Workers como versión sin activar: al desplegar ya están en Cloudflare.

    26/12: con las 31.000 fichas cambiadas, la subida duró cinco minutos. Las fichas nuevas ya se servían y su hoja de estilos,
    que sale con el núcleo, daba 404 hasta el final. Solo acorta ese hueco: si falla (un Worker que aún no existe), el
    despliegue sube lo que falte, como antes."""
    def una(w):
        try:
            subir(repartido, w, resumen)
        except (OSError, subprocess.SubprocessError) as exc:
            print(f'::warning::{w}: ficheros sin adelantar ({exc}); los sube el despliegue')
    _a_la_vez(una, list(resumen['workers']))


def desplegar(repartido, token, api=_api, wrangler=None, subir=None):
    repartido = Path(repartido)
    resumen = validar_resumen(json.loads((repartido / 'reparto.json').read_text(encoding='utf-8')))
    registro = repartido / REGISTRO_DNS
    adelantar_ficheros(repartido, resumen, subir or (_subir_version if wrangler is None else lambda *_: None))
    wrangler = wrangler or _wrangler
    # Orden sin hueco: fragmentos, rutas nuevas o movidas (apuntan a Workers que ya tienen sus ficheros), núcleo y,
    # al final, las rutas sobrantes. Si algo falla antes del núcleo, el núcleo anterior sigue entero.
    _a_la_vez(lambda w: wrangler(repartido, w, resumen), [w for w in resumen['workers'] if w != resumen['nucleo']])
    for linea in sincronizar_rutas(resumen, token, api=api, fase='crear'):
        print(linea)
    for r in liberar_host(resumen, token, registro, api=api):
        print(f'liberar host: borrar {r["type"]} {r["name"]} -> {r["content"]}')
    try:
        wrangler(repartido, resumen['nucleo'], resumen)
    except BaseException:
        _reponer_seguro(resumen, token, registro, api)  # el host vuelve a su origen anterior (también si se interrumpe)
        raise
    if registro.exists():
        registro.unlink()  # el núcleo ya sirve el host: no hay nada que reponer
    for linea in sincronizar_rutas(resumen, token, api=api, fase='borrar'):
        print(linea)
    for nombre in borrar_huerfanos(resumen, token, os.environ['CLOUDFLARE_ACCOUNT_ID'], api=api):
        print(f'borrar Worker huérfano {nombre}')
    print(asegurar_https(resumen, token, api=api))
    return resumen


def _subir_version(repartido, w, resumen):
    _wrangler(repartido, w, resumen, orden=('versions', 'upload'))


def _wrangler(repartido, w, resumen, orden=('deploy',)):
    npx = shutil.which('npx')  # npx.cmd en Windows: ruta completa, sin shell
    if not npx:
        raise FileNotFoundError('npx no está en PATH')
    hecho = subprocess.run([npx, '--yes', WRANGLER, *orden, '--config', str(Path(repartido) / w / 'wrangler.jsonc')],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    # De una vez: van varios en paralelo y las líneas se mezclarían.
    print(f'::group::wrangler {" ".join(orden)} {w} ({resumen["workers"][w]} ficheros)\n{hecho.stdout}\n::endgroup::', flush=True)
    hecho.check_returncode()


# Tras liberar el DNS del host (corte Pages -> Workers, #1825) el resolvedor del runner tarda en ver el registro nuevo:
# el 05/12 las cinco muestras dieron «No address associated with hostname» y el despliegue salió rojo con la web
# sirviendo bien. Fallos de red y 5xx se reintentan con espera creciente (~6 min en total); un 4xx no.
ESPERAS_HUMO = (10, 20, 40, 60, 90, 120)


def _probar(url, abrir):
    try:
        with abrir(urllib.request.Request(url, headers={'User-Agent': 'reparto-workers-humo'}), timeout=30) as r:
            return None if r.status == 200 else (f'{r.status}', r.status >= 500)
    except urllib.error.HTTPError as e:  # antes que OSError: también hereda de él
        return f'{e.code}', e.code >= 500
    except OSError as e:  # URLError (DNS, conexión), timeout
        return f'{e}', True


def humo(resumen, abrir=urllib.request.urlopen, esperar=time.sleep, esperas=ESPERAS_HUMO):
    """Cada Worker sirve su muestra por el host público; los fallos transitorios se reintentan."""
    validar_resumen(resumen)
    pendientes = {w: f'https://{resumen["host"]}/' + (rel[:-len('index.html')] if rel.endswith('index.html') else rel)
                  for w, rel in resumen['muestras'].items() if rel}
    fallos = {}
    for espera in (0, *esperas):
        if espera:
            print(f'humo: {len(pendientes)} muestra(s) sin responder; reintento en {espera} s')
            esperar(espera)
        for w, url in list(pendientes.items()):
            r = _probar(url, abrir)
            if r is None:
                pendientes.pop(w)
                fallos.pop(w, None)
                continue
            fallos[w] = f'{w}: {url} -> {r[0]}'
            if not r[1]:
                pendientes.pop(w)   # 4xx: definitivo, no mejora esperando
        if not pendientes:
            break
    return list(fallos.values())


def raices_permitidas():
    """Donde puede leer o escribir el CLI: el repo, el temporal del runner y el del sistema."""
    raices = [ROOT, Path(tempfile.gettempdir())]
    if os.environ.get('RUNNER_TEMP'):
        raices.append(Path(os.environ['RUNNER_TEMP']))
    return [os.path.realpath(r) for r in raices]


def ruta_cli(raw):
    """Ruta de argv acotada a raices_permitidas() (Sonar S8707: realpath + commonpath, el patrón que reconoce)."""
    if raw is None:
        return None
    real = os.path.realpath(raw)
    for raiz in raices_permitidas():
        try:
            dentro = os.path.commonpath([raiz, real]) == raiz
        except ValueError:  # otra unidad en Windows
            dentro = False
        if dentro:
            return real
    raise SystemExit(f'Ruta fuera del repo y del temporal: {real}')


def main(argv=None):  # skipcq: PY-R1000 - despacho plano de subórdenes, heredado; refactor en la orden P2-1
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='orden', required=True)
    p = sub.add_parser('planificar'); p.add_argument('--dist', required=True); p.add_argument('--escribir', action='store_true')
    r = sub.add_parser('repartir'); r.add_argument('--dist', required=True); r.add_argument('--out', required=True)
    d = sub.add_parser('desplegar'); d.add_argument('--repartido', required=True)
    rp = sub.add_parser('reponer', help='devuelve el DNS liberado si el despliegue murió o lo cancelaron')
    rp.add_argument('--repartido', required=True)
    for s in (p, r, d, rp):
        s.add_argument('--plan', default=str(PLAN))
    a = ap.parse_args(argv)
    a.plan = ruta_cli(a.plan)
    a.dist = ruta_cli(getattr(a, 'dist', None))
    a.out = ruta_cli(getattr(a, 'out', None))
    a.repartido = ruta_cli(getattr(a, 'repartido', None))
    plan = leer_plan(a.plan)

    if a.orden == 'planificar':
        nuevo = planificar(ficheros(a.dist), plan)
        cuentas = {w: len(rs) for w, rs in asignar(ficheros(a.dist), nuevo).items()}
        print(json.dumps({'fragmentos': nuevo['fragmentos'], 'ficheros': cuentas}, indent=2, ensure_ascii=False))
        if a.escribir:
            Path(a.plan).write_text(json.dumps(nuevo, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        return 0

    if a.orden == 'repartir':
        asignacion, errores, avisos = repartir(a.dist, a.out, plan)
        for w, rels in asignacion.items():
            print(f'{w}: {len(rels)} ficheros')
        for x in avisos:
            print(f'::warning::{x}')
        for x in errores:
            print(f'::error::{x}')
        return 1 if errores and plan.get('bloqueante') else 0

    token = os.environ.get('CLOUDFLARE_API_TOKEN', '')
    if not token or not os.environ.get('CLOUDFLARE_ACCOUNT_ID'):
        print('Sin CLOUDFLARE_API_TOKEN/CLOUDFLARE_ACCOUNT_ID: no se despliega a Workers.')
        return 1 if plan.get('bloqueante') else 0  # tras el corte, sin credenciales no hay producción
    if a.orden == 'reponer':
        repartido = Path(ruta_cli(a.repartido))
        if not (repartido / REGISTRO_DNS).exists():
            print('Nada que reponer.')
            return 0
        resumen = validar_resumen(json.loads((repartido / 'reparto.json').read_text(encoding='utf-8')))
        errores = reponer_host(resumen, token, repartido / REGISTRO_DNS)
        for x in errores:
            print(f'::error::No se pudo reponer el DNS: {x}')
        print('DNS del host repuesto.' if not errores else f'Quedan {len(errores)} registro(s) en {REGISTRO_DNS}.')
        return 1 if errores else 0
    try:
        resumen = desplegar(a.repartido, token)
        fallos = humo(resumen)
    except (subprocess.CalledProcessError, OSError, KeyError, IndexError, ValueError) as e:
        fallos = [f'despliegue a Workers: {e}']
    for x in fallos:
        print(f'::error::{x}')
    # Mientras Pages sirva producción (bloqueante=false), un fallo de Workers avisa sin tumbar el despliegue.
    return 1 if fallos and plan.get('bloqueante') else 0


if __name__ == '__main__':
    sys.exit(main())
