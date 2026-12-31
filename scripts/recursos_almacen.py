#!/usr/bin/env python3
"""Recursos oficiales de cada libro (ficha de la editorial, primer capítulo, avance, guía): búsqueda y vigencia.

Reparto, como el de las sinopsis (`sinopsis_almacen`): `reading-recursos.yml` mira cada noche las webs de las
editoriales y guarda en `recursos.json` (rama `catalogo-estado`); la carga y «Autores pendientes» solo leen ese fichero
y ponen, cambian o quitan `recursos_oficiales` en los libros, sin red. Sin IA y sin una búsqueda por libro: el mapa web
público de cada editorial dice qué ficha mirar y se acepta solo si esa ficha declara el ISBN (`recursos_oficiales`).

El almacén es la memoria permanente (no se poda al publicar):
  '<isbn>': {'mirado', 'hasta', 'ficha_editorial'?, 'fragmento'?, 'avance_obra'?, 'guia_lectura'?, 'caida'?}
  'p:<id>': '<isbn>'   ficha de Planeta ya leída (su mapa web no trae el ISBN): cada una se lee una sola vez

Los enlaces rotos se detectan volviendo a la ficha, escalonado (cada 3-5 meses; a los 10 días si el libro es reciente o
futuro, que es cuando aparece el capítulo): si la ficha ya no enlaza el recurso, o su destino da 404, se retira.
Cortacircuitos: si una editorial «pierde» en una pasada 20 libros o más y son la mayoría de los revisados, ha cambiado su web, no sus libros; no se retira nada y la ejecución falla con
aviso.
"""
from __future__ import annotations

import argparse
import collections
import copy
import json
import re
import sys
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import catalogo_estado
import fecha_cercana
import recursos_oficiales as recursos
from recursos_oficiales import MILKYWAY, PENGUIN, PLANETA, TIPOS
from reading_intake_core import normalize_text
from sinopsis_almacen import UA, fusionar, pedidor, salida

ROOT = Path(__file__).resolve().parents[1]
NOMBRE = 'recursos.json'
GUARDAR_CADA = 40 * 60
RECIENTE_DIAS, REPASO_RECIENTE, REPASO, ESCALON = 60, 10, 90, 60
PERDIDAS_MINIMAS, MIRADAS_SIN_ACIERTO = 20, 50

# Sellos del grupo Planeta con ficha en planetadelibros.com, tal como los escribe el catálogo.
SELLOS_PLANETA = {normalize_text(s) for s in (
    'Planeta Cómic', 'Editorial Planeta', 'Booket', 'Destino Infantil & Juvenil', 'Editorial Espasa', 'Espasa', 'Minotauro',
    'Ediciones Destino', 'Destino', 'Crossbooks', 'Austral Editorial', 'Austral', 'Libros Disney', 'Geoplaneta',
    'Ediciones Paidós', 'Paidós', 'Ediciones Martínez Roca', 'Martínez Roca', 'Seix Barral', 'Tusquets Editores', 'Tusquets',
    'Maxi-tusquets', 'Ediciones Península', 'Península', 'Lunwerg Editores', 'Lunwerg', 'Planeta Junior', 'Deusto',
    'Libros Cúpula', 'Esencia', 'Zenith', 'Temas de Hoy', 'Editorial Crítica', 'Crítica', 'Editorial Ariel', 'Ariel', 'Diana',
    'Alienta Editorial', 'Alienta', 'Planeta Gastro', 'NdeNovela', 'Luciérnaga CAS', 'Ediciones Luciérnaga', 'Luciérnaga',
    'Fundación José Manuel Lara', 'Neko Books', 'Istoría', 'Yoyo', 'Planeta Gifts', 'Planetalector')}
SELLOS_MILKYWAY = {'milky way ediciones', 'milky way'}


def abrir(leer=catalogo_estado.leer):
    crudo = leer(NOMBRE)
    return json.loads(crudo) if crudo else {}


def hallados(entrada):
    """{tipo: url} de una entrada del almacén; {} si no tiene ficha editorial."""
    if not isinstance(entrada, dict) or not entrada.get('ficha_editorial'):
        return {}
    return {t: entrada[t] for t in TIPOS if entrada.get(t)}


def aplicar(catalogo, almacen):
    """Pone en los libros lo que dice el almacén, sin red. Devuelve cuántos cambian.

    Solo cambia un libro si cambian sus recursos (comprobarlos de nuevo no lo toca), y no toca los que el almacén aún
    no ha mirado: pueden traerlos ya de la ficha con la que entraron."""
    cambiados = 0
    for libro in catalogo['libros']:
        entrada = almacen.get(libro.get('isbn13'))
        if not isinstance(entrada, dict):
            continue
        actuales, nuevos = libro.get('recursos_oficiales'), recursos.lista(hallados(entrada), entrada.get('mirado'))
        if nuevos and not recursos.errores(nuevos) and not recursos.iguales(actuales, nuevos):
            libro['recursos_oficiales'] = nuevos
            cambiados += 1
        elif actuales and entrada.get('caida'):
            del libro['recursos_oficiales']
            cambiados += 1
    return cambiados


# --- Qué ficha mirar: los mapas web de las editoriales -------------------------------------------------------------

def _slug(texto):
    return normalize_text(texto).replace(' ', '-')


def slugs(titulo):
    """Las formas en que una editorial puede haber escrito el título en la dirección de su ficha.

    Amazon añade al título la colección entre paréntesis y Planeta borra los signos sin separar («nº 08/17» es
    «n-0817»). Pecar de generoso solo cuesta una lectura: quien decide es el ISBN de la ficha."""
    base = re.sub(r'\([^)]*\)', ' ', titulo or '')
    pegado = re.sub(r"[^\w\s-]|[ªº]", '', base)
    tomo = re.match(r'.*?\b[nN][º°]?\.?\s*\d+(?:/\d+)?', base)
    sin_cola = re.sub(r':\s*\d+\s*$', '', base)
    formas = [titulo or '', base, pegado, base.split(':')[0], sin_cola, re.sub(r"[^\w\s-]|[ªº]", '', base.split(':')[0])]
    if tomo:
        formas += [tomo.group(0), re.sub(r'[^\w\s-]|[ªº]', '', tomo.group(0))]
    return list(dict.fromkeys(s for s in map(_slug, formas) if s))


def leer_texto(url, intentos=3, dormir=time.sleep):
    """El texto de un mapa web o listado público; None si no existe (404)."""
    for intento in range(intentos):
        try:
            with urlopen(Request(url, headers={'User-Agent': UA}), timeout=60) as r:  # skipcq: BAN-B310 - direcciones fijas https
                return r.read().decode('utf-8', errors='replace')
        except HTTPError as exc:
            if exc.code in (404, 410):
                return None
            if exc.code in (403, 429) or intento == intentos - 1:
                raise
        except OSError:
            if intento == intentos - 1:
                raise
        dormir(5 * (intento + 1))
    return None


def indice_penguin(leer=leer_texto, dormir=time.sleep):
    por_isbn = {}
    for n in range(1, 21):
        xml = leer(f'https://{PENGUIN}/es/sitemap-products-1-es-{n}.xml')
        if not xml:
            break
        for trozo in xml.split('<loc>')[1:]:
            url = trozo.partition('</loc>')[0].strip()
            isbn = url[-13:]
            if url.startswith('https://') and re.search(r'/[0-9]+-libro-', url) and re.fullmatch(r'-97[89]\d{10}', url[-14:]):
                por_isbn.setdefault(isbn, url)
        dormir(1)
    return lambda libro: [por_isbn[libro['isbn13']]] if libro['isbn13'] in por_isbn else [], len(por_isbn)


def _por_titulo(sellos, por_slug):
    def candidatos(libro):
        if normalize_text(libro.get('editorial') or '') not in sellos:
            return []
        return list(dict.fromkeys(u for s in slugs(libro.get('titulo')) for u in por_slug.get(s, ())))
    return candidatos


def indice_planeta(leer=leer_texto):
    por_slug = collections.defaultdict(list)
    xml = leer(f'https://{PLANETA}/sitemap/sitemap-catalogo-libros.xml') or ''
    for url, slug in re.findall(r'<loc>\s*(https://www\.planetadelibros\.com/libro-([a-z0-9-]+)/\d+)/?\s*</loc>', xml):
        por_slug[slug].append(url)
    return _por_titulo(SELLOS_PLANETA, por_slug), len(por_slug)


def indice_milkyway(leer=leer_texto, dormir=time.sleep):
    por_slug = {}
    for n in range(1, 41):
        productos = json.loads(leer(f'https://{MILKYWAY}/products.json?limit=250&page={n}') or '{}').get('products') or []
        for p in productos:
            por_slug[p['handle']] = [f'https://{MILKYWAY}/products/{p["handle"]}']
        if len(productos) < 250:
            break
        dormir(1)
    return _por_titulo(SELLOS_MILKYWAY, por_slug), len(por_slug)


INDICES = {PENGUIN: indice_penguin, PLANETA: indice_planeta, MILKYWAY: indice_milkyway}


# --- Recogida ------------------------------------------------------------------------------------------------------

def _reciente(libro, hoy):
    dia = salida(libro)
    return bool(dia) and dia >= hoy - timedelta(days=RECIENTE_DIAS)


def proxima(libro, hoy, tiene):
    """Cuándo volver a mirar: pronto si es reciente o futuro y aún no hay nada que leer; si no, escalonado por ISBN."""
    if _reciente(libro, hoy) and not (tiene.keys() - {'ficha_editorial'}):
        return (hoy + timedelta(days=REPASO_RECIENTE)).isoformat()
    return (hoy + timedelta(days=REPASO + zlib.crc32(libro['isbn13'].encode()) % ESCALON)).isoformat()


def _id_planeta(url):
    m = re.search(r'/libro-[a-z0-9-]+/(\d+)/?$', url)
    return 'p:' + m.group(1) if m and urlsplit(url).hostname == PLANETA else None


class Repaso:
    """Una editorial en una pasada. Lo que se encuentra se guarda al momento; lo que se deja de encontrar, solo al
    final y si la web parece sana (cortacircuitos)."""

    def __init__(self, host, libros, almacen, candidatos, hoy, cerrojo):
        self.host, self.almacen, self.hoy, self.cerrojo = host, almacen, hoy, cerrojo
        self.libros = {b['isbn13']: b for b in libros}
        self.negativos = {}
        self.cuenta = collections.Counter()
        self.averiada = self.frenada = False
        cola = []
        for libro in libros:
            entrada = almacen.get(libro['isbn13']) or {}
            if entrada.get('hasta', '') > hoy.isoformat():
                continue
            urls = self._direcciones(libro, candidatos)
            if urls:
                cola.append(((bool(entrada), fecha_cercana.de_libro(libro, hoy), libro['isbn13']), libro, urls))
        self.cola = [(libro, urls) for _, libro, urls in sorted(cola, key=lambda x: x[0])]
        self.cuenta['cola'] = len(self.cola)

    def _antes(self, isbn):
        entrada = self.almacen.get(isbn) or {}
        if entrada.get('caida'):
            return {}  # ya contada como pérdida, aunque el catálogo no lo haya aplicado todavía
        return hallados(entrada) or {r['tipo']: r['url'] for r in self.libros[isbn].get('recursos_oficiales') or []}

    def _direcciones(self, libro, candidatos):
        """La ficha ya conocida o, si no hay, las que propone el mapa web."""
        conocida = self._antes(libro['isbn13']).get('ficha_editorial')
        if conocida:
            return [conocida] if urlsplit(conocida).hostname == self.host else []
        urls = candidatos(libro)
        return [u for u in urls if self.almacen.get(_id_planeta(u), libro['isbn13']) == libro['isbn13']]

    def _anotar(self, isbn, nuevos):
        libro, antes = self.libros[isbn], self._antes(isbn)
        if antes:
            self.cuenta['revisadas'] += 1
        entrada = {**nuevos, 'mirado': self.hoy.isoformat(), 'hasta': proxima(libro, self.hoy, nuevos)}
        if antes.keys() - nuevos.keys():
            self.cuenta['perdidas'] += 1
            if not nuevos:
                entrada.update(caida=True, hasta=(self.hoy + timedelta(days=REPASO_RECIENTE)).isoformat())
            self.negativos[isbn] = entrada
        elif not nuevos:
            if (self.almacen.get(isbn) or {}).get('caida'):
                entrada['caida'] = True  # sigue retirado hasta que vuelva a tener ficha
            self.negativos[isbn] = entrada
        else:
            with self.cerrojo:
                self.almacen[isbn] = entrada
        if nuevos:
            self.cuenta['con_ficha'] += 1
            for tipo in nuevos.keys() - {'ficha_editorial'}:
                self.cuenta[tipo] += 1

    @staticmethod
    def _vivos(nuevos, pedir):
        """Sin los recursos cuyo destino ya no está aunque la ficha los siga enlazando. El `/fragmento` de Penguin no se
        pregunta: responde 200 siempre."""
        return {t: u for t, u in nuevos.items()
                if t == 'ficha_editorial' or urlsplit(u).hostname == PENGUIN or not pedir.retirado(u)}

    def _visitar(self, libro, urls, pedir):
        isbn, pasajero = libro['isbn13'], False
        for url in urls:
            clave = _id_planeta(url)
            if clave and self.almacen.get(clave, isbn) != isbn:
                continue  # leída en esta misma pasada: es otra edición
            respuesta = pedir(url)
            self.cuenta['lecturas'] += 1
            if respuesta is None:
                pasajero = True
                continue
            final, pagina = respuesta
            if clave and pagina:
                de_quien = recursos.isbn_de_planeta(pagina)
                if de_quien:
                    with self.cerrojo:
                        self.almacen[clave] = de_quien
                if de_quien != isbn:
                    # La ficha es de otra edición; si también la tenemos y nadie la ha mirado, ya está leída.
                    if de_quien in self.libros and de_quien not in self.almacen:
                        otros = recursos.en_ficha(pagina, final, de_quien)
                        if otros:
                            self._anotar(de_quien, self._vivos(otros, pedir))
                    continue
            nuevos = recursos.en_ficha(pagina, final, isbn)
            if nuevos:
                return self._anotar(isbn, self._vivos(nuevos, pedir))
        if pasajero:
            self.cuenta['errores'] += 1
        else:
            self._anotar(isbn, {})

    def _mala_pinta(self):
        perdidas, revisadas = self.cuenta['perdidas'], self.cuenta['revisadas']
        return (perdidas >= PERDIDAS_MINIMAS and perdidas * 2 > revisadas
                or self.cuenta['lecturas'] >= MIRADAS_SIN_ACIERTO and not self.cuenta['con_ficha'])

    def pasar(self, pedir, sigue):
        for libro, urls in self.cola:
            if not sigue():
                break
            anterior = self.almacen.get(libro['isbn13']) or {}
            if anterior.get('mirado') == self.hoy.isoformat():
                continue  # la leyó ya una edición hermana
            try:
                self._visitar(libro, urls, pedir)
            except HTTPError:  # 403/429: la web frena; el resto, en la próxima pasada
                self.frenada = True
                break
            if self._mala_pinta():
                self.averiada = True
                break
        if not self.averiada:
            with self.cerrojo:
                self.almacen.update(self.negativos)
        return self


SIN_MAPA = 'su mapa web no se deja leer'


def corte(avisos, escribir=print):
    """Lo que corta el run. Un mapa web perdido no: las fichas conocidas se han repasado y solo faltan las nuevas.

    Penguin retiró sus mapas (31/12/2026, todos 404) y cada día salía en rojo sin que nadie pudiera hacer nada:
    se queda en advertencia y la búsqueda de un índice nuevo va en .ci/pendientes/."""
    for a in avisos:
        if SIN_MAPA in a:
            escribir(f'::warning::{a}')
    graves = [a for a in avisos if SIN_MAPA not in a]
    return '\n'.join(f'::error::{a}' for a in graves) or None


def recoger(catalogo, almacen, hoy, *, pedir, guardar, segundos, indices=None, reloj=time.monotonic, cada=GUARDAR_CADA):
    """Mira las fichas que tocan, una editorial por hilo. Devuelve (cuenta por editorial, avisos)."""
    indices = INDICES if indices is None else indices
    libros = [b for b in catalogo['libros'] if b.get('estado') == 'publicado' and re.fullmatch(r'97[89]\d{10}', b.get('isbn13') or '')]
    cerrojo, inicio, avisos, repasos = threading.Lock(), reloj(), [], []
    for host, indice in indices.items():
        try:
            candidatos, total = indice()
        except (OSError, ValueError, KeyError) as exc:
            candidatos, total = None, repr(exc)[:120]
        if not candidatos or not total:
            avisos.append(f'{host}: {SIN_MAPA} ({total})')  # las fichas conocidas se repasan igual
        repasos.append(Repaso(host, libros, almacen, candidatos if candidatos and total else lambda _libro: [], hoy, cerrojo))

    def sigue():
        return reloj() - inicio < segundos

    def resumen():
        return {r.host: dict(r.cuenta) for r in repasos}

    with ThreadPoolExecutor(max_workers=max(1, len(repasos))) as hilos:
        faenas = {hilos.submit(r.pasar, pedir(), sigue) for r in repasos}
        while faenas:
            hechas, faenas = wait(faenas, timeout=cada)
            for f in hechas:
                f.result()
            if faenas and not hechas:
                with cerrojo:
                    foto = copy.deepcopy(almacen)
                guardar(foto, resumen())
    guardar(almacen, resumen())
    for r in repasos:
        if r.averiada:
            avisos.append(f'{r.host}: ha cambiado su web ({dict(r.cuenta)}); no se ha retirado nada, revisar recursos_oficiales.py')
        elif r.frenada and not r.cuenta['con_ficha']:
            avisos.append(f'{r.host}: rechaza las lecturas (403/429)')
    return resumen(), avisos


def guardador(original, escribir=catalogo_estado.escribir):
    """guardar(almacen, cuenta): sube los cambios sobre la cabeza de la rama (compare-and-swap de catalogo_estado)."""
    def guardar(almacen, cuenta):
        datos = fusionar(None, almacen, {})
        con_ficha = sum(1 for v in almacen.values() if hallados(v))
        escribir(NOMBRE, datos, f'Recursos oficiales: {con_ficha} libros', rehacer=lambda remoto: fusionar(remoto, almacen, original))
        print(f'Recursos guardados: {con_ficha} libros, {json.dumps(cuenta)}, {len(datos) // 1024} KB', flush=True)
    return guardar


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--minutos', type=float, default=330)
    args = parser.parse_args()
    import reading_catalogue_store as catalogue_store
    almacen = abrir()
    _, avisos = recoger(catalogue_store.load(ROOT / 'data/reading-catalogue.json'), almacen,
                        datetime.now(ZoneInfo('Europe/Madrid')).date(), pedir=pedidor,
                        guardar=guardador(copy.deepcopy(almacen)), segundos=args.minutos * 60)
    fallo = corte(avisos)
    if fallo:
        sys.exit(fallo)


if __name__ == '__main__':
    main()
