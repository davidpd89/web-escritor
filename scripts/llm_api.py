"""Chat por API compatible con OpenAI (Gemini, Groq) con la misma firma que el chat web de reading-texts.py.

`make_send(proveedor)` devuelve `send(pregunta, puerto, espera_min, follow_up)`: una conversación con varios turnos
donde, tras cada respuesta, `follow_up(respuesta, turno)` da el siguiente mensaje o None. El puerto no se usa (no hay
navegador). Claves: variable de entorno o `.env.local` del repositorio (worktree o checkout principal).

Ritmo: el que marca el servicio. Ante 429/503 se espera lo que diga Retry-After (o `retryDelay` del cuerpo de Gemini)
y se repite; sin cupos propios.
"""
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'ci'))
import proceso as proceso_ci  # noqa: E402  (git con plazo: al vencer cae el árbol entero)

ROOT = Path(__file__).resolve().parents[1]
PROVEEDORES = {
    'gemini': ('https://generativelanguage.googleapis.com/v1beta/openai/chat/completions', 'GEMINI_API_KEY', 'gemini-flash-latest'),
    'groq': ('https://api.groq.com/openai/v1/chat/completions', 'GROQ_API_KEY', 'openai/gpt-oss-120b'),
}
REINTENTOS = 6  # errores transitorios seguidos (429/5xx/red) antes de dar el lote por fallido


class SinCupo(RuntimeError):
    """El servicio pide esperar más de lo razonable dentro de un lote (cupo diario): el bucle duerme `segundos`."""

    def __init__(self, segundos, motivo):
        super().__init__(motivo)
        self.segundos = segundos


class ErrorConfiguracion(RuntimeError):
    """Clave inválida, sin permiso o modelo inexistente (401/403/404): ningún lote saldrá; el bucle debe parar.
    08/12: «llama-3.3-70b-versatile» ya no existía en Groq y el bucle reintentaba y apartaba lotes cada minuto."""


def checkout_principal(raiz=ROOT):
    """Carpeta del checkout principal, también desde un worktree fuera de .worktrees/ (C:/GIT/wt-textos-bucle).

    El 08/12 el bucle Gemini de wt-textos-bucle no encontraba la clave: ROOT.parents[1] era C:/ y no el repo.
    """
    try:
        comun = proceso_ci.run(['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=raiz,
                               capture_output=True, text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return Path(comun).parent if comun else None


def clave(nombre):
    if os.environ.get(nombre):
        return os.environ[nombre]
    principal = checkout_principal()
    for env in (ROOT / '.env.local', *([principal / '.env.local'] if principal else [])):
        if env.exists():
            for line in env.read_text(encoding='utf-8').splitlines():
                k, _, v = line.partition('=')
                if k.strip() == nombre:
                    return v.strip().strip('"').strip("'")
    raise RuntimeError(f'falta {nombre} (entorno o .env.local)')


def espera_de(exc, cuerpo):
    """Segundos que pide el servicio: Retry-After o retryDelay de Gemini («37s»)."""
    ra = exc.headers.get('Retry-After') if getattr(exc, 'headers', None) else None
    if ra and ra.strip().isdigit():
        return int(ra)
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', cuerpo or '')
    return math.ceil(float(m.group(1))) if m else None


def completar(proveedor, mensajes, modelo=None, plazo=300):
    url, nombre_clave, por_defecto = PROVEEDORES[proveedor]
    datos = json.dumps({'model': modelo or por_defecto, 'messages': mensajes}).encode()
    fallos = 0
    while True:
        req = urllib.request.Request(url, data=datos, headers={
            'Authorization': f'Bearer {clave(nombre_clave)}', 'Content-Type': 'application/json', 'User-Agent': 'reading-texts/1'})
        try:
            with urllib.request.urlopen(req, timeout=plazo) as r:
                cuerpo = json.load(r)
            return cuerpo['choices'][0]['message'].get('content') or ''
        except urllib.error.HTTPError as exc:
            texto = exc.read().decode('utf-8', 'replace')
            if exc.code in (401, 403, 404):
                raise ErrorConfiguracion(f'{proveedor} HTTP {exc.code}: {texto[:300]}') from exc
            if exc.code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f'{proveedor} HTTP {exc.code}: {texto[:300]}') from exc
            espera = espera_de(exc, texto)
            fallos += 1
            if espera and espera > 900:  # cupo diario: que el bucle duerma, no este lote
                raise SinCupo(espera, f'{proveedor} {exc.code}: espera {espera} s') from exc
            if fallos > REINTENTOS:
                raise RuntimeError(f'{proveedor} HTTP {exc.code} tras {REINTENTOS} reintentos: {texto[:200]}') from exc
            pausa = espera or min(300, 15 * 2 ** fallos)
            print(f'  {proveedor} HTTP {exc.code}: reintento {fallos} en {pausa:.0f} s', file=sys.stderr, flush=True)
            time.sleep(pausa)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            fallos += 1
            if fallos > REINTENTOS:
                raise
            time.sleep(min(300, 15 * 2 ** fallos))


def make_send(proveedor, modelo=None):
    if proveedor not in PROVEEDORES:
        raise ValueError(f'proveedor desconocido: {proveedor}')

    def send(question, _port, wait_min, follow_up):
        mensajes, message, n = [], question, 0
        while message:
            mensajes.append({'role': 'user', 'content': message})
            answer = completar(proveedor, mensajes, modelo, plazo=max(60, wait_min * 60))
            mensajes.append({'role': 'assistant', 'content': answer})
            n += 1
            if n == 1 and not answer:
                raise RuntimeError(f'respuesta vacía de {proveedor}')
            message = follow_up(answer, n)

    send.origen = f'{proveedor}-api:{modelo or PROVEEDORES[proveedor][2]}'
    return send
