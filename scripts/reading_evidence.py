#!/usr/bin/env python3
"""Evidencia de los módulos «Antes de elegir este libro» (D4, tarea 1, 23/12/2026): auditoría sin tocar el HTML.

28.256 fichas publican bloques de `data/reading-texts` y muchos están escritos solo con el título y los metadatos
(«El título identifica…», «La tapa dura protege…»): es el patrón de contenido escalado que más riesgo tiene para el
sitio (.ci/posicionamiento-d4-2026-12-23.md). Este módulo decide, bloque a bloque, qué hacer con cada uno según la
evidencia que cita y la que tiene la ficha:

- keep: cita evidencia propia (la sinopsis editorial real de la ficha) y no infiere nada del título ni del formato;
  en `esta_edicion`, nombra un extra de edición que está en una fuente verificada.
- deterministic: lo que dice sale de un dato verificado (edad, avisos, saga de Amazon, traducción) o de una relación
  elegida por código (afines del catálogo): se sustituye por una plantilla o un enlace, sin prosa.
- regenerate: la ficha tiene sinopsis editorial, pero el bloque no la usa o infiere del título o del formato.
- suppress: solo cita título, formato, páginas u otros metadatos; o es `que_formato_elegir`, que ya dice el selector.

Lo usarán `scripts/reading-texts.py` (qué módulos admite un libro) y el builder (qué bloques se pintan) en la tarea 2;
por eso no importa a ninguno de los dos. Aquí no se retira nada: solo se cuenta.

    python scripts/reading_evidence.py [--gsc .local/seo-auditoria/gsc-rendimiento.json] [--salida auditoria.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXTS_DIR = 'data/reading-texts'
ESTADOS = ('keep', 'deterministic', 'regenerate', 'suppress')

# Datos de la ficha que ya se ven en la página o que no describen el libro: con solo esto, la prosa es relleno.
BIBLIOGRAFICAS = frozenset({'titulo', 'autores', 'editorial', 'edicion', 'fecha_publicacion', 'numero_paginas',
                            'formato_edicion', 'formatos_disponibles', 'idioma', 'isbn13', 'medidas_y_peso',
                            'otros_papeles'})
# Etiquetas de la web o de la tienda: dicen el género, no de qué va este libro.
CLASIFICACION = frozenset({'categorias', 'categorias_amazon', 'mas_vendidos_amazon'})
# Datos verificados con su fuente: se pintan con una plantilla, no hace falta prosa de IA.
VERIFICADAS = frozenset({'edad_recomendada', 'avisos_contenido', 'saga_amazon', 'traduccion'})

# Inferencias desde el título, el subtítulo, el formato o las páginas (los tres ejemplos reales del informe D4).
INFERENCIA = re.compile(
    r'\b(?:el|su|del|al|en el|en su) (?:propio )?(?:t[ií]tulo|subt[ií]tulo)\b'
    r'|\bcomo (?:anuncia|indica|sugiere|adelanta|promete|dice) (?:el|su) (?:t[ií]tulo|subt[ií]tulo)\b'
    r'|\bla tapa (?:dura|blanda) (?:protege|permite|resiste|aguanta|facilita|ofrece|soporta)\b'
    r'|\b(?:el formato|la versi[oó]n|la edici[oó]n) (?:kindle|digital|electr[oó]nica|de bolsillo) (?:permite|facilita|ofrece)\b'
    r'|\ben kindle se (?:lleva|lee|consulta)\b'
    r'|\bporque (?:son|tiene|ocupa) \d[\d.]* p[aá]ginas\b', re.I)

# Extras que distinguen una edición (mismo criterio que el módulo `esta_edicion` de reading-texts.py).
EXTRA_EDICION = re.compile(
    r'traduc\w*|pr[oó]logo|ep[ií]logo|introducci[oó]n de|ilustrad[oa] por|ilustraciones de|cantos (?:tintados|pintados|decorados)|'
    r'notas de|ap[eé]ndice|texto [ií]ntegro|edici[oó]n (?:especial|ilustrada|conmemorativa|limitada|revisada|anotada|'
    r'definitiva|aniversario|biling[uü]e)|cap[ií]tulo (?:extra|in[eé]dito|adicional)|contenido (?:extra|adicional|in[eé]dito)', re.I)


def sinopsis_real(ficha):
    """La editorial dio sinopsis (breve o completa). Mismo criterio que `has_real_synopsis` del builder: sin ella, la
    evidencia «sinopsis_editorial» de reading-texts.py es la descripción de plantilla («Edición de X… Consta de N
    páginas…»), que no describe el libro."""
    return bool(ficha.get('sinopsis_breve') or (ficha.get('sinopsis_tipo') != 'resumen_propio' and ficha.get('sinopsis_completa')))


def texto_sinopsis(ficha):
    return ' '.join(x for x in (ficha.get('sinopsis_completa'), ficha.get('sinopsis_breve')) if x)


def _extra_verificado(bloque, ficha):
    """Extra de edición que nombra el bloque y que está en una fuente verificada que el bloque cita: la sinopsis
    editorial real, el campo `edicion` de la ficha o la traducción que dio Amazon. El título no cuenta: ya es el H1."""
    citadas = set(bloque.get('evidencias') or ())
    fuentes = []
    if 'sinopsis_editorial' in citadas and sinopsis_real(ficha):
        fuentes.append(texto_sinopsis(ficha))
    if 'edicion' in citadas:
        fuentes.append(ficha.get('edicion') or '')
    if 'traduccion' in citadas:
        fuentes.append(json.dumps(ficha.get('traduccion') or '', ensure_ascii=False))
    en_fuentes = {m.group().casefold() for f in fuentes for m in EXTRA_EDICION.finditer(f)}
    en_texto = {m.group().casefold() for m in EXTRA_EDICION.finditer(bloque.get('texto') or '')}
    return sorted(en_fuentes & en_texto)


def clasificar(bloque, ficha):
    """(estado, motivo) de un bloque de data/reading-texts según la evidencia que cita y la que tiene su ficha."""
    modulo = bloque.get('modulo')
    citadas = set(bloque.get('evidencias') or ())
    texto = bloque.get('texto') or ''
    real = sinopsis_real(ficha)
    propia = real and 'sinopsis_editorial' in citadas
    infiere = INFERENCIA.search(texto)
    if modulo == 'que_formato_elegir':
        return 'suppress', 'el selector de formatos ya lo dice'
    if modulo == 'esta_edicion':
        extras = _extra_verificado(bloque, ficha)
        if extras and not infiere:
            return 'keep', 'extra de edición verificado: ' + ', '.join(extras)
        if real:
            return 'regenerate', 'sin extra verificado; la ficha tiene sinopsis editorial'
        return 'suppress', 'sin extra de edición verificado'
    if propia:
        if infiere:
            return 'regenerate', f'cita la sinopsis pero infiere de «{infiere.group()}»'
        return 'keep', 'cita la sinopsis editorial'
    if modulo == 'lecturas_afines' and 'afines_catalogo' in citadas:
        return 'deterministic', 'afines elegidos por código: enlace sin prosa'
    verificadas = sorted(citadas & VERIFICADAS)
    if verificadas:
        return 'deterministic', 'dato verificado en plantilla: ' + ', '.join(verificadas)
    if real:
        return 'regenerate', 'la ficha tiene sinopsis editorial y el bloque no la usa'
    if infiere:
        return 'suppress', f'infiere de «{infiere.group()}»'
    resto = citadas - BIBLIOGRAFICAS - CLASIFICACION - {'sinopsis_editorial'}
    return 'suppress', ('cita ' + ', '.join(sorted(resto))) if resto else 'solo título, formato, páginas o metadatos'


# --- Evidencia de los textos por escaneo (D1, scripts/escaneo_posicionamiento.py) -----------------------------------

CALCO_ESCANEO = 0.3     # parte de los tríos de palabras del texto que ya están en una página (norma 5 del plan D4)
SEGUIDAS_ESCANEO = 5    # nunca cinco palabras seguidas de una fuente
MIN_EVIDENCIAS = 2
MAX_EVIDENCIAS = 12
NOMBRE_PROPIO = re.compile(r'\b[A-ZÁÉÍÓÚÑÜ][a-záéíóúñüA-ZÁÉÍÓÚÑÜ\'’-]+')
CIFRA = re.compile(r'\d+')


def _plano(texto):
    import unicodedata  # noqa: PLC0415
    t = unicodedata.normalize('NFKD', str(texto or '').casefold())
    return ''.join(c for c in t if not unicodedata.combining(c))


def _palabras(texto):
    return re.findall(r'\w+', _plano(texto))


def _secuencias(texto, n, nombres=()):
    """Secuencias de n palabras del texto, sin cruzar un título entre «», un nombre ni una palabra con mayúscula
    («el Premio Ciudad de Soria», «en Salamanca»): citar nombres propios no es copiar."""
    trozos = re.split(r'«[^»]*»|"[^"]*"|' + NOMBRE_PROPIO.pattern, texto or '')
    nombres = sorted((_palabras(x) for x in nombres if x), key=len, reverse=True)
    out = set()
    for trozo in trozos:
        w = _palabras(trozo)
        for nombre in nombres:
            k, i = len(nombre), 0
            while k and i <= len(w) - k:
                if w[i:i + k] == nombre:
                    w[i:i + k] = ['\x00']
                i += 1
        partes, actual = [], []
        for x in w:
            if x == '\x00':
                partes.append(actual)
                actual = []
            else:
                actual.append(x)
        partes.append(actual)
        for p in partes:
            out |= {tuple(p[i:i + n]) for i in range(len(p) - n + 1)}
    return out


def _nombres_propios(texto):
    """Palabras con mayúscula que no abren frase, más las de los títulos entre «»: deben salir de las páginas."""
    out = set()
    for frase in re.split(r'(?<=[.:;])\s+', texto or ''):
        for i, m in enumerate(NOMBRE_PROPIO.finditer(frase)):
            if m.start() == 0 or (i == 0 and not frase[:m.start()].strip(' «"(')):
                continue
            out.add(m.group())
    for titulo in re.findall(r'«([^»]*)»', texto or ''):
        out |= {w for w in re.findall(r'\w{4,}', titulo)}
    return out


def clasificar_escaneo(texto, evidencias, paginas, nombres=()):
    """('keep', []) si el texto se sostiene en las páginas escaneadas; si no, ('suppress', motivos).

    Mismo criterio que `clasificar` para los módulos de libro: solo vale lo que cita evidencia propia. Aquí la evidencia
    es la lista de GPT (dato, URL y cita literal) frente al texto guardado de cada web: la URL está en el escaneo, la
    cita está en esa página, hay al menos dos webs distintas, ninguna cifra ni nombre propio del texto falta en las
    páginas y el texto no calca ninguna (ni cinco palabras seguidas ni más del 30 % de sus tríos)."""
    motivos = []
    por_url = {p['url']: p for p in paginas or ()}
    planos = {u: ' '.join(_palabras(p.get('texto'))) for u, p in por_url.items()}
    if not isinstance(evidencias, list) or not MIN_EVIDENCIAS <= len(evidencias) <= MAX_EVIDENCIAS:
        motivos.append(f'evidencias: de {MIN_EVIDENCIAS} a {MAX_EVIDENCIAS}, cada una con dato, url y cita')
        evidencias = evidencias if isinstance(evidencias, list) else []
    hosts = set()
    for i, e in enumerate(evidencias, 1):
        if not isinstance(e, dict):
            motivos.append(f'evidencia {i}: no es un objeto')
            continue
        url, dato, cita = e.get('url'), str(e.get('dato') or ''), str(e.get('cita') or '')
        if url not in por_url:
            motivos.append(f'evidencia {i}: la URL no es de las páginas dadas ({str(url)[:80]})')
            continue
        hosts.add(re.sub(r'^www\.', '', (url.split('/')[2] if url.count('/') >= 2 else url).lower()))
        if len(_palabras(dato)) < 3:
            motivos.append(f'evidencia {i}: el dato debe decir qué sostiene (3 palabras o más)')
        if not 3 <= len(_palabras(cita)) <= 40:
            motivos.append(f'evidencia {i}: la cita debe ser un trozo literal de 3 a 40 palabras de la página')
        elif ' '.join(_palabras(cita)) not in planos[url]:
            motivos.append(f'evidencia {i}: la cita no está en {url}')
    if len(hosts) < 2:
        motivos.append('evidencias: al menos dos webs distintas')
    todo = ' '.join(planos.values())
    vocabulario = set(todo.split())
    for c in sorted(set(CIFRA.findall(texto or ''))):
        if c not in vocabulario:
            motivos.append(f'cifra que no está en las páginas: {c}')
    for n in sorted(_nombres_propios(texto)):
        if any(w not in vocabulario for w in _palabras(n)):
            motivos.append(f'nombre que no está en las páginas: {n}')
    mios3 = _secuencias(texto, 3, nombres)
    mios5 = _secuencias(texto, SEGUIDAS_ESCANEO, nombres)
    for u, plano in planos.items():
        suyas = plano.split()
        s5 = {tuple(suyas[i:i + SEGUIDAS_ESCANEO]) for i in range(len(suyas) - SEGUIDAS_ESCANEO + 1)}
        if copia := mios5 & s5:
            motivos.append(f'calco: «{" ".join(sorted(copia)[0])}» está tal cual en {u}')
            break
        s3 = {tuple(suyas[i:i + 3]) for i in range(len(suyas) - 2)}
        if mios3 and len(mios3 & s3) / len(mios3) > CALCO_ESCANEO:
            motivos.append(f'calco: más del {int(CALCO_ESCANEO * 100)} % de sus tríos de palabras están en {u}')
            break
    return ('suppress', motivos) if motivos else ('keep', [])


# --- Auditoría del corpus publicado -------------------------------------------------------------------------------

ISBN_URL = re.compile(r'(97[89]\d{10})/?(?:[?#].*)?$')


def gsc_por_isbn(informe):
    """ISBN-13 → (clics, impresiones) de un informe de scripts/gsc_rendimiento.py (las fichas acaban en su ISBN)."""
    total = defaultdict(lambda: [0, 0])
    for fila in informe.get('todas_las_paginas') or []:
        m = ISBN_URL.search(fila['keys'][0])
        if m:
            total[m.group(1)][0] += int(fila.get('clicks') or 0)
            total[m.group(1)][1] += int(fila.get('impressions') or 0)
    return dict(total)


def auditar(textos, fichas, gsc=None):
    """Recuento por módulo y estado (bloques, fichas, clics e impresiones de esas fichas) y por ficha.

    textos: iterable de dicts de data/reading-texts; fichas: id → libro del catálogo; gsc: ISBN-13 → (clics, imp.)."""
    gsc = gsc or {}
    por_modulo = defaultdict(lambda: defaultdict(lambda: {'bloques': 0, 'clics': 0, 'impresiones': 0}))
    motivos = Counter()
    por_ficha = {}
    for t in textos:
        ficha = fichas.get(t['id'])
        if ficha is None or ficha.get('estado') != 'publicado':
            continue
        clics, imp = gsc.get(ficha.get('isbn13') or t['id'].removeprefix('isbn-'), (0, 0))
        estados = []
        for b in t.get('bloques') or ():
            estado, motivo = clasificar(b, ficha)
            fila = por_modulo[b['modulo']][estado]
            fila['bloques'] += 1
            fila['clics'] += clics
            fila['impresiones'] += imp
            motivos[(b['modulo'], estado, re.sub(r'«[^»]*»|: .*', '', motivo).strip())] += 1
            estados.append((b['modulo'], estado))
        por_ficha[t['id']] = {'estados': estados, 'clics': clics, 'impresiones': imp}
    return por_modulo, motivos, por_ficha


def resumen_fichas(por_ficha):
    """Fichas según la prosa que les quedaría al retirar los suppress (tarea 2): con algún keep, solo regenerate o
    plantillas, o nada; con sus clics e impresiones."""
    out = defaultdict(lambda: {'fichas': 0, 'clics': 0, 'impresiones': 0})
    for f in por_ficha.values():
        e = {s for _, s in f['estados']}
        clase = ('1 con algún keep' if 'keep' in e else '2 sin keep, con regenerate' if 'regenerate' in e
                 else '3 solo plantillas (deterministic)' if 'deterministic' in e else '4 sin ningún bloque')
        out[clase]['fichas'] += 1
        out[clase]['clics'] += f['clics']
        out[clase]['impresiones'] += f['impresiones']
    return out


def informe(por_modulo, motivos, por_ficha, con_gsc):
    lineas = ['## Bloques por módulo y estado', '',
              '| Módulo | ' + ' | '.join(ESTADOS) + ' | Total |', '|---|' + '---|' * (len(ESTADOS) + 1)]
    totales = Counter()
    for modulo in sorted(por_modulo, key=lambda m: -sum(x['bloques'] for x in por_modulo[m].values())):
        fila = [por_modulo[modulo][e]['bloques'] if e in por_modulo[modulo] else 0 for e in ESTADOS]
        totales.update(dict(zip(ESTADOS, fila)))
        lineas.append(f'| {modulo} | ' + ' | '.join(f'{n:,}'.replace(',', '.') for n in fila) + f' | {sum(fila):,} |'.replace(',', '.'))
    lineas.append('| **Total** | ' + ' | '.join(f'{totales[e]:,}'.replace(',', '.') for e in ESTADOS)
                  + f' | {sum(totales.values()):,} |'.replace(',', '.'))
    if con_gsc:
        lineas += ['', '## Clics e impresiones de las fichas que llevan cada bloque (GSC, una ficha cuenta en cada módulo que tenga)', '',
                   '| Módulo | Estado | Bloques | Clics | Impresiones |', '|---|---|---|---|---|']
        for modulo in sorted(por_modulo):
            for e in ESTADOS:
                if e in por_modulo[modulo]:
                    x = por_modulo[modulo][e]
                    lineas.append(f"| {modulo} | {e} | {x['bloques']} | {x['clics']} | {x['impresiones']} |")
    lineas += ['', '## Fichas', '', '| Fichas | N | Clics | Impresiones |', '|---|---|---|---|']
    for clase, x in sorted(resumen_fichas(por_ficha).items()):
        lineas.append(f"| {clase} | {x['fichas']} | {x['clics']} | {x['impresiones']} |")
    lineas += ['', '## Motivos', '', '| Módulo | Estado | Motivo | Bloques |', '|---|---|---|---|']
    for (modulo, estado, motivo), n in sorted(motivos.items(), key=lambda kv: (kv[0][0], -kv[1])):
        lineas.append(f'| {modulo} | {estado} | {motivo} | {n} |')
    return '\n'.join(lineas) + '\n'


def leer_textos(root):
    for path in sorted((root / TEXTS_DIR).glob('*.json')):
        yield json.loads(path.read_text(encoding='utf-8'))


def leer_fichas(root):
    sys.path.insert(0, str(root / 'scripts'))
    import reading_catalogue_store as store  # noqa: PLC0415 - solo la auditoría necesita el catálogo
    data = store.load(root / 'data' / 'reading-catalogue.json', quitar=('resenas', 'portada_fuente_url', 'portada_local'))
    return {b['id']: b for b in data['libros']}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--gsc', type=Path, help='JSON de scripts/gsc_rendimiento.py --salida, para cruzar con los clics')
    ap.add_argument('--salida', type=Path, help='JSON con el estado de cada bloque por ficha')
    args = ap.parse_args(argv)
    gsc = gsc_por_isbn(json.loads(args.gsc.read_text(encoding='utf-8'))) if args.gsc else None
    por_modulo, motivos, por_ficha = auditar(leer_textos(ROOT), leer_fichas(ROOT), gsc)
    print(informe(por_modulo, motivos, por_ficha, gsc is not None))
    if args.salida:
        args.salida.write_text(json.dumps(por_ficha, ensure_ascii=False, indent=0), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
