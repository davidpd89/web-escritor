"""Cliente del modelo gratuito de CI: Workers AI (API compatible con OpenAI).

GitHub Models se retiró el 30/07/2026 (responde 200 «OK» sin JSON). Cupo gratuito de Workers AI: 10.000 neuronas
al día; en el plan gratuito, al agotarse falla con error y no factura. Credenciales: CLOUDFLARE_ACCOUNT_ID y CLOUDFLARE_API_TOKEN
(permiso Workers AI), solo en el paso que consulta.
"""
import http.client
import json
import os
import re
import urllib.error
import urllib.request

MODELOS = ('@cf/openai/gpt-oss-120b', '@cf/meta/llama-3.3-70b-instruct-fp8-fast')   # el segundo, si el primero falla


class ModeloNoDisponible(RuntimeError):
    pass


def _pedir(mensajes, modelo, max_tokens=3000):
    cuenta, token = (os.environ.get(k, '').strip() for k in ('CLOUDFLARE_ACCOUNT_ID', 'CLOUDFLARE_API_TOKEN'))
    if not re.fullmatch(r'[0-9a-f]{32}', cuenta) or not token:
        raise ModeloNoDisponible('faltan CLOUDFLARE_ACCOUNT_ID o CLOUDFLARE_API_TOKEN')
    cuerpo = json.dumps({'model': modelo, 'messages': mensajes, 'temperature': 0.2, 'max_tokens': max_tokens}).encode()
    req = urllib.request.Request(f'https://api.cloudflare.com/client/v4/accounts/{cuenta}/ai/v1/chat/completions',
                                 data=cuerpo, method='POST',
                                 headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=180) as r:  # noqa: S310 - URL fija de Cloudflare
        crudo = r.read()
    try:
        texto = json.loads(crudo)['choices'][0]['message']['content']
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise ValueError(f'sin respuesta de chat ({type(e).__name__}): {crudo[:200]!r}') from e
    if not isinstance(texto, str) or not texto.strip():
        raise ValueError('respuesta vacía')
    return texto


def objeto_json(texto):
    """El objeto JSON de la respuesta, aunque venga entre vallas o con una frase delante."""
    ini, fin = texto.find('{'), texto.rfind('}')
    datos = json.loads(texto[ini:fin + 1]) if ini >= 0 and fin > ini else None
    if not isinstance(datos, dict):
        raise ValueError('la respuesta no contiene un objeto JSON')
    return datos


def preguntar(mensajes, validar=lambda t: t, modelos=MODELOS):
    """(modelo, validar(texto)) del primer modelo que responda algo válido; si ninguno lo hace, error explícito."""
    fallos = []
    for modelo in modelos:
        try:
            return modelo, validar(_pedir(mensajes, modelo))
        except urllib.error.HTTPError as e:
            fallos.append(f'{modelo}: HTTP {e.code} {e.read()[:200]!r}')
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
            fallos.append(f'{modelo}: {type(e).__name__}: {str(e)[:300]}')
        print(fallos[-1])
    raise ModeloNoDisponible('ningún modelo respondió: ' + ' | '.join(fallos))
