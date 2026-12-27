#!/usr/bin/env python3
"""Da de alta en el radar las candidatas del descubridor que su página oficial confirma.

Hasta el 10/12/2026 el descubridor (radar_discovery.py) dejaba ~175 candidatas por semana en un issue y nadie las
pasaba a ficha: el radar tenía 165 fichas pero solo 10 abiertas. Este script cierra ese hueco sin inventar nada:

- Solo entran candidatas con URL oficial (no agregador), plazo conocido, sin cuota declarada, sin requisitos de
  residencia/edad, sin señales de vanity ni de cesión de derechos (las «banderas» de radar_discovery.tier).
- La página oficial (HTML o PDF de bases) tiene que mostrar el día del plazo (la misma prueba que reverify_radar) y la
  mayoría de las palabras del título. Si no, la candidata se queda fuera y se informa el motivo.
- Los campos salen de la candidata (Convoca, CC BY 4.0; BDNS; BOE) y de lo que la página confirma. La cuota solo es 0
  si la fuente la declara gratuita y las bases no piden pago; si no consta, queda en null («no consta»).
- eligibility, prize y submission_mode salen de Convoca cuando los da; si no, quedan vacíos: no se deducen.

Las fichas entran publicadas con verified_at = hoy; a partir de ahí las mantiene reverify_radar.py (renueva o deja
caducar a los 30 días). Lo que no se confirma queda en el informe para revisión.

Uso: python scripts/radar_promote.py [--candidatas] [--informe] [--today AAAA-MM-DD]
Con --candidatas lee radar-candidates.json del directorio actual; sin él ejecuta el descubridor (red).
--informe escribe radar-promote.json en el directorio actual. Ninguna ruta llega por argumentos (Sonar S8707).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import radar_discovery as disc  # noqa: E402
import reverify_radar as rv  # noqa: E402

DATA = ROOT / 'data' / 'radar-opportunities.json'
# Banderas de radar_discovery.tier que impiden el alta automática. «gratuidad sin acreditar» no: la cuota queda null.
BLOQUEAN = ('solo agregador', 'plazo en las bases', 'cuota de inscripción', 'posible vanity', 'cesión de derechos')
# «requisitos de residencia/edad» no bloquea: es el «restricted» de Convoca (28 de 142 descartes el 10/12, sobre
# todo certámenes municipales). Entra con «Quién puede participar» sacado de la página, o con un aviso genérico.
RESTRINGIDA = 'requisitos de residencia/edad'
REQUISITO = re.compile(
    r'(?:empadronad[oa]s?|residentes?\s+en|residir\s+en|vecin[oa]s?\s+de|nacid[oa]s?\s+en|naturales\s+de|'
    r'mayores\s+de\s+(?:edad|\d{1,2}\s+años)|menores\s+de\s+\d{1,2}\s+años|entre\s+\d{1,2}\s+y\s+\d{1,2}\s+años|'
    r'de\s+\d{1,2}\s+a\s+\d{1,2}\s+años|alumn[oa]s?\s+(?:de|matriculad)|estudiantes\s+de)', re.I)
ELEGIBILIDAD_GENERICA = ('Con requisitos de participación (edad, residencia o vinculación con el convocante): '
                         'consulta las bases antes de enviar.')
ELEGIBILIDAD_MAX = 220
ARRANQUE = re.compile(r'\b(?:Podr[áa]n?|Pueden?|Abiert[oa]|Dirigid[oa]|Destinad[oa]|El concurso|El certamen|'
                      r'La convocatoria|Los participantes|Las personas|Requisitos:)')
# Géneros del descubridor -> etiqueta pública (la que ya usan las fichas hechas a mano).
GENEROS = {'cuento': 'cuento', 'relato': 'relato', 'microrrelato': 'microrrelato', 'poesia': 'poesía',
           'novela': 'novela', 'ensayo': 'ensayo', 'teatro': 'teatro', 'comic': 'cómic', 'periodismo': 'periodismo',
           'no_ficcion': 'no ficción', 'traduccion': 'traducción', 'infantil': 'literatura infantil y juvenil'}
# Pago en las bases: importe junto a «cuota/derechos/tasa de inscripción/participación/lectura».
_IMPORTE = r'[1-9]\d*(?:[.,]\d+)?\s*(?:€|euros?\b|eur\b|usd\b|us\$|\$)'
PAGO = re.compile(r'(?:(?:cuota|derechos?|tasa|precio|coste)\s+de\s+(?:inscripci[oó]n|participaci[oó]n|lectura)'
                  r'|inscripci[oó]n\s*(?::|con un coste de)'
                  r'|(?:abono|transferencia|ingreso|pago)\s+de)[^.]{0,80}?' + _IMPORTE, re.I)
# Convocatoria anulada o suspendida que sigue publicada con su plazo: fuera.
ANULADA = re.compile(r'quedan? sin efecto|(?:se|ha sido|han sido|queda|quedan)\s+(?:cancelad|suspendid|anulad)[oa]s?\b'
                     r'|convocatoria\s+(?:cancelada|suspendida|anulada)\b|se\s+(?:cancela|suspende|anula)\b', re.I)
TITULO_MIN = 0.6  # fracción de palabras significativas del título que deben aparecer en la página oficial
DIAS_MIN = 7


def _norm(texto: str) -> str:
    texto = unicodedata.normalize('NFKD', texto.lower())
    return ''.join(c for c in texto if not unicodedata.combining(c))


def bloqueada(cand: dict) -> str:
    for flag in cand.get('flags') or []:
        for b in BLOQUEAN:
            if flag.startswith(b):
                return flag
    return ''


# Género que nombra el título («Concurso de Relatos Breves»), cuando la fuente no lo clasifica.
GENERO_EN_TEXTO = (('microrrelato', r'micro-?r?relat|microcuent'), ('poesía', r'poesia|poemas?|haiku|versos'),
                   ('novela', r'novelas?'), ('teatro', r'teatro|microteatro|dramaturg'), ('ensayo', r'ensayos?'),
                   ('cuento', r'cuentos?'), ('relato', r'relatos?|narrativa|narracion'), ('traducción', r'traduccion'),
                   ('cómic', r'comics?|historieta'), ('periodismo', r'periodis'))
CITAS_MIN = 3  # en unas bases, el género de verdad se repite; una mención suelta no basta


def generos_del_texto(texto: str, minimo: int = 1) -> list[str]:
    """Géneros nombrados al menos `minimo` veces. Un «concurso de microrrelatos» no es además de relatos."""
    t = _norm(texto)
    out = [g for g, patron in GENERO_EN_TEXTO if len(re.findall(rf'\b(?:{patron})', t)) >= minimo]
    return out[:3]


def generos(cand: dict) -> list[str]:
    micro = 'microrrelat' in _norm(cand.get('title', ''))
    out = []
    for g in cand.get('genres') or []:
        etiqueta = GENEROS.get(g)
        # Convoca agrupa el microrrelato en «cuento»: si el título lo pide, se etiqueta como las fichas a mano.
        if micro and etiqueta == 'cuento':
            etiqueta = 'microrrelato'
        if etiqueta and etiqueta not in out:
            out.append(etiqueta)
    return out or generos_del_texto(cand.get('title', ''))


def tipo(cand: dict) -> str:
    titulo = _norm(cand['title'])
    if cand.get('origin') == 'bdns' and re.search(r'\b(ayuda|subvenci|beca)', titulo):
        return 'ayuda'
    if 'revista' in titulo and not re.search(r'\b(concurso|premio|certamen)', titulo):
        return 'manuscritos'
    return 'premio' if re.match(r'^(?:[\w.ºª]+\s+)?premios?\b', titulo) else 'concurso'


def slug(texto: str, anio: str, usados: set[str]) -> str:
    base = re.sub(r'[^a-z0-9]+', '-', _norm(texto)).strip('-')
    # Fuera palabras vacías, ordinales («4.º» deja una «o»), números romanos y años: el año va al final.
    palabras = [w for w in base.split('-') if len(w) > 2 and w not in disc.STOP and not w.isdigit()
                and not disc.ROMAN.match(w)]
    raiz = '-'.join(palabras[:6])[:60].rstrip('-') or 'convocatoria'
    cand = f'{raiz}-{anio}'
    n = 2
    while cand in usados:
        cand = f'{raiz}-{anio}-{n}'
        n += 1
    usados.add(cand)
    return cand


def titulo_confirmado(titulo: str, texto: str) -> bool:
    palabras = disc.tokens(titulo)
    if not palabras:
        return False
    t = _norm(texto)
    presentes = sum(1 for w in palabras if re.search(rf'\b{re.escape(w)}(?:e?s)?\b', t))
    return presentes / len(palabras) >= TITULO_MIN


def fecha_es(plazo: str) -> str:
    y, m, d = map(int, plazo.split('-'))
    return f'{d} de {rv.MESES[m - 1]} de {y}'


_ROL_OTRO = re.compile(r'fallo|entrega\s+de\s+(?:los\s+)?premios|acto\s+de\s+entrega|ceremonia|resoluci[oó]n'
                       r'|se\s+(?:dar[áa]\s+a\s+conocer|publicar[áa]|comunicar[áa])|jurado')
_ROL_PLAZO = re.compile(r'plazo|presentaci[oó]n|admisi[oó]n|recepci[oó]n|env[ií]o|inscripci[oó]n|hasta|finaliza'
                        r'|termina|concluye|cierre|cierra')


def _ultima(patron: re.Pattern, frase: str) -> int:
    return max((m.start() for m in patron.finditer(frase)), default=-1)


def plazo_es_de_otra_cosa(texto: str, plazo: str) -> bool:
    """True si en cada mención del día del plazo la palabra clave más cercana por delante (en su frase) es «fallo»,
    «entrega de premios», «jurado»… y no «plazo/presentación/hasta»: el descubridor tomó como cierre la fecha del
    fallo o de la ceremonia. Sin ninguna de las dos, la mención cuenta como plazo (no se descarta por dudar)."""
    _, m, d = map(int, plazo.split('-'))
    menciones = list(re.finditer(rf'(?<!\d)0?{d}\s*(?:de\s+)?{rv.MESES[m - 1]}\b', texto))
    if not menciones:
        return False
    for mt in menciones:
        frase = re.split(r'[.;]\s', texto[max(0, mt.start() - 160):mt.start()])[-1]
        if _ultima(_ROL_OTRO, frase) <= _ultima(_ROL_PLAZO, frase):
            return False
    return True


def requisitos(pagina: str) -> str:
    """Primera frase de la página que fija quién puede participar (edad, residencia, centro); '' si no hay."""
    if '<' in pagina:
        pagina = re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', pagina)
        pagina = rv.html.unescape(re.sub(r'<[^>]+>', ' ', pagina))
    plano = re.sub(r'\s+', ' ', pagina).strip()
    m = REQUISITO.search(plano)
    if not m:
        return ''
    punto = plano.rfind('. ', 0, m.start())
    inicio = max(punto + 2 if punto >= 0 else 0, m.start() - 120)
    # Sin punto, la ventana arrastra el título del apartado («REQUISITOS DEL PARTICIPANTE Podrán…»):
    # se empieza en el último arranque de frase de requisitos, si lo hay.
    arranques = list(ARRANQUE.finditer(plano, inicio, m.start()))
    if arranques:
        inicio = arranques[-1].start()
    fin = plano.find('. ', m.end())
    fin = len(plano) if fin < 0 else fin + 1
    frase = re.sub(r'^(?:\d{1,2}|[a-z])\s*[-.)º]\s*', '', plano[inicio:fin].strip(' ,;:-'))
    if len(frase) > ELEGIBILIDAD_MAX:
        corte = frase.rfind(' ', 0, ELEGIBILIDAD_MAX - 1)
        frase = frase[:corte if corte > 0 else ELEGIBILIDAD_MAX - 1].rstrip(' ,;:') + '…'
    # Unas bases en PDF parten las frases («N participar en el concurso todos…»): si no arranca como un requisito, no se copia.
    return frase[:1].upper() + frase[1:] if ARRANQUE.match(frase[:1].upper() + frase[1:]) or REQUISITO.match(frase) else ''


CAMPOS_FUENTE = ('prize', 'eligibility', 'submission_mode')


def completar(data: dict, payload: dict, hoy: date) -> int:
    """Rellena premio, requisitos y envío que falten en las fichas abiertas con lo que Convoca da de la misma edición
    (mismo premio y mismo cierre). Nunca cambia un dato ya escrito."""
    indice = [(disc.tokens(i.get('title', '')), (i.get('source_url') or '').rstrip('/'), i.get('deadline') or '', i)
              for i in data.get('items', []) if (i.get('deadline') or '') >= hoy.isoformat()]
    n = 0
    for item in payload.get('contests') or []:
        urls = [item.get('source_url'), (item.get('bases_reading') or {}).get('document_url')]
        mismas = [e for e in indice if e[2] == item.get('deadline')]
        entrada = disc.match_known(item.get('title') or '', [u for u in urls if u and not disc.is_aggregator(u)], mismas)
        if not entrada:
            continue
        nuevos = {k: v for k, v in disc.datos_convoca(item).items() if not entrada[3].get(k)}
        entrada[3].update(nuevos)
        n += bool(nuevos)
    return n


def comprobar(cand: dict, hoy: date, fetch) -> tuple[dict | None, str]:
    """(ficha, '') si la página oficial la confirma; (None, motivo) si no."""
    motivo = bloqueada(cand)
    if motivo:
        return None, f'bandera: {motivo}'
    if not cand.get('official_url') or disc.is_aggregator(cand['official_url']):
        return None, 'sin URL oficial'
    if not cand.get('deadline'):
        return None, 'sin plazo'
    if (date.fromisoformat(cand['deadline']) - hoy).days < DIAS_MIN:
        return None, 'cierra en menos de una semana'
    if cand['official_url'].startswith('http://'):  # casi todas responden también por HTTPS: si no, la descarga falla
        cand = {**cand, 'official_url': 'https://' + cand['official_url'][len('http://'):]}
    if not cand['official_url'].startswith('https://'):
        return None, 'la URL oficial no es HTTPS'
    try:
        pagina = fetch(cand['official_url'])
    except Exception as e:  # noqa: BLE001 - cualquier fallo de red deja la candidata fuera, nunca dentro
        return None, f'fuente inaccesible: {str(e)[:60]}'
    texto = rv._texto(pagina) if '<' in pagina else pagina.lower()
    gen = generos(cand) or generos_del_texto(texto, CITAS_MIN)
    if not gen:
        return None, 'sin género literario reconocible'
    if not rv.fecha_en_texto(pagina, cand['deadline']):
        return None, rv.motivo_sin_plazo(pagina, cand['deadline'])
    # «Hasta el 31 de enero» sin año confirma el día, pero no la edición: sin el año del plazo en ninguna parte de
    # la página puede ser la convocatoria anterior. Mejor fuera (la reverificación la recogerá cuando se actualice).
    if cand['deadline'][:4] not in texto:
        return None, f'la página no menciona {cand["deadline"][:4]}: ¿edición anterior?'
    if plazo_es_de_otra_cosa(texto, cand['deadline']):
        return None, 'la fecha del plazo es la del fallo o la entrega de premios'
    if not titulo_confirmado(cand['title'], texto):
        return None, 'la página oficial no nombra la convocatoria'
    if ANULADA.search(texto):
        return None, 'la página habla de convocatoria anulada o suspendida'
    if PAGO.search(texto):
        return None, 'las bases piden cuota'
    fee = 0 if cand.get('fee') == 'gratis' else None
    fuente = {'convoca': 'Convoca (convocaliteraria.com, CC BY 4.0)', 'bdns': 'la BDNS', 'boe': 'el BOE'}.get(
        cand.get('origin'), 'una fuente abierta')
    ficha = {
        'title': cand['title'].strip(),
        'type': tipo(cand),
        'organizer': (cand.get('organizer') or '').strip(),
        'deadline': cand['deadline'],
        'genres': gen,
        'fee_eur': fee,
        'source_url': cand['official_url'],
        'verified_at': hoy.isoformat(),
        'editorial_note': (f'Alta automática: la página oficial mostraba el plazo ({fecha_es(cand["deadline"])}) '
                           f'el {fecha_es(hoy.isoformat())}. Descubierta en {fuente}. Lee las bases completas '
                           'antes de enviar: requisitos, extensión y forma de envío.'),
        'published': True,
    }
    if not ficha['organizer']:
        return None, 'sin organizador'
    if any(f.startswith(RESTRINGIDA) for f in cand.get('flags', [])) or cand.get('restricted'):
        ficha['eligibility'] = cand.get('eligibility') or requisitos(pagina) or ELEGIBILIDAD_GENERICA
    for campo in CAMPOS_FUENTE:
        if cand.get(campo):
            ficha.setdefault(campo, cand[campo])
    return ficha, ''


def comprobar_seguro(cand: dict, hoy: date, fetch) -> tuple[dict | None, str]:
    """comprobar() sin que una candidata mal formada (plazo '31/01/2027', título None…) tumbe la ejecución."""
    try:
        return comprobar(cand, hoy, fetch)
    except Exception as e:  # noqa: BLE001 - la candidata defectuosa queda fuera y las demás siguen
        return None, f'error interno: {type(e).__name__}'


def promover(data: dict, candidatas: list[dict], hoy: date, fetch=rv.descargar, hilos: int = 6) -> dict:
    """Añade a data['items'] las fichas confirmadas. Devuelve el informe {altas, descartes}."""
    usados = {i['id'] for i in [*data.get('items', []), *data.get('watchlist', [])]}
    indice = disc.known_index(data)
    pendientes = []
    for cand in candidatas:
        if not isinstance(cand.get('title'), str) or not cand['title'].strip():
            continue  # candidata mal formada: ni se compara con lo conocido
        # El descubridor ya filtra lo conocido; se repite por si las candidatas vienen de otra ejecución.
        entrada = disc.match_known(cand['title'], [cand.get('official_url', ''), cand.get('discovery_url', '')], indice)
        if entrada and not disc.new_edition_of(entrada, cand, hoy.isoformat()):
            continue
        pendientes.append(cand)
    with ThreadPoolExecutor(max(1, hilos)) as ex:
        resultados = list(ex.map(lambda c: comprobar_seguro(c, hoy, fetch), pendientes))
    altas, descartes = [], []
    for cand, (ficha, motivo) in zip(pendientes, resultados):
        if not ficha:
            descartes.append({'title': cand.get('title'), 'url': cand.get('official_url') or cand.get('discovery_url'),
                              'motivo': motivo})
            continue
        # Dos candidatas de la misma ejecución que resultan el mismo premio: entra la primera.
        if disc.already_known(ficha['title'], [ficha['source_url']], indice):
            continue
        ficha = {'id': slug(ficha['title'], ficha['deadline'][:4], usados), **ficha}
        data.setdefault('items', []).append(ficha)
        indice.append((disc.tokens(ficha['title']), ficha['source_url'].rstrip('/'), ficha['deadline'], ficha['id']))
        altas.append(ficha['id'])
    return {'altas': altas, 'descartes': descartes}


CONVOCA_HOST = 'convocaliteraria.com'


def sin_confirmar(data: dict, payload: dict, hoy: date) -> list[dict]:
    """Convocatorias abiertas que solo conocemos por Convoca: su ficha no enlaza ninguna página oficial (David, 27/12/2026:
    se enseñan como «sin confirmar»).

    La lista se rehace entera en cada ejecución, así que una convocatoria sale de ella sola cuando cierra, cuando Convoca la
    retira o cuando promover() encuentra sus bases y la da de alta. Las que sí tienen página oficial y no la superan
    (plazo distinto, cuota, anulada) siguen fuera: ahí hay un motivo, no una falta de datos."""
    usados = {i['id'] for i in [*data.get('items', []), *data.get('watchlist', [])]}
    indice = disc.known_index(data)
    out = []
    for cand in sorted(disc.from_convoca(payload, hoy, 0), key=lambda c: (c['deadline'], c['external_id'])):
        titulo, organiza, url = (' '.join(str(cand.get(k) or '').split()) for k in ('title', 'organizer', 'discovery_url'))
        if cand['official_url'] or not titulo or not organiza or not url.startswith(f'https://{CONVOCA_HOST}/'):
            continue
        _nivel, banderas = disc.tier(cand)
        if any(f.startswith(b) for f in banderas for b in BLOQUEAN if b != 'solo agregador') or disc.CATALAN.search(titulo):
            continue
        gen = generos(cand)
        entrada = disc.match_known(titulo, [url], indice)
        if not gen or (entrada and not disc.new_edition_of(entrada, cand, hoy.isoformat())):
            continue
        out.append({'id': slug(titulo, cand['deadline'][:4], usados), 'title': titulo, 'type': tipo(cand), 'organizer': organiza,
                    'deadline': cand['deadline'], 'genres': gen, 'fee_eur': 0 if cand['fee'] == 'gratis' else None, 'source_url': url,
                    'verified_at': hoy.isoformat(), **{c: cand[c] for c in CAMPOS_FUENTE if cand.get(c)}, 'published': True})
        # Convoca repite a veces un premio con dos fichas: la segunda ya se reconoce como conocida.
        indice.append((disc.tokens(titulo), url.rstrip('/'), cand['deadline'], out[-1]['id']))
    return out


CANDIDATAS = 'radar-candidates.json'  # nombres fijos: ninguna ruta llega por argumentos (Sonar S8707)
INFORME = 'radar-promote.json'


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--candidatas', action='store_true', help=f'lee {CANDIDATAS} (si no, ejecuta el descubridor)')
    ap.add_argument('--informe', action='store_true', help=f'escribe {INFORME}')
    ap.add_argument('--today', default=None)
    args = ap.parse_args()
    from site_clock import site_today
    hoy = date.fromisoformat(args.today) if args.today else site_today()
    path = DATA
    data = json.loads(path.read_text(encoding='utf-8'))
    antes = data.get('unconfirmed', [])
    pedir = lru_cache(maxsize=None)(disc.get_json)  # Convoca se usa dos veces: altas y datos que faltan
    if args.candidatas:
        candidatas = json.loads(Path(CANDIDATAS).read_text(encoding='utf-8'))['candidates']
    else:
        candidatas = disc.discover(data, pedir, hoy)['candidates']
    inicio = time.monotonic()
    informe = promover(data, candidatas, hoy)
    try:
        convoca = pedir(disc.CONVOCA_URL)
        informe['completadas'] = completar(data, convoca, hoy)
        data['unconfirmed'] = sin_confirmar(data, convoca, hoy)
    except (OSError, ValueError) as e:  # sin Convoca, las altas siguen
        print(f'::warning::no se completan datos con Convoca: {type(e).__name__}')
        informe['completadas'] = 0
    informe['sin_confirmar'] = len(data.get('unconfirmed', []))
    if informe['altas'] or informe['completadas'] or data.get('unconfirmed', []) != antes:
        tmp = path.with_suffix('.json.tmp')  # un corte a mitad no deja el JSON del radar truncado
        tmp.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        tmp.replace(path)
    if args.informe:
        Path(INFORME).write_bytes(json.dumps(informe, ensure_ascii=False, indent=2).encode('utf-8'))
    print(f"altas={len(informe['altas'])} descartes={len(informe['descartes'])} completadas={informe['completadas']} "
          f"sin_confirmar={informe['sin_confirmar']} "
          f"segundos={time.monotonic() - inicio:.0f}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
