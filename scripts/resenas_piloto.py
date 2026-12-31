#!/usr/bin/env python3
"""Piloto de textos de lectores para posicionamiento (decisión de David, 23/12/2026). NO se publica.

Método completo: docs/resenas-seo-metodo.md. Textos sin firma, propios, en positivo, a partir de lo que dicen los
lectores en reseñas públicas (Amazon, Goodreads, librerías, blogs), resumido y parafraseado: nunca frases literales
ni atribuidas a personas.

1. Selección automática: los libros publicados con más valoraciones en Amazon según data/reading-amazon-audit.json
   (la mejor señal de ventas que hay en el repo; Search Console no deja datos locales), con sinopsis, y una sola
   edición por obra.
2. Un chat nuevo de ChatGPT Instant por libro (scripts/gpt-consulta.mjs, búsqueda web) con PLANTILLA.
3. Contrato de calidad (`contrato`): estructura, longitud, sin literales de la sinopsis, sin citas largas, sin
   juicios negativos, sin firma ni atribución a personas, sin cifras de valoración, sin frases comodín y similitud
   anonimizada (la medida de #2738) por debajo de UMBRAL_SIMILITUD. Si falla, se repregunta en el mismo chat con
   los fallos (hasta REINTENTOS veces).
4. Escribe data/resenas-seo-piloto.json con "publicar": false. Ningún generador de la web lo lee.

    GPT_PUERTO=9263 python scripts/resenas_piloto.py [--n 10] [--cache DIR] [--solo-contrato]

Las respuestas se guardan en --cache (fuera del repo) y no se repiten: el script se puede relanzar por tandas.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import portada_provisional  # noqa: E402
import textos_casi_duplicados as tcd  # noqa: E402

SALIDA = ROOT / 'data' / 'resenas-seo-piloto.json'
AUDITORIA = ROOT / 'data' / 'reading-amazon-audit.json'
UMBRAL_SIMILITUD = tcd.UMBRAL_AVISO   # 0,8: el umbral provisional de #2738 (Jaccard de shingles anonimizados)
OBJETIVO_SIMILITUD = 0.3              # aviso: por encima ya no es azar (azar p99 entre 0,03 y 0,11 en #2738)
VENTANA_LITERAL = 6                   # 6 palabras seguidas iguales a la sinopsis = frase copiada
CUERPO_MIN, CUERPO_MAX = 120, 260     # palabras de de_que_va + para_quien + que_destacan
RESPUESTA_MAX = 70                    # palabras por respuesta de las preguntas frecuentes
CITA_MAX = 8                          # palabras dentro de comillas (un título largo cabe; una frase de reseña, no)
REINTENTOS = 2

NEGATIVOS = [
    r'aburrid', r'\blent[oa]s?\b', r'decepci', r'defraud', r'\bfloj[oa]', r'pesad[oa]', r'predecible', r'\bmal[oa]s?\b',
    r'\bpeor', r'se hace larg', r'relleno', r'no recomiend', r'no convence', r'mediocre', r'repetitiv', r'confus',
    r'sobrevalorad', r'irregular', r'\bflaquea', r'tedios', r'insufrible', r'divide opiniones', r'no apto para todos',
]
FIRMA = [
    r'reseña de', r'\bleído en\b', r'\bhe leído\b', r'\bme (ha|han|gust|encant|parec)', r'\bnos (ha|han)\b',
    r'\b(un|una|algún|alguna) (lector|lectora|reseñador|reseñadora|usuario|usuaria)\b', r'\bsegún [A-ZÁÉÍÓÚ][a-z]',
    r'\bDavid Porto\b', r'\bescribe (un|una)\b', r'\bcomenta (un|una)\b',
]
# Solo la puntuación («cinco estrellas»), no el cielo ni un título: «Cuando no queden más estrellas que contar» gastaba
# una ronda de GPT por nombrarse (25/12).
VALORACION = [r'\b(?:\d|una|dos|tres|cuatro|cinco)\s+estrellas?\b',r'\b\d[.,]\d\s*(de|sobre)\s*5\b', r'\bvaloraciones\b', r'\bcalificaciones\b', r'\bopiniones en amazon\b']
COMODIN = [  # frases que valen para cualquier libro: no ayudan ni a Google ni a una IA a distinguir este
    r'no (te )?dejará indiferente', r'desde la primera página', r'imprescindible', r'obra maestra', r'una joya',
    r'no podrás soltar', r'engancha desde', r'de principio a fin', r'lectura obligada', r'para todos los públicos',
    r'te atrapará', r'una montaña rusa', r'no te lo puedes perder', r'apto para cualquier lector',
]
EDICION = [  # fechas y datos de una edición concreta: caducan y ya están en la ficha (23/12: «Maldita Roma», 2025 por 2027)
    r'publicad[ao]s? en (?:\w+ de )?(?:19|20)\d\d', r'edición (?:de bolsillo )?(?:de|publicada en) (?:19|20)\d\d',
    r'edición de (?:bolsillo|tapa \w+) (?:publicada|de) ',
]
SPOILER = [r'\bdesenlace\b', r'\bel final\b', r'\bal final\b', r'\bmuere\b', r'\bresulta ser\b', r'\bgiro final\b',
           r'\bculpable es\b', r'\basesin[oa] es\b']   # aviso para la revisión, no bloquea

CAMPOS_TEXTO = ('de_que_va', 'para_quien', 'que_destacan')

PLANTILLA = """Eres redactor de una web de recomendaciones de libros en español (España). Busca en la web lo que dicen \
los lectores de este libro en reseñas públicas (Amazon.es, Goodreads, Casa del Libro, Fnac, todostuslibros, blogs \
y foros de lectura) y escribe un texto propio, sin firma, que ayude a alguien a decidir si es su libro.

LIBRO
- Título: {titulo}
- Autor: {autores}
- Editorial y edición: {editorial}, {paginas} páginas
- Sinopsis de la editorial (solo para no contradecirla; NO copies ninguna frase suya):
{sinopsis}

REGLAS
1. Resume y parafrasea lo que repiten muchos lectores. Nada de citas literales de reseñas ni de la sinopsis (ni 6 \
palabras seguidas iguales), nada de nombres de reseñadores ni «un lector dice».
2. Solo en positivo: qué valoran los lectores. Sin pegas, sin «pero», sin «divide opiniones», sin comparar a la baja.
3. Sin destripar: nada del final, de giros ni de quién es culpable; como mucho, la premisa de la sinopsis.
4. Sin primera persona, sin firma, sin «reseña de», sin estrellas ni número de valoraciones.
5. Nada de fechas ni datos de una edición concreta (año de publicación, precio): ya están en la ficha.
6. Concreto y propio de ESTE libro (lugar, época, personajes, tema, tipo de lector). Prohibidas las frases \
comodín: «imprescindible», «obra maestra», «desde la primera página», «no te dejará indiferente», «de principio a \
fin», «te atrapará», «una joya».
7. Palabras clave naturales (título, autor, género, tema), sin repetirlas de más.
8. Longitud: de_que_va + para_quien + que_destacan juntos entre 140 y 230 palabras. Cada respuesta frecuente, \
menos de 60 palabras.
9. Libros afines: 2 o 3 libros reales de otros autores (o del mismo, si es su serie), con el porqué en una frase.

Responde SOLO con este JSON, sin texto alrededor:
{{"fuentes_consultadas": [{{"plataforma": "", "url": ""}}],
 "temas_lectores": ["4 a 6 temas que repiten los lectores, parafraseados"],
 "de_que_va": "", "para_quien": "", "que_destacan": "",
 "con_que_casa": [{{"titulo": "", "autor": "", "por_que": ""}}],
 "preguntas": [{{"pregunta": "", "respuesta": ""}}],
 "palabras_clave": [""]}}
"""

REPREGUNTA = """El texto no cumple estas reglas:
{fallos}
Corrígelo y devuelve SOLO el JSON completo con el mismo formato."""


# --- datos -------------------------------------------------------------------------------------------------------

def cargar_catalogo(raiz=ROOT):
    libros = {}
    for f in sorted(glob.glob(str(raiz / 'data' / 'reading-catalogue' / 'libros' / '*.json'))):
        datos = json.loads(Path(f).read_text(encoding='utf-8'))
        items = datos if isinstance(datos, list) else datos.get('libros', datos)
        if isinstance(items, dict):
            items = list(items.values())
        for b in items:
            if isinstance(b, dict) and b.get('id'):
                libros[b['id']] = b
    return libros


def titulo_corto(titulo):
    return re.split(r'\s*[:(/]\s*', str(titulo or ''))[0].strip()


def clave_obra(libro):
    autores = libro.get('autores') or ['']
    return tcd.plegar(titulo_corto(libro.get('titulo'))), tcd.plegar(autores[0])


def seleccionar(catalogo, auditoria, n=10):
    """Los n libros publicados con más valoraciones en Amazon, con sinopsis y uno por obra (sin ediciones repetidas)."""
    filas = []
    for k, v in auditoria.items():
        val = v.get('valoracion') or {}
        libro = catalogo.get(k)
        if not val.get('numero_valoraciones') or not libro:
            continue
        if not portada_provisional.en_la_web(libro) or not (libro.get('sinopsis_completa') or '').strip():
            continue
        filas.append((-val['numero_valoraciones'], k, libro, val, v.get('fecha')))
    filas.sort(key=lambda f: (f[0], f[1]))
    vistos, elegidos = set(), []
    for _, k, libro, val, fecha in filas:
        clave = clave_obra(libro)
        if clave in vistos:
            continue
        vistos.add(clave)
        elegidos.append({'libro': libro, 'valoracion': val, 'fecha_valoracion': fecha})
        if len(elegidos) == n:
            break
    return elegidos


def variables(libro):
    return {
        'titulo': titulo_corto(libro.get('titulo')),
        'autores': ', '.join(libro.get('autores') or []),
        'editorial': libro.get('editorial') or '',
        'paginas': libro.get('numero_paginas') or '?',
    }


def prompt_de(libro):
    return PLANTILLA.format(sinopsis=(libro.get('sinopsis_completa') or '').strip(), **variables(libro))


# --- contrato ----------------------------------------------------------------------------------------------------

def palabras(texto):
    return re.findall(r'\w+', tcd.plegar(texto))


def ngramas(texto, n=VENTANA_LITERAL):
    p = palabras(texto)
    return {' '.join(p[i:i + n]) for i in range(len(p) - n + 1)}


def texto_completo(r):
    partes = [r.get(c, '') for c in CAMPOS_TEXTO]
    partes += [a.get('por_que', '') for a in r.get('con_que_casa') or []]
    partes += [f"{q.get('pregunta', '')} {q.get('respuesta', '')}" for q in r.get('preguntas') or []]
    return '\n'.join(p for p in partes if p)


def _buscar(patrones, texto):
    return sorted({m.group(0) for p in patrones for m in re.finditer(p, texto, re.I)})


def nombres_para_anonimizar(libro, r):
    nombres = set(tcd.nombres_de(libro))
    for a in r.get('con_que_casa') or []:
        nombres |= tcd.nombres_de({'titulo': a.get('titulo'), 'autores': [a.get('autor')]})
    return nombres


def anonimo(libro, r):
    return tcd.shingles_anonimos(tcd.anonimizar(texto_completo(r), nombres_para_anonimizar(libro, r)))


def contrato(r, libro):
    """Fallos (bloquean) y avisos (revisión humana) de un texto, sin mirar a los demás textos."""
    fallos, avisos = [], []
    for c in CAMPOS_TEXTO:
        if not str(r.get(c) or '').strip():
            fallos.append(f'falta {c}')
    afines, preguntas = r.get('con_que_casa') or [], r.get('preguntas') or []
    if not 2 <= len(afines) <= 3:
        fallos.append(f'con_que_casa debe tener 2 o 3 libros (tiene {len(afines)})')
    if not 2 <= len(preguntas) <= 4:
        fallos.append(f'preguntas debe tener de 2 a 4 (tiene {len(preguntas)})')
    if not 3 <= len(r.get('palabras_clave') or []) <= 8:
        fallos.append('palabras_clave debe tener de 3 a 8')
    cuerpo = len(palabras(' '.join(str(r.get(c) or '') for c in CAMPOS_TEXTO)))
    if not CUERPO_MIN <= cuerpo <= CUERPO_MAX:
        fallos.append(f'de_que_va + para_quien + que_destacan: {cuerpo} palabras (entre {CUERPO_MIN} y {CUERPO_MAX})')
    for q in preguntas:
        if len(palabras(q.get('respuesta', ''))) > RESPUESTA_MAX:
            fallos.append(f'respuesta de más de {RESPUESTA_MAX} palabras: {q.get("pregunta", "")[:60]}')
    texto = texto_completo(r)
    fuente = ' '.join(str(libro.get(c) or '') for c in ('sinopsis_completa', 'sinopsis_breve', 'descripcion_breve'))
    copiadas = ngramas(texto) & ngramas(fuente)
    if copiadas:
        fallos.append(f'{len(copiadas)} tramos de {VENTANA_LITERAL} palabras copiados de la sinopsis: '
                      + '; '.join(sorted(copiadas)[:3]))
    for cita in re.findall(r'[«"“]([^»"”]+)[»"”]', texto):
        if len(palabras(cita)) > CITA_MAX:
            fallos.append(f'cita entre comillas demasiado larga: «{cita[:60]}»')
    for nombre, patrones in (('juicio negativo', NEGATIVOS), ('firma o atribución a personas', FIRMA),
                             ('cifra de valoración', VALORACION), ('frase comodín', COMODIN),
                             ('dato de edición (va en la ficha)', EDICION)):
        hallado = _buscar(patrones, texto)
        if hallado:
            fallos.append(f'{nombre}: ' + ', '.join(hallado))
    posible = _buscar(SPOILER, texto)
    if posible:
        avisos.append('posible destripe, revisar: ' + ', '.join(posible))
    if not r.get('fuentes_consultadas'):
        avisos.append('sin fuentes consultadas declaradas')
    return fallos, avisos


def similitudes(items):
    """Jaccard de shingles anonimizados (medida de #2738) entre todos los pares del piloto y, por libro, frente a
    sus bloques ya publicados en data/reading-texts. Devuelve {id: máximo} y la lista de pares."""
    conj = {it['id']: anonimo(it['libro'], it['resultado']) for it in items}
    maximo, pares = {k: 0.0 for k in conj}, []
    for a, b in combinations(conj, 2):
        j = round(tcd.jaccard(conj[a], conj[b]), 3)
        pares.append((j, a, b))
        maximo[a], maximo[b] = max(maximo[a], j), max(maximo[b], j)
    for it in items:
        ruta = ROOT / 'data' / 'reading-texts' / f"{it['id']}.json"
        if not ruta.exists():
            continue
        nombres = tcd.nombres_de(it['libro'])
        for bloque in json.loads(ruta.read_text(encoding='utf-8')).get('bloques', []):
            j = round(tcd.jaccard(conj[it['id']], tcd.shingles_anonimos(tcd.anonimizar(bloque.get('texto', ''), nombres))), 3)
            maximo[it['id']] = max(maximo[it['id']], j)
    return maximo, sorted(pares, reverse=True)


# --- GPT ---------------------------------------------------------------------------------------------------------

def preguntar(texto, url=None):
    env = dict(os.environ, GPT_PUERTO=os.environ.get('GPT_PUERTO', '9263'), GPT_MODO='instant')
    if env['GPT_PUERTO'] == '9240':
        sys.exit('el Edge 9240 es el de los libros: usa otro GPT_PUERTO')
    cmd = ['node', str(ROOT / 'scripts' / 'gpt-consulta.mjs')] + ([url] if url else [])
    p = subprocess.run(cmd, input=texto, capture_output=True, text=True, encoding='utf-8', env=env, timeout=900)
    if p.returncode:
        raise RuntimeError(f'gpt-consulta salió con {p.returncode}: {p.stderr[-400:]}')
    m = re.search(r'https://chatgpt\.com/c/[\w-]+', p.stderr + p.stdout)
    return p.stdout, (m.group(0) if m else url)


def extraer_json(respuesta):
    i, j = respuesta.find('{'), respuesta.rfind('}')
    if i < 0 or j < i:
        raise ValueError('la respuesta no trae JSON')
    return json.loads(respuesta[i:j + 1])


def generar(item, cache, solo_contrato=False):
    """Texto de un libro: el de la caché si cumple el contrato; si no (o si el contrato ha cambiado), se repregunta en
    el mismo chat con los fallos."""
    ruta = cache / f"{item['id']}.json"
    if ruta.exists():
        g = json.loads(ruta.read_text(encoding='utf-8'))
        r, url, rondas = g['resultado'], g['chat'], g['rondas']
        fallos, _ = contrato(r, item['libro'])
        if not fallos or solo_contrato:
            return g
        tope = rondas + REINTENTOS
    else:
        respuesta, url = preguntar(prompt_de(item['libro']))
        rondas, tope = 1, REINTENTOS + 1
        r = extraer_json(respuesta)
        fallos, _ = contrato(r, item['libro'])
    while fallos and rondas < tope:
        print(f'  ronda {rondas} ({url}):', '; '.join(fallos)[:300], flush=True)
        respuesta, url = preguntar(REPREGUNTA.format(fallos='\n'.join(f'- {f}' for f in fallos)), url)
        rondas += 1
        r = extraer_json(respuesta)
        fallos, _ = contrato(r, item['libro'])
    guardado = {'resultado': r, 'chat': url, 'rondas': rondas}
    ruta.write_text(json.dumps(guardado, ensure_ascii=False, indent=1), encoding='utf-8')
    return guardado


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--cache', default=str(Path(tempfile.gettempdir()) / 'resenas-seo-piloto'))
    ap.add_argument('--solo-contrato', action='store_true', help='no pregunta a GPT: usa solo lo que haya en --cache')
    ap.add_argument('--max-nuevos', type=int, default=0, help='pregunta a GPT por N libros como mucho (0 = todos)')
    args = ap.parse_args(argv)
    cache = Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    auditoria = json.loads(AUDITORIA.read_text(encoding='utf-8'))['libros']
    elegidos = seleccionar(cargar_catalogo(), auditoria, args.n)
    items, nuevos = [], 0
    for e in elegidos:
        item = {'id': e['libro']['id'], **e}
        en_cache = (cache / f"{item['id']}.json").exists()
        if not en_cache and args.max_nuevos and nuevos >= args.max_nuevos:
            continue
        nuevos += not en_cache
        if args.solo_contrato and not en_cache:
            print('sin respuesta en cache:', item['id'])
            continue
        print('…', item['id'], titulo_corto(e['libro'].get('titulo')), flush=True)
        try:
            g = generar(item, cache, args.solo_contrato)
        except (RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            print('  fallo:', exc)
            continue
        item.update(resultado=g['resultado'], chat=g['chat'], rondas=g['rondas'])
        items.append(item)
    maximo, pares = similitudes(items) if items else ({}, [])
    libros_salida, ok_total = [], True
    for it in items:
        fallos, avisos = contrato(it['resultado'], it['libro'])
        if maximo[it['id']] >= UMBRAL_SIMILITUD:
            fallos.append(f'similitud anonimizada {maximo[it["id"]]} >= {UMBRAL_SIMILITUD}')
        elif maximo[it['id']] > OBJETIVO_SIMILITUD:
            avisos.append(f'similitud anonimizada {maximo[it["id"]]} > objetivo {OBJETIVO_SIMILITUD}')
        ok_total &= not fallos
        b, r = it['libro'], it['resultado']
        libros_salida.append({
            'id': b['id'], 'slug': b.get('slug'), 'titulo': b.get('titulo'), 'autores': b.get('autores'),
            'editorial': b.get('editorial'),
            'senal_seleccion': {'numero_valoraciones_amazon': it['valoracion']['numero_valoraciones'],
                                'puntuacion_amazon': it['valoracion']['puntuacion'], 'fecha': it['fecha_valoracion']},
            'prompt_variables': variables(b),
            'fuentes_consultadas': r.get('fuentes_consultadas') or [],
            'temas_lectores': r.get('temas_lectores') or [],
            'texto': {c: r.get(c) for c in (*CAMPOS_TEXTO, 'con_que_casa', 'preguntas', 'palabras_clave')},
            'contrato': {'ok': not fallos, 'fallos': fallos, 'avisos': avisos,
                         'similitud_max_anonimizada': maximo[it['id']],
                         'palabras_cuerpo': len(palabras(' '.join(str(r.get(c) or '') for c in CAMPOS_TEXTO)))},
            'gpt': {'modo': 'instant', 'chat': it.get('chat'), 'rondas': it.get('rondas')},
            'revision_humana': 'pendiente',
        })
    salida = {
        'nota': ('PILOTO SIN PUBLICAR: ningún generador lo lee. Textos de lectores sin firma para posicionamiento; '
                 'método en docs/resenas-seo-metodo.md. Lo genera scripts/resenas_piloto.py.'),
        'publicar': False,
        'fecha': dt.date.today().isoformat(),
        'criterio_seleccion': ('Libros publicados con más valoraciones en Amazon (data/reading-amazon-audit.json), con '
                               'sinopsis y una edición por obra. Search Console no deja datos locales por libro.'),
        'prompt_plantilla': PLANTILLA,
        'prompt_repregunta': REPREGUNTA,
        'contrato': {
            'umbral_similitud_anonimizada': UMBRAL_SIMILITUD, 'objetivo_similitud': OBJETIVO_SIMILITUD,
            'ventana_literal_palabras': VENTANA_LITERAL, 'cuerpo_palabras': [CUERPO_MIN, CUERPO_MAX],
            'respuesta_max_palabras': RESPUESTA_MAX, 'cita_max_palabras': CITA_MAX,
            'negativos': NEGATIVOS, 'firma': FIRMA, 'valoracion': VALORACION, 'comodin': COMODIN, 'spoiler_aviso': SPOILER,
        },
        'pares_mas_parecidos': [{'similitud': j, 'a': a, 'b': b} for j, a, b in pares[:5]],
        'libros': libros_salida,
    }
    SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'{len(libros_salida)} textos, contrato {"OK" if ok_total else "CON FALLOS"} -> {SALIDA.relative_to(ROOT)}')
    for lb in libros_salida:
        c = lb['contrato']
        print(f"  {lb['id']} ok={c['ok']} sim={c['similitud_max_anonimizada']} pal={c['palabras_cuerpo']} "
              f"{'; '.join(c['fallos'] + c['avisos'])[:200]}")
    return 0 if ok_total and len(libros_salida) == args.n else 1


if __name__ == '__main__':
    sys.exit(main())
