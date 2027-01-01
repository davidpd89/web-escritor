"""Equipo de expertos automáticos: elige el rol del día y prepara datos deterministas para el experto LLM.

Subórdenes:
  elegir [--rol R] [--fecha AAAA-MM-DD]   imprime el rol (y lo escribe en GITHUB_OUTPUT si existe)
  muestra --sitemap URL --n N --salida F  escribe N URL del sitemap (portada y novedades primero)
  resumir-siteone --json F --salida F     resume el JSON de SiteOne Crawler en markdown corto
  geo --base URL --muestra F --salida F   comprueba robots.txt, llms.txt y JSON-LD de la muestra
  seguridad --base URL --salida F         cabeceras de seguridad, bots de IA y ficheros sensibles versionados

Las herramientas deterministas miden; el experto LLM lee el resumen y propone (issues con la etiqueta `experto`).
Lista del equipo y estado: .ci/empleados-expertos.md.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))  # módulos hermanos también al cargarlo con importlib
import gh_listas  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import robots_politica  # noqa: E402  (única lista de agentes de IA y buscadores)
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import sitemap_urls  # noqa: E402  (lector único: sigue el índice de sitemaps)
PROMPTS = ROOT / '.github' / 'empleados'
# Todo lo que lee o escribe el script vive aquí: ningún argumento puede sacar una ruta fuera.
DATOS = Path(os.environ.get('EMPLEADOS_DATOS') or ROOT / '.empleados').resolve()
# Solo se descarga del sitio propio, por HTTPS: ni una URL del sitemap ni un argumento abren otra petición.
HOSTS = {'davidportodiaz.com', 'www.davidportodiaz.com'}
# Lunes=0. El investigador va una vez por semana (condición de Fable, R3-14).
ROTACION = ['investigador', 'seo', 'geo', 'ux', 'rendimiento', 'arquitecto', 'tester']
# Turno extra: el de seguridad va los domingos a otra hora (segundo cron del workflow), sin quitar el día a nadie.
ROLES = set(ROTACION) | {'seguridad'}
UA = 'Mozilla/5.0 (compatible; equipo-expertos/1.0; +https://davidportodiaz.com/)'
PRIORIDAD = ('/recomendaciones/pagina', '/recomendaciones/libros/', '/recomendaciones/autores/',
             '/recomendaciones/editoriales/')


def elegir(rol=None, fecha=None):
    if rol:
        if rol not in ROLES:
            raise SystemExit(f'rol desconocido: {rol}; válidos: {", ".join(sorted(ROLES))}')
        return rol
    fecha = fecha or date.today()
    return ROTACION[fecha.weekday()]


def url_segura(url):
    """La URL si es HTTPS del sitio propio; ValueError si no."""
    partes = urllib.parse.urlsplit(url)
    if partes.scheme != 'https' or partes.hostname not in HOSTS or partes.username or partes.port:
        raise ValueError(f'URL fuera del sitio: {url[:120]}')
    return partes.geturl()


def ruta_segura(nombre):
    """Ruta dentro de DATOS; ValueError si un argumento intenta salir (../, absoluta a otro sitio)."""
    ruta = Path(nombre).resolve()
    if not ruta.is_relative_to(DATOS):
        raise ValueError(f'ruta fuera de {DATOS}: {nombre}')
    return ruta


class _SinRedireccionAjena(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, url_segura(newurl))


_ABRIR = urllib.request.build_opener(_SinRedireccionAjena).open


def descargar(url, limite=5_000_000):
    req = urllib.request.Request(url_segura(url), headers={'User-Agent': UA})
    with _ABRIR(req, timeout=30) as r:  # noqa: S310 - url_segura: solo HTTPS del sitio propio
        return r.status, r.read(limite).decode('utf-8', 'replace')


def ordenar_muestra(urls, n):
    """Portada primero, luego las rutas prioritarias (novedades, lecturas…) y después repartidas por el resto."""
    vistas, salida = set(), []

    def meter(u):
        if u not in vistas and len(salida) < n:
            vistas.add(u)
            salida.append(u)

    for u in urls:  # portada y portales de primer nivel (/recomendaciones/, /libros/…)
        if re.fullmatch(r'https?://[^/]+(/[^/]+)?/?', u):
            meter(u)
        if len(salida) >= max(2, n // 5):
            break
    for pref in PRIORIDAD:
        for u in [u for u in urls if pref in u][:max(1, n // 10)]:
            meter(u)
    resto = [u for u in urls if u not in vistas]
    if resto and len(salida) < n:
        paso = max(1, len(resto) // (n - len(salida)))
        for u in resto[::paso]:
            meter(u)
    return salida


def resumir_siteone(datos, maximo=12000):
    lineas = ['# Resumen SiteOne Crawler', '']
    resumen = (datos.get('summary') or {}).get('items') or []
    if resumen:
        orden = {'CRITICAL': 0, 'WARNING': 1, 'NOTICE': 2, 'INFO': 3, 'OK': 4}
        resumen = sorted(resumen, key=lambda i: orden.get(str(i.get('status', '')).upper(), 5))
        lineas.append('## Hallazgos (por gravedad)')
        for item in resumen:
            estado = str(item.get('status', '?')).upper()
            if estado == 'OK':
                continue
            lineas.append(f"- [{estado}] {item.get('aplCode', '')}: {item.get('text', '')}")
    else:
        lineas.append('(sin sección summary; claves: ' + ', '.join(sorted(datos)) + ')')
    texto = '\n'.join(lineas)
    return texto[:maximo]


class _Pagina(HTMLParser):
    """Bloques JSON-LD, <title> y canonical con el parser de la biblioteca estándar (sin regex con backtracking)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.jsonld, self.titulo, self.canonical = [], None, False
        self._en = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v or '') for k, v in attrs}
        if tag == 'script' and 'ld+json' in a.get('type', '').lower():
            self._en = 'jsonld'
            self.jsonld.append('')
        elif tag == 'title' and self.titulo is None:
            self._en = 'title'
            self.titulo = ''
        elif tag == 'link' and 'canonical' in a.get('rel', '').lower().split() and a.get('href'):
            self.canonical = True

    def handle_endtag(self, tag):
        if tag in ('script', 'title'):
            self._en = None

    def handle_data(self, data):
        if self._en == 'jsonld':
            self.jsonld[-1] += data
        elif self._en == 'title':
            self.titulo += data


def leer_pagina(html):
    p = _Pagina()
    p.feed(html)
    p.close()
    return p


def revisar_jsonld(html):
    tipos, errores = [], 0
    for b in leer_pagina(html).jsonld:
        try:
            d = json.loads(b)
        except ValueError:
            errores += 1
            continue
        for nodo in (d if isinstance(d, list) else d.get('@graph', [d]) if isinstance(d, dict) else []):
            if isinstance(nodo, dict):
                t = nodo.get('@type')
                tipos.extend(t if isinstance(t, list) else [t])
    return [t for t in tipos if t], errores


# La lista propia se dejaba Claude-SearchBot y Claude-User, y cada ronda abría la misma issue (#1950, #2417).
BOTS_IA = tuple(robots_politica.PERMITIDOS)


def robots_bots(robots, base):
    """Estado de cada bot en la portada según RFC 9309: sin grupo propio, hereda el de `User-agent: *`."""
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(robots.splitlines())
    return [(bot, 'permitido' if rp.can_fetch(bot, base.rstrip('/') + '/') else 'BLOQUEADO') for bot in BOTS_IA]


def geo(base, muestra):
    base = base.rstrip('/')
    out = ['# Comprobaciones GEO deterministas', '']
    for ruta in ('/robots.txt', '/llms.txt', '/sitemap.xml'):
        try:
            st, cuerpo = descargar(base + ruta, 200_000)
            out.append(f'- {ruta}: {st}, {len(cuerpo)} car.')
            if ruta == '/robots.txt':
                out += [f'  - {bot}: {estado}' for bot, estado in robots_bots(cuerpo, base)]
        except Exception as e:  # noqa: BLE001 - informe, no fallo
            out.append(f'- {ruta}: ERROR {type(e).__name__}')
    out += ['', '## JSON-LD por página']
    for u in muestra:
        try:
            _, html = descargar(u)
            tipos, errores = revisar_jsonld(html)
            pagina = leer_pagina(html)
            out.append(f'- {u}: tipos={sorted(set(tipos)) or "NINGUNO"}'
                       f'{" JSON-LD roto=" + str(errores) if errores else ""}'
                       f'; title={len((pagina.titulo or "").strip())} car.'
                       f'; canonical={"sí" if pagina.canonical else "NO"}')
        except Exception as e:  # noqa: BLE001
            out.append(f'- {u}: ERROR {type(e).__name__}')
    return '\n'.join(out)


CABECERAS = ('strict-transport-security', 'content-security-policy', 'x-content-type-options',
             'referrer-policy', 'permissions-policy', 'x-frame-options')
# Por nombre de fichero, nunca por contenido: el catálogo tiene títulos con «secreto».
SENSIBLES = re.compile(r'(^|/)(\.env(\.(?!example$|sample$)[^/]*)?|id_[rd]sa[^/]*|[^/]*\.(pem|key|p12|pfx|keystore|jks|sqlite3?)'
                       r'|credentials[^/]*\.json|service[-_]account[^/]*\.json|\.npmrc|\.pypirc|\.netrc)$', re.I)


def ficheros_sensibles(rutas):
    return [r for r in rutas if SENSIBLES.search(r)]


def cabeceras(base):
    req = urllib.request.Request(url_segura(base.rstrip('/') + '/'), headers={'User-Agent': UA}, method='HEAD')
    with _ABRIR(req, timeout=30) as r:  # noqa: S310 - url_segura: solo HTTPS del sitio propio
        return {k.lower(): v for k, v in r.headers.items()}


class _MetasSeguridad(HTMLParser):
    """CSP y política de referencia puestas en el <meta> de la página: el navegador las aplica igual."""

    def __init__(self):
        super().__init__()
        self.valores = {}

    def handle_starttag(self, tag, attrs):
        a = {k: v or '' for k, v in attrs}
        nombre = (a.get('http-equiv') or a.get('name') or '').lower()
        if tag == 'meta' and nombre in ('content-security-policy', 'referrer'):
            self.valores['referrer-policy' if nombre == 'referrer' else nombre] = a.get('content', '')


def estado_cabeceras(h, html):
    metas = _MetasSeguridad()
    metas.feed(html)
    out = []
    for c in CABECERAS:
        partes = [h[c][:160]] if c in h else []
        if c in metas.valores:
            partes.append(f'en el <meta> del HTML: {metas.valores[c][:600]}')
        out.append(f'- {c}: {" · ".join(partes) or "FALTA"}')
    return out


def seguridad(base):
    base = base.rstrip('/')
    out = ['# Comprobaciones de seguridad deterministas', '', '## Cabeceras de la portada']
    try:
        h = cabeceras(base)
        out += estado_cabeceras(h, descargar(base + '/')[1])
        # Sin esto el modelo propone reglas de Cloudflare para una portada que sirve GitHub Pages (29/11).
        out.append(f"- servida por: {h.get('server', '?')}, {'con' if 'cf-ray' in h else 'SIN'} proxy de Cloudflare delante")
    except Exception as e:  # noqa: BLE001 - informe, no fallo
        out.append(f'- ERROR {type(e).__name__}')
    out += ['', '## Bots de IA en robots.txt (un bloqueo quita visibilidad en buscadores de IA)']
    try:
        _, robots = descargar(base + '/robots.txt', 200_000)
        out += [f'- {bot}: {estado}' for bot, estado in robots_bots(robots, base)]
    except Exception as e:  # noqa: BLE001
        out.append(f'- ERROR {type(e).__name__}')
    try:
        rutas = arbol_publicado.listar(ROOT)
    except (OSError, subprocess.CalledProcessError):
        rutas = []
    sens = ficheros_sensibles(rutas)
    out += ['', '## Ficheros con nombre sensible versionados (solo la ruta, nunca el contenido)']
    out += [f'- {r}' for r in sens[:50]] or ['- ninguno']
    out += ['', 'Línea base de avisos de workflows: `.github/seguridad-base.json` (auditoría semanal zizmor/pip-audit/gitleaks).']
    return '\n'.join(out)


# --- Experto LLM: GPT web desde el PC (scripts/expertos_gpt.py). GitHub Models se retiró el 30/07/2026 ---
# Claude por la cuenta queda para emergencias (autorreparación de la carga y las publicaciones), no para rondas diarias.
MAX_DATOS = 14000        # pregunta corta: datos resumidos, no volcados
MAX_ISSUES = 3
REPO_TEMAS = ('seo', 'web-performance', 'accessibility', 'structured-data', 'github-actions-security',
              'link-checker', 'static-site', 'llms-txt')


def _gh(*args):
    r = subprocess.run(['gh', *args], capture_output=True, text=True, encoding='utf-8', check=False, timeout=120)
    if r.returncode:   # callado, un fallo al crear la issue pasaba por publicada y uno al buscar, por «sin datos»
        raise RuntimeError(f'gh {" ".join(args[:2])}: {r.stderr[:300]}')
    return r.stdout


def datos_rol(rol, hoy=None):
    """Datos deterministas de los roles que no miran la web: el LLM nunca trabaja sin evidencia."""
    hoy = hoy or date.today()
    if rol == 'arquitecto':
        fallos = '\n'.join(f"#{i['number']} [{i['state']}] {i['title']}" for i in
                           gh_listas.ultimas(_gh, 'issue', 'list', '--label', 'fallo', '--state', 'all',
                                             '--json', 'number,title,state', n=30))
        cis = sorted((ROOT / '.ci').glob('*.md'), key=lambda f: f.stat().st_mtime)[-12:]
        return ('# Issues `fallo` recientes\n' + (fallos or '(ninguna)') + '\n\n# Informes .ci más recientes\n'
                + '\n'.join(f'## {f.name}\n{f.read_text(encoding="utf-8", errors="replace")[:600]}' for f in cis))
    if rol == 'tester':
        tests = ' '.join(f.read_text(encoding='utf-8', errors='replace') for f in (ROOT / 'tests').glob('*.py'))
        sin = [f.name for f in sorted((ROOT / 'scripts').glob('*.py'))
               if f.stem not in tests and f.stem.replace('-', '_') not in tests]
        return '# Scripts sin ningún test que los nombre\n' + '\n'.join(f'- {s}' for s in sin)
    if rol == 'investigador':
        desde = date.fromordinal(hoy.toordinal() - 30).isoformat()
        filas = []
        for tema in REPO_TEMAS:
            consulta = urllib.parse.quote(f'topic:{tema} pushed:>={desde} stars:>=300')
            for r in gh_listas.rest_ultimas(lambda ruta: json.loads(_gh('api', '-X', 'GET', ruta) or '{}'),
                                            f'search/repositories?q={consulta}&sort=stars', 'items', 8):
                licencia = (r.get('license') or {}).get('spdx_id') or 'sin licencia'
                filas.append(f"- {r['full_name']} ★{r['stargazers_count']} [{licencia}] "
                             f"{(r.get('description') or '')[:140]} {r['html_url']}")
        return f'# Repositorios públicos activos (último push ≥ {desde}, ≥300 estrellas)\n' + '\n'.join(sorted(set(filas)))
    return ''


def prompt_experto(rol, datos):
    comun = (PROMPTS / 'comun.md').read_text(encoding='utf-8')
    propio = (PROMPTS / f'{rol}.md').read_text(encoding='utf-8')
    equipo = (ROOT / '.ci' / 'empleados-expertos.md')
    equipo = equipo.read_text(encoding='utf-8')[:3000] if equipo.exists() else ''
    return [{'role': 'system', 'content': comun + '\n\n' + propio},
            {'role': 'user', 'content': f'# Equipo actual (resumen)\n{equipo}\n\n# Datos de hoy\n{datos[:MAX_DATOS]}'}]


def objeto_json(texto):
    """El objeto JSON de la respuesta, aunque venga entre vallas o con una frase delante."""
    ini, fin = texto.find('{'), texto.rfind('}')
    datos = json.loads(texto[ini:fin + 1]) if ini >= 0 and fin > ini else None
    if not isinstance(datos, dict):
        raise ValueError('la respuesta no contiene un objeto JSON')
    return datos


def propuestas(texto):
    """Lista de issues válidas del JSON del modelo; lo que no tenga las cuatro partes se descarta."""
    datos = objeto_json(texto)
    if not isinstance(datos.get('issues'), list):   # `{"issues": []}` es «sin hallazgos»; otra cosa no es una respuesta
        raise ValueError('la respuesta no trae la lista `issues`')
    salida = []
    for p in datos['issues']:
        if not isinstance(p, dict):
            continue
        campos = [str(p.get(k) or '').strip() for k in ('titulo', 'evidencia', 'impacto', 'arreglo', 'comprobar')]
        if all(campos):
            salida.append(dict(zip(('titulo', 'evidencia', 'impacto', 'arreglo', 'comprobar'), campos)))
    return salida[:MAX_ISSUES]


def _sin_menciones(texto):
    return re.sub(r'@(?=\w)', '@​', texto)   # el texto del modelo no avisa a nadie en GitHub


def cuerpo_issue(p, rol, modelo):
    return _sin_menciones(
        f"**Evidencia**\n\n{p['evidencia'][:3000]}\n\n**Impacto**\n\n{p['impacto'][:1500]}\n\n"
        f"**Arreglo propuesto**\n\n{p['arreglo'][:3000]}\n\n**Cómo comprobarlo**\n\n{p['comprobar'][:1500]}\n\n"
        f"_Experto automático `{rol}` ({modelo}). Equipo: `.ci/empleados-expertos.md`._")


def publicar(props, rol, modelo, dry=False):
    """Crea las issues que no tengan ya una abierta con el mismo título. Devuelve los títulos creados."""
    abiertas = {i['title'] for i in gh_listas.lista(_gh, 'issue', 'list', '--state', 'open', '--label', 'experto',
                                                    '--json', 'title', tope=1000)}
    creadas = []
    for p in props:
        titulo = _sin_menciones(f"{rol}: {p['titulo']}")[:200]
        if titulo in abiertas:
            continue
        if not dry:
            # Por fichero: ningún texto del modelo llega a la línea de órdenes (Sonar S8705).
            f = ruta_segura(DATOS / f'issue-{len(creadas)}.json')
            f.write_text(json.dumps({'title': titulo, 'body': cuerpo_issue(p, rol, modelo),
                                     'labels': ['experto', f'rol:{rol}']}), encoding='utf-8')
            _gh('api', '-X', 'POST', 'repos/{owner}/{repo}/issues', '--input', str(f))
        creadas.append(titulo)
    return creadas


def preparar(rol):
    """Escribe la pregunta del rol con los datos medidos hoy; la responde `expertos_gpt.py` en el PC."""
    partes = [f.read_text(encoding='utf-8', errors='replace')
              for f in sorted(DATOS.glob('*.md')) if not f.name.startswith('issue-')]
    muestra = DATOS / 'muestra.txt'
    if rol == 'ux' and muestra.exists():
        partes.insert(0, '# Páginas de la muestra\n' + muestra.read_text(encoding='utf-8'))
    datos = '\n\n'.join([*partes, datos_rol(rol)])
    if not datos.strip():
        raise SystemExit('sin datos que consultar: las herramientas no han medido nada')
    DATOS.mkdir(parents=True, exist_ok=True)
    texto = '\n\n'.join(m['content'] for m in prompt_experto(rol, datos))
    ruta_segura(DATOS / 'pregunta.txt').write_text(texto, encoding='utf-8')
    print(f'pregunta de {rol}: {len(texto)} caracteres')


def main(argv=None):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='orden', required=True)
    e = sub.add_parser('elegir')
    e.add_argument('--rol', default='')
    e.add_argument('--fecha', default='')
    m = sub.add_parser('muestra')
    m.add_argument('--sitemap', required=True)
    m.add_argument('--n', type=int, default=40)
    m.add_argument('--salida', required=True)
    r = sub.add_parser('resumir-siteone')
    r.add_argument('--json', required=True)
    r.add_argument('--salida', required=True)
    g = sub.add_parser('geo')
    g.add_argument('--base', required=True)
    g.add_argument('--muestra', required=True)
    g.add_argument('--salida', required=True)
    s = sub.add_parser('seguridad')
    s.add_argument('--base', required=True)
    s.add_argument('--salida', required=True)
    x = sub.add_parser('preparar')
    x.add_argument('--rol', required=True)
    a = p.parse_args(argv)

    if a.orden == 'elegir':
        rol = elegir(a.rol or None, date.fromisoformat(a.fecha) if a.fecha else None)
        if not (PROMPTS / f'{rol}.md').exists():
            raise SystemExit(f'falta el prompt {rol}.md')
        print(rol)
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
                f.write(f'rol={rol}\n')
    elif a.orden == 'muestra':
        # sitemap.xml es un índice: el lector descarga también cada hijo con el mismo `descargar` (solo HTTPS propio).
        urls = list(sitemap_urls.fetch(a.sitemap, lambda u: descargar(u)[1]))
        ruta_segura(a.salida).write_text('\n'.join(ordenar_muestra(urls, a.n)) + '\n', encoding='utf-8')
    elif a.orden == 'resumir-siteone':
        try:
            datos = json.loads(ruta_segura(a.json).read_text(encoding='utf-8'))
        except (OSError, ValueError) as ex:
            datos = {'summary': {'items': [{'status': 'CRITICAL', 'aplCode': 'crawler',
                                            'text': f'sin JSON del crawler: {type(ex).__name__}'}]}}
        ruta_segura(a.salida).write_text(resumir_siteone(datos), encoding='utf-8')
    elif a.orden == 'geo':
        muestra = [u for u in ruta_segura(a.muestra).read_text(encoding='utf-8').split() if u]
        ruta_segura(a.salida).write_text(geo(url_segura(a.base), muestra), encoding='utf-8')
    elif a.orden == 'seguridad':
        ruta_segura(a.salida).write_text(seguridad(url_segura(a.base)), encoding='utf-8')
    elif a.orden == 'preparar':
        DATOS.mkdir(parents=True, exist_ok=True)
        preparar(elegir(a.rol))
    return 0


if __name__ == '__main__':
    sys.exit(main())
