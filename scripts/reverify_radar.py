#!/usr/bin/env python3
"""Reverifica las convocatorias del radar contra su fuente oficial.

Una convocatoria deja de mostrarse a los 30 días de su `verified_at` (STALE_DAYS). Nadie lo renovaba, y el 19/11/2026
el radar público quedó vacío con 25 convocatorias aún abiertas. Este script renueva `verified_at` SOLO de las fichas con
plazo futuro cuya página oficial sigue mostrando ese plazo. No toca ningún otro campo y no inventa nada: lo que la
fuente no confirma queda sin renovar y se informa (informe JSON) para que una persona lo revise antes de que caduque.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import ssl
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import radar_bdns  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data' / 'radar-opportunities.json'
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']
UA = 'Mozilla/5.0 (compatible; radar-reverificador; +https://github.com)'


def _texto(raw: str) -> str:
    raw = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', raw)
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', raw))).lower()


def fecha_en_texto(texto: str, plazo: str) -> bool:
    """True si el texto de la fuente menciona el día del plazo (en formatos habituales en español)."""
    y, m, d = map(int, plazo.split('-'))
    mes = MESES[m - 1]
    t = _texto(texto) if '<' in texto else texto.lower()
    literales = [f'{d:02d}/{m:02d}/{y}', f'{d}/{m}/{y}', f'{d:02d}-{m:02d}-{y}', f'{d}-{m}-{y}', f'{plazo}',
                 f'{d:02d}.{m:02d}.{y}', f'{d:02d}/{m:02d}/{y % 100:02d}']
    if any(x in t for x in literales):
        return True
    if _dia_mes(t, rf'(?<!\d)0?{d}\s*(?:de\s+)?{mes}\b', y):
        return True
    # «hasta las 00:00 (horas) del 31 de diciembre» cierra al acabar el día 30: el plazo guardado es el día anterior.
    sig = date(y, m, d) + timedelta(days=1)
    return _dia_mes(t, rf'\b(?:00:00|24:00|0:00)\s*(?:h\b|horas?\b|hrs?\b)?\.?\s*(?:del?\s+)?(?:d[ií]a\s+)?'
                       rf'0?{sig.day}\s*(?:de\s+)?{MESES[sig.month - 1]}\b', sig.year)


def _dia_mes(t: str, patron: str, anio: int) -> bool:
    """Día y mes sin año, o con el año del plazo. «31 de enero de 2026» no confirma el 31 de enero de 2027: es la
    edición del año pasado que sigue en la misma URL, y darla por buena publicaría una convocatoria caducada."""
    for m in re.finditer(patron + r'(?:\s*(?:de|del|,)?\s*(\d{4})\b)?', t):
        if m.group(m.re.groups) in (None, str(anio)):
            return True
    return False


# Páginas de comprobación antibots (Cloudflare, Sucuri, foros con recarga por JS): no son «la fuente sin plazo».
_ANTIBOT = re.compile(r'(?i)just a moment|cf-chl|checking your browser|attention required|sucuri|'
                      r'enable javascript|window\.location\.reload|ddos-guard')


def motivo_sin_plazo(texto: str, plazo: str) -> str:
    """Por qué la fuente no confirma el plazo, para que la revisión manual sepa qué mirar."""
    if _ANTIBOT.search(texto[:5000]) or len(_texto(texto) if '<' in texto else texto) < 300:
        return 'la fuente pide comprobación antibots o no tiene texto: revisar en el navegador'
    y, m, _d = map(int, plazo.split('-'))
    t = _texto(texto) if '<' in texto else texto.lower()
    if re.search(rf'\b{MESES[m - 1]}\s+(?:de\s+|del\s+)?{y}\b', t):
        return f'la fuente solo da el mes ({MESES[m - 1]} de {y}), no el día guardado'
    if str(y) not in t:
        return f'la fuente ya no menciona {y}: ¿página de otra edición?'
    return 'la fuente no muestra ya el plazo'


def texto_pdf(raw: bytes) -> str:
    """Texto de un PDF de bases. Sin pypdf (requirements-radar.txt) devuelve '' y la ficha queda sin confirmar."""
    try:
        import io
        from pypdf import PdfReader
    except ImportError:
        return ''
    try:
        return ' '.join((p.extract_text() or '') for p in PdfReader(io.BytesIO(raw)).pages[:30])
    except Exception:  # noqa: BLE001 - PDF roto o cifrado = sin texto, nunca «confirmada»
        return ''


def _abrir(url: str, timeout: int = 25) -> bytes:
    req = urllib.request.Request(url, headers={'User-Agent': UA})
    return urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()).read()


def descargar(url: str, timeout: int = 25) -> str:
    if num := radar_bdns.numero(url):  # su página se pinta con JavaScript: se lee la ficha y las bases por su API
        return radar_bdns.en_texto(num, lambda u: _abrir(u, timeout), texto_pdf)
    raw = _abrir(url, timeout)
    if raw[:5] == b'%PDF-':
        return texto_pdf(raw)
    return raw.decode('utf-8', 'ignore')


def reverificar(data: dict, hoy: date, fetch=descargar, edad_min: int = 10, pausa: float = 1.0) -> dict:
    """Actualiza `verified_at` in situ. Devuelve {confirmadas, sin_confirmar:[{id, motivo, plazo, verified_at}]}."""
    confirmadas, pendientes = [], []
    primera = True
    for item in data.get('items', []):
        plazo = item.get('deadline') or ''
        if plazo < hoy.isoformat() or not item.get('source_url'):
            continue
        verif = date.fromisoformat(item['verified_at'])
        if (hoy - verif).days < edad_min:
            continue
        if not primera and pausa:
            time.sleep(pausa)
        primera = False
        try:
            pagina = fetch(item['source_url'])
            ok = fecha_en_texto(pagina, plazo)
            motivo = motivo_sin_plazo(pagina, plazo) if not ok else ''
        except Exception as e:  # noqa: BLE001 - cualquier fallo de red es «sin confirmar», nunca «confirmada»
            ok, motivo = False, f'fuente inaccesible: {str(e)[:60]}'
        if ok:
            item['verified_at'] = hoy.isoformat()
            confirmadas.append(item['id'])
        else:
            pendientes.append({'id': item['id'], 'motivo': motivo, 'plazo': plazo, 'verified_at': item['verified_at']})
    return {'confirmadas': confirmadas, 'sin_confirmar': pendientes}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--data', default=str(DATA))
    ap.add_argument('--today', default=None)
    ap.add_argument('--edad-min', type=int, default=10)
    ap.add_argument('--informe', default=None, help='ruta del informe JSON')
    ap.add_argument('--aviso-dias', type=int, default=22, help='edad (días) desde la que «sin confirmar» es urgente')
    args = ap.parse_args()
    sys.path.insert(0, str(ROOT / 'scripts'))
    from site_clock import site_today
    hoy = date.fromisoformat(args.today) if args.today else site_today()
    path = Path(args.data)
    data = json.loads(path.read_text(encoding='utf-8'))
    informe = reverificar(data, hoy, edad_min=args.edad_min)
    if informe['confirmadas']:
        # Mismo formato que el resto de data/: se reescribe solo si algo cambió.
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    informe['urgentes'] = [p for p in informe['sin_confirmar']
                           if (hoy - date.fromisoformat(p['verified_at'])).days >= args.aviso_dias]
    if args.informe:
        Path(args.informe).write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"reverificadas={len(informe['confirmadas'])} sin_confirmar={len(informe['sin_confirmar'])} "
          f"urgentes={len(informe['urgentes'])}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
