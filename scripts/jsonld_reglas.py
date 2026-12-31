#!/usr/bin/env python3
"""Reglas de validación del JSON-LD publicado (23/12/2026).

Una sola implementación para la auditoría de producción (`scripts/auditar_jsonld_produccion.py`) y para el contrato
sobre las páginas generadas (`tests/test-published-jsonld-integrity.py`). Cada fallo es `(código, detalle)`; el código
agrupa la clase de error (p. ej. `propiedad-desconocida`, `breadcrumb-sin-item`).

Comprueba:
  - JSON válido, raíz objeto/lista y contexto schema.org;
  - tipos, propiedades y miembros de enumeración que existen en schema.org (`data/schemaorg-vocab.json`), y que la
    propiedad aplica al tipo (domainIncludes con herencia);
  - mínimos de resultados enriquecidos de Google: Book, BreadcrumbList, FAQPage, Person, Organization, ItemList, Offer;
  - duplicados en la página: dos nodos con el mismo @id y datos contradictorios, varias BreadcrumbList.
"""
from __future__ import annotations

import html as htmllib
import json
import re
import unicodedata
from collections import defaultdict

import schemaorg_vocab

SCRIPT_RE = re.compile(r'<script\b[^>]*\btype\s*=\s*["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>', re.I)
SCHEMA_PREFIX = re.compile(r'^https?://schema\.org/')
# Tipos de datos de schema.org: aparecen como valores literales, no como @type de nodos.
_KEYWORDS = {'@context', '@type', '@id', '@graph', '@value', '@language', '@list', '@reverse'}
_CONTRADICCION_IGNORA = {'@context'}
_MENCION = {'@type', '@id', 'name', 'url'}


def bloques(html: str) -> list[str]:
    return SCRIPT_RE.findall(html)


def _tipos(node: dict) -> list[str]:
    t = node.get('@type')
    items = t if isinstance(t, list) else [t] if t is not None else []
    return [SCHEMA_PREFIX.sub('', x) if isinstance(x, str) else x for x in items]


def nodos(value, ruta='$'):
    """(ruta, nodo) de todos los objetos, en profundidad."""
    if isinstance(value, list):
        for i, item in enumerate(value):
            yield from nodos(item, f'{ruta}[{i}]')
    elif isinstance(value, dict):
        yield ruta, value
        for k, v in value.items():
            if k not in ('@context',):
                yield from nodos(v, f'{ruta}.{k}')


def _lista(v):
    return v if isinstance(v, list) else [v] if v is not None else []


def _texto(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _nombre(v) -> bool:
    """Autor válido: texto, nodo con name o referencia @id a un nodo descrito en otro sitio del grafo."""
    if _texto(v):
        return True
    return isinstance(v, dict) and (_texto(v.get('name')) or _texto(v.get('@id')))


def _vocab_errores(ruta, node, out):
    vocab = schemaorg_vocab.cargar()
    tipos = _tipos(node)
    conocidos = []
    for t in tipos:
        if not isinstance(t, str) or t not in vocab['tipos']:
            out.append(('tipo-desconocido', f'{ruta}: @type {t!r}'))
        else:
            conocidos.append(t)
    dominio = set()
    for t in conocidos:
        dominio |= schemaorg_vocab.ancestros(t)
    for prop, valor in node.items():
        if prop in _KEYWORDS or prop.startswith('@'):
            continue
        clave = SCHEMA_PREFIX.sub('', prop)
        # Anotaciones de acciones potenciales (query-input, url-output...): https://schema.org/docs/actions.html
        if re.search(r'-(input|output)$', clave):
            continue
        if clave not in vocab['propiedades']:
            out.append(('propiedad-desconocida', f'{ruta}: {prop} en {"/".join(map(str, tipos)) or "sin tipo"}'))
            continue
        # Un papel repite la propiedad que lo enlaza: «actor» → PerformanceRole → «actor» (https://schema.org/Role).
        if 'Role' in dominio and re.search(rf'\.{re.escape(clave)}(?:\[\d+\])?$', ruta):
            continue
        dom = vocab['propiedades'][clave]
        if conocidos and dom and not dominio.intersection(dom):
            out.append(('propiedad-fuera-de-tipo', f'{ruta}: {prop} no aplica a {"/".join(conocidos)}'))
        for v in _lista(valor):
            if isinstance(v, str) and SCHEMA_PREFIX.match(v):
                miembro = SCHEMA_PREFIX.sub('', v).strip('/')
                if miembro not in vocab['miembros'] and miembro not in vocab['tipos']:
                    out.append(('enumeracion-desconocida', f'{ruta}.{prop}: {v}'))


def _google_errores(ruta, node, out):
    tipos = set(_tipos(node))
    # Una edición en workExample hereda título y autor de la obra (Google: @id, isbn/bookFormat, url).
    edicion = re.search(r'\.workExample(\[\d+\])?$', ruta) is not None
    if 'Book' in tipos and set(node) - {'@type', '@id'} and not edicion:
        if not _texto(node.get('name')):
            out.append(('book-sin-name', ruta))
        # Obra colectiva (antología): basta editor o contributor; inventar un autor sería contradecir la página.
        autores = _lista(node.get('author')) or _lista(node.get('editor')) or _lista(node.get('contributor'))
        # Una mención (solo @type, @id, name, url: un libro de la saga sin ficha, el tema de un artículo) no es una
        # entidad descrita aquí: su ficha está en su url.
        if (autores or set(node) - _MENCION) and not (autores and all(_nombre(a) for a in autores)):
            out.append(('book-sin-author', ruta))
    if 'Book' in tipos:
        for i, w in enumerate(_lista(node.get('workExample'))):
            if isinstance(w, dict) and not (_texto(w.get('isbn')) or _texto(w.get('bookFormat')) or w.get('@id')):
                out.append(('book-edicion-sin-isbn-ni-formato', f'{ruta}.workExample[{i}]'))
    if 'BreadcrumbList' in tipos:
        items = _lista(node.get('itemListElement'))
        if not items:
            out.append(('breadcrumb-vacia', ruta))
        for i, it in enumerate(items):
            r = f'{ruta}.itemListElement[{i}]'
            if not isinstance(it, dict) or 'ListItem' not in _tipos(it):
                out.append(('breadcrumb-sin-listitem', r))
                continue
            if it.get('position') != i + 1:
                out.append(('breadcrumb-posicion', f'{r}: position {it.get("position")!r}, esperado {i + 1}'))
            item = it.get('item')
            nombre = it.get('name') or (item.get('name') if isinstance(item, dict) else None)
            if not _texto(nombre):
                out.append(('breadcrumb-sin-name', r))
            if i < len(items) - 1 and not (_texto(item) or (isinstance(item, dict) and _texto(item.get('@id') or item.get('url')))):
                out.append(('breadcrumb-sin-item', r))
    if 'FAQPage' in tipos:
        preguntas = _lista(node.get('mainEntity'))
        if not preguntas:
            out.append(('faq-sin-preguntas', ruta))
        for i, q in enumerate(preguntas):
            r = f'{ruta}.mainEntity[{i}]'
            if not isinstance(q, dict) or 'Question' not in _tipos(q) or not _texto(q.get('name')):
                out.append(('faq-pregunta-invalida', r))
                continue
            a = q.get('acceptedAnswer')
            a = a[0] if isinstance(a, list) and a else a
            if not (isinstance(a, dict) and 'Answer' in _tipos(a) and _texto(a.get('text'))):
                out.append(('faq-sin-respuesta', r))
    if tipos & {'Person', 'Organization', 'Corporation', 'NewsMediaOrganization'} and not node.get('@id', '').startswith('_:'):
        es_ref = set(node) <= {'@type', '@id'}
        if not es_ref and not _texto(node.get('name')):
            out.append(('persona-u-organizacion-sin-name', ruta))
    if 'ItemList' in tipos:
        items = _lista(node.get('itemListElement'))
        for i, it in enumerate(items):
            r = f'{ruta}.itemListElement[{i}]'
            if isinstance(it, dict) and 'ListItem' in _tipos(it):
                if not isinstance(it.get('position'), int):
                    out.append(('itemlist-sin-position', r))
                if not (it.get('url') or it.get('item')):
                    out.append(('itemlist-sin-url-ni-item', r))
        n = node.get('numberOfItems')
        if isinstance(n, int) and items and n < len(items):
            out.append(('itemlist-numberofitems', f'{ruta}: numberOfItems {n} < {len(items)} elementos'))
    if 'Offer' in tipos:
        if node.get('price') in (None, '') or not _texto(node.get('priceCurrency')):
            out.append(('offer-sin-precio-o-moneda', ruta))
        else:
            try:
                float(str(node['price']).replace(',', '.'))
            except ValueError:
                out.append(('offer-precio-no-numerico', f'{ruta}: {node["price"]!r}'))
    if 'AggregateRating' in tipos or 'Review' in tipos:
        out.append(('valoracion-en-jsonld', ruta))


def _firma(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False)


def errores_pagina(textos: list[str]) -> list[tuple[str, str]]:
    """Fallos de los bloques JSON-LD de una página."""
    out: list[tuple[str, str]] = []
    por_id: dict[str, list[tuple[str, dict]]] = defaultdict(list)
    breadcrumbs = 0
    firmas = defaultdict(int)
    for n, texto in enumerate(textos, 1):
        firmas[texto.strip()] += 1
        try:
            value = json.loads(texto)
        except ValueError as exc:
            out.append(('json-invalido', f'bloque {n}: {exc}'))
            continue
        if not isinstance(value, (dict, list)):
            out.append(('raiz-invalida', f'bloque {n}'))
            continue
        tops = value if isinstance(value, list) else [value]
        ctx_ok = all(isinstance(t, dict) and isinstance(t.get('@context'), str)
                     and t['@context'].rstrip('/') in ('https://schema.org', 'http://schema.org') for t in tops)
        if not ctx_ok:
            out.append(('sin-contexto-schemaorg', f'bloque {n}'))
        for ruta, node in nodos(value, f'b{n}'):
            if '@graph' in node and set(node) <= {'@context', '@graph'}:
                continue
            if '@type' not in node and set(node) - {'@id', '@context'}:
                # Nodo anónimo sin tipo con datos: schema.org no puede interpretarlo.
                out.append(('nodo-sin-tipo', ruta))
            elif '@type' in node:
                _vocab_errores(ruta, node, out)
                _google_errores(ruta, node, out)
            if 'BreadcrumbList' in _tipos(node):
                breadcrumbs += 1
            nid = node.get('@id')
            if isinstance(nid, str) and set(node) - {'@id', '@type', '@context'}:
                por_id[nid].append((ruta, node))
    if breadcrumbs > 1:
        out.append(('breadcrumb-duplicada', f'{breadcrumbs} BreadcrumbList'))
    for texto, veces in firmas.items():
        if veces > 1:
            out.append(('bloque-duplicado', f'{veces} bloques idénticos ({texto[:60]}...)'))
    for nid, defs in por_id.items():
        if len(defs) < 2:
            continue
        valores: dict[str, set[str]] = defaultdict(set)
        for _, node in defs:
            for k, v in node.items():
                if k not in _CONTRADICCION_IGNORA:
                    valores[k].add(_firma(v))
        for k, vs in valores.items():
            if len(vs) > 1 and k != '@type':
                out.append(('id-contradictorio', f'{nid}: {k} con {len(vs)} valores distintos'))
    return out


def libros(textos: list[str], url: str | None = None) -> list[dict]:
    """Nodos Book con name, para comparar con el HTML visible; con `url`, solo el Book cuya `url` es la de la página."""
    out = []
    for texto in textos:
        try:
            value = json.loads(texto)
        except ValueError:
            continue
        for _, node in nodos(value):
            if 'Book' in _tipos(node) and _texto(node.get('name')):
                if url is None or node.get('url') == url:
                    out.append(node)
    return out


# --- Paridad con el HTML visible (Book de la propia ficha) ---

def visible(html: str) -> str:
    html = re.sub(r'<(script|style|noscript|template)\b[\s\S]*?</\1>', ' ', html, flags=re.I)
    return ' '.join(htmllib.unescape(re.sub(r'<[^>]+>', ' ', html)).split())


def h1(html: str) -> str:
    m = re.search(r'<h1\b[^>]*>([\s\S]*?)</h1>', html, re.I)
    return ' '.join(htmllib.unescape(re.sub(r'<[^>]+>', ' ', m.group(1))).split()) if m else ''


def norm(s: str) -> str:
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode().casefold()
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', s).split())


def paridad(html: str, libros: list[dict]) -> list[tuple[str, str]]:
    out = []
    if not libros:
        return out
    # 31/12: una vez por página; se recalculaba por cada precio y fecha (dos tercios del contrato, que no acabó en 900 s).
    pagina = visible(html)
    texto = norm(pagina)
    titulo = norm(h1(html))
    b = libros[0]
    nombre = norm(b.get('name'))
    if titulo and nombre and nombre not in titulo and titulo not in nombre:
        out.append(('paridad-titulo', f'h1 {h1(html)!r} vs name {b.get("name")!r}'))
    for a in _lista(b.get('author')):
        n = a.get('name') if isinstance(a, dict) else a
        if isinstance(n, str) and norm(n) not in texto:
            out.append(('paridad-autor', n))
    nodos = [b] + [w for w in _lista(b.get('workExample')) if isinstance(w, dict)]
    for nd in nodos:
        # El ISBN es un identificador, no una afirmación sobre el libro: puede ir en el JSON-LD sin estar en el texto
        # (las fichas lo llevan en la URL y en la portada). Main-contratos 23/12: 21.247 fichas en rojo por exigirlo.
        for of in _lista(nd.get('offers')):
            if isinstance(of, dict) and of.get('price') not in (None, ''):
                p = str(of['price']).replace('.', ',')
                if p not in pagina and str(of['price']) not in pagina:
                    out.append(('paridad-precio', f'{of["price"]} {of.get("priceCurrency", "")}'))
        fecha = str(nd.get('datePublished') or '')
        if fecha[:4].isdigit() and fecha[:4] not in pagina:
            out.append(('paridad-fecha', fecha))
    return out
