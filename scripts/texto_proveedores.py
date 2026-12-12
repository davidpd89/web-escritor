"""Enrutador de proveedores gratuitos de LLM para el bucle de textos (prototipo).

Cola persistente en SQLite, rotacion entre proveedores y reintento SOLO por 429 / Retry-After.
Sin cupos propios: el unico limite es el que devuelve el servicio. Un proveedor sin clave en el
entorno (o en .env.local) queda desactivado. Nunca imprime ni guarda claves.

Proveedores (por orden de preferencia): groq, gemini, cloudflare, openrouter, ollama.
Uso:
  python scripts/texto_proveedores.py estado
  python scripts/texto_proveedores.py sonda [--proveedor groq]     # mide limites reales con una peticion minima
"""
import argparse
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / '.local/texto-proveedores/cola.sqlite3'
ENV_FILES = (ROOT / '.env.local', ROOT.parents[1] / '.env.local')  # worktree o repo principal


def cargar_env():
    """Variables de .env.local sin sobrescribir las del entorno. Devuelve el diccionario fusionado."""
    env = {}
    for f in ENV_FILES:
        if f.is_file():
            for linea in f.read_text(encoding='utf-8').splitlines():
                if '=' in linea and not linea.lstrip().startswith('#'):
                    k, v = linea.split('=', 1)
                    env.setdefault(k.strip(), v.strip().strip('"\''))
    return {**env, **os.environ}


class Limite(Exception):
    """429 del proveedor: espera `segundos` antes de volver a usarlo."""

    def __init__(self, segundos, detalle=''):
        super().__init__(detalle)
        self.segundos = segundos


class Fallo(Exception):
    """Error que no es 429: el trabajo pasa al siguiente proveedor, este no se reintenta."""


def _post(url, cuerpo, cabeceras, timeout=180):
    req = urllib.request.Request(url, json.dumps(cuerpo).encode(), {'Content-Type': 'application/json', 'User-Agent': 'texto-proveedores/1.0', **cabeceras})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode()), dict(r.headers)
    except urllib.error.HTTPError as e:
        cab = dict(e.headers)
        texto = e.read().decode(errors='replace')[:1500]
        if e.code == 429:
            raise Limite(_espera(cab, texto), texto) from None
        raise Fallo(f'HTTP {e.code}: {texto}') from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Fallo(f'red: {e}') from None


def _espera(cab, cuerpo=''):
    """Segundos de espera segun Retry-After o los avisos del cuerpo («try again in 1m2.5s», «retry in 33s»)."""
    import re
    c = {k.lower(): v for k, v in cab.items()}
    if c.get('retry-after'):
        try:
            return float(c['retry-after'])
        except ValueError:
            pass
    m = re.search(r'\b(?:in|after)\s+(?=\d)(?:(\d+)h)?(?:(\d+)m(?!s))?(?:([\d.]+)s)?', cuerpo)
    if m and any(m.groups()):
        h, mi, s = (float(x or 0) for x in m.groups())
        return h * 3600 + mi * 60 + s
    return 60.0  # 429 sin pista: un minuto y se reevalua


def _openai_compat(url, clave, modelo, prompt, maximo, extra=None):
    cuerpo = {'model': modelo, 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': maximo, 'temperature': 0.4, **(extra or {})}
    d, cab = _post(url, cuerpo, {'Authorization': f'Bearer {clave}'})
    try:
        return d['choices'][0]['message']['content'] or '', d.get('usage', {}), cab
    except (KeyError, IndexError):
        raise Fallo(f'respuesta sin contenido: {str(d)[:200]}') from None


def groq(env, prompt, maximo):
    return _openai_compat('https://api.groq.com/openai/v1/chat/completions', env['GROQ_API_KEY'],
                          env.get('GROQ_MODEL', 'openai/gpt-oss-120b'), prompt, maximo,
                          {'reasoning_effort': 'low'})


def openrouter(env, prompt, maximo):
    return _openai_compat('https://openrouter.ai/api/v1/chat/completions', env['OPENROUTER_API_KEY'],
                          env.get('OPENROUTER_MODEL', 'openai/gpt-oss-120b:free'), prompt, maximo)


def gemini(env, prompt, maximo):
    modelo = env.get('GEMINI_MODEL', 'gemini-3.5-flash-lite')
    cuerpo = {'contents': [{'parts': [{'text': prompt}]}],
              'generationConfig': {'maxOutputTokens': maximo, 'temperature': 0.4}}
    d, cab = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent', cuerpo,
                   {'x-goog-api-key': env['GEMINI_API_KEY']})
    try:
        texto = ''.join(p.get('text', '') for p in d['candidates'][0]['content']['parts'])
    except (KeyError, IndexError):
        raise Fallo(f'respuesta sin contenido: {str(d)[:200]}') from None
    u = d.get('usageMetadata', {})
    return texto, {'prompt_tokens': u.get('promptTokenCount'), 'completion_tokens': u.get('candidatesTokenCount')}, cab


def cloudflare(env, prompt, maximo):
    modelo = env.get('CLOUDFLARE_MODEL', '@cf/openai/gpt-oss-120b')
    url = f"https://api.cloudflare.com/client/v4/accounts/{env['CLOUDFLARE_ACCOUNT_ID']}/ai/v1/chat/completions"
    return _openai_compat(url, env['CLOUDFLARE_API_TOKEN'], modelo, prompt, maximo)


def ollama(env, prompt, maximo):
    base = env.get('OLLAMA_URL', 'http://127.0.0.1:11434')
    cuerpo = {'model': env.get('OLLAMA_MODEL', 'qwen3:4b'), 'prompt': prompt, 'stream': False, 'think': False,
              'options': {'num_predict': maximo, 'temperature': 0.4}}
    d, cab = _post(base + '/api/generate', cuerpo, {}, timeout=1800)
    return d.get('response', ''), {'completion_tokens': d.get('eval_count'), 'eval_duration_ns': d.get('eval_duration')}, cab


PROVEEDORES = {  # nombre: (funcion, variables de entorno necesarias)
    'groq': (groq, ('GROQ_API_KEY',)),
    'gemini': (gemini, ('GEMINI_API_KEY',)),
    'cloudflare': (cloudflare, ('CLOUDFLARE_ACCOUNT_ID', 'CLOUDFLARE_API_TOKEN')),
    'openrouter': (openrouter, ('OPENROUTER_API_KEY',)),
    'ollama': (ollama, ('OLLAMA_MODEL',)),  # local: solo si se pide expresamente con OLLAMA_MODEL
}


def activos(env):
    solo = [x for x in env.get('TEXTO_PROVEEDORES', '').split(',') if x]  # p. ej. TEXTO_PROVEEDORES=groq,gemini fija orden y conjunto
    nombres = solo or list(PROVEEDORES)
    return [n for n in nombres if n in PROVEEDORES and all(env.get(v) for v in PROVEEDORES[n][1])]


def abrir(db=DB):
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.executescript('''
        CREATE TABLE IF NOT EXISTS proveedores(nombre TEXT PRIMARY KEY, no_antes REAL DEFAULT 0, limites INTEGER DEFAULT 0,
                                               ok INTEGER DEFAULT 0, fallos INTEGER DEFAULT 0, ultimo_error TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS trabajos(id TEXT PRIMARY KEY, prompt TEXT NOT NULL, estado TEXT DEFAULT 'pendiente',
                                            proveedor TEXT, respuesta TEXT, tokens_salida INTEGER, segundos REAL, descartados TEXT DEFAULT '');
    ''')
    return con


def encolar(con, trabajo_id, prompt):
    con.execute('INSERT OR IGNORE INTO trabajos(id, prompt) VALUES (?, ?)', (trabajo_id, prompt))
    con.commit()


def procesar(con, env, maximo=8000, espera_max=900, log=print, ahora=time.time, dormir=time.sleep):
    """Despacha los pendientes. Rota proveedores; un 429 aparca ese proveedor hasta su Retry-After.
    Si todos estan aparcados espera hasta el primero que se libere (o termina si supera `espera_max`)."""
    env = env if env is not None else cargar_env()
    nombres = activos(env)
    if not nombres:
        log('Sin proveedores con clave.')
        return 0
    for n in nombres:
        con.execute('INSERT OR IGNORE INTO proveedores(nombre) VALUES (?)', (n,))
    hechos = 0
    while True:
        fila = con.execute("SELECT id, prompt, descartados FROM trabajos WHERE estado='pendiente' LIMIT 1").fetchone()
        if not fila:
            return hechos
        tid, prompt, descartados = fila
        ya = set(filter(None, descartados.split(',')))  # proveedores que fallaron (no 429) con este trabajo
        probados_ahora = False
        for n in nombres:
            if n in ya:
                continue
            libre = con.execute('SELECT no_antes FROM proveedores WHERE nombre=?', (n,)).fetchone()[0]
            if libre > ahora():
                continue
            probados_ahora = True
            t0 = ahora()
            try:
                texto, uso, _cab = PROVEEDORES[n][0](env, prompt, maximo)
            except Limite as e:
                con.execute('UPDATE proveedores SET no_antes=?, limites=limites+1, ultimo_error=? WHERE nombre=?',
                            (ahora() + e.segundos, f'429 {e.segundos:.0f}s', n))
                con.commit()
                log(f'{n}: 429, espera {e.segundos:.0f}s')
                continue
            except Fallo as e:
                con.execute('UPDATE proveedores SET fallos=fallos+1, ultimo_error=? WHERE nombre=?', (str(e)[:200], n))
                con.execute('UPDATE trabajos SET descartados=? WHERE id=?', (','.join(sorted(ya | {n})), tid))
                con.commit()
                log(f'{n}: fallo ({str(e)[:120]})')
                ya.add(n)
                continue
            con.execute("UPDATE trabajos SET estado='hecho', proveedor=?, respuesta=?, tokens_salida=?, segundos=? WHERE id=?",
                        (n, texto, (uso or {}).get('completion_tokens'), round(ahora() - t0, 2), tid))
            con.execute('UPDATE proveedores SET ok=ok+1 WHERE nombre=?', (n,))
            con.commit()
            hechos += 1
            break
        else:
            if set(nombres) <= ya:  # todos fallaron por otra causa distinta de 429: no se reintenta
                con.execute("UPDATE trabajos SET estado='fallido' WHERE id=?", (tid,))
                con.commit()
                continue
            libres = [r[0] for r in con.execute('SELECT no_antes FROM proveedores WHERE nombre IN (%s)' % ','.join('?' * len(nombres)),
                                                nombres) if r[0] > ahora()]
            if not libres:
                continue
            espera = min(libres) - ahora()
            if espera > espera_max:
                log(f'Todos los proveedores aparcados; la primera ventana abre en {espera:.0f}s. Fin de pasada.')
                return hechos
            log(f'Esperando {espera:.0f}s (Retry-After)')
            dormir(espera + 0.5)
            continue
        if not probados_ahora:
            continue


def sonda(env, nombre, log=print):
    """Una peticion minima: confirma que la clave sirve y registra cabeceras de limite (nombres y valores, sin claves)."""
    f = PROVEEDORES[nombre][0]
    t0 = time.time()
    try:
        texto, uso, cab = f(env, 'Responde solo con la palabra: hola', 50)
    except Limite as e:
        return {'proveedor': nombre, 'estado': '429', 'espera_s': round(e.segundos), 'detalle': str(e)[:200]}
    except Fallo as e:
        return {'proveedor': nombre, 'estado': 'fallo', 'detalle': str(e)[:200]}
    lim = {k: v for k, v in cab.items() if 'ratelimit' in k.lower() or 'retry' in k.lower()}
    return {'proveedor': nombre, 'estado': 'ok', 'segundos': round(time.time() - t0, 2), 'respuesta': texto.strip()[:40], 'uso': uso, 'cabeceras_limite': lim}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('orden', choices=('estado', 'sonda'))
    ap.add_argument('--proveedor')
    a = ap.parse_args(argv)
    env = cargar_env()
    if a.orden == 'estado':
        print('activos:', ', '.join(activos(env)) or 'ninguno')
        print('sin clave:', ', '.join(n for n in PROVEEDORES if n not in activos(env)))
        return 0
    for n in ([a.proveedor] if a.proveedor else activos(env)):
        print(json.dumps(sonda(env, n), ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
