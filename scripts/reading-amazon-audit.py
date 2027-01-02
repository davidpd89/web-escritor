#!/usr/bin/env python3
"""Auditoría continua de Amazon, libro a libro, desde este equipo.

  run       bucle: audita la ficha de Amazon de cada libro publicado (el más antiguo primero), guarda el registro
            en .local y publica a las horas de --publish-at en segundo plano
  publish   aplica el registro a un árbol limpio de origin/main: formatos que faltan, portadas reales y
            data/reading-amazon-audit.json; pruebas locales y PR con el flujo protegido del barrido

Sin cupo de libros: el ritmo lo marca la pausa entre fichas y, si Amazon pide captcha, una espera creciente.
"""
import argparse
import importlib.util
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from ci import proceso  # noqa: E402  (git con plazo en red y árbol entero)
import git_estado  # noqa: E402
import gh_listas  # noqa: E402
import push_rama  # noqa: E402
import amazon_fichas_completas  # noqa: E402
import amazon_fichas_planas  # noqa: E402
import amazon_listados_aplicar  # noqa: E402
import orden_sagas  # noqa: E402
import portada_provisional  # noqa: E402
import reading_normalizar  # noqa: E402
from reading_titles import tidy_title  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402
from reading_amazon_market import FICHA_V, PRECIOS_V, SINOPSIS_V, asin_from_url, audit_book, apply_audit, apply_format_covers, cover_kind, drop_foreign_asins, format_covers_due, fetch_amazon_image, fetch_amazon_page, isbn10, key, replace_cover  # noqa: E402
from sinopsis_google_books import cercania, sinopsis_de  # noqa: E402
from reading_formato_idioma import idiomas_creibles, repara_formato_en_otra_lengua  # noqa: E402
from reading_sinopsis_idioma import codigo_lengua, contradice_castellano, idioma_de  # noqa: E402
from reparar_en_origen import _palabras, fecha_publicacion_imposible  # noqa: E402
from campos_ficha_amazon import PERSONAS_CON_FUENTE  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402
from cerrojo_build_pesado import pid_vivo  # noqa: E402

LOCAL = ROOT / '.local/reading-amazon-audit'
RECORD = LOCAL / 'audit.json'
RECORD_PLANO = LOCAL / 'audit-plano.json'  # fichas leídas sin navegador (scripts/amazon_fichas_planas.py)
# El árbol limpio de origin/main para publicar NO va dentro de LOCAL: desde el 22/12 el lanzador de la tarea enlaza
# LOCAL (junction) a %LOCALAPPDATA%/amazon-fichas-estado, su ruta real queda fuera del repo y reading_catalogue_store
# rechaza el catálogo («Catálogo fuera del repo»). Así no se publicó ninguna auditoría del 22/12 al 24/12.
TREE = ROOT / '.local/reading-amazon-audit-main'
PUBLISHED = 'data/reading-amazon-audit.json'
AUDIT_AFTER = timedelta(days=7)  # un libro auditado bien se repasa cada semana
RETRY_AFTER = timedelta(days=1)  # sin ASIN todavía (la API lo busca cada noche), sin ficha o error: al día siguiente
# Portada provisional cerca de su salida (25/12, .ci/portadas-provisionales-clases-2026-12-25.md): de 2039 libros sin
# cubierta, el 96 % tenía en Amazon «Imagen no disponible» y la recibe días después (3423 portadas llegaron así tras el
# alta). Pero esperaban la cola general: 1274 sin leer nunca, tras ~23 000 libros, y los leídos sin imagen, una semana.
# Los que salen de hoy a COVER_AHEAD o salieron hace menos de COVER_BEHIND van primero y se releen cada COVER_AFTER.
COVER_AFTER = timedelta(days=3)
COVER_AHEAD, COVER_BEHIND = 92, 60
# Segundos entre páginas, además de la navegación humana del lector Edge (carga, mirar, ratón). Eran 15 fijos: con unas
# 800 páginas sin un solo captcha (21-22/12) la pausa era el 40 % del tiempo por ficha. Si Amazon pide captcha, la
# espera creciente del bucle sigue frenando.
# 23/12 (David): solo se abren enlaces y se copia, sin clics; Amazon no pone pegas. Pausa corta; el captcha sigue frenando.
PAUSE = (1, 3)


def pausa():
    return random.uniform(*PAUSE)
MADRID = ZoneInfo('Europe/Madrid')
# Portadas reales por publicación (~65 kB cada una con su miniatura): unas 50 MB por PR; el resto, en la siguiente.
COVERS_PER_PUBLISH = 800
FORMAT_COVERS_PER_PUBLISH = 3000  # Kindle y audiolibro: 4.596 por bajar el 25/12; de una en una, 800 costaban 15 min
COVER_THREADS = 6                 # la descarga espera a la red y PIL suelta el GIL al comprimir
COVER_CHUNK = 60                  # portadas en memoria a la vez


def read_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


TROZO_ESCRITURA = 1 << 20  # caracteres por escritura al guardar un registro


def write_json(path, value):
    """Lo mismo que `json.dumps(value, ensure_ascii=False, indent=2) + '\n'`, escrito por trozos. 26/12/2026: con el
    registro sin navegador de 54 MB la cadena entera eran 202 MB (un emoji la pasa a 4 bytes por carácter), más sus
    bytes, cada 90 s; por trozos el pico se queda en unos MB y tarda lo mismo."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as fh:  # como write_text: CRLF en Windows
        trozo, largo = [], 0
        for parte in json.JSONEncoder(ensure_ascii=False, indent=2).iterencode(value):
            trozo.append(parte)
            largo += len(parte)
            if largo >= TROZO_ESCRITURA:
                fh.write(''.join(trozo))
                trozo, largo = [], 0
        fh.write(''.join(trozo) + '\n')
    tmp.replace(path)


def write_registro(path, nota, libros):
    """El registro publicado, un libro por línea y sin sangrar. 26/12/2026: con 31.000 libros eran 53 MB, 20 de ellos
    espacios; GitHub rechaza un fichero de 100 MB y las altas suman miles por noche. Así ocupa 33 y caben unos 90.000."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('{\n"nota": ' + json.dumps(nota, ensure_ascii=False) + ',\n"libros": {')
        for n, (i, registro) in enumerate(sorted(libros.items())):
            fh.write((',\n' if n else '\n') + json.dumps(i) + ': ' + json.dumps(registro, ensure_ascii=False, separators=(',', ':')))
        fh.write('\n}\n}\n')
    tmp.replace(path)


def git(*args, cwd=ROOT, capture=False):
    if capture:
        return proceso.git(['git', *args], cwd=cwd, check=True, stdout=subprocess.PIPE, text=True, encoding='utf-8').stdout
    proceso.git(['git', *args], cwd=cwd, check=True)


def sin_sinopsis(book):
    return not book.get('sinopsis_breve') and not book.get('sinopsis_completa') and book.get('sinopsis_tipo') != 'resumen_propio'


def sin_categoria(book):
    """Sin el camino de categorías de Amazon el libro no sale al filtrar el catálogo por género; la ficha lo da en sus migas."""
    return not book.get('categorias_amazon')


def sin_precio(book):
    return not any(o.get('precio_centimos') for o in book.get('formatos_compra') or [])




def releer(book, record):
    """Ficha leída con un extractor viejo: la entera (FICHA_V, todos los libros una vez) o la sinopsis o el precio que falta."""
    if record.get('estado') != 'ok':
        return False
    return ((sin_sinopsis(book) and record.get('sinopsis_v') != SINOPSIS_V)
            or (sin_precio(book) and record.get('precios_v') != PRECIOS_V)
            or record.get('ficha_v') != FICHA_V)


def portada_por_llegar(book, today):
    """¿Portada provisional y salida entre hace COVER_BEHIND días y dentro de COVER_AHEAD? (fecha parcial: su día más cercano)."""
    if cover_kind(book) != 'generada':
        return False
    tramo, dias = cercania(book, today)
    return tramo in (0, 1) and dias <= COVER_AHEAD or tramo == 2 and dias <= COVER_BEHIND


def due(data, records, now):
    """Libros publicados por auditar, los que llevan más tiempo sin mirar primero.
    Lo primero, los de portada provisional cerca de su salida (portada_por_llegar), de la fecha más cercana a la más
    lejana, cada COVER_AFTER. Luego los que no tienen sinopsis o precio y cuya ficha aún no se leyó con el extractor que
    los saca (los más cercanos a hoy primero): la API de Amazon no da la descripción y a menudo tampoco el precio; la ficha sí.
    Entre los que nunca se leyeron, los que no tienen sinopsis o categoría de Amazon: solo por la sinopsis, 1.474 libros de
    -30 a +60 días que ya la traían de la editorial quedaban sin categoría detrás de 22.000 del fondo (25/12/2026)."""
    today = now.date()

    def last(b, cubierta):
        r = records.get(b['id'])
        if not r or releer(b, r):
            return ''
        if cubierta and r.get('estado') == 'ok':
            wait = COVER_AFTER
        else:
            wait = AUDIT_AFTER if r.get('estado') in ('ok', 'otra_obra') else RETRY_AFTER
        return None if r['fecha'] > (now - wait).date().isoformat() else r['fecha']  # auditado hace poco: aún no

    def orden(x):
        when, cubierta, b = x
        if cubierta:
            return (0, cercania(b, today), when)
        return (1, when, (not (sin_sinopsis(b) or sin_categoria(b)), cercania(b, today)) if when == '' else (0, (0, 0)))
    books = [(last(b, c), c, b) for b in data['libros'] if b.get('estado') == 'publicado' for c in [portada_por_llegar(b, today)]]
    return [b for _, _, b in sorted((x for x in books if x[0] is not None), key=orden)]


# --- la ficha leída es otro libro (28/12/2026) ----------------------------------------------------------------------
# Amazon agrupa bajo un título ediciones que no son la misma obra: «El Conde de Montecristo» de Edimat (720 páginas) leyó
# una novela gráfica de 56 y heredó su sinopsis y su «ilustrador», y un tomo de Galdós con tres novelas, la sinopsis de
# «Fortunata y Jacinta». Con el mismo ISBN no hay duda; con otro, lo que describe la obra solo entra si nada lo desmiente.
PAGINAS_OTRA_OBRA = 2.5   # 612 frente a 315 es otra maquetación; 720 frente a 56, otro libro
COMIC = re.compile(r'c[oó]mics?\b|manga\b|novelas? gr[aá]ficas?', re.I)
CITA = re.compile(r'[«“"]([^»”"\n]{4,80})[»”"]')
DE_LA_OBRA = ('edad', 'pvp_centimos', 'paginas', 'migas', 'saga', 'serie', 'fecha_publicacion', 'traductores',
              'ilustradores', 'otros_papeles')


def otra_edicion(book, record):
    """True si la ficha leída dice un ISBN y no es el del libro."""
    leido = (record.get('ficha') or {}).get('isbn13')
    return bool(leido and book.get('isbn13') and leido != book['isbn13'])


# «Editorial Alma» y «Editorial Anagrama» no son el mismo sello por compartir «Editorial».
SELLO_GENERICO = frozenset('editorial editoriales edicion ediciones edicions editores editora editor editions edition '
                           'publishing publishers publications press books book libros libro grupo group sa sl slu sau ltd inc llc del las los the and'.split())


def _mismo_sello(book, record):
    leido, propio = (_palabras(x) for x in ((record.get('ficha') or {}).get('editorial'), book.get('editorial')))
    return bool((leido & propio) - SELLO_GENERICO or leido and leido == propio)


def cita_otra_obra(book, texto):
    """La obra que el texto cita entre comillas dos veces o más sin nombrar en ningún sitio la del libro, o None."""
    propias = _palabras(book.get('titulo'))
    if not propias or propias & _palabras(texto):
        return None
    veces = {}
    for cita in CITA.findall(texto):
        if clave := frozenset(_palabras(cita)):
            veces.setdefault(clave, []).append(cita)
    return next((v[0] for v in veces.values() if len(v) >= 2), None)


def ficha_de_otra_obra(book, record):
    """Motivo por el que la ficha leída describe otro libro; None si es la del libro o no se puede asegurar."""
    if not otra_edicion(book, record):
        return None
    ficha = record.get('ficha') or {}
    suyas, leidas = book.get('numero_paginas'), ficha.get('paginas')
    if type(suyas) is int and type(leidas) is int and min(suyas, leidas) > 0:
        if max(suyas, leidas) / min(suyas, leidas) > PAGINAS_OTRA_OBRA:
            return f'{leidas} páginas frente a {suyas}'
    rutas = ' '.join([book.get('titulo') or '', *(r for r in book.get('categorias_amazon') or [] if isinstance(r, str))])
    # Con el mismo sello es otra edición suya mal colocada por Amazon («La bendición del oficial del cielo», Norma).
    if (book.get('categorias_amazon') and not _mismo_sello(book, record)
            and COMIC.search(' '.join(ficha.get('migas') or [])) and not COMIC.search(rutas)):
        return 'la ficha es de un cómic y el libro no'
    if obra := cita_otra_obra(book, record.get('sinopsis_amazon') or ''):
        return f'la sinopsis habla de «{obra}»'
    return None


def con_personas_normalizadas(ficha):
    """La ficha con los nombres como quedan en el libro: «María Garci´a» y «María García» son la misma voz, no otra grabación."""
    ficha = dict(ficha)
    reading_normalizar.normalizar_personas(ficha)
    return ficha


def ficha_aplicable(book, record):
    """La ficha leída sin lo que no es de este libro: de otra obra, nada que la describa; de otra edición de otro sello,
    ni traductores ni ilustradores (cada sello encarga los suyos). Los nombres, escritos como los guarda el catálogo."""
    ficha = con_personas_normalizadas(record.get('ficha') or {})
    fuera = ()
    if ficha_de_otra_obra(book, record):
        fuera = DE_LA_OBRA
    elif otra_edicion(book, record) and not _mismo_sello(book, record):
        fuera = ('traductores', 'ilustradores', 'otros_papeles')
    return {k: v for k, v in ficha.items() if k not in fuera} if fuera else ficha


def retirar_heredado(book, record):
    """Quita del libro lo que ya había tomado de la ficha de otra obra; devuelve los campos retirados. 28/12: con la regla
    puesta en la entrada, 33 libros seguían enseñando la sinopsis, la edad, el precio o la saga del libro ajeno. Solo se
    va lo que tiene esa ficha como fuente o su mismo valor: lo que puso la editorial se queda, y el hueco vuelve a la cola."""
    if not record.get('asin') or not ficha_de_otra_obra(book, record):
        return []
    suyos = con_personas_normalizadas(book)  # el libro guardado puede no haber pasado aún por la carga
    ficha, fuera = con_personas_normalizadas(record.get('ficha') or {}), []
    suya = f"/dp/{record['asin']}"

    def quitar(nombre, *campos):
        for campo in campos:
            book.pop(campo, None)
        fuera.append(nombre)

    if str(book.get('sinopsis_fuente_url') or '').endswith(suya):
        quitar('sinopsis', 'sinopsis_breve', 'sinopsis_completa', 'sinopsis_tipo', 'sinopsis_fuente_url')
    if str(book.get('fuente_edad_url') or '').endswith(suya):
        quitar('edad', 'edad_recomendada', 'fuente_edad_url')
    if book.get('pvp_centimos') and book['pvp_centimos'] == ficha.get('pvp_centimos'):
        quitar('pvp', 'pvp_centimos', 'pvp_fecha_verificacion')
    if book.get('saga_amazon') and book['saga_amazon'] == orden_sagas.saga_corregida(book.get('titulo') or '', saga_ficha(ficha.get('saga'))):
        quitar('saga', 'saga_amazon')
    for campo in ('traductores', 'ilustradores', 'otros_papeles'):
        if suyos.get(campo) and suyos[campo] == ficha.get(campo):
            quitar(campo, campo, campo + '_fuente')
    return fuera


def apply_synopsis(book, record):
    """Sinopsis de la ficha de Amazon para el libro que sigue sin ninguna; 1 si la pone."""
    if record.get('estado') != 'ok' or not sin_sinopsis(book) or not record.get('asin') or record.get('sinopsis_v') != SINOPSIS_V:
        return 0
    if ficha_de_otra_obra(book, record):
        return 0
    textos = sinopsis_de(record.get('sinopsis_amazon') or '')
    if not textos or any(idioma_de(t) for t in textos):
        return 0  # Ficha de Amazon con la sinopsis en otro idioma: el mismo detector que el contrato del catálogo.
    book['sinopsis_breve'], book['sinopsis_completa'] = textos
    book['sinopsis_tipo'] = 'extracto_editorial'
    book['sinopsis_fuente_url'] = f"https://www.amazon.es/dp/{record['asin']}"
    return 1


def listing_turn(barredor, today):
    """Un turno del barredor de listados (scripts/amazon_listados.py): 'captcha', None si no tocaba, u otro estado."""
    if barredor is None:
        return None
    if not barredor.pendiente(today):
        # Novedades leídas: publicar sigue pasando el barrido rápido al listado (amazon_listados.IMPORTAR_CADA y antes
        # de la carga nocturna) y sube lo pendiente cada hora, sin otra tarea ni esperar al final del bucle.
        try:
            barredor.publicar()
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f'Listados sin publicar: {exc}', flush=True)
        return None
    try:
        result = barredor.turno(today)
    except OSError as exc:  # pestaña perdida o red: el siguiente turno abre otra
        print(f'Listado sin leer: {exc}', flush=True)
        return 'error'
    try:
        barredor.publicar(forzar=not barredor.pendiente(today))
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:  # la rama se reintenta en la próxima hora
        print(f'Listados sin publicar: {exc}', flush=True)
    return result


def author_turn(autores, today):
    """Un turno del lector de páginas de autor (scripts/amazon_autores.py): como `listing_turn`."""
    if autores is None or not autores.pendiente(today):
        return None
    try:
        result = autores.turno(today)
    except OSError as exc:
        print(f'Autor sin leer: {exc}', flush=True)
        return 'error'
    try:
        autores.publicar()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f'Autores sin publicar: {exc}', flush=True)
    return result


def suelto_turn(sueltos, today):
    """Un ISBN de la cola sin ruta de Amazon (scripts/amazon_isbn_sueltos.py): como `listing_turn`."""
    if sueltos is None or not sueltos.pendiente(today):
        return None
    try:
        return sueltos.turno(today)
    except OSError as exc:
        print(f'ISBN suelto sin leer: {exc}', flush=True)
        return 'error'


def impreso_turn(sueltos, today):
    """Un impreso sin ISBN en su tarjeta que sale ahora o pronto (Sueltos.impreso_cercano): como `listing_turn`."""
    if sueltos is None or not sueltos.impreso_cercano(today):
        return None
    return suelto_turn(sueltos, today)


def lote_turn(lotes, today):
    """Una búsqueda con 16 libros publicados (scripts/amazon_lotes.py): precio, formatos y valoración al día."""
    if lotes is None or not lotes.pendiente():
        return None
    try:
        return lotes.turno(today)
    except OSError as exc:
        print(f'Lote sin leer: {exc}', flush=True)
        return 'error'


def pantalla_turn(pantalla, today):
    """Una búsqueda de película, serie o banda sonora (scripts/libros_en_pantalla.py), uno de cada TURNO_CADA turnos."""
    if pantalla is None or not pantalla.toca():
        return None
    try:
        return pantalla.turno(today)
    except OSError as exc:
        print(f'Película sin buscar: {exc}', flush=True)
        return 'error'


# Libros que faltan en la web por cada página de listado, autor o impreso. Con 1, el 25/12 abría unos 80 por hora y
# quedaban 1.300: el presente y el futuro son lo primero (David). Sin libros pendientes el turno pasa al siguiente.
NUEVOS_POR_TURNO = 3


def nuevo_turn(nuevos, today):
    """Una tanda de libros del maestro que aún no están en la web (scripts/amazon_fichas_completas.py): como `listing_turn`."""
    if nuevos is None:
        return None
    try:
        nuevos.publicar(today)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:  # se reintenta en la próxima hora
        print(f'Fichas listas sin subir: {exc}', flush=True)
    return nuevos.turno(today) if nuevos.pendiente(today) else None


def loop(args, fetch=fetch_amazon_page, barredor=None, autores=None, sueltos=None, planas=None, nuevos=None, lotes=None, pantalla=None):
    """Fichas por auditar, intercaladas con una página de listado, una de autor y la de un impreso sin ISBN que sale
    ahora o pronto, mientras quede trabajo de cada uno: listado, ficha, autor, ficha, impreso, ficha, listado... Lo que
    no tiene trabajo cede su turno al siguiente (o a la ficha).
    Sin fichas, listados ni autores por leer, la cola de ISBN sin ruta de Amazon (`sueltos`), sin tope: solo la
    frena un captcha o un 429.
    `nuevos` (amazon_fichas_completas.Nuevos): los libros que faltan en la web van en NUEVOS_POR_TURNO de cada NUEVOS_POR_TURNO + 1 turnos.
    `lotes` (amazon_lotes.Lotes): los publicados con el precio por comprobar van delante de todo; son unas 1.900 páginas.
    `planas` (amazon_fichas_planas.FichasPlanas): mientras lee las fichas sin navegador, aquí no se abre ninguna y el
    Edge queda para listados, autores e ISBN sueltos; si Amazon la frena, este bucle vuelve a leerlas."""
    records = read_json(RECORD, {})
    listing, turno_de, de_autores = False, 0, False
    deadline = time.time() + args.hours * 3600
    backoff, last, data, loaded, vistos = 0, '', None, 0, {}
    while time.time() < deadline:
        now = datetime.now(MADRID)
        if now.hour in args.publish_at and now.strftime('%Y-%m-%d %H') != last and (records or planas is not None):
            last = now.strftime('%Y-%m-%d %H')
            if not dueno_publicacion():  # con una en marcha no se le cambian los ficheros
                proceso.arbol_en_main(ROOT)
            if start_publish():
                print('Publicación lanzada aparte (sigue aunque el lector se reinicie)', flush=True)
        if data is None or time.time() - loaded > 1800:  # libros nuevos de la ingesta
            try:
                git('fetch', '-q', 'origin', 'main')
                data, loaded = catalogue_store.from_git(ROOT, 'origin/main', campos=CAMPOS_BUCLE), time.time()
                vistos = resumen_publicado(publicados_en_main())
                if planas is not None:
                    planas.actualizar(data, amazon_fichas_planas.mas_reciente(vistos, records))
                if nuevos is not None:
                    quedan = nuevos.poner_cola({b.get('isbn13') for b in data.get('libros') or []}, now.date().isoformat(),
                                               data.get('libros') or [])
                    print(f'Libros del maestro que faltan en la web y toca leer: {quedan}', flush=True)
                if barredor is not None:  # las filas del fondo de libros del catálogo se publican (precios, opiniones)
                    barredor.conocidos = {b.get('isbn13') for b in data.get('libros') or [] if b.get('isbn13')}
                if autores is not None:  # autores con página de Amazon conocida
                    import amazon_autores
                    por_autor = {}
                    for libro in data.get('libros') or []:
                        for nombre in libro.get('autores') or []:
                            por_autor[nombre] = por_autor.get(nombre, 0) + 1
                    en_main = git('show', f'origin/main:{amazon_autores.AUTORES}', capture=True)
                    autores.ids = amazon_autores.ids_de_autores(en_main, por_autor)
                    if getattr(autores, 'ligero', None) is not None:
                        from author_names import author_key
                        con_id = {author_key(a['nombre']) for a in json.loads(en_main)['autores'] if a.get('amazon_autor_id')}
                        autores.poner_busquedas(data.get('libros') or [], con_id, now.date().isoformat())
                if lotes is not None:
                    import amazon_lotes
                    fuera = [] if altas_en_pausa() else amazon_lotes.de_la_carga({b.get('isbn13') for b in data.get('libros') or []})
                    lotes.poner_cola(data.get('libros') or [], now.date().isoformat(), fuera)
                if pantalla is not None:
                    pantalla.poner_cola(data.get('libros') or [], now.date().isoformat())
                if sueltos is not None:  # libros publicados sin ruta de Amazon
                    sueltos.poner_cola(data.get('libros') or [], now.date().isoformat(),
                                       amazon_fichas_planas.mas_reciente(vistos, planas.vistas() if planas else {}, records))
            except (subprocess.CalledProcessError, ValueError, OSError) as exc:
                print(f'Catálogo sin refrescar: {exc}', flush=True)
                if data is None:
                    time.sleep(300)
                    continue
        # Lo publicado en main cuenta como ya mirado: sin el registro local (worktree rehecho, limpieza del 22/12) el
        # lector volvía a abrir desde cero miles de fichas leídas esa misma semana. El local, más reciente, manda.
        if planas is not None and autores is not None and (nuevas := planas.leidas_sin_recoger()):
            try:
                autores.de_fichas(nuevas, now.date().isoformat())
            except OSError as exc:
                print(f'Autores de las fichas sin guardar: {exc}', flush=True)
        today = now.date().isoformat()
        # Las páginas de autor en tandas se turnan una a una con los lotes: 20.000 autores no esperan a que acaben.
        de_autores = not de_autores and getattr(autores, 'ligero', None) is not None
        if de_autores and author_turn(autores, today) is not None:
            continue
        result = pantalla_turn(pantalla, today)
        if result is None:
            result = lote_turn(lotes, today)
        if result in ('lote', 'pantalla'):
            backoff = 0
            continue
        leyendo = planas is not None and planas.activa
        # Con las altas en pausa el Edge no tiene libros nuevos que leer: comparte la cola de los publicados.
        books = (planas.siguiente() if leyendo and nuevos is None and getattr(args, 'fichas', True) else due(data, amazon_fichas_planas.mas_reciente(vistos, planas.vistas() if planas else {}, records), now)
                 if getattr(args, 'fichas', True) and not leyendo else [])  # --sin-fichas: las lee otro Edge
        listing = not listing or not books or (nuevos is not None and nuevos.pendiente())
        if listing and result != 'captcha':  # el hueco entre fichas se turna entre los tres; el que no tiene trabajo lo cede al siguiente
            turnos = [(listing_turn, barredor), (author_turn, autores), (impreso_turn, sueltos)]
            if nuevos is not None:  # lo que falta en la web va delante; el resto no se para
                turnos = [t for otro in turnos for t in (*[(nuevo_turn, nuevos)] * NUEVOS_POR_TURNO, otro)]
            for i in range(len(turnos)):
                puesto = (turno_de + i) % len(turnos)
                turno, lector = turnos[puesto]
                result = turno(lector, today)
                if result is not None:  # sigue el de detrás de quien ha leído: si no, el que cubre un hueco repetía
                    turno_de = (puesto + 1) % len(turnos)
                    break
        if result is not None and result != 'captcha':
            backoff = 0
            time.sleep(pausa())
            continue
        if not books and result is None and (result := suelto_turn(sueltos, today)) is not None:
            # Nada más que hacer: un ISBN de la cola sin ruta. Un captcha o 429 espera como el de las fichas.
            if result == 'captcha':
                backoff = min(max(backoff * 2, 300), 3600)
                print(f'Amazon pide captcha: espera {backoff // 60} min', flush=True)
                time.sleep(backoff)
            else:
                backoff = 0
                time.sleep(pausa())
            continue
        if not books and result is None:
            # Sin fichas en este proceso y sin listados ni autores por leer: todo barrido, se cierra (David, 22/12)
            # en vez de dormir hasta el plazo de 23,5 h. Con fichas sigue esperando a los libros nuevos de la ingesta.
            if not getattr(args, 'fichas', True) and not any(x is not None and x.pendiente(today) for x in (barredor, autores)):
                print('Barrido completo: listados y autores al día, el motor se cierra', flush=True)
                break
            time.sleep(60 if leyendo else 600)  # con fichas sin navegador, lo que lean trae autores nuevos
            continue
        book = books[0] if books else None
        if leyendo and book is not None:
            planas.quitar(book)
        record = None if result == 'captcha' or book is None else audit_book(book, fetch, now.date().isoformat())
        if record is None:
            backoff = min(max(backoff * 2, 300), 3600)
            print(f'Amazon pide captcha: espera {backoff // 60} min', flush=True)
            time.sleep(backoff)
            continue
        backoff = 0
        records[book['id']] = record
        write_json(RECORD, records)
        if autores is not None and record.get('estado') == 'ok':  # autores de la ficha → almacén y cola de páginas
            try:
                autores.de_ficha(record, now.date().isoformat())
            except OSError as exc:
                print(f'Autores de la ficha sin guardar: {exc}', flush=True)
        print(f"{book['id']}: {record['estado']} amazon={','.join(record['amazon']) or '-'} faltan={','.join(record['faltan']) or '-'}", flush=True)
        time.sleep(pausa())
    if barredor is not None:
        try:
            barredor.publicar(forzar=True)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f'Listados sin publicar: {exc}', flush=True)
    if autores is not None:
        try:
            autores.publicar(forzar=True)
        except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
            print(f'Autores sin publicar: {exc}', flush=True)


# Campos de libro que lee el bucle (colas de fichas, lotes, ISBN sueltos y autores, y audit_book): el catálogo entero
# eran unos 350 MB del lector y estos 19 campos, menos de la mitad (26/12/2026). Medido con un dict que anota cada
# clave leída en `due`, `audit_book` (1.596 fichas guardadas), las colas y autores; `fuente_publicacion_url`, de
# audit_asin (979 sin ISBN-10). La publicación (`apply_records`) lee su catálogo entero del árbol, no este.
CAMPOS_BUCLE = ('id', 'estado', 'isbn13', 'titulo', 'autores', 'formatos_compra', 'formato_edicion', 'url_amazon_afiliada',
                'fuente_publicacion_url', 'portadas_formato', 'portada_sustituida', 'portada_fuente_url',
                'autorizacion_o_base_uso', 'fecha_publicacion', 'fecha_publicacion_parcial', 'categorias_amazon',
                'sinopsis_breve', 'sinopsis_completa', 'sinopsis_tipo', 'saga_amazon')


def resumen_publicado(publicados):
    """El registro publicado con lo que mira el bucle: fecha, estado y versiones (`due`, `mas_reciente`) y las migas de
    la ficha (cola de ISBN sueltos). Entero eran 67 MB que solo servían para eso."""
    out = {}
    for i, r in publicados.items():
        corto = {k: r[k] for k in amazon_fichas_planas.RESUMEN if k in r}
        if (migas := (r.get('ficha') or {}).get('migas')):
            corto['ficha'] = {'migas': migas}
        out[i] = corto
    return out


def publicados_en_main():
    """Registro publicado en origin/main ({id: registro}); vacío si aún no existe o no se lee."""
    try:
        return json.loads(git('show', f'origin/main:{PUBLISHED}', capture=True)).get('libros') or {}
    except (subprocess.CalledProcessError, ValueError, AttributeError):
        return {}


def altas_en_pausa(root=ROOT):
    """El mismo ajuste que para las altas de la carga: `amazon_catalogo.altas_en_pausa` (motivo) en la configuración."""
    return (read_json(root / 'data/reading-intake-config.json', {}).get('amazon_catalogo') or {}).get('altas_en_pausa')


def fichas_planas(ligero=None):
    """El lector sin navegador con el registro de este worktree. `ligero` (amazon_edge.LectorLigero): las pide con una
    pestaña del Edge, tres veces más deprisa; se usa con las altas en pausa, en lugar del barrido de categorías."""
    import amazon_plano
    if ligero:
        import amazon_edge
        pedir = amazon_edge.LectorParalelo(ligero, amazon_fichas_planas.HILOS_LIGERO).fetch
    else:
        pedir = amazon_plano.fetch

    def guardar(registro):
        write_json(RECORD_PLANO, registro)
    almacen = amazon_fichas_completas.Almacen(LOCAL / 'completas')
    return amazon_fichas_planas.FichasPlanas(
        lambda libro, dia: audit_book(libro, almacen.guardando(pedir, lambda: dia), dia), due, lambda: read_json(RECORD_PLANO, {}), guardar, MADRID,
        ritmo=amazon_fichas_planas.RITMO_LIGERO if ligero else amazon_fichas_planas.RITMO,
        hilos=amazon_fichas_planas.HILOS_LIGERO if ligero else 1)


# Publicación aparte del lector y de una en una (26/12, PR #3148). Era hija del lector (Popen): al reiniciarse la tarea,
# amazon-edge-limpiar.ps1 cierra el lector con `taskkill /T` y se llevaba la publicación de 20-40 min a medias, con la
# PR abierta y sin auto-merge. Ahora la lanza un intermedio que sale en el acto: la publicación no cuelga del árbol del
# lector (ni, si Windows lo deja, de su trabajo) y un cerrojo con su PID impide que el lector reiniciado, la
# autorreparación o una mano lancen otra mientras siga viva.
TECHO_PUBLICACION_S = 10 * 3600  # espera a la carga (4 h) + preparación + CI de la PR; más viejo, el PID ya es de otro
DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP, CREATE_BREAKAWAY_FROM_JOB = 0x8, 0x200, 0x01000000
# El intermedio, sin importar este módulo (arranca en décimas): [orden, log, cwd, flags] en argv[1].
SOLTAR = """
import json, os, subprocess, sys
orden, log, cwd, flags = json.loads(sys.argv[1])
with open(log, 'a', encoding='utf-8') as salida:
    kw = dict(cwd=cwd, stdin=subprocess.DEVNULL, stdout=salida, stderr=salida, close_fds=True)
    if os.name != 'nt':
        subprocess.Popen(orden, start_new_session=True, **kw)
    else:
        try:
            subprocess.Popen(orden, creationflags=flags[0] | flags[1], **kw)
        except OSError:  # el trabajo de la tarea no deja salir de él: basta con no colgar del árbol del lector
            subprocess.Popen(orden, creationflags=flags[0], **kw)
"""


def orden_publicacion():
    return [sys.executable, '-u', str(Path(__file__).resolve()), 'publish']


def _creado(pid):
    """Hora (epoch) a la que nació el proceso `pid`, o None si no se sabe."""
    try:
        if os.name == 'nt':
            import ctypes
            k32 = ctypes.windll.kernel32
            h = k32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                return None
            try:
                tiempos = [ctypes.c_ulonglong() for _ in range(4)]
                if not k32.GetProcessTimes(h, *[ctypes.byref(t) for t in tiempos]):
                    return None
                return tiempos[0].value / 1e7 - 11644473600  # FILETIME (100 ns desde 1601) a epoch
            finally:
                k32.CloseHandle(h)
        campos = Path(f'/proc/{int(pid)}/stat').read_text().rsplit(')', 1)[1].split()
        arranque = next(float(linea.split()[1]) for linea in Path('/proc/stat').read_text().splitlines() if linea.startswith('btime'))
        return arranque + int(campos[19]) / os.sysconf('SC_CLK_TCK')
    except (OSError, ValueError, IndexError, StopIteration, AttributeError):
        return None


def _cerrojo():
    return LOCAL / 'publish.lock'


def dueno_publicacion():
    """{pid, desde} de la publicación en marcha, o None si no hay ninguna viva.

    Rancio (no cuenta): PID muerto, más viejo que TECHO_PUBLICACION_S o un PID que hoy es de un proceso nacido después
    del cerrojo (Windows reutiliza los PID). Un cerrojo recién creado y aún vacío cuenta como vivo un minuto."""
    ruta = _cerrojo()
    try:
        datos = json.loads(ruta.read_text(encoding='utf-8'))
        pid, desde = int(datos['pid']), float(datos['desde'])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        try:
            return {'pid': None, 'desde': None} if time.time() - ruta.stat().st_mtime < 60 else None
        except OSError:
            return None
    nacido = _creado(pid)
    if time.time() - desde > TECHO_PUBLICACION_S or not pid_vivo(pid) or (nacido is not None and nacido > desde + 5):
        return None
    return {'pid': pid, 'desde': desde}


def tomar_cerrojo():
    """True si esta publicación queda como la única en marcha; un cerrojo rancio se sustituye."""
    ruta = _cerrojo()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(ruta, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if dueno_publicacion():
                return False
            try:
                ruta.unlink()
            except OSError:
                return False
            continue
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump({'pid': os.getpid(), 'desde': time.time()}, f)
        return True
    return False


def soltar_cerrojo():
    try:
        if json.loads(_cerrojo().read_text(encoding='utf-8')).get('pid') == os.getpid():
            _cerrojo().unlink()
    except (OSError, ValueError, AttributeError):
        pass


def start_publish():
    """Lanza la publicación aparte del lector; False si ya hay una viva o no se pudo lanzar."""
    if dueno := dueno_publicacion():
        print(f'Publicación ya en marcha (PID {dueno["pid"]}): no se lanza otra', flush=True)
        return False
    LOCAL.mkdir(parents=True, exist_ok=True)
    log = LOCAL / 'publish.log'
    with open(log, 'a', encoding='utf-8') as f:
        f.write(f'--- {datetime.now(MADRID):%Y-%m-%d %H:%M} publicación\n')
    # Sin heredar el stdin/stdout del lector (bucle.log): ver anotar_pid_lector.
    intermedio = subprocess.Popen(
        [sys.executable, '-I', '-c', SOLTAR,
         json.dumps([orden_publicacion(), str(log), str(ROOT), [DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP, CREATE_BREAKAWAY_FROM_JOB]])],
        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, close_fds=True, text=True,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        _, error = intermedio.communicate(timeout=120)  # sale en cuanto arranca la publicación
    except subprocess.TimeoutExpired:
        intermedio.kill()
        print('Publicación sin lanzar: el intermedio no terminó en 120 s', flush=True)
        return False
    if intermedio.returncode:
        print(f'Publicación sin lanzar: {error.strip()[-300:]}', flush=True)
        return False
    return True


PIDS_LECTOR = ROOT / '.local/amazon-edge/lector.pids'


def anotar_pid_lector(path=PIDS_LECTOR, pid=None, guardar=50):
    """Apunta el PID de este lector (los últimos `guardar`).

    23/12: al matar el lector quedaban hijos (spawn_main del barrido y su Edge 9275) con el handle de bucle.log y el
    siguiente arranque moría sin escribir nada. scripts/amazon-edge-limpiar.ps1 cierra antes de arrancar los spawn_main
    cuyo parent_pid es uno de estos PID ya muertos, sin tocar pythons ajenos.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        previos = path.read_text(encoding='utf-8').split() if path.exists() else []
        path.write_text('\n'.join([*previos, str(pid or os.getpid())][-guardar:]) + '\n', encoding='utf-8')
    except OSError as exc:  # sin el apunte solo se pierde la limpieza de restos; el lector sigue
        print(f'no se pudo anotar el PID del lector: {exc}', flush=True)


def days_from(book, today):
    """Distancia en días entre la fecha de publicación (completa, solo mes o solo año) y hoy; sin fecha, al final."""
    value = str(book.get('fecha_publicacion') or '')[:10]
    if len(value) in (4, 7):
        value += '-01-01'[len(value) - 4:]
    try:
        return abs((date.fromisoformat(value) - today).days)
    except ValueError:
        return 10 ** 6


RATING_DAYS = 30  # como las de Goodreads: el bucle vuelve a auditar cada libro antes de que caduque


def stamp(moment):
    return moment.isoformat(timespec='seconds').replace('+00:00', 'Z')


def apply_ratings(tree, published, tag):
    """Estrellas de la ficha de Amazon que la auditoría ya descargó: una valoración «amazon» por libro, fechada el
    día de la auditoría. Las de otras fuentes no se tocan. Devuelve cuántos libros tienen nota de Amazon."""
    found = {}
    for book, record in published:
        rating, asin = record.get('valoracion'), record.get('asin')
        if record.get('estado') != 'ok' or not isinstance(rating, dict) or not asin:
            continue
        start = datetime.fromisoformat(record.get('valoracion_fecha') or record['fecha']).replace(tzinfo=timezone.utc)
        found[book['id']] = {'libro_id': book['id'], 'puntuacion': rating['puntuacion'],
                             'numero_valoraciones': rating['numero_valoraciones'], 'fuente': 'amazon',
                             'url': f'https://www.amazon.es/dp/{asin}?tag={tag}#customerReviews',
                             'actualizado_en': stamp(start), 'caduca_en': stamp(start + timedelta(days=RATING_DAYS))}
    if not found:
        return 0
    from reading_ratings_refresh import write_changed
    path = tree / 'assets/reading-market.json'
    market = read_json(path, {'schema_version': 1, 'offers': [], 'ratings': []})
    kept = [r for r in market.get('ratings', []) if not (r.get('fuente') == 'amazon' and r.get('libro_id') in found)]
    market['ratings'] = kept + [found[k] for k in sorted(found)]
    write_changed(path, market)
    return len(found)


FICHA_NO_PUBLICADA = ('precios_fecha', 'comprados_juntos', 'del_autor', 'tambien_compraron', 'tambien_vieron', 'relacionados', 'mas_vendidos_en')


def public_record(book, record):
    """Lo que se publica de la auditoría de un libro: la ficha de Amazon frente a lo que muestra la web (sin el
    texto de la sinopsis, que ya va en la ficha del libro)."""
    shown = [o['formato'] for o in book.get('formatos_compra', [])]
    record = dict(record)
    if isinstance(record.get('ficha'), dict):
        # Los carruseles ya van al libro como ids del catálogo y las biografías al almacén de autores (y de ahí a la
        # cola de textos): repetirlos aquí multiplicaba el registro publicado por cinco.
        ficha = {k: v for k, v in record['ficha'].items() if k not in FICHA_NO_PUBLICADA}
        if ficha.get('autores_amazon'):
            ficha['autores_amazon'] = [{k: v for k, v in a.items() if k in ('nombre', 'id')} for a in ficha['autores_amazon']]
        record['ficha'] = ficha
    return {**{k: v for k, v in record.items() if k not in ('sinopsis_amazon', 'sinopsis_v')}, 'mostrados': shown,
            'faltan': [f for f in record['amazon'] if f not in shown], 'portada': cover_kind(book)}


def age_text(age):
    """{'min': 16, 'max': None} -> 'A partir de 16 años'; {'min': 3, 'max': 5} -> 'De 3 a 5 años'; None si no hay edad."""
    low, high = (age or {}).get('min'), (age or {}).get('max')
    if not isinstance(low, int):
        return None
    if isinstance(high, int) and high > low:
        return f'De {low} a {high} años'
    return 'A partir de 1 año' if low == 1 else f'A partir de {low} años'


def apply_ficha(book, record, asins=None):
    """Edad, PVP, páginas y saga que la ficha de Amazon del libro dice y el catálogo no tiene (ADR 0011). Nunca pisa un dato que ya
    está: la edad de la editorial o el PVP del barrido mandan. Devuelve los campos puestos."""
    if record.get('estado') != 'ok' or not record.get('asin'):
        return []
    ficha, puestos = ficha_aplicable(book, record), []
    if record.get('audiolibro_ajeno') and drop_foreign_asins(book, [{'libro_id': book['id'], 'asin': record['audiolibro_ajeno']}]):
        puestos.append('audiolibro_ajeno')
    if portada_provisional.con_titulo_provisional(book) and record.get('titulo_amazon'):
        book['titulo'] = tidy_title(record['titulo_amazon'])  # «Untitled Sl6101» → el título que la editorial ya anunció
        puestos.append('titulo')
    if not book.get('edad_recomendada') and (texto := age_text(ficha.get('edad'))):
        book['edad_recomendada'] = texto
        book['fuente_edad_url'] = f"https://www.amazon.es/dp/{record['asin']}"
        puestos.append('edad')
    pvp = ficha.get('pvp_centimos')
    if not book.get('pvp_centimos') and type(pvp) is int and 100 <= pvp <= 20000:
        book.update(pvp_centimos=pvp, pvp_fecha_verificacion=record['fecha'])
        puestos.append('pvp')
    paginas = ficha.get('paginas')
    # 27/12: las páginas anunciadas antes de salir cambian (340 libros recientes): las de la misma edición se ponen al día.
    if (type(paginas) is int and 8 <= paginas <= 5000 and paginas != book.get('numero_paginas')
            and (not book.get('numero_paginas') or misma_edicion_reciente(book, record))):
        book['numero_paginas'] = paginas
        puestos.append('paginas')
    saga = orden_sagas.saga_corregida(book.get('titulo') or '', saga_ficha(ficha.get('saga')))
    if saga and book.get('saga_amazon') != saga:
        book['saga_amazon'] = saga
        puestos.append('saga')
    if not book.get('categorias_amazon') and not record.get('categorias_amazon') and (ruta := ruta_migas(ficha.get('migas'))):
        record['categorias_amazon'] = [ruta]  # aplicar_categorias la lleva al libro (y al público infantil)
    puestos += apply_ficha_completa(book, record, ficha, asins or {})
    return puestos


def _asin_enlace(url):
    m = re.search(r'amazon[.]es/(?:[^?#]*/)?(?:dp|gp/product)/([A-Z0-9]{10})', url or '') if isinstance(url, str) else None
    return m[1] if m else None


def marcar_suscripcion(book, vistos, dia):
    """libro.formatos_en_suscripcion: {formato: día} de los que Amazon da a 0 € con Kindle Unlimited o Audible. `vistos` es
    {formato: True | False} de esta lectura; lo que no vio se queda, y el builder lo deja caducar por su día."""
    if not isinstance(vistos, dict) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', dia or ''):
        return None
    antes = book.get('formatos_en_suscripcion') or {}
    ahora = {f: d for f, d in antes.items() if vistos.get(f) is not False or d > dia}
    ahora.update({f: max(dia, antes.get(f, '')) for f, si in vistos.items() if si})
    if ahora == antes:
        return None
    if ahora:
        book['formatos_en_suscripcion'] = dict(sorted(ahora.items()))
    else:
        book.pop('formatos_en_suscripcion', None)
    return 'suscripcion' if set(ahora) != set(antes) else None


def marcar_solo_terceros(book, estados, record):
    """libro.formatos_solo_terceros: los formatos del libro cuyo ASIN la ficha dice que solo venden otros vendedores
    («1 opción a partir de…»); el builder no los enlaza (purchase_formats). Se casa por ASIN, no por nombre, para no
    marcar el formato de otra edición que agrupe la ficha. Lo que esta lectura no vio se queda como estaba; lo que vio
    vendido por Amazon (o agotado, o en preventa) se desmarca. Devuelve 'solo_terceros' si cambió."""
    if not isinstance(estados, list):
        return None  # ficha anterior al 23/12 o sin selector: no se sabe
    leidos = {e['asin']: e.get('estado') for e in estados if isinstance(e, dict) and isinstance(e.get('asin'), str)}
    enlaces = [(o.get('formato'), _asin_enlace(o.get('url'))) for o in book.get('formatos_compra') or [] if isinstance(o, dict)]
    if book.get('formato_edicion'):
        enlaces.append((book['formato_edicion'], _asin_enlace(book.get('url_amazon_afiliada'))))
    antes = list((book.get('formatos_solo_terceros') or {}).get('formatos') or [])
    marcados = [f for f in antes if not any(fmt == f and asin in leidos for fmt, asin in enlaces)]
    for fmt, asin in enlaces:
        if fmt and leidos.get(asin) == 'terceros' and fmt not in marcados:
            marcados.append(fmt)
    if marcados == antes:
        return None
    if marcados:
        book['formatos_solo_terceros'] = {'fecha': str(record.get('fecha') or '')[:10], 'formatos': marcados}
    else:
        book.pop('formatos_solo_terceros', None)
    return 'solo_terceros'


def apply_ficha_completa(book, record, ficha, asins):
    '''El resto de la ficha (docs/amazon-campos.md §8): más vendidos, traductores y otros papeles, medidas y peso de
    esta edición, «también compraron/vieron» como libros del catálogo, serie sin número y fecha que faltaba. Lo que
    cambia con el tiempo (puestos, carruseles) se refresca en cada lectura; lo fijo de la edición solo si falta.'''
    puestos = []
    ranks = [r for r in ficha.get('mas_vendidos') or [] if isinstance(r, dict) and type(r.get('puesto')) is int
             and r['puesto'] > 0 and isinstance(r.get('categoria'), str) and r['categoria'].strip()]
    if ranks:
        nuevo = {'fecha': str(ficha.get('mas_vendidos_fecha') or record['fecha'])[:10], 'puestos': [{'puesto': r['puesto'], 'categoria': r['categoria'].strip()} for r in ranks]}
        if (book.get('mas_vendidos_amazon') or {}).get('puestos') != nuevo['puestos']:
            puestos.append('mas_vendidos')
        if book.get('mas_vendidos_amazon') != nuevo:
            book['mas_vendidos_amazon'] = nuevo
    # Traductores e ilustradores guardan su fuente (la ficha leída, D4 tarea 8): sin ella no van al JSON-LD. Un dato que
    # ya estaba no se pisa; si es el mismo que dice la ficha y le faltaba la fuente, se le pone.
    fuente = {'origen': 'amazon_ficha_firma', 'url': f"https://www.amazon.es/dp/{record['asin']}",
              'fecha': str(record['fecha'])[:10]} if record.get('asin') and record.get('fecha') else None
    # La voz es de una grabación, no del libro. 28/12: «El secreto de la asistenta» pasó a enlazar la castellana y seguía
    # diciendo la narradora latina, porque solo se ponía si faltaba. Leída la que hoy enlazamos, su voz y su duración mandan.
    leida = (record.get('amazon') or {}).get('audiolibro')
    suya = bool(leida) and leida in {asin_from_url(o.get('url')) for o in book.get('formatos_compra') or [] if o.get('formato') == 'audiolibro'}
    ajena = bool(leida) and leida in (book.get('asin_ajenos') or [])  # descartada: su voz no vuelve
    narradores = None if ajena else ficha.get('narradores')
    if isinstance(narradores, list) and narradores and all(isinstance(n, str) and n.strip() for n in narradores):
        narradores = [n.strip() for n in narradores]
        if not book.get('narradores') or suya and set(book['narradores']) != set(narradores):
            if book.get('narradores'):
                book.pop('duracion_audiolibro_min', None)  # era la de la otra grabación
            book['narradores'] = narradores
            puestos.append('narradores')
    duracion = None if ajena else ficha.get('duracion_min')
    if type(duracion) is int and 1 <= duracion <= 6000 and (not book.get('duracion_audiolibro_min') or suya and book['duracion_audiolibro_min'] != duracion):
        book['duracion_audiolibro_min'] = duracion
        puestos.append('duracion_audiolibro')
    for campo in ('traductores', 'ilustradores', 'otros_papeles'):
        valor = ficha.get(campo)
        if campo != 'otros_papeles' and isinstance(valor, list):
            valor = [n for n in valor if not reading_normalizar.es_el_sello(n, book)]  # el sello no es una persona
        if not (isinstance(valor, list) and valor):
            continue
        con_fuente = campo in PERSONAS_CON_FUENTE and fuente
        if not book.get(campo):
            book[campo] = valor
            if con_fuente:
                book[campo + '_fuente'] = fuente
            puestos.append(campo)
        elif con_fuente and book[campo] == valor and not book.get(campo + '_fuente'):
            book[campo + '_fuente'] = fuente
            puestos.append(campo + '_fuente')
    # Peso y medidas son de una edición: solo si la ficha leída es la del ISBN del libro (la del ASIN de un Kindle o de
    # otra tapa daría las de otro objeto).
    if ficha.get('isbn13') and ficha['isbn13'] == book.get('isbn13'):
        # «Idioma» de la ficha de esta edición (23/12): si no es castellano se anota y la carga siguiente la retira a
        # borrador (reading_quarantine.repair_retire_otra_lengua, que también quita su página). Se conserva el libro.
        lengua = codigo_lengua(ficha.get('idioma'))
        if lengua and lengua != 'es' and book.get('idioma') != lengua and not contradice_castellano(book, lengua):
            book['idioma'] = lengua
            puestos.append('idioma')
        medidas = ficha.get('dimensiones_cm')
        if not book.get('dimensiones_cm') and isinstance(medidas, list) and len(medidas) == 3:
            book['dimensiones_cm'] = medidas
            puestos.append('dimensiones')
        peso = ficha.get('peso_g')
        if not book.get('peso_g') and type(peso) is int and 10 <= peso <= 10000:
            book['peso_g'] = peso
            puestos.append('peso')
    idiomas = idiomas_creibles(book, ficha.get('otros_idiomas'))
    if idiomas and idiomas != book.get('otros_idiomas'):  # una lectura sin el selector no borra lo que ya había
        book['otros_idiomas'] = idiomas
        puestos.append('otros_idiomas')
    if (cambio := marcar_suscripcion(book, ficha.get('en_suscripcion'), str(ficha.get('en_suscripcion_fecha') or record.get('fecha') or '')[:10])):
        puestos.append(cambio)
    for campo, claves in (('tambien_compraron', ('comprados_juntos', 'tambien_compraron')), ('tambien_vieron', ('tambien_vieron',))):
        if not any(k in ficha for k in claves):
            continue  # la ficha no trajo el carrusel (lectura parcial): se queda lo que había
        ids = []
        for clave in claves:
            for asin in ficha.get(clave) or []:
                if (otro := asins.get(asin)) and otro != book['id'] and otro not in ids:
                    ids.append(otro)
        ids = ids[:RELACIONADOS_MAX]
        if ids != book.get(campo, []):
            if ids:
                book[campo] = ids
            else:
                book.pop(campo, None)
            puestos.append(campo)
    if (cambio := marcar_solo_terceros(book, ficha.get('disponibilidad_formatos'), record)):
        puestos.append(cambio)
    serie = ficha.get('serie')
    if not book.get('saga_amazon') and not ficha.get('saga') and isinstance(serie, str) and serie.strip():
        book['saga_amazon'] = {'nombre': serie.strip()}
        puestos.append('saga')
    fecha = ficha.get('fecha_publicacion')
    # 26/12: Amazon rellena con 1900-01-01, 2028-01-01 o 2105-07-17 lo que no sabe (13 libros); el contrato las rechaza.
    if (not book.get('fecha_publicacion') and isinstance(fecha, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fecha)
            and fecha != '1900-01-01' and not fecha_publicacion_imposible({'fecha_publicacion': fecha})):
        book['fecha_publicacion'] = fecha
        book.setdefault('anio_publicacion', int(fecha[:4]))
        book.pop('fecha_publicacion_parcial', None)
        puestos.append('fecha')
    elif fecha_movida(book, record, fecha):
        book.update(fecha_publicacion=fecha, anio_publicacion=int(fecha[:4]))
        puestos.append('fecha_movida')
    return puestos


FECHA_MOVIDA_MAX = 183      # días: un salto mayor es otra edición u otro dato, no un lanzamiento que se mueve
FECHA_MOVIDA_RECIENTE = 120  # días: los libros que salieron antes de esto ya no cambian de fecha


def fecha_movida(book, record, fecha):
    '''¿Amazon ha cambiado el día de lanzamiento de ESTA edición? 27/12: solo se rellenaban las fechas vacías, así que un
    libro que se retrasaba seguía «a la venta» en la web («El palacio del agua» de bolsillo: 27/12/2026 aquí, 14/01/2027 en
    Amazon). Solo con el mismo ISBN en la ficha leída: el ASIN de otro formato trae la fecha de otra edición.'''
    if not misma_edicion_reciente(book, record) or not isinstance(fecha, str):
        return False
    try:
        antes, ahora = date.fromisoformat(book['fecha_publicacion']), date.fromisoformat(fecha)
    except ValueError:
        return False
    return antes != ahora and abs((ahora - antes).days) <= FECHA_MOVIDA_MAX and not fecha_publicacion_imposible({'fecha_publicacion': fecha})


def misma_edicion_reciente(book, record):
    '''La ficha leída es la de este mismo ISBN y el libro está por salir o salió hace menos de FECHA_MOVIDA_RECIENTE días.'''
    if not book.get('isbn13') or (record.get('ficha') or {}).get('isbn13') != book['isbn13']:
        return False
    try:
        return (date.fromisoformat(str(record.get('fecha') or '')[:10]) - date.fromisoformat(book.get('fecha_publicacion') or '')).days <= FECHA_MOVIDA_RECIENTE
    except ValueError:
        return False


RELACIONADOS_MAX = 12


def indice_asin(libros, records):
    '''ASIN → id de libro publicado: el ISBN-10 de su ISBN-13, los /dp/ de sus formatos y el ASIN que leyó la auditoría.
    Así «también compraron» se convierte en libros nuestros; los ASIN que no están son altas posibles, no enlaces.'''
    idx = {}
    for b in libros:
        if b.get('estado') != 'publicado':
            continue
        asins = [isbn10(b.get('isbn13') or ''), (records.get(b['id']) or {}).get('asin')]
        asins += [asin_from_url(o.get(k)) for o in b.get('formatos_compra') or [] for k in ('fuente_url', 'url')]
        for asin in asins:
            if isinstance(asin, str) and asin:
                idx.setdefault(asin, b['id'])
    return idx


def amazon_autor_ids(autores, published):
    '''ID /e/ de Amazon de cada autor de la ficha con papel «Autor», para los autores del catálogo que aún no lo tienen.
    Solo con nombre idéntico (normalizado) a uno de los autores del libro: un homónimo de otro libro no se cuela, y
    el ID abre la página de autor (biografía, foto, libro más popular) en la cola de amazon_autores. Devuelve cuántos.'''
    por_nombre = {key(a.get('nombre') or ''): a for a in autores if isinstance(a, dict)}
    puestos = 0
    for book, record in published:
        nombres = {key(n) for n in book.get('autores') or []}
        for firma in ((record.get('ficha') or {}).get('autores_amazon') or []):
            nombre, ident = key(firma.get('nombre') or ''), firma.get('id')
            autor = por_nombre.get(nombre)
            if (nombre in nombres and autor and not autor.get('amazon_autor_id') and isinstance(ident, str)
                    and re.fullmatch(r'[A-Z0-9]{10}', ident)):
                autor['amazon_autor_id'] = ident
                puestos += 1
    return puestos


def ids_por_firma(published):
    '''{author_key: ID de Amazon} de cada firma de un libro publicado que su ficha de Amazon identifica con el mismo
    nombre. Si dos fichas dan IDs distintos (homónimos), esa firma no entra.'''
    from author_names import author_key
    ids, dudosos = {}, set()
    for book, record in published:
        firmas = {author_key(n) for n in book.get('autores') or []}
        for a in (record.get('ficha') or {}).get('autores_amazon') or []:
            clave, ident = author_key(a.get('nombre') or ''), a.get('id')
            if clave not in firmas or not isinstance(ident, str) or not re.fullmatch(r'[A-Z0-9]{10}', ident):
                continue
            if ids.setdefault(clave, ident) != ident:
                dudosos.add(clave)
    return {k: v for k, v in ids.items() if k not in dudosos}


def saga_ficha(saga):
    '''Saga que la ficha de Amazon declara («Libro 1 de 7: Harry Potter»), limpia, o None.'''
    if not isinstance(saga, dict) or not isinstance(saga.get('nombre'), str) or not saga['nombre'].strip():
        return None
    numero, total = saga.get('numero'), saga.get('total')
    if type(numero) is not int or numero < 1 or (total is not None and (type(total) is not int or total < numero)):
        return None
    return {'nombre': saga['nombre'].strip(), 'numero': numero, **({'total': total} if total else {})}


def apply_author_sagas(books, sagas_autor):
    '''Pone `saga_amazon` desde la página de autor (amazon_autores.sagas_por_isbn) en los libros publicados que no
    la tienen. La ficha del libro manda: nunca pisa una saga ya puesta. Devuelve cuántos libros la ganaron.'''
    puestas = 0
    for book in books:
        if book.get('estado') != 'publicado' or book.get('saga_amazon') or not book.get('isbn13'):
            continue
        if saga := saga_ficha((sagas_autor or {}).get(book['isbn13'])):
            book['saga_amazon'] = orden_sagas.saga_corregida(book.get('titulo') or '', saga)
            puestas += 1
    return puestas


def ruta_migas(migas):
    '''Las migas de la ficha («Libros > Infantil > Fantasía») como ruta de departamento, sin la raíz «Libros».'''
    if not isinstance(migas, list):
        return None
    partes = [m.strip() for m in migas if isinstance(m, str) and m.strip()]
    if partes and partes[0].casefold() == 'libros':
        partes = partes[1:]
    return ' > '.join(partes) or None


def portadas_de_formato(published, tree, fetch_bytes, convert, tope=FORMAT_COVERS_PER_PUBLISH):
    """Portadas propias de Kindle y audiolibro: se bajan y convierten COVER_THREADS a la vez y se guardan en orden."""
    def lista(url):
        try:
            return convert(fetch_bytes(url))
        except Exception:  # noqa: BLE001 - marcador, pequeña o caída: se reintenta en la siguiente publicación
            return None

    def poner(tanda, pool):
        urls = list(dict.fromkeys(u for _, _, us in tanda for u in us))
        hechas = dict(zip(urls, pool.map(lista, urls)))

        def ya(url):
            if hechas.get(url) is None:
                raise ValueError('portada no disponible')
            return hechas[url]
        return sum(apply_format_covers(book, record, tree, ya, lambda x: x, record['fecha']) for book, record, _ in tanda)

    puestas, tanda = 0, []
    with ThreadPoolExecutor(COVER_THREADS) as pool:
        for book, record in published:
            due = format_covers_due(book, record)
            if not due:
                continue
            tanda.append((book, record, [url for _, _, url in due if url]))
            if sum(len(us) for _, _, us in tanda) >= COVER_CHUNK:
                puestas, tanda = puestas + poner(tanda, pool), []
                if puestas >= tope:
                    break
        return puestas + (poner(tanda, pool) if tanda else 0)


def apply_records(tree, records, tag, fetch_bytes=fetch_amazon_image, convert=None, today=None, covers=COVERS_PER_PUBLISH,
                  filas=None, arbol=None, sagas_autor=None, almacen_autores=None):
    """Lleva el registro al catálogo del árbol: formatos que faltan y portada real donde la nuestra es generada.
    La portada se decide por el libro tal como está en main, no por lo que decía el registro al auditarlo: antes
    de reconocer las tipográficas de la ingesta de Amazon, 1449 quedaron registradas como «editorial».
    Con más portadas que el tope, primero las de los libros que salen o salieron más cerca de hoy.
    `filas`: lo que los listados de Amazon vieron de cada ISBN (amazon_listados_aplicar); rellena lo que la ficha no
    trae y cubre los libros que el lector aún no abrió; con `arbol` (departamentos del barredor) también sus
    `categorias_amazon`. `sagas_autor` ({ISBN-13: saga}, amazon_autores.sagas_por_isbn): serie y número que la página
    de autor da a los libros cuya ficha no trae saga. `almacen_autores` (`.local/amazon-autores/autores.json`): biografía,
    libro más popular y libros de cada autor con `amazon_autor_id` (amazon_autores.datos_catalogo), solo datos."""
    if convert is None:
        from reading_intake_pipeline import amazon_cover_bytes as convert
    today = today or datetime.now(MADRID).date()
    data = catalogue_store.load(tree / 'data/reading-catalogue.json')
    if filas is not None:  # {} en los tests: así tampoco entran los precios por ASIN de este equipo
        records = amazon_listados_aplicar.combinar(records, filas, data['libros'], arbol)
    stats = {'formats_added': 0, 'foreign_formats_dropped': 0, 'covers_replaced': 0, 'synopses_added': 0, 'ages_added': 0, 'pvps_added': 0,
             'categories_added': 0, 'pages_added': 0, 'sagas_added': 0, 'ficha_fields': {}, 'retired': {}}
    # Las filas de los listados fechan con hora (para comparar valoraciones); los campos del libro solo guardan el
    # día (check-reading-data: «fecha ISO obligatoria»). Se normaliza aquí, en la única entrada al catálogo (#2651).
    published = [(book, {**records[book['id']], 'fecha': str(records[book['id']].get('fecha') or '')[:10] or today.isoformat()})
                 for book in data['libros'] if book.get('estado') == 'publicado' and records.get(book['id'])]
    asins = indice_asin(data['libros'], records)
    con_sinopsis = []
    for book, record in published:
        for campo in retirar_heredado(book, record):
            stats['retired'][campo] = stats['retired'].get(campo, 0) + 1
        stats['formats_added'] += apply_audit(book, record, tag)
        if apply_synopsis(book, record):
            stats['synopses_added'] += 1
            con_sinopsis.append(book)
        puestos = apply_ficha(book, record, asins)
        # Aquí y no con las demás reglas: esas solo pasan por las fichas con sinopsis nueva, y cualquiera puede traer hoy
        # un formato que Amazon da a la vez como traducción.
        stats['foreign_formats_dropped'] += repara_formato_en_otra_lengua(book)
        stats['ages_added'] += 'edad' in puestos
        stats['pvps_added'] += 'pvp' in puestos
        stats['pages_added'] += 'paginas' in puestos
        stats['sagas_added'] += 'saga' in puestos
        for campo in puestos:
            stats['ficha_fields'][campo] = stats['ficha_fields'].get(campo, 0) + 1
        stats['categories_added'] += 'categorias' in amazon_listados_aplicar.aplicar_categorias(book, record)
    if desde_autores := apply_author_sagas(data['libros'], sagas_autor):  # página de autor (ADR 0011, fase 4)
        stats['sagas_added'] += desde_autores
        stats['ficha_fields']['saga_autor'] = desde_autores
    pending = [(book, record) for book, record in published
               if cover_kind(book) == 'generada' and record.get('portada_amazon') and book.get('portada_local')]
    with cover_store.lote(tree):
        for book, record in sorted(pending, key=lambda pair: days_from(pair[0], today)):
            if stats['covers_replaced'] >= covers:
                break
            try:
                image, small, size = convert(fetch_bytes(record['portada_amazon']))
            except Exception:  # marcador, imagen pequeña o proporción rara: se queda la tipográfica
                continue
            if replace_cover(book, tree, image, small, size, record['portada_amazon'], record['fecha']):
                stats['covers_replaced'] += 1
        # Portada propia de Kindle y de audiolibro (David, 21/12): después de la general, que decide si hay imagen.
        stats['format_covers_added'] = portadas_de_formato(published, tree, fetch_bytes, convert)
    stats['ratings'] = apply_ratings(tree, published, tag)
    stats['author_ids_added'] = 0
    authors_path = tree / 'data/reading-authors.json'
    if filas and authors_path.exists():  # el /e/ID de cada autor en las tarjetas del listado
        authors = read_json(authors_path, {})
        lista = authors if isinstance(authors, list) else authors.get('autores') or []
        stats['author_ids_added'] = amazon_listados_aplicar.autores_amazon(filas, data['libros'], lista)
        if stats['author_ids_added']:  # mismo formato que enrich-amazon-author-ids.py
            authors_path.write_text(json.dumps(authors, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                                    encoding='utf-8', newline='\n')
    # Se suma a lo ya publicado: el registro local solo guarda lo leído desde que existe (se pierde al rehacer el
    # worktree) y reescribir con él borraba lo de días anteriores (#2689: 422 libros frente a 4.945 en main). Sale
    # solo lo de libros que ya no están publicados.
    vivos = {book['id'] for book in data['libros'] if book.get('estado') == 'publicado'}
    public = {k: v for k, v in (read_json(tree / PUBLISHED, {}) or {}).get('libros', {}).items() if k in vivos}
    for book, record in published:
        if record.get('fuente') != 'listado':  # el registro publicado es el de las fichas abiertas
            public[book['id']] = public_record(book, record)
    # Las sinopsis, edades y ediciones de Amazon llegan a veces sin tildes («en cada linea», «biografia»): se reparan
    # aquí con la misma regla que la carga (reading_quarantine.repair_title_accents), porque esta publicación no pasa
    # por la carga. Origen (24/12, #2883): 641 sinopsis nuevas tumbaron check-copy-tildes en main con 8 avisos.
    import reading_quarantine
    # Lo mismo con el resto de reglas de la carga: el 24/12 cinco sinopsis cortadas dejaron main en rojo y la carga
    # sin arrancar. Solo las fichas que reciben sinopsis ahora: el resto ya pasó por la carga.
    import reparar_en_origen
    stats['repaired'] = reparar_en_origen.reparar_uno_a_uno(con_sinopsis)
    stats['repaired'] |= reparar_en_origen.reparar_de_lote(data['libros'])  # frente al catálogo entero
    stats['accents_repaired'] = reading_quarantine.repair_title_accents([book for book, _ in published], tree, today)
    # Las categorías de Amazon deciden el público (`publico_amazon`): sin el repaso de la carga, el 25/12 tres libros
    # infantiles quedaron sin su etiqueta y los contratos de main en rojo hasta la carga siguiente.
    if data.get('libro_categorias') and data.get('categorias'):
        from reading_taxonomy import repair_classification
        stats['reclassified'] = len(repair_classification(data, today=today.isoformat()))
    catalogue_store.save(tree / 'data/reading-catalogue.json', data)
    autores_path = tree / 'data/reading-authors.json'
    if autores_path.exists():
        autores = read_json(autores_path, {})
        antes_autores = json.dumps(autores, sort_keys=True)
        # David, 25/12: todo autor de un libro publicado tiene su página, con lo que Amazon dé de él.
        import amazon_autores
        from author_names import author_key
        from reading_intake_pipeline import alta_autores
        con_amazon = {**ids_por_firma(published),
                      **amazon_autores.confirmados(almacen_autores, amazon_autores.libros_por_firma(data['libros']))}
        stats['authors_added'] = (alta_autores(autores, data, today.isoformat(), con_amazon=con_amazon)['altas']
                                  if autores.get('autores') else 0)
        for autor in autores.get('autores') or []:  # los que ya tenían ficha y se han encontrado ahora
            if not autor.get('amazon_autor_id') and (ident := con_amazon.get(author_key(autor.get('nombre') or ''))):
                autor['amazon_autor_id'] = ident
                stats['author_ids_added'] += 1
        # Se suma al /e/ID de los listados (bloque de arriba): ese ya escribió el fichero que se relee aquí.
        desde_fichas = amazon_autor_ids(autores.get('autores') or [], published)
        stats['author_ids_added'] += desde_fichas
        stats['author_ids_shared_removed'] = len(amazon_autores.quitar_id_compartido(autores.get('autores'), data['libros']))
        stats['author_pages_applied'] = 0
        if almacen_autores:  # página de autor (ADR 0011, fase 4): después de los ID recién puestos
            por_isbn = {b['isbn13']: b['id'] for b in data['libros'] if b.get('estado') == 'publicado' and b.get('isbn13')}
            stats['author_pages_applied'] = amazon_autores.aplicar_a_autores(
                autores.get('autores') or [], amazon_autores.datos_catalogo(almacen_autores, por_isbn))
        if json.dumps(autores, sort_keys=True) != antes_autores:  # mismo formato que la ingesta (reading_intake_fetch.write_if_changed)
            autores_path.write_text(json.dumps(autores, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                                    encoding='utf-8', newline='\n')
    write_registro(tree / PUBLISHED, 'Registro por libro de la ficha de Amazon frente a lo que muestra la web; '
                                     'lo escribe scripts/reading-amazon-audit.py.', public)
    return stats


def load_module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



ESPERA_CARGA_S = 4 * 3600


def esperar_a_la_carga(gh, tope=ESPERA_CARGA_S, cada=300, dormir=time.sleep):
    """Espera a que no haya una carga del catálogo en marcha antes de preparar la PR; True si quedó libre.

    25/12: la PR de Amazon (#3114) entró mientras la carga comprobaba los mismos libros; la PR de la carga nació en
    conflicto y repitió la vuelta entera (más de una hora). Tras `tope` se publica igual: el traslado une por campos."""
    for _ in range(int(tope // cada) + 1):
        try:
            activas = gh_listas.ultimas(gh, 'run', 'list', '--workflow', 'reading-catalogue-sync.yml', '--status', 'in_progress',
                                        '--json', 'databaseId', n=5)
        except (subprocess.SubprocessError, OSError, ValueError, RuntimeError) as exc:
            print(f'Sin saber si hay carga en marcha ({type(exc).__name__}): se publica', flush=True)
            return True
        if not activas:
            return True
        print(f'Carga del catálogo en marcha ({activas[0]["databaseId"]}): la publicación espera', flush=True)
        dormir(cada)
    print('La carga sigue en marcha tras el tope de espera: se publica', flush=True)
    return False


def reading_quarantine_build():
    """El builder (build-reading-catalogue.py) tal como lo carga la cuarentena de la carga."""
    import reading_quarantine
    return reading_quarantine.build


class _Texto:
    """Lo único que load_author_records pide a su ruta: read_text()."""

    def __init__(self, texto):
        self.texto = texto

    def read_text(self, encoding=None):
        return self.texto


def autores_validados(payload, previo):
    """(payload, avisos): las fichas de autor que no pasan `build.load_author_records` (el validador del builder) se
    apartan: una ya publicada vuelve a su versión de main (`previo`) y una nueva sale hasta la pasada siguiente.

    25/12 (PR #3148): una ficha «Autor sin fuentes» tumbó la construcción de la PR en Actions; dos regeneraciones
    fallidas y la PR huérfana. Un fichero roto entero (esquema) no es un registro: lanza ValueError y para."""
    build = reading_quarantine_build()

    def valida(fichas):
        build.load_author_records(_Texto(json.dumps({**payload, 'autores': fichas}, ensure_ascii=False)))
    try:
        valida(payload['autores'])
        return payload, []
    except (ValueError, KeyError, TypeError) as exc:
        if not isinstance(payload, dict) or set(payload) != {'schema_version', 'autores'} or not isinstance(payload['autores'], list):
            raise ValueError(f'reading-authors.json no pasa el validador del builder: {exc}') from exc

    def motivo(ficha):
        try:
            valida([ficha])
            return None
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            return str(exc) or type(exc).__name__
    de_main = {a.get('slug'): a for a in (previo or {}).get('autores') or [] if isinstance(a, dict)}
    fichas, avisos, nombres, slugs = [], [], set(), set()
    for ficha in payload['autores']:
        clave = ficha.get('slug') if isinstance(ficha, dict) else None
        why = motivo(ficha)
        if why is None and (ficha['slug'] in slugs or ficha['nombre'] in nombres):
            why = 'Autor duplicado o slug inválido'
        if why is None:
            elegida = ficha
        else:
            vieja = de_main.get(clave)
            elegida = vieja if vieja is not None and motivo(vieja) is None and vieja['slug'] not in slugs and vieja['nombre'] not in nombres else None
            avisos.append(f'autor {clave or "(sin slug)"}: {why}; ' + ('vuelve a su versión de main' if elegida else 'apartado hasta la pasada siguiente'))
        if elegida is not None:
            fichas.append(elegida)
            slugs.add(elegida['slug'])
            nombres.add(elegida['nombre'])
    limpio = {**payload, 'autores': fichas}
    valida(fichas)  # lo que queda pasa entero; si no, es la regla y la publicación para
    return limpio, avisos


def catalogo_validado(data, previo, raiz):
    """(data, avisos): el catálogo pasa por `build.validate` con la misma cuarentena que la carga
    (reading_quarantine.isolate): un libro ya publicado que falla vuelve a su versión de main (`previo`) y uno nuevo
    sale. Una regla rota o demasiados apartados lanzan ValidationError: la publicación para con el motivo."""
    import reading_quarantine
    # Y las reglas por libro de la carga (reparar_en_origen): solo lo que esta publicación empeora, no lo que ya estaba.
    antes = {b['id']: b for b in (previo or {}).get('libros', [])}
    tocados = [b for b in data['libros'] if b != antes.get(b['id'])]
    peor = reading_quarantine.preflagged(tocados, previo, solo_graves=False)
    if peor:
        ya = reading_quarantine.preflagged([antes[i] for i in peor if i in antes], previo, solo_graves=False)
        peor = {i: motivo for i, motivo in peor.items() if i not in ya}
    limpio, apartados = reading_quarantine.isolate(data, raiz, previo, por_libro=peor)
    return limpio, [f'libro {h["libro"].get("id")}: {h["motivo"]}; vuelve a su versión de main o sale' for h in apartados]


def validar_antes_de_pr(tree, catalogo_main, autores_main):
    """Avisos de lo apartado en el árbol por el validador del builder (catálogo y fichas de autor); reescribe lo que cambie."""
    avisos = []
    ruta_catalogo = tree / 'data/reading-catalogue.json'
    if ruta_catalogo.exists():
        limpio, de_libros = catalogo_validado(catalogue_store.load(ruta_catalogo), catalogo_main, tree)
        if de_libros:
            catalogue_store.save(ruta_catalogo, limpio)
        avisos += de_libros
    ruta_autores = tree / 'data/reading-authors.json'
    if ruta_autores.exists():
        limpio, de_autores = autores_validados(read_json(ruta_autores, {}), autores_main)
        if de_autores:  # mismo formato que apply_records
            ruta_autores.write_text(json.dumps(limpio, ensure_ascii=False, indent=2, sort_keys=True) + '\n',
                                    encoding='utf-8', newline='\n')
        avisos += de_autores
    for aviso in avisos:
        print(f'::warning::Apartado por el validador del builder: {aviso}', flush=True)
    return avisos


def contratos_antes_de_pr(tree, catalogo_main):
    """Avisos de los libros que esta publicación cambia y que un contrato de datos rechaza: vuelven a su versión de main (o no
    entran) y el resto sale. Los mismos contratos que la carga, en este equipo y antes de enviar (28/12)."""
    ruta = tree / 'data/reading-catalogue.json'
    if not catalogue_store.exists(ruta) or not catalogo_main:
        return []
    import contratos_en_casa
    import reading_quarantine
    data = catalogue_store.load(ruta)
    antes = {b['id']: b for b in catalogo_main.get('libros', [])}
    cambiados = {b['id'] for b in data['libros'] if b != antes.get(b['id'])}
    mal = {i: motivo for i, motivo in contratos_en_casa.libros_que_fallan(tree).items() if i in cambiados}
    if not mal:
        return []
    limpio, _ = reading_quarantine.isolate(data, tree, catalogo_main, por_libro=mal)
    catalogue_store.save(ruta, limpio)
    avisos = [f'libro {i}: {motivo}; vuelve a su versión de main o sale' for i, motivo in mal.items()]
    for aviso in avisos:
        print(f'::warning::Apartado por un contrato de datos: {aviso}', flush=True)
    return avisos


PREFIJO_PR = 'automation/reading-catalogue-amazon-'


def retomar_huerfana(gh, publisher, textos):
    """True si una PR de Amazon abierta y sin auto-merge (la publicación que la abrió murió o su regeneración falló)
    se regeneró y fusionó; así no se abre otra. Si no se puede retomar, se cierra y sale una publicación nueva
    (validada antes de abrir su PR)."""
    abiertas = gh_listas.lista(gh, 'pr', 'list', '--state', 'open', '--json', 'number,headRefName,autoMergeRequest')
    for pr in abiertas:
        if not pr['headRefName'].startswith(PREFIJO_PR) or pr.get('autoMergeRequest'):
            continue
        print(f'Retomando la PR #{pr["number"]} sin auto-merge ({pr["headRefName"]})', flush=True)
        try:
            textos.regenerar_en_actions(gh, pr['number'])
            publisher.run(pr['headRefName'])
            return True
        except Exception as exc:  # noqa: BLE001 - sea cual sea el fallo, la huérfana no debe bloquear cada pasada
            if type(exc).__name__ == 'PrAbierta':  # la CI o la carga no acabaron a tiempo: la PR vale y no se cierra
                print(f'La PR #{pr["number"]} sigue abierta: {exc}', flush=True)
                return True
            print(f'::warning::La PR #{pr["number"]} no se pudo retomar ({type(exc).__name__}: {exc}): sale una nueva', flush=True)
            gh('pr', 'close', str(pr['number']), '--comment',
               f'No se pudo retomar ({type(exc).__name__}); la sustituye una publicación nueva validada antes de abrir su PR.')
    return False


def publish():
    publisher = load_module('publish_reading_refresh', 'scripts/publish-reading-refresh.py')
    esperar_a_la_carga(publisher.publication.gh)  # antes de leer: lo que el lector traiga en esas horas también sale
    textos = load_module('reading_texts', 'scripts/reading-texts.py')
    if retomar_huerfana(publisher.publication.gh, publisher, textos):
        return True
    records = amazon_fichas_planas.mas_reciente(amazon_fichas_planas.publicables(read_json(RECORD_PLANO, {})), read_json(RECORD, {}))
    filas = amazon_listados_aplicar.filas_locales()
    if not records and not filas:
        print('Sin registro que publicar')
        return False
    tree = publisher.clean_main_tree(ROOT, TREE)
    config = read_json(tree / 'data/reading-intake-config.json')
    # Lo de main, para devolver a su versión lo que el validador del builder rechace (validar_antes_de_pr).
    catalogo_main = catalogue_store.load(ruta) if (ruta := tree / 'data/reading-catalogue.json').exists() else None
    autores_main = read_json(tree / 'data/reading-authors.json', {})
    import amazon_autores
    stats = apply_records(tree, records, config['amazon_partner_tag'], filas=filas,
                          arbol=amazon_listados_aplicar.arbol_local(),
                          sagas_autor=amazon_autores.sagas_por_isbn(almacen := amazon_autores._leer(amazon_autores.SALIDA, {})),
                          almacen_autores=almacen)
    print('Auditoría aplicada: ' + json.dumps(stats), flush=True)
    import libros_en_pantalla
    if catalogo_main is not None:
        libros_en_pantalla.escribir(tree, catalogue_store.load(tree / 'data/reading-catalogue.json')['libros'])
    # Una persona con una grafía, el mismo paso que da la carga (assemble): con una ficha por autor, un libro que lo escribe
    # de otra forma no la enlazaba y tumbaba el contrato (25/12: «José María» y «José Maria Beneyto»).
    subprocess.run([sys.executable, str(tree / 'scripts/normalize-reading-authors.py')], cwd=tree, check=True)
    # El validador del builder antes de abrir la PR (26/12, #3148): un registro que lo rompe se aparta con aviso y el
    # resto sale, en vez de tumbar la construcción en Actions y dejar la PR huérfana.
    apartados = validar_antes_de_pr(tree, catalogo_main, autores_main) + contratos_antes_de_pr(tree, catalogo_main)
    del catalogo_main
    # Solo datos, como la publicación de textos: las páginas las regenera regenerar-pr.yml en Actions tras abrir la
    # PR. Aquí se construían y comprobaban las cuatro páginas en este PC: 21/12 la publicación de las 18:12 seguía
    # sin PR a las 00:30. Los contratos que leen páginas corren en la CI de la PR, tras regenerar.
    paths = git_estado.rutas(tree)
    if not paths:
        print('La auditoría ya está en main')
        return False
    outside = [p for p in paths if not publisher.allowed_path(p)]
    if outside:
        raise ValueError('Cambios fuera de los artefactos permitidos: ' + str(outside))
    branch = PREFIJO_PR + datetime.now(MADRID).strftime('%Y-%m-%d-%H%M%S')
    title = (f"Amazon: {stats['formats_added']} formatos, {stats['covers_replaced']} portadas y "
             f"{stats['synopses_added']} sinopsis, {stats['ages_added']} edades y {stats['pvps_added']} PVP; "
             f"registro de {len(records)} fichas y {len(filas)} libros de listados")
    git('switch', '-q', '-c', branch, cwd=tree)
    git_estado.preparar(tree, paths)  # sin fallar por un borrado ya en el índice (#1318)
    git('commit', '-q', '-m', title, cwd=tree)
    push_rama.empujar(branch, cwd=tree)  # aguanta que main cambie un workflow tras el checkout
    body = LOCAL / 'pr-body.md'
    body.write_text('Auditoría continua de la ficha de Amazon de cada libro publicado (scripts/reading-amazon-audit.py): '
                    'añade los formatos que Amazon vende y la web no mostraba, cambia las portadas generadas por la real '
                    f'y actualiza {PUBLISHED}. Los listados de Amazon (novedades y fondo, scripts/amazon_listados_aplicar.py) '
                    'rellenan formatos, precios que faltan, PVP, valoraciones y portadas de los libros del catálogo. '
                    'Los precios los pone el barrido nocturno de la API.\n'
                    + (f'\nApartado por el validador del builder ({len(apartados)}; sale en la pasada siguiente si se corrige):\n'
                       + ''.join(f'- {a}\n' for a in apartados[:50]) if apartados else ''), encoding='utf-8')
    for old in gh_listas.lista(publisher.publication.gh, 'pr', 'list', '--state', 'open', '--json', 'number,headRefName'):
        if old['headRefName'].startswith(PREFIJO_PR):
            publisher.publication.gh('pr', 'close', str(old['number']), '--comment', 'Sustituida por una auditoría más reciente.')
    url = publisher.publication.gh('pr', 'create', '--base', 'main', '--head', branch, '--title', title, '--body-file', str(body))
    git('switch', '-q', '--detach', cwd=tree)
    textos.regenerar_en_actions(publisher.publication.gh, textos.numero_pr(url))
    publisher.run(branch)
    return True


def publicar_con_reintentos(publicar=None, intentos=3):
    """publish() repetida si main avanzó durante la CI de su PR (StaleMerge): es el caso previsto que se cura
    regenerando desde main, y la pasada siguiente lo hacía (retomar_huerfana), pero esta acababa en «failure» y el
    pulso avisaba de una publicación fallida (26/12, lote de avisos 1055: #3186, tercera vez en tres lotes).
    Cualquier otro fallo, o el StaleMerge del último intento, sigue saliendo como fallo."""
    publicar = publicar or publish
    for intento in range(1, intentos + 1):
        try:
            return publicar()
        except Exception as exc:  # noqa: BLE001 - StaleMerge vive en publish-radar-refresh.py, cargado dentro
            if type(exc).__name__ == 'PrAbierta':  # la carga sigue en marcha: se fusiona cuando acabe
                print(f'Publicación aplazada: {exc}', flush=True)
                return False
            if type(exc).__name__ != 'StaleMerge' or intento == intentos:
                raise
            print(f'::warning::{exc} (intento {intento + 1} de {intentos})', flush=True)
    return False


def barrer_vigilado(barrer, parar, horas=None, espera=60, reloj=time.monotonic, **kwargs):
    """El barrido, que vuelve a arrancar si su hilo cae por una excepción, hasta agotar `horas` o hasta `parar`.

    28/12 (avisos lote 2349): a las 09:26 un «Acceso denegado» de Windows mató el hilo y el barrido estuvo parado hasta
    que acabó el bucle (23,5 h): el resto del proceso seguía y nadie lo relanzaba. #3353 quitó esa excepción; esta guarda
    es para la siguiente que no conozcamos."""
    import traceback
    fin = reloj() + horas * 3600 if horas else None
    quedan = horas or None  # 29/12: la primera vez, las horas pedidas tal cual (restar el reloj daba 23,4999… en Linux)
    while not parar.is_set():
        if quedan is not None and quedan <= 0:
            return
        try:
            barrer(horas=quedan, parar=parar, **kwargs)
            return
        except Exception:  # noqa: BLE001 - cualquier fallo del barrido: se anota y se vuelve a empezar
            print('Barrido caído; se relanza en ' + str(espera) + ' s:\n' + traceback.format_exc(), flush=True)
            if parar.wait(espera):
                return
        quedan = None if fin is None else (fin - reloj()) / 3600


def arrancar_barrido(args, amazon_edge):
    """23/12 (David): un solo Edge y un solo puerto para todo Amazon. El barrido rápido de categorías corre en un hilo
    de este proceso con sus pestañas en el Edge del lector (fichas, autores y novedades se turnan en otra pestaña).
    El Edge se abre aquí primero, para que las pestañas del barrido no lancen otro a la vez. Devuelve (parar, hilo)."""
    import threading
    import amazon_barrido
    try:
        amazon_edge.lector().abrir()
    except OSError as exc:  # el barrido lo vuelve a intentar al abrir sus pestañas
        print(f'Edge sin abrir antes del barrido: {exc}', flush=True)
    parar = threading.Event()
    hilo = threading.Thread(target=barrer_vigilado, name='barrido', daemon=True, args=(amazon_barrido.barrer, parar), kwargs={
        'pestanas': args.barrido, 'puerto': amazon_edge.PUERTO, 'horas': args.hours, 'perfil': amazon_edge.PERFIL,
        'cerrar_edge': False})
    hilo.start()
    return parar, hilo


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    ru = sub.add_parser('run')
    ru.add_argument('--hours', type=float, default=23.5)
    ru.add_argument('--publish-at', type=int, nargs='*', default=[7, 11, 16, 20],
                    help='horas de Madrid a las que publicar (sin navegador se leen miles de fichas al día)')
    ru.add_argument('--sin-listados', dest='listados', action='store_false',
                    help='solo fichas, sin el barredor de listados (scripts/amazon_listados.py)')
    ru.add_argument('--sin-autores', dest='autores', action='store_false',
                    help='sin el lector de páginas de autor (scripts/amazon_autores.py)')
    ru.add_argument('--sin-fichas', dest='fichas', action='store_false',
                    help='sin auditar fichas: un segundo Edge (AMAZON_EDGE_PUERTO y AMAZON_EDGE_PERFIL propios, '
                         'worktree propio) barre listados mientras el primero lee fichas y autores')
    ru.add_argument('--sin-fondo', dest='fondo', action='store_false',
                    help='listados solo de novedades, sin seguir con el fondo de catálogo')
    ru.add_argument('--sin-sueltos', dest='sueltos', action='store_false',
                    help='sin la búsqueda suelta por ISBN de los libros sin ruta de Amazon (scripts/amazon_isbn_sueltos.py); '
                         'solo la hace el proceso que lee fichas (Edge 9275)')
    ru.add_argument('--barrido', type=int, default=0, metavar='PESTANAS',
                    help='barrido rápido de categorías (scripts/amazon_barrido.py) con estas pestañas en el MISMO Edge: '
                         'un solo Edge y un solo puerto para todo Amazon; el fondo lo lee el barrido y los listados '
                         'solo leen novedades. 0 = sin barrido')
    ru.add_argument('--sin-planas', dest='planas', action='store_false',
                    help='todas las fichas con el Edge, sin la lectura sin navegador (scripts/amazon_fichas_planas.py)')
    ru.add_argument('--sin-nuevos', dest='nuevos', action='store_false',
                    help='sin leer la ficha de los libros que faltan en la web (scripts/amazon_fichas_completas.py)')
    sub.add_parser('publish')
    args = parser.parse_args(argv)
    if args.cmd == 'run':
        # Las fichas se leen con un Edge de verdad (scripts/amazon_edge.py): el selector de formatos, Audible y
        # los detalles ya no llegan en el HTML que devuelve urllib.
        import amazon_edge
        import amazon_autores
        import amazon_listados
        import amazon_isbn_sueltos
        import amazon_lotes
        import libros_en_pantalla
        anotar_pid_lector()
        # En pausa todo el Edge es para los publicados: ni categorías, ni novedades, ni ISBN sueltos: buscan libros que no van a entrar.
        pausa_altas = altas_en_pausa()
        if pausa_altas:
            args.barrido, args.listados, args.sueltos = 0, False, False
            print(f'Altas en pausa: solo libros publicados ({pausa_altas})', flush=True)
        barrido = arrancar_barrido(args, amazon_edge) if args.barrido else None
        ligero = amazon_edge.LectorLigero() if pausa_altas and args.fichas and args.planas else None
        planas = fichas_planas(ligero) if args.fichas and args.planas else None
        # Autores, altas y lotes leen por turnos en este mismo hilo: una pestaña ligera para los tres. Tenían una cada uno y el
        # Edge guardaba cinco abiertas todo el día (David, 26/12). La de `planas` va aparte porque la usan varios hilos.
        turnos = amazon_edge.LectorLigero()
        lector_autores = amazon_autores.Lector(amazon_edge.lector(), ligero=turnos) if args.autores else None
        nuevos = (amazon_fichas_completas.Nuevos(amazon_edge.lector(), LOCAL, amazon_listados.leer_fondo, amazon_listados.arbol_completo,
                                                 autores=lector_autores, ligero=turnos)
                  if args.fichas and args.nuevos and not pausa_altas else None)
        almacen = amazon_fichas_completas.Almacen(LOCAL / 'completas')
        try:
            loop(args, almacen.guardando(amazon_edge.fetch, lambda: datetime.now(MADRID).date().isoformat()),
                 amazon_listados.Barredor(amazon_edge.lector(), fondo=args.fondo, rapido=barrido is not None)
                 if args.listados else None,
                 lector_autores,
                 amazon_isbn_sueltos.Sueltos(amazon_edge.lector()) if args.fichas and args.sueltos else None, planas, nuevos,
                 amazon_lotes.Lotes(turnos) if args.fichas else None, libros_en_pantalla.Pantalla(turnos) if args.fichas else None)
        finally:
            if planas is not None:
                planas.terminar()
            if ligero is not None:
                ligero.cerrar()
            turnos.cerrar()
            if barrido is not None:
                parar, hilo = barrido
                parar.set()
                hilo.join(120)
            amazon_edge.cerrar()
    else:
        # Antes de vigilar: una segunda publicación no pisa en estado_local el «en marcha» de la que sigue viva.
        if not tomar_cerrojo():
            dueno = dueno_publicacion() or {}
            print(f'Otra publicación de Amazon sigue en marcha (PID {dueno.get("pid")}): esta no sale', flush=True)
            return
        try:
            # La autorreparación vigila esta publicación como un workflow más (scripts/estado_local.py).
            import estado_local
            with estado_local.vigilado('publicacion-amazon', LOCAL / 'publish.log', orden_publicacion(), ROOT):
                publicar_con_reintentos()
        finally:
            soltar_cerrojo()


if __name__ == '__main__':
    main()
