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
import uuid
from contextlib import closing
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / '.local/texto-proveedores/cola.sqlite3'


def cargar_env():
    """Variables de .env.local sin sobrescribir las del entorno. Devuelve el diccionario fusionado."""
    env = {}
    from llm_api import checkout_principal
    principal = checkout_principal(ROOT)
    for f in (ROOT / '.env.local', *([principal / '.env.local'] if principal else [])):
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
            raise Limite(_espera(cab, texto), 'HTTP 429') from None
        raise Fallo(f'HTTP {e.code}') from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise Fallo(f'red: {type(e).__name__}') from None
    except (ValueError, KeyError, TypeError) as e:
        raise Fallo(f'respuesta inválida: {type(e).__name__}') from None


def _espera(cab, cuerpo=''):
    """Retry-After o google.rpc.RetryInfo; 60 s explícitos si el 429 carece de ambos.

    La prosa del error nunca determina el control de flujo.
    """
    import re
    c = {k.lower(): v for k, v in cab.items()}
    if c.get('retry-after'):
        try:
            return max(0, float(c['retry-after']))
        except ValueError:
            try:
                fecha = parsedate_to_datetime(c['retry-after'])
                return max(0, (fecha - datetime.now(timezone.utc)).total_seconds())
            except (ValueError, TypeError, OverflowError):
                pass
    try:
        detalles = json.loads(cuerpo).get('error', {}).get('details', [])
        for detalle in detalles:
            if detalle.get('@type') == 'type.googleapis.com/google.rpc.RetryInfo':
                m = re.fullmatch(r'(\d+(?:\.\d+)?)s', detalle.get('retryDelay', ''))
                if m:
                    return float(m.group(1))
    except (ValueError, AttributeError, TypeError):
        pass
    return 60.0  # 429 sin pista: un minuto y se reevalua


def _openai_compat(url, clave, modelo, prompt, maximo, extra=None):
    cuerpo = {'model': modelo, 'messages': [{'role': 'user', 'content': prompt}], 'max_tokens': maximo, 'temperature': 0.4, **(extra or {})}
    d, cab = _post(url, cuerpo, {'Authorization': f'Bearer {clave}'})
    try:
        uso = d.get('usage') or {}
        if not isinstance(uso, dict):
            raise Fallo('uso inválido')
        return d['choices'][0]['message']['content'] or '', uso, cab
    except (KeyError, IndexError, TypeError, AttributeError):
        raise Fallo('respuesta sin contenido') from None


def groq(env, prompt, maximo):
    return _openai_compat('https://api.groq.com/openai/v1/chat/completions', env['GROQ_API_KEY'],
                          env.get('GROQ_MODEL', 'openai/gpt-oss-120b'), prompt, maximo,
                          {'reasoning_effort': 'low'})


def openrouter(env, prompt, maximo):
    return _openai_compat('https://openrouter.ai/api/v1/chat/completions', env['OPENROUTER_API_KEY'],
                          env.get('OPENROUTER_MODEL', 'openai/gpt-oss-120b:free'), prompt, maximo)


def gemini(env, prompt, maximo):
    modelo = env.get('GEMINI_MODEL', 'gemini-flash-latest')
    cuerpo = {'contents': [{'parts': [{'text': prompt}]}],
              'generationConfig': {'maxOutputTokens': maximo, 'temperature': 0.4}}
    d, cab = _post(f'https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent', cuerpo,
                   {'x-goog-api-key': env['GEMINI_API_KEY']})
    try:
        parts = d['candidates'][0]['content']['parts']
        if not isinstance(parts, list) or not all(isinstance(p, dict) for p in parts):
            raise Fallo('partes inválidas')
        texto = ''.join(p.get('text', '') for p in parts)
    except (KeyError, IndexError, TypeError, AttributeError):
        raise Fallo('respuesta sin contenido') from None
    u = d.get('usageMetadata') or {}
    if not isinstance(u, dict):
        raise Fallo('uso inválido')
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
    if not isinstance(d, dict):
        raise Fallo('respuesta inválida')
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
    db = Path(db)
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db, timeout=30)
    con.executescript('''
        CREATE TABLE IF NOT EXISTS proveedores(nombre TEXT PRIMARY KEY, no_antes REAL DEFAULT 0, limites INTEGER DEFAULT 0,
                                               ok INTEGER DEFAULT 0, fallos INTEGER DEFAULT 0, ultimo_error TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS trabajos(id TEXT PRIMARY KEY, prompt TEXT NOT NULL, estado TEXT DEFAULT 'pendiente',
                                            proveedor TEXT, respuesta TEXT, tokens_salida INTEGER, segundos REAL, descartados TEXT DEFAULT '');
    ''')
    return con


def encolar(con, trabajo_id, prompt, privado=False):
    con.execute('INSERT OR IGNORE INTO trabajos(id, prompt, estado) VALUES (?, ?, ?)',
                (trabajo_id, prompt, 'privado' if privado else 'pendiente'))
    con.commit()
    if con.execute('SELECT prompt FROM trabajos WHERE id=?', (trabajo_id,)).fetchone()[0] != prompt:
        raise ValueError('id de trabajo reutilizado con otro prompt')


def reclamar(con, trabajo_id=None):
    """Reclama antes de red. Un trabajo en curso nunca caduca ni se roba automáticamente.

    Tras una caída queda en curso para revisión: repetir una petición de resultado desconocido
    no puede garantizar ausencia de duplicados. Solo se recuperan pendientes sin envío activo.
    """
    con.execute('BEGIN IMMEDIATE')
    try:
        condicion = "estado IN ('pendiente', 'privado')" if trabajo_id else "estado='pendiente'"
        sql = 'SELECT id, prompt, descartados FROM trabajos WHERE ' + condicion
        fila = con.execute(sql + (' AND id=?' if trabajo_id else '') + ' ORDER BY rowid LIMIT 1',
                           (trabajo_id,) if trabajo_id else ()).fetchone()
        if fila:
            con.execute("UPDATE trabajos SET estado='en_curso' WHERE id=?", (fila[0],))
        con.commit()
        return fila
    except BaseException:
        con.rollback()
        raise


def procesar(con, env, maximo=8000, espera_max=900, log=print, ahora=time.time, dormir=time.sleep,
             trabajo_id=None, al_aparcar='pendiente'):
    """Despacha los pendientes. Rota proveedores; un 429 aparca ese proveedor hasta su Retry-After.
    Si todos estan aparcados espera hasta el primero que se libere (o termina si supera `espera_max`)."""
    env = env if env is not None else cargar_env()
    nombres = activos(env)
    if not nombres:
        log('Sin proveedores con clave.')
        return 0
    for n in nombres:
        con.execute('INSERT OR IGNORE INTO proveedores(nombre) VALUES (?)', (n,))
    con.commit()
    hechos = 0
    while True:
        fila = reclamar(con, trabajo_id)
        if not fila:
            return hechos
        tid, prompt, descartados = fila
        ya = set(filter(None, descartados.split(',')))  # proveedores que fallaron (no 429) con este trabajo
        # La reclamación se conserva durante las esperas y la rotación de proveedores.
        while True:
            resultado = _procesar_reclamado(con, env, nombres, tid, prompt, ya, maximo,
                                             espera_max, log, ahora, dormir, al_aparcar)
            if resultado != 'esperar':
                break
        if resultado == 'aparcar':
            return hechos
        hechos += resultado == 'hecho'


def _procesar_reclamado(con, env, nombres, tid, prompt, ya, maximo, espera_max, log, ahora, dormir, al_aparcar):
    for n in nombres:
        if n in ya:
            continue
        libre = con.execute('SELECT no_antes FROM proveedores WHERE nombre=?', (n,)).fetchone()[0]
        if libre > ahora():
            continue
        t0 = ahora()
        try:
            texto, uso, _cab = PROVEEDORES[n][0](env, prompt, maximo)
            if not isinstance(texto, str) or not texto.strip():
                raise Fallo('respuesta vacía')
        except Limite as e:
            con.execute('UPDATE proveedores SET no_antes=MAX(no_antes, ?), limites=limites+1, ultimo_error=? WHERE nombre=?',
                        (ahora() + e.segundos, f'429 {e.segundos:.0f}s', n))
            con.commit()
            log(f'{n}: 429, espera {e.segundos:.0f}s')
            continue
        except (Fallo, ValueError, KeyError, TypeError) as e:
            con.execute('UPDATE proveedores SET fallos=fallos+1, ultimo_error=? WHERE nombre=?', (type(e).__name__, n))
            con.execute('UPDATE trabajos SET descartados=? WHERE id=?', (','.join(sorted(ya | {n})), tid))
            con.commit()
            log(f'{n}: fallo ({type(e).__name__})')
            ya.add(n)
            continue
        con.execute("UPDATE trabajos SET estado='hecho', proveedor=?, respuesta=?, tokens_salida=?, segundos=? WHERE id=?",
                    (n, texto, (uso or {}).get('completion_tokens'), round(ahora() - t0, 2), tid))
        con.execute('UPDATE proveedores SET ok=ok+1 WHERE nombre=?', (n,))
        con.commit()
        return 'hecho'
    if set(nombres) <= ya:  # todos fallaron por otra causa distinta de 429: no se reintenta
        con.execute("UPDATE trabajos SET estado='fallido' WHERE id=?", (tid,))
        con.commit()
        return 'fallido'
    libres = [con.execute('SELECT no_antes FROM proveedores WHERE nombre=?', (n,)).fetchone()[0]
              for n in nombres if n not in ya]
    espera = max(0, min(libres) - ahora())
    if espera > espera_max:
        log(f'Todos los proveedores aparcados; la primera ventana abre en {espera:.0f}s. Fin de pasada.')
        con.execute('UPDATE trabajos SET estado=? WHERE id=?', (al_aparcar, tid))
        con.commit()
        return 'aparcar'
    log(f'Esperando {espera:.0f}s (Retry-After)')
    dormir(espera + 0.5)
    return 'esperar'


def make_send(db=DB, env=None):
    """Adaptador optativo. Cada conversación tiene ids propios y cada turno una reclamación.

    El llamante mantiene las reservas de libros hasta guardar/validar el lote completo.
    SQLite solo almacena el resultado de transporte; 'hecho' no significa texto validado.
    """
    def send(question, _port, _wait_min, follow_up):
        from llm_api import SinCupo
        sesion, mensajes, n = uuid.uuid4().hex, [], 0
        with closing(abrir(db)) as con:
            while question:
                mensajes.append({'role': 'user', 'content': question})
                tid = f'{sesion}:{n}'
                prompt = json.dumps(mensajes, ensure_ascii=False)
                # Nunca es visible para un consumidor genérico, tampoco antes de reclamarlo.
                encolar(con, tid, prompt, privado=True)
                procesar(con, env, espera_max=0, trabajo_id=tid, al_aparcar='cancelado')
                estado, respuesta = con.execute('SELECT estado, respuesta FROM trabajos WHERE id=?', (tid,)).fetchone()
                if estado in ('privado', 'cancelado'):
                    hasta = con.execute('SELECT MIN(no_antes) FROM proveedores WHERE no_antes>?', (time.time(),)).fetchone()[0]
                    # El bucle va a liberar los libros: este turno ya no puede despacharse después.
                    con.execute("UPDATE trabajos SET estado='cancelado' WHERE id=? AND estado='privado'", (tid,))
                    con.commit()
                    raise SinCupo(max(1, (hasta or time.time() + 60) - time.time()), 'enrutador sin cupo disponible')
                if estado != 'hecho' or not respuesta:
                    raise Fallo('enrutador sin respuesta')
                mensajes.append({'role': 'assistant', 'content': respuesta})
                n += 1
                question = follow_up(respuesta, n)
    send.origen = 'enrutador-api'
    return send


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
