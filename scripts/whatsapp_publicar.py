"""Canales de WhatsApp: la misma selección, historial y protección contra repetidos que Telegram, con otro envío.

Los canales salen de data/communities.json (plataforma «whatsapp»: `origen` es el grupo de Telegram del que copian la
selección, `canal` el nombre exacto en WhatsApp y `maximo` los mensajes por día). Corre en el PC.

  python scripts/whatsapp_publicar.py                    # vista previa de todos, no envía nada
  python scripts/whatsapp_publicar.py --enviar           # publica
  python scripts/whatsapp_publicar.py --solo todos       # solo los canales con ese origen (se puede repetir)

Para detenerlo: crear el fichero PARAR en %LOCALAPPDATA%\\web-escritor\\whatsapp.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canales_comunidad  # noqa: E402
import reading_telegram as tg  # noqa: E402
import reading_telegram_worker as worker  # noqa: E402
import whatsapp_formato  # noqa: E402
import whatsapp_web  # noqa: E402

RAIZ = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'web-escritor' / 'whatsapp'
AQUI = Path(__file__).resolve().parents[1]
SESION = 'WHATSAPP_SESION'  # run() exige un «token» por canal; aquí la credencial es la sesión del Edge


def canales_whatsapp(comunidades: dict, solo=()) -> list[dict]:
    return [g for g in comunidades.get('groups', [])
            if g.get('platform') == 'whatsapp' and g.get('origen') and g.get('status') == 'active'
            and (not solo or g['origen'] in solo)]


def comunidades_actuales() -> dict:
    """Las de main (lo publicado); los canales de WhatsApp, del código en curso si main aún no los tiene."""
    datos = worker.main_json('communities.json')
    if not canales_whatsapp(datos):
        local = json.loads((AQUI / 'data' / 'communities.json').read_text(encoding='utf-8'))
        datos['groups'] += canales_whatsapp(local)
    return datos


def destinos(canales: list[dict]) -> list[dict]:
    return [{'chat_id': c['id'], 'token_env': SESION, 'group': c['origen']} for c in canales]


def catalogo_de_libros(canales, comunidades, hoy) -> dict:
    """El resumen del día, con la verificación de ediciones del publicador de Telegram (vista previa: no envía)."""
    grupos = {g['id']: g for g in comunidades['groups'] if g.get('platform') != 'whatsapp'}
    carpeta = Path(tempfile.gettempdir()) / 'web-escritor-whatsapp'  # el lector del catálogo solo admite repo o temporales
    config = {'enabled': True, 'channels': destinos(canales)}
    worker.atomic_json(carpeta / 'channels.json', config)
    informe = worker.cycle(carpeta, live=False)
    if informe['status'] == 'waiting':
        return {}
    return tg.from_reading_catalogue(
        carpeta / 'catalogue.json', carpeta / 'channels.json', grupos, cover_root=carpeta / 'covers',
        rutas=worker.main_json('reading-amazon-rutas.json'), today=hoy, comunidades={**comunidades, 'anuncios': []},
        veredictos=worker.main_json('reading-classification-verdicts.json'),
        opiniones=worker.main_json('reading-classification-gpt.json'))


def seleccion_de_formatos(canales, hoy, historial: Path) -> dict:
    """Kindle y audiolibros, comprobados en su ficha como los de Telegram. Se guarda la del día: un reintento no vuelve
    a abrir las fichas de Amazon."""
    import telegram_kindle
    guardada = RAIZ / f'seleccion-{hoy.isoformat()}.json'
    if guardada.is_file():
        texto = guardada.read_text(encoding='utf-8')
    else:
        enviados = json.loads(historial.read_text(encoding='utf-8')) if historial.is_file() else {}
        libros, audios = [], []
        origenes = {c['origen'] for c in canales}
        if 'kindle' in origenes:
            libros, _ = telegram_kindle.seleccionar(enviados)
        if 'audiolibros' in origenes:
            audios, _ = telegram_kindle.seleccionar_audio(enviados, telegram_kindle.candidatos_audio(hoy), hoy)
        texto = json.dumps({'fecha': hoy.isoformat(), 'prueba': telegram_kindle.prueba_kindle(),
                            'libros': libros, 'audiolibros': audios}, ensure_ascii=False)
        if libros or audios:
            guardada.write_text(texto, encoding='utf-8')
    tag = whatsapp_formato.TAG
    return {'books': [], 'kindle': canales_comunidad.leer_kindle(texto, hoy, tag),
            'audiolibros': canales_comunidad.leer_audiolibros(texto, hoy, tag), 'anuncios': [],
            'channels': tg.resolve_groups(destinos(canales), {g: {'formato': g} for g in canales_comunidad.FORMATOS})}


def recortar(catalogo: dict, canales: list[dict]) -> None:
    """En WhatsApp se publica menos que en Telegram: `maximo` por canal y día."""
    for c in canales:
        clave = {'kindle': 'kindle', 'audiolibros': 'audiolibros'}.get(c['origen'])
        if clave and catalogo.get(clave) and c.get('maximo'):
            catalogo[clave] = catalogo[clave][:c['maximo']]


def emisor(sesion, nombres: dict, enviados: list):
    def enviar(_token, chat_id, texto, foto=None, **_extra):
        portada = None
        try:
            if foto:
                try:
                    portada = whatsapp_web.descargar(foto)
                except Exception as exc:  # sin portada sale el texto, con la vista previa del enlace
                    print(f'portada no disponible: {type(exc).__name__}')
            if enviados:
                time.sleep(random.uniform(45, 150))  # nadie publica dos mensajes en el mismo segundo
            mensaje = whatsapp_formato.a_whatsapp(whatsapp_formato.resumen_corto(texto))
            estado = sesion.publicar(nombres[chat_id], mensaje, portada)
            enviados.append(chat_id)
            return estado, None
        except Exception as exc:  # antes de enviar: se reintenta en la siguiente pasada
            print(f'sin enviar ({nombres[chat_id]}): {type(exc).__name__}: {str(exc)[:200]}')
            return f'retry:{int(time.time()) + 1800}', None
        finally:
            if portada:
                portada.unlink(missing_ok=True)
    return enviar


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--enviar', action='store_true')
    parser.add_argument('--solo', action='append', default=[])
    args = parser.parse_args(argv)
    ahora = datetime.now(ZoneInfo('Europe/Madrid'))
    hoy = ahora.date()
    print(f'[{ahora:%Y-%m-%d %H:%M}] inicio {" ".join(args.solo) or "todos"}', flush=True)
    RAIZ.mkdir(parents=True, exist_ok=True)
    if (RAIZ / 'PARAR').exists():
        print('detenido por el fichero PARAR')
        return 0
    comunidades = comunidades_actuales()
    canales = canales_whatsapp(comunidades, args.solo)
    nombres = {c['id']: c['canal'] for c in canales}
    catalogos = []
    libros = [c for c in canales if c['origen'] not in canales_comunidad.FORMATOS]
    formatos = [c for c in canales if c['origen'] in canales_comunidad.FORMATOS]
    fallo = False
    for grupo, construir in ((libros, lambda g: catalogo_de_libros(g, comunidades, hoy)),
                             (formatos, lambda g: seleccion_de_formatos(g, hoy, RAIZ / 'enviados.json'))):
        if not grupo:
            continue
        try:  # un fallo en los resúmenes no deja sin ebooks, y al revés
            catalogo = construir(grupo)
            if catalogo:
                recortar(catalogo, grupo)
                catalogo['digests'] = tg.digest_candidate_keys(catalogo, hoy)
                catalogos.append(catalogo)
        except Exception as exc:
            print(f'ERROR al preparar {[c["origen"] for c in grupo]}: {type(exc).__name__}: {str(exc)[:200]}')
            fallo = True
    if not args.enviar:
        for catalogo in catalogos:
            for r in tg.run(catalogo, hoy, RAIZ / 'vista.db', live=False):
                print(f'\n===== {nombres[r["chat_id"]]} =====')
                print(whatsapp_formato.a_whatsapp(whatsapp_formato.resumen_corto(r['text'])))
        return 1 if fallo else 0
    os.environ[SESION] = 'edge'
    sesion, enviados = whatsapp_web.Canales(), []
    try:
        for catalogo in catalogos:
            for r in tg.run(catalogo, hoy, RAIZ / 'entregas.db', live=True, sender=emisor(sesion, nombres, enviados)):
                print(f'{nombres[r["chat_id"]]}: {r["status"]}')
                fallo = fallo or r['status'].startswith(('uncertain', 'retry', 'rejected'))
                if r['status'] == 'sent' and r['asin'].startswith(('kindle-', 'audio-')):
                    historial = RAIZ / 'enviados.json'
                    previos = json.loads(historial.read_text(encoding='utf-8')) if historial.is_file() else {}
                    clave = r['asin'].removeprefix('kindle-')
                    historial.write_text(json.dumps({**previos, clave: hoy.isoformat()}, indent=1), encoding='utf-8')
    finally:
        sesion.cerrar()
    return 1 if fallo else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    raise SystemExit(main())
