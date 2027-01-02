#!/usr/bin/env python3
"""Citas en Copilot: descarga los CSV de AI Performance de Bing Webmaster Tools y los guarda (29/12/2026).

Bing no documenta una API para este informe, así que se usa su botón de descarga en un Edge con perfil propio donde
David ya ha iniciado sesión. Una descarga trae tres meses: una semana perdida se recupera sola en la siguiente.

- Si la última semana cerrada ya está guardada, termina sin abrir el navegador.
- Sin sesión, avisa por ntfy (uno al día como mucho), deja la pestaña abierta y espera unos minutos; si nadie entra,
  la siguiente pasada lo vuelve a intentar.
- Las consultas con las que Copilot llega a la web se quedan en este equipo (`CONSULTAS`): el histórico es público y de
  ellas solo lleva cuántas hay.
- Al acabar cierra su pestaña, y el Edge entero si no queda en él trabajo de nadie.

  python scripts/bing_web.py [--rehacer]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import visibilidad as v  # noqa: E402

PUERTO = 9221
PERFIL = str(Path(os.environ.get('LOCALAPPDATA', '.')) / f'Edge-CDP-{PUERTO}')
CONSULTAS = Path(os.environ.get('LOCALAPPDATA', '.')) / 'web-escritor' / 'bing-consultas'
WEBMASTERS = 'https://www.bing.com/webmasters/'
URL = f'{WEBMASTERS}aiperformance?siteUrl=https://{v.ZONA}/'
CARGA_S = 60       # tope para que la página pinte sus botones
DESCARGA_S = 30    # tope por fichero
RENOVAR_S = 20     # paso por la página de acceso que no significa sesión caducada
LOGIN_S = 480      # lo que se espera a David tras avisarle
AVISO_H = 20
# Hosts que pueden quedar abiertos de un inicio de sesión: no son trabajo de nadie.
DE_PASO = ('www.bing.com', 'login.live.com', 'login.microsoftonline.com', 'account.live.com', 'accounts.google.com')


class SinSesion(RuntimeError):
    """Bing pide iniciar sesión: solo puede hacerlo David."""


def estado(url):
    """'sin sesion', 'dentro' o 'otra' según la dirección. Sin sesión, Bing lleva a /webmasters/about (visto 29/12)."""
    p = urllib.parse.urlsplit(url or '')
    if p.netloc in DE_PASO[1:] or (p.netloc == DE_PASO[0] and p.path.rstrip('/') == '/webmasters/about'):
        return 'sin sesion'
    return 'dentro' if p.netloc == DE_PASO[0] and p.path.startswith('/webmasters') else 'otra'


def sobra(url):
    """Pestaña que se puede cerrar: en blanco, de Bing o de un inicio de sesión."""
    return not (url or '').startswith('http') or urllib.parse.urlsplit(url).netloc in DE_PASO


# --- navegador ---------------------------------------------------------------------------------------------------

def _http(ruta, metodo='GET'):
    req = urllib.request.Request(f'http://127.0.0.1:{PUERTO}{ruta}', method=metodo)
    with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310  # skipcq: BAN-B310 - puerto local
        return json.load(r)


def _paginas():
    return [t for t in _http('/json/list') if t['type'] == 'page']


class Pestana:
    def __init__(self):
        import websocket  # solo en el equipo
        ficha = next((t for t in _paginas() if t['url'].startswith(WEBMASTERS)), None) \
            or _http('/json/new?about:blank', 'PUT')
        self.id, self.n = ficha['id'], 0
        self.ws = websocket.create_connection(ficha['webSocketDebuggerUrl'], timeout=30, suppress_origin=True)

    def cmd(self, metodo, **p):
        self.n += 1
        self.ws.send(json.dumps({'id': self.n, 'method': metodo, 'params': p}))
        while True:
            r = json.loads(self.ws.recv())
            if r.get('id') == self.n:
                if 'error' in r:
                    raise v.SinDatos(f'Edge rechazó {metodo}')
                return r['result']

    def js(self, expresion):
        return self.cmd('Runtime.evaluate', expression=expresion, returnByValue=True)['result'].get('value')

    def ir(self, url):
        self.cmd('Page.navigate', url=url)

    def pulsar(self, texto):
        return self.js("(()=>{const e=[...document.querySelectorAll('button,[role=tab],[role=radio]')].find(e=>"
                       f"e.ariaLabel==={json.dumps(texto)}||e.innerText.trim()==={json.dumps(texto)});"
                       "if(!e||e.disabled)return false;e.click();return true})()")

    def ventana(self, como):
        self.cmd('Browser.setWindowBounds', windowId=self.cmd('Browser.getWindowForTarget')['windowId'],
                 bounds={'windowState': como})

    def al_frente(self):
        self.ventana('normal')
        self.cmd('Page.bringToFront')
        return True

    def cerrar(self, abierto_por_mi):
        """Cierra la pestaña; y el Edge si lo abrió esta pasada o solo quedan pestañas de paso."""
        if abierto_por_mi or all(sobra(t['url']) for t in _paginas()):
            self.cmd('Browser.close')
        else:
            self.cmd('Page.close')


def _hasta(condicion, tope, dormir=time.sleep, cada=1.0):
    """Primer valor verdadero de `condicion` antes de `tope` segundos, o None."""
    for _ in range(max(1, int(tope / cada))):
        valor = condicion()
        if valor:
            return valor
        dormir(cada)
    return None


def descargar(p, carpeta, dormir=time.sleep):
    """Textos de los CSV (por día, por página, por consulta). SinSesion si Bing pide entrar; SinDatos si la página ha cambiado."""
    p.cmd('Browser.setDownloadBehavior', behavior='allow', downloadPath=str(carpeta))
    p.ir(URL)
    textos, vistos = [], set()

    def fichero():
        nuevos = {f for f in carpeta.glob('*.csv') if f.stat().st_size} - vistos
        return nuevos.pop() if nuevos else None

    def pulsar(texto):
        # Renovar una sesión viva pasa un instante por la página de acceso: solo cuenta si se queda en ella.
        if not _hasta(lambda: estado(p.js('location.href')) != 'sin sesion', RENOVAR_S, dormir):
            raise SinSesion
        return p.pulsar(texto)

    # «Download» baja el gráfico por día; «Download all», la lista elegida.
    for pasos in (('Download',), ('Pages', 'Download all'), ('Grounding Queries', 'Download all')):
        for paso in pasos:
            if not _hasta(lambda t=paso: pulsar(t), CARGA_S, dormir):
                raise v.SinDatos(f'AI Performance no muestra «{paso}»: Bing ha cambiado la página o no ha cargado')
            dormir(3)
        ruta = _hasta(fichero, DESCARGA_S, dormir)
        if not ruta:
            raise v.SinDatos(f'Bing no entregó el CSV de «{pasos[-1]}»')
        vistos.add(ruta)
        textos.append(ruta.read_text(encoding='utf-8-sig'))
    return textos


def guardar_consultas(textos, hoy):
    """Copia local del CSV por consulta, uno por descarga."""
    for texto in textos:
        if 'consultas' in v.leer_csv_bing(texto):
            CONSULTAS.mkdir(parents=True, exist_ok=True)
            (CONSULTAS / f'{hoy.isoformat()}.csv').write_text(texto, encoding='utf-8')


def _avisar():
    from meta_web import avisar_login
    return avisar_login(PUERTO, horas=AVISO_H, nombre='Bing Webmaster', titulo='Bing Webmaster sin sesión',
                        texto=f'Entra en la pestaña de Bing que ha quedado abierta en el Edge {PUERTO}. '
                              'Las citas de Copilot se descargan solas después.')


def obtener(p, carpeta, avisar=_avisar, dormir=time.sleep):
    try:
        return descargar(p, carpeta, dormir)
    except SinSesion:
        if avisar() and p.al_frente() and _hasta(lambda: estado(p.js('location.href')) == 'dentro', LOGIN_S, dormir, 5.0):
            return descargar(p, carpeta, dormir)
        raise


def _bajar():
    from resenas_lectores import abrir_edge
    mio = abrir_edge(PUERTO, PERFIL, 'about:blank')
    p = Pestana()
    if mio:
        p.ventana('minimized')  # no tapa lo que esté haciendo David
    conservar = False
    try:
        with tempfile.TemporaryDirectory(prefix='bing-') as tmp:
            return obtener(p, Path(tmp))
    except SinSesion:
        conservar = True  # la pestaña se queda para que David entre
        raise
    finally:
        if not conservar:
            p.cerrar(mio)


# --- orden -------------------------------------------------------------------------------------------------------

def main(argv=None, bajar=_bajar, hoy=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--rehacer', action='store_true', help='descarga aunque la última semana ya esté guardada')
    args = ap.parse_args(argv)
    hoy = hoy or dt.datetime.now(dt.timezone.utc).date()
    esperada = v.semanas_cerradas(hoy, 1, v.RETRASO['copilot'])[0][0].isoformat()
    if not args.rehacer and v._get(v.leer_historico(), 'semanas', esperada, 'copilot'):
        print('copilot: al día')
        return 0
    try:
        textos = bajar()
        nuevo = v.importar_bing(textos, hoy)
        guardar_consultas(textos, hoy)
        if esperada not in nuevo['semanas']:
            raise v.SinDatos(f'Bing aún no ha publicado entera la semana {esperada}')
    except SinSesion:
        print('::warning::copilot: Bing pide iniciar sesión')
        return 1
    except (v.SinDatos, OSError, RuntimeError) as e:
        print(f'::warning::copilot: {type(e).__name__}: {e}')
        return 1
    v.guardar(nuevo)
    print(f'copilot: {len(nuevo["semanas"])} semanas guardadas, la última {esperada}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
