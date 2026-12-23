#!/usr/bin/env python3
"""Política de crawlers de davidportodiaz.com y su evaluador RFC 9309 (D2, 23/12/2026).

David delegó la decisión (Cloudflare y robots.txt, «el mejor posicionamiento del mundo»). Decisión: abrir a todo
buscador y a todo agente de respuesta de IA, y también a los crawlers de entrenamiento con producto propio (el
conocimiento del autor y de su obra en las respuestas sin búsqueda, el grounding de Gemini, Alexa/Rufus y Meta AI).
Sin Disallow: la web no tiene rutas privadas que vetar.

Por qué un evaluador propio y no urllib.robotparser: Cloudflare antepone su «managed robots.txt» con grupos
`Disallow: /` para varios de estos bots, y nuestro robots.txt va detrás con `Allow: /` para el mismo user-agent.
RFC 9309 (2.2.1 y 2.2.2) obliga a juntar los grupos del mismo agente y, a igual longitud, gana Allow; Google y Bing
lo hacen así. robotparser se queda con el primer grupo y daría un bloqueo que los buscadores no aplican.

  python scripts/robots_politica.py               # comprueba el robots.txt del repo
  python scripts/robots_politica.py --produccion  # robots.txt servido + código HTTP por agente (red)
"""
from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORIGEN = 'https://davidportodiaz.com'

# Agente -> para qué sirve. Todos deben poder rastrear las rutas clave, con grupo explícito en robots.txt.
BUSCADORES = {
    'Googlebot': 'Google Search, AI Overviews y AI Mode',
    'Bingbot': 'Bing, Copilot y los buscadores que usan su índice (DuckDuckGo, Ecosia)',
    'Applebot': 'Siri, Spotlight y Safari',
    'DuckDuckBot': 'DuckDuckGo',
}
RESPUESTAS_IA = {
    'OAI-SearchBot': 'ChatGPT search',
    'ChatGPT-User': 'ChatGPT, visitas pedidas por el usuario',
    'PerplexityBot': 'Perplexity search',
    'Perplexity-User': 'Perplexity, visitas pedidas por el usuario',
    'Claude-SearchBot': 'Claude search',
    'Claude-User': 'Claude, visitas pedidas por el usuario',
    'Amzn-SearchBot': 'Alexa y búsquedas de Amazon (sin entrenamiento)',
    'Amzn-User': 'Alexa, visitas pedidas por el usuario',
    'DuckAssistBot': 'Respuestas de IA de DuckDuckGo',
    'meta-externalfetcher': 'Meta AI, visitas pedidas por el usuario',
    'MistralAI-User': 'Le Chat, visitas pedidas por el usuario',
}
ENTRENAMIENTO = {
    'GPTBot': 'OpenAI: conocimiento de modelo (respuestas sin búsqueda)',
    'ClaudeBot': 'Anthropic: conocimiento de modelo',
    'Google-Extended': 'Gemini y Vertex AI: entrenamiento y grounding (no afecta a Google Search)',
    'Applebot-Extended': 'Apple Intelligence: entrenamiento (Applebot no lo necesita para Siri/Spotlight)',
    'Amazonbot': 'Amazon: mejora de productos y modelos (Alexa, Rufus)',
    'meta-externalagent': 'Meta AI: entrenamiento e indexación',
}
PERMITIDOS = {**BUSCADORES, **RESPUESTAS_IA, **ENTRENAMIENTO}
# Lo que decimos en Content-Signal (convención de Cloudflare / contentsignals.org) para todos los grupos.
CONTENT_SIGNAL = {'search': 'yes', 'ai-input': 'yes', 'ai-train': 'yes'}
RUTAS_CLAVE = ['/', '/robots.txt', '/sitemap.xml', '/llms.txt', '/recomendaciones/', '/recomendaciones/libros/x/',
               '/recomendaciones/autores/', '/editoriales/', '/autor', '/cuaderno/', '/assets/css/x.css']


def grupos(texto: str) -> list[dict]:
    """Grupos RFC 9309: user-agents seguidos de reglas. Content-Signal y otras líneas se guardan aparte."""
    out: list[dict] = []
    actual = None
    for linea in str(texto or '').replace('\r\n', '\n').split('\n'):
        linea = linea.split('#', 1)[0].strip()
        if ':' not in linea:
            continue
        clave, valor = (x.strip() for x in linea.split(':', 1))
        clave = clave.lower()
        if clave == 'user-agent':
            if actual is None or actual['reglas'] or actual['senales']:
                actual = {'agentes': [], 'reglas': [], 'senales': []}
                out.append(actual)
            actual['agentes'].append(valor.lower())
        elif actual is None:
            continue
        elif clave in ('allow', 'disallow'):
            actual['reglas'].append((clave, valor))
        elif clave == 'content-signal':
            actual['senales'].append(valor)
    return out


def _patron(ruta: str) -> re.Pattern:
    fin = ruta.endswith('$')
    cuerpo = re.escape(ruta[:-1] if fin else ruta).replace(r'\*', '.*')
    return re.compile(cuerpo + ('$' if fin else ''))


def grupos_de(texto: str, agente: str) -> list[dict]:
    """Todos los grupos del agente (juntados, RFC 9309 2.2.1); si no hay ninguno, los de «*»."""
    todos = grupos(texto)
    propios = [g for g in todos if agente.lower() in g['agentes']]
    return propios or [g for g in todos if '*' in g['agentes']]


def permitido(texto: str, agente: str, ruta: str) -> bool:
    """Regla más larga que casa; a igual longitud gana Allow; sin reglas, permitido (RFC 9309 2.2.2)."""
    mejor = None
    for g in grupos_de(texto, agente):
        for tipo, valor in g['reglas']:
            if not valor or not _patron(valor).match(ruta):
                continue
            clave = (len(valor), tipo == 'allow')
            if mejor is None or clave > mejor:
                mejor = clave
    return mejor is None or mejor[1]


def senales(valor: str) -> dict:
    return dict(p.strip().split('=', 1) for p in valor.split(',') if '=' in p)


def fallos(texto: str, explicitos: bool = True) -> list[str]:
    """Incumplimientos de la política. explicitos=False para un robots.txt ajeno (p. ej. el servido completo)."""
    out = []
    for agente in PERMITIDOS:
        cerradas = [r for r in RUTAS_CLAVE if not permitido(texto, agente, r)]
        if cerradas:
            out.append(f'{agente} bloqueado en {", ".join(cerradas)} ({PERMITIDOS[agente]})')
        if explicitos and not any(agente.lower() in g['agentes'] for g in grupos(texto)):
            out.append(f'{agente} sin grupo explícito en robots.txt')
    if explicitos:
        for g in grupos(texto):
            if not any(senales(s) == CONTENT_SIGNAL for s in g['senales']):
                out.append(f'grupo {g["agentes"]} sin Content-Signal {CONTENT_SIGNAL}')
    return out


def _http(url: str, ua: str) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={'User-Agent': ua, 'Cache-Control': 'no-cache'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 (URL fija del sitio)
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''


def produccion() -> list[str]:
    """robots.txt servido (con el bloque de Cloudflare) evaluado como un buscador, y 403 por user-agent."""
    _, servido = _http(f'{ORIGEN}/robots.txt', 'Mozilla/5.0 (compatible; robots-politica/1.0)')
    out = [f'servido: {f}' for f in fallos(servido, explicitos=False)]
    if 'ai-train=no' in servido.replace(' ', ''):
        out.append('servido: Content-Signal con ai-train=no (managed robots.txt de Cloudflare activo)')
    for agente in PERMITIDOS:
        codigo, _ = _http(f'{ORIGEN}/', f'Mozilla/5.0 (compatible; {agente}/1.0)')
        if codigo != 200:
            out.append(f'HTTP {codigo} para {agente} en / (bloqueo de bots de Cloudflare)')
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--produccion', action='store_true')
    args = p.parse_args()
    lista = produccion() if args.produccion else fallos((ROOT / 'robots.txt').read_text(encoding='utf-8'))
    for f in lista:
        print(f'FALLO {f}')
    print(f'{len(PERMITIDOS)} agentes, {len(lista)} fallos')
    return 1 if lista else 0


if __name__ == '__main__':
    sys.exit(main())
