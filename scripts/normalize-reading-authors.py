#!/usr/bin/env python3
"""Una persona por autor en el catálogo de lecturas.

Aplica `split_authors` a los libros ya publicados («A / B», «A y B», usuarios de redes y nombres
repetidos). Las fichas bibliográficas que se quedan sin libros se retiran, y las nuevas se crean
con la misma función que usa la ingesta. Las biografías manuales no se tocan.
Cada ficha retirada queda anotada en `data/reading-author-retirements.json` con las fichas que la
sustituyen; el control de enlaces (qa/findability-inventory.mjs) acepta su baja si existen, y
su página se borra para que el build no la tome por una ficha huérfana.
`--check` falla si queda algo por normalizar (contrato de datos).
"""
from __future__ import annotations

import argparse
import collections
import difflib
import json
import re
import sys
from datetime import date
from pathlib import Path
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RETIREMENTS = ROOT / 'data/reading-author-retirements.json'
AUTHOR_URL = '/recomendaciones/autores/{}/'
sys.path.insert(0, str(ROOT / 'scripts'))

from amazon_autores import quitar_id_compartido  # noqa: E402
from reading_intake_core import _name_words, persona_unica, author_index, canonical_authors, display_author, grafia_de_ficha, NOMBRE_DE_SELLO, separar_homonimos, sin_editorial_firmante, split_authors, unify_spellings  # noqa: E402
from reading_intake_fetch import write_if_changed  # noqa: E402
from reading_intake_pipeline import alta_autores, update_authors  # noqa: E402
from reading_normalizar import firma_limpia  # noqa: E402
from reading_ratings_refresh import write_changed  # noqa: E402


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def resolve_heir_chains(payload):
    """Una ficha ya retirada puede haber sido heredera de otra anterior: la baja antigua pasa a apuntar a las
    herederas de la nueva, y nunca a una página que ya no existe."""
    heirs_of = {r['url']: r['sustituidaPor'] for r in payload['retiradas']}

    def live(url, path=()):
        if url not in heirs_of or url in path:
            return [url]
        return [h for heir in heirs_of[url] for h in live(heir, path + (url,))]

    for record in payload['retiradas']:
        record['sustituidaPor'] = sorted({h for heir in record['sustituidaPor'] for h in live(heir, (record['url'],))} - {record['url']})


def sanear_bajas(authors, check=False):
    """Deja las bajas anotadas como el registro de fichas de hoy, haya o no grafías que unificar. Devuelve las que cambian.

    Corre en cada carga: una heredera que se va por otra causa (su libro se retira) dejaba la baja apuntando a una página que
    ya no existe, y nadie la volvía a mirar (27/12: antonio-chica-ortega y j-p-romero costaron una vuelta con 6 sondas).
    Sin herederas la baja se queda: su dirección sigue redirigiendo, al índice de autores (reparto_workers.reglas_retiradas).
    """
    if not RETIREMENTS.exists():
        return []
    payload = read(RETIREMENTS)
    antes = {r['url']: list(r['sustituidaPor']) for r in payload['retiradas']}
    vivas = {AUTHOR_URL.format(a['slug']) for a in authors['autores']}
    # Una ficha que vuelve a estar viva ya no es una baja. Con «Rafael» retirado a favor de «Dr. Rafael» y al día siguiente al
    # revés, las dos se quedaban sin sustituta y las dos direcciones acababan en el índice de autores (26/12).
    payload['retiradas'] = [r for r in payload['retiradas'] if r['url'] not in vivas]
    resolve_heir_chains(payload)
    for record in payload['retiradas']:
        record['sustituidaPor'] = [h for h in record['sustituidaPor'] if h in vivas]
    despues = {r['url']: r['sustituidaPor'] for r in payload['retiradas']}
    cambian = sorted(url for url in antes if despues.get(url) != antes[url])
    if cambian and not check:
        write(RETIREMENTS, payload)
    return cambian


def trasladar_textos(authors, root=ROOT):
    """El texto propio de una ficha retirada pasa a su heredera si es una sola y no tiene el suyo. Devuelve {vieja: nueva}.

    El build busca el texto por la dirección de la ficha: al unir dos grafías, la que se quedaba salía sin biografía, sin
    recomendaciones y sin preguntas aunque ya estuvieran escritas (28/12: Carlos Blanco, Cabeza de Vaca y Sergio Mira)."""
    carpeta, registro = root / 'data/reading-author-texts', root / RETIREMENTS.relative_to(ROOT)
    if not registro.exists():
        return {}
    vivas = {a['slug']: a['nombre'] for a in authors['autores']}
    movidos = {}
    for baja in read(registro)['retiradas']:
        vieja, herederas = baja['url'].strip('/').split('/')[-1], baja['sustituidaPor']
        # El texto de un sello que firmaba por error no es la biografía de la persona que lo sustituye (02/01: Xarpa Books).
        if len(herederas) != 1 or vieja in vivas or NOMBRE_DE_SELLO.search(baja.get('nombre', '')):
            continue
        nueva = herederas[0].strip('/').split('/')[-1]
        origen, destino = carpeta / f'{vieja}.json', carpeta / f'{nueva}.json'
        if nueva not in vivas or not origen.is_file() or destino.exists():
            continue
        write_if_changed(destino, {**read(origen), 'slug': nueva})
        origen.unlink()
        movidos[vieja] = nueva
    return movidos


def trasladar_respaldo(authors, root=ROOT):
    """La comprobación del Wikidata de una ficha pasa a la que hereda ese identificador. Devuelve {ficha: origen}.

    `heredar_datos` lleva el identificador, pero la comprobación se guarda aparte y por dirección: seguía apuntada a la
    retirada y la heredera enlazaba un Wikidata sin respaldo (30/12: 9 fichas, sameAs en rojo). Solo desde una ficha
    retirada en su favor o desde otra grafía decidida de la misma persona: «Kishimoto» llevaba el de otro autor."""
    ruta, registro = root / 'data/reading-authors-wikidata.json', root / RETIREMENTS.relative_to(ROOT)
    if not ruta.exists():
        return {}
    informe = read(ruta)
    slug = lambda url: url.strip('/').split('/')[-1]  # noqa: E731
    origenes = collections.defaultdict(list)
    for baja in read(registro)['retiradas'] if registro.exists() else ():
        for heredera in baja['sustituidaPor']:
            origenes[slug(heredera)].append(slug(baja['url']))
    personas = collections.defaultdict(list)
    for a in authors['autores']:
        personas[persona_unica(a['nombre'])].append(a['slug'])
    pasados = {}
    for a in authors['autores']:
        qid, fila = a.get('wikidata'), informe.get(a['slug']) or {}
        if not qid or fila.get('qid') or qid in fila.get('descartados', ()):
            continue
        origen = next((s for s in origenes[a['slug']] + personas[persona_unica(a['nombre'])]
                       if (informe.get(s) or {}).get('qid') == qid), None)
        if origen:
            # Solo lo que respalda la identidad; las marcas de búsquedas (foto, premios…) son de cada ficha.
            informe[a['slug']] = {**{k: v for k, v in fila.items() if k == 'descartados'},
                                  **{k: v for k, v in informe[origen].items()
                                     if k in ('qid', 'motivo', 'fecha', 'ids', 'descripcion')}}
            pasados[a['slug']] = origen
    if pasados:
        ruta.write_text(json.dumps(informe, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8', newline='')
    return pasados


def record_retirements(retired, changed, authors, today):
    slugs = {a['nombre']: a['slug'] for a in authors['autores']}
    vivas = {AUTHOR_URL.format(slug) for slug in slugs.values()}
    payload = read(RETIREMENTS) if RETIREMENTS.exists() else {'retiradas': []}
    known = {r['url'] for r in payload['retiradas']}
    for author in retired:
        url = AUTHOR_URL.format(author['slug'])
        # Heredan las firmas que sustituyen a la retirada, no los coautores que ya estaban en el libro (30/12: «Rossis
        # Alfo» apuntaba también a Vicente del Rosario). Si en ningún libro aparece una firma nueva, los que quedan.
        cambios = [(set(old), set(new)) for _, old, new in changed if author['nombre'] in old]
        nombres = set().union(*(new - old for old, new in cambios)) or set().union(*(new for _, new in cambios))
        heirs = sorted({AUTHOR_URL.format(slugs[n]) for n in nombres if n in slugs})
        # La ficha nueva puede heredar la misma dirección («Stanislaw Lem» → «Stanisław Lem»): sigue viva, no es una baja.
        if url not in known and url not in vivas and heirs:
            payload['retiradas'].append({'url': url, 'nombre': author['nombre'], 'retirada': today,
                                         'sustituidaPor': heirs})
    payload['retiradas'].sort(key=lambda r: r['url'])
    write(RETIREMENTS, payload)
    sanear_bajas(authors)
    return {r['url'] for r in read(RETIREMENTS)['retiradas']}


def remove_retired_pages(retired, recorded, root=ROOT):
    """Borra la página de cada ficha retirada con sustitutas anotadas.

    Sin sustitutas no hay baja anotada: la página se queda y el build la señala para revisarla.
    """
    removed = []
    for author in retired:
        url = AUTHOR_URL.format(author['slug'])
        page = root / url.strip('/') / 'index.html'
        if url in recorded and page.exists():
            page.unlink()
            if not any(page.parent.iterdir()):
                page.parent.rmdir()
            removed.append(url)
    return removed


PARTICULAS = {'de', 'del', 'la', 'las', 'los'}


def misma_persona(palabras):
    """True si las firmas (en palabras plegadas) pueden ser una persona, dado que ya comparten identificador: el mismo
    apellido final y un nombre compatible, o una que continúa a la otra con un apellido más («Haizea López» / «Haizea
    López Martínez»). Una firma conjunta («Sonia Calaza López e Ixusko Ordeñana», «Milo Manara Jean-Pierre Enard»)
    continúa a la de su primera persona y no es ella; «Hans» y «Martina Thörn Durefelt» son un matrimonio (26/12)."""
    if any(len(p) < 2 for p in palabras):
        return False
    larga = max(palabras, key=len)
    if any({'y', 'e', 'i', 'and'} & set(larga[len(p):]) for p in palabras):
        return False
    if all(larga[:len(p)] == p and len([w for w in larga[len(p):] if w not in PARTICULAS]) <= 1 for p in palabras):
        return True
    return len({p[-1] for p in palabras}) == 1 and (
        len({p[0][0] for p in palabras}) == 1 or all(set(p) <= set(larga) for p in palabras))


TITULOS = {'md', 'mph', 'phd', 'mba', 'msc', 'dr', 'dra', 'op', 'sj', 'osb', 'ocd', 'ofm'}
# Comparten identificador y está bien así: quien firma a propósito con dos nombres, o una pareja con un solo perfil de
# Amazon. Son dos fichas; no hay nada que unir ni que avisar.
FIRMAS_DISTINTAS = [
    {'Geronimo Stilton', 'Elisabetta Dami'}, {'J.K. Rowling', 'Robert Galbraith'}, {'Benjamin Black', 'John Banville'},
    {'Jean Giraud', 'MOEBIUS'}, {'Amelia Mayo', 'Júlia Díez'}, {'Benedicto XVI', 'Joseph Ratzinger'},
    {'El Torres', 'Juan Antonio Torres García'}, {'Tres Iniciados', 'William Walker Atkinson'},
    {'Cyndarion', 'Cyndarion y Galitica'}, {'Luis Fresno', 'Fresno, Carlos y Luis'},
    {'Ricarda Jordan', 'Sarah Lark'}, {'Buronson', 'Sho Fumimura'}, {'Pierdomenico Baccalario', 'Ulysses Moore'},
]


def misma_firma(una, otra, *, wikidata=False):
    """True si dos firmas que ya comparten identificador son la misma persona escrita de dos maneras (28/12: 37 parejas
    avisaban en cada carga y había que decidirlas a mano). Además de `misma_persona`: una errata o una transcripción
    («Lewis Caroll», «Dostoyevski»), un título académico al final («Marc S. Sabatine, MD, MPH»), un segundo nombre y
    un segundo apellido a la vez («Fernando Cabal» / «Fernando Luis Cabal Riera») y, solo si el identificador es de
    Wikidata, el segundo apellido con «y» («José Zorrilla y Moral»). Un coautor siempre trae nombre y apellido."""
    a, b = ([w for w in _name_words(n)] for n in (una, otra))
    for palabras in (a, b):
        while len(palabras) > 2 and palabras[-1] in TITULOS:
            palabras.pop()
    if a == b or misma_persona([a, b]):
        return True
    if len(a) < 2 or len(b) < 2:
        return False
    corta, larga = sorted((a, b), key=len)
    if a[0] == b[0] and difflib.SequenceMatcher(None, ''.join(a), ''.join(b)).ratio() >= 0.9 and len(larga) - len(corta) <= 1:
        return True
    if {'y', 'e', 'i', 'and'} & set(larga):
        cola = larga[len(corta):]
        return wikidata and larga[:len(corta)] == corta and len(cola) == 2 and cola[0] in {'y', 'e', 'i'}
    if corta[0] == larga[0] and len(larga) - len(corta) == 2 and corta[-1] == larga[-2] and larga[1] != corta[1]:
        return corta[1:] == larga[2:-1]
    return False


def letra_perdida(nombre, entero):
    """True si `nombre` es `entero` sin sus letras con tilde o eñe: «Eva Muoz» / «Eva Muñoz», «Ana Prez» / «Ana Pérez
    (nacídramática)». Solo entre fichas con el mismo identificador: «Mara Torres» y «María Torres» son dos personas
    (27/12)."""
    def solo_ascii(n):
        return [c for c in re.sub(r'\([^)]*\)', '', n).casefold() if c.isascii() and c.isalpha()]
    return nombre.isascii() and not entero.isascii() and solo_ascii(nombre) == solo_ascii(entero)


def mismo_identificador(authors, cuenta, firmas=()):
    """{nombre: nombre} de fichas bibliográficas distintas con el mismo Wikidata o el mismo autor de Amazon.

    24/12: 15 personas tenían dos fichas con el mismo identificador. El identificador solo no basta: «Kishimoto» (una
    comedia romántica) llevaba el de Masashi Kishimoto. Se pide además que los nombres casen
    (`misma_firma`) y que no firmen juntos ningún libro (`firmas`: los autores de cada uno); lo demás lo avisa el
    control y se decide en `AUTORES_UNIFICADOS`. Gana la elegida allí y, si no, la de más libros: el 28/12 «Marta del
    Riego Anta» acabó como «Marta del Riego», al revés de lo decidido, y el contrato apartó el libro."""
    mapping, avisos = {}, []
    for campo in ('wikidata', 'amazon_autor_id'):
        grupos = collections.defaultdict(list)
        for a in authors['autores']:
            if a.get(campo) and cuenta.get(a['nombre']):
                grupos[a[campo]].append(a)
        for ident, fichas in grupos.items():
            if len(fichas) < 2:
                continue
            nombres = {a['nombre'] for a in fichas}
            # La grafía entera gana aunque tenga menos libros.
            rotas = {a['nombre']: b['nombre'] for a in fichas for b in fichas
                     if a.get('tipo') == 'bibliografico' and letra_perdida(a['nombre'], b['nombre'])}
            if rotas:
                mapping.update(rotas)
                fichas = [a for a in fichas if a['nombre'] not in rotas]
                nombres -= rotas.keys()
                if len(fichas) < 2:
                    continue
            # Cada ficha se compara con la que se queda: en un grupo de tres se unen las que casan y se avisa del resto.
            juntas = any(len(nombres & set(f)) > 1 for f in firmas)
            best = min(fichas, key=lambda a: (a.get('tipo') == 'bibliografico', persona_unica(a['nombre']) != a['nombre'],
                                              -cuenta[a['nombre']], a['nombre']))
            quedan = [best['nombre']]
            for a in fichas:
                if a is best or mapping.get(a['nombre']) == best['nombre']:
                    continue
                if (not juntas and a.get('tipo') == 'bibliografico'
                        and misma_firma(a['nombre'], best['nombre'], wikidata=campo == 'wikidata')):
                    mapping[a['nombre']] = best['nombre']
                else:
                    quedan.append(a['nombre'])
            if len(quedan) > 1 and not any(set(quedan) <= f for f in FIRMAS_DISTINTAS):
                avisos.append(f'{campo} {ident}: ' + ' / '.join(sorted(quedan)))
    # Una cadena A → B → C por dos identificadores acaba en la última ficha.
    for origen in list(mapping):
        vistos = {origen}
        while mapping[origen] in mapping and mapping[origen] not in vistos:
            vistos.add(mapping[origen])
            mapping[origen] = mapping[mapping[origen]]
    return {o: d for o, d in mapping.items() if o != d}, avisos


def work_key(book, names):
    """La clave que el contrato de datos exige única: título y autores."""
    return book['titulo'].strip().casefold(), tuple(sorted(n.strip().casefold() for n in names))


def unify_variants(catalogue, authors):
    """Una grafía por persona en todo el catálogo: «Andres Guinaldo» y «Andrés Guinaldo» (1 libro cada una) no
    llegaban a ficha (pide 2) y «Hyuganatsu»/«Hyūga Natsu» tenían dos. Devuelve (id, antes, después) por libro cambiado."""
    books = [b for b in catalogue['libros'] if b['estado'] == 'publicado']
    mapping = unify_spellings([b['autores'] for b in books], [a['nombre'] for a in authors['autores']],
                              [a['nombre'] for a in authors['autores'] if a.get('tipo') != 'bibliografico'],
                              [a['nombre'] for a in authors['autores'] if a.get('wikidata')])
    cuenta = collections.Counter(mapping.get(n, n) for b in books for n in b['autores'])
    iguales, avisos = mismo_identificador(authors, cuenta, [b['autores'] for b in books if len(b['autores']) > 1])
    for aviso in avisos:
        print(f'::warning::Dos fichas de autor con el mismo identificador y nombres distintos ({aviso}): '
              'unirlas en AUTORES_UNIFICADOS o corregir el identificador')
    mapping = {**iguales, **{n: iguales.get(d, d) for n, d in mapping.items()}}
    taken = {}
    for b in books:  # la edición que ya pasó a borrador no impide corregir la firma de la que se queda
        taken[work_key(b, b['autores'])] = taken.get(work_key(b, b['autores']), 0) + 1
    changed = []
    for book in books:
        fixed = list(dict.fromkeys(mapping.get(n, n) for n in book['autores']))
        if fixed != book['autores']:
            # Si al unificar la grafía dos ediciones quedaran con el mismo título y autores, la segunda se queda
            # como estaba: el contrato las pide en una sola ficha y eso lo decide la carga, no esta normalización.
            old, new = work_key(book, book['autores']), work_key(book, fixed)
            if new != old and new in taken:
                continue
            taken[old] -= 1
            if not taken[old]:
                del taken[old]
            taken[new] = taken.get(new, 0) + 1
            changed.append((book['id'], book['autores'], fixed))
            book['autores'] = fixed
    return changed


# Lo que describe a la ficha y no a la persona: lo rehace la ficha que se queda.
PROPIO_DE_LA_FICHA = {'nombre', 'slug', 'tipo', 'descripcion', 'fuentes', 'fecha_verificacion', 'identificadores'}


def heredar_datos(retired, changed, authors):
    """La ficha que se queda recibe lo que solo tenía la retirada: foto, biografía, nacimiento, autor de Amazon.

    26/12: al unir «Flavia Company i Navau» con «Flavia Company» se perdían su foto y su biografía. Solo si la firma se
    sustituye una a una y ningún identificador las desmiente (dos Wikidata distintos son dos personas)."""
    fichas = {a['nombre']: a for a in authors['autores']}
    destino = collections.defaultdict(set)
    for _, old, new in changed:
        for nombre in old:
            if nombre not in new:
                destino[nombre] |= set(new) - set(old) if len(old) == len(new) else {None}
    heredado = {}
    for vieja in retired:
        nombres = destino.get(vieja['nombre'], set())
        nueva = fichas.get(next(iter(nombres))) if len(nombres) == 1 else None
        if not nueva or any(vieja.get(k) and nueva.get(k) and vieja[k] != nueva[k] for k in ('wikidata', 'nacimiento')):
            continue
        # Lo de Amazon es un bloque (identificador, biografía, libros, fecha): se lleva entero o no se lleva.
        otro_amazon = nueva.get('amazon_autor_id') not in (None, vieja.get('amazon_autor_id'))
        claves = [k for k in vieja if k not in PROPIO_DE_LA_FICHA and k not in nueva
                  and not (otro_amazon and k.startswith('amazon_'))]
        for k in claves:
            nueva[k] = vieja[k]
        ids = {**vieja.get('identificadores', {}), **nueva.get('identificadores', {})}
        if ids:
            nueva['identificadores'] = ids
        if claves:
            heredado[nueva['nombre']] = claves
    return heredado


def rename_in_descriptions(catalogue, changed):
    """La descripción breve generada repite la firma («Unholy Blood 01, de Lim Lina»): al cambiar la grafía de una
    persona, cambia también ahí. Solo cuando la firma se sustituye una a una (no al partir «A / B» en dos)."""
    books = {b['id']: b for b in catalogue['libros']}
    for ident, old, new in changed:
        book = books[ident]
        text = book.get('descripcion_breve')
        if text and set(new) < set(old):  # una firma que sobraba: «de Antonio Manuel, Manuel Antonio Rubio Sánchez»
            for sobra in set(old) - set(new):
                text = text.replace(f'{sobra}, ', '', 1)
            book['descripcion_breve'] = text
            continue
        if not text or len(old) != len(new):
            continue
        for before, after in zip(old, new):
            if before != after:
                text = text.replace(before, after)
        book['descripcion_breve'] = text


FIN_FIRMA = re.compile(r'\. (?=Edición de |Consta de |La editorial |Publicación editorial)')


def firma_de_la_descripcion(catalogue):
    """La descripción breve («Título, de Firma. Edición de…») dice los mismos autores que el libro. Se generaba con la
    firma de la tienda y se quedaba con ella («de Vvaa Vvaa», «de Laura Fernandez»): 704 libros el 30/12/2026."""
    cambiados = []
    for book in catalogue['libros']:
        text, inicio = book.get('descripcion_breve') or '', f"{book.get('titulo')}, de "
        fin = FIN_FIRMA.search(text, len(inicio)) if text.startswith(inicio) and book.get('autores') else None
        firma = ', '.join(book.get('autores') or [])
        if fin and text[len(inicio):fin.start()] != firma:
            book['descripcion_breve'] = inicio + firma + text[fin.start():]
            cambiados.append(book['id'])
    return cambiados


def corregir_grafia_de_fichas(catalogue, authors):
    """Renombra la ficha mal escrita («Lope De Vega») y la firma de sus libros, sin cambiar su dirección. La firma del
    libro sigue siempre a la ficha (`canonical_authors`), así que corregir solo el libro no servía: 24 obras de Lope
    salían con la grafía mala aunque la tabla tuviera la buena (26/12). La ficha pasa por la misma limpieza que la firma
    del libro: si no, le devolvía lo que `normalizar_autores` acababa de quitar («Anna MILBOURNE», «Auto Laura Cosci»;
    27/12, 33 fichas). Devuelve (id, antes, después) por libro."""
    ocupados = {a['nombre'] for a in authors['autores']}
    nuevo = {}
    for a in authors['autores']:
        bueno = grafia_de_ficha(firma_limpia(a['nombre']))
        if bueno != a['nombre'] and bueno not in ocupados:
            nuevo[a['nombre']] = bueno
            ocupados.add(bueno)
            if isinstance(a.get('descripcion'), str):
                a['descripcion'] = a['descripcion'].replace(a['nombre'], bueno)
            a['nombre'] = bueno
    changed = []
    for book in catalogue['libros']:
        fixed = [nuevo.get(n, n) for n in book['autores']]
        if fixed != book['autores']:
            changed.append((book['id'], book['autores'], fixed))
            book['autores'] = fixed
    return changed, nuevo


def normalizar():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    cat_path, auth_path = ROOT / 'data/reading-catalogue.json', ROOT / 'data/reading-authors.json'
    catalogue, authors = catalogue_store.load(cat_path), read(auth_path)
    changed, renombradas = corregir_grafia_de_fichas(catalogue, authors)
    indice = author_index([display_author(a['nombre']) for a in authors['autores']])  # las fichas ya corregidas, como se muestran
    taken = collections.Counter(work_key(b, b['autores']) for b in catalogue['libros'])
    for book in catalogue['libros']:
        fixed = separar_homonimos(book['id'], canonical_authors(split_authors(book['autores']), indice))
        fixed = sin_editorial_firmante(fixed, book.get('editorial'))
        if fixed != book['autores']:
            # Como en `unify_variants`: si la grafía de la ficha dejara dos ediciones con el mismo título y autores,
            # esta se queda como estaba (el contrato las pide en una ficha; lo decide la carga). 14/12: isbn-9788419356871.
            old_key, new_key = work_key(book, book['autores']), work_key(book, fixed)
            if new_key != old_key and taken[new_key]:
                continue
            taken[old_key] -= 1
            taken[new_key] += 1
            changed.append((book['id'], book['autores'], fixed))
            book['autores'] = fixed
    split_ids = {ident for ident, _, _ in changed}
    changed += unify_variants(catalogue, authors)
    if args.check:
        for ident, old, new in changed:
            print(f'{ident}: {old} -> {new}')
        for antes, despues in renombradas.items():
            print(f'ficha: {antes} -> {despues}')
        if changed or renombradas:
            print('Autores sin normalizar; ejecutar scripts/normalize-reading-authors.py', file=sys.stderr)
            return 1
        print(f'Autores normalizados: {len(catalogue["libros"])} libros')
        return 0
    # Con cambios las sanea record_retirements, después del alta: antes, una heredera cuya ficha nace en esta pasada se perdía.
    if not changed and not renombradas and (saneadas := sanear_bajas(authors)):
        print(f'Bajas de autor puestas al día con las fichas que hay: {saneadas}')
    sin_id = quitar_id_compartido(authors['autores'], catalogue['libros'])
    if sin_id:
        print('Coautores con el autor de Amazon de otro, retirado: ' + ', '.join(sin_id))
        if not changed and not renombradas:
            write_if_changed(auth_path, authors)
            return 0
    if not changed and not renombradas:
        if descritos := firma_de_la_descripcion(catalogue):
            catalogue_store.save(cat_path, catalogue)
            print(f'Descripciones con la firma del libro: {len(descritos)}')
            return 0
        print('Nada que normalizar')
        return 0
    rename_in_descriptions(catalogue, changed)
    firma_de_la_descripcion(catalogue)
    used = {name for book in catalogue['libros'] for name in book['autores']}
    # Solo se retiran las fichas que este cambio deja sin libros; una huérfana por otra causa (libros en cuarentena)
    # no se toca: su ficha vuelve a servir cuando el libro se libera.
    replaced = {name for _, old, _ in changed for name in old}
    gone = lambda a: a.get('tipo') == 'bibliografico' and a['nombre'] not in used and a['nombre'] in replaced  # noqa: E731
    retired = [a for a in authors['autores'] if gone(a)]
    authors['autores'] = [a for a in authors['autores'] if not gone(a)]
    update_authors(authors, catalogue, [b for b in catalogue['libros'] if b['id'] in split_ids], date.today().isoformat())
    alta_autores(authors, catalogue, date.today().isoformat())  # las grafías unificadas: ficha desde 2 libros, sin sellos
    # Después del alta: la ficha que hereda puede ser nueva («Stanisław Lem» en lugar de «Stanislaw Lem»).
    for nombre, claves in heredar_datos(retired, changed, authors).items():
        print(f'{nombre}: recibe de la ficha retirada {claves}')
    # Mismo serializador que el refresco de precios: conserva el orden de claves del catálogo.
    catalogue_store.save(cat_path, catalogue)
    write_if_changed(auth_path, authors)
    recorded = record_retirements(retired, changed, authors, date.today().isoformat())
    removed = remove_retired_pages(retired, recorded)
    for ident, old, new in changed:
        print(f'{ident}: {old} -> {new}')
    print(f'{len(changed)} libros normalizados; fichas retiradas: {[a["nombre"] for a in retired]}; '
          f'páginas borradas: {removed}')
    return 0


def main():
    codigo = normalizar()
    if '--check' not in sys.argv[1:] and codigo == 0:  # lo último: con las fichas y las bajas ya guardadas
        fichas = read(ROOT / 'data/reading-authors.json')
        for vieja, nueva in trasladar_textos(fichas).items():
            print(f'Texto propio de {vieja}: pasa a {nueva}')
        for nueva, vieja in trasladar_respaldo(fichas).items():
            print(f'Wikidata de {nueva}: comprobado en {vieja}')
    return codigo


if __name__ == '__main__':
    raise SystemExit(main())
