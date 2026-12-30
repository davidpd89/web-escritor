"""Coherencia bibliográfica del texto de un autor: el puesto en nuestro catálogo no es el número en la saga.

29/12/2026: el autor de «Witch Watch» recomendaba empezar por el tomo 21 porque era el primero que teníamos. Le pasaba a
126 autores. Un solo detector para todo: la ficha de autor pinta el texto ya corregido (`normaliza`), la redacción pide
otra versión si recomienda un tomo suelto (`inicios_intermedios`) y las pruebas usan las mismas funciones. Puro: no lee
ficheros ni carga el catálogo; el número de cada título sale de `orden_sagas`.
"""
from __future__ import annotations

import re

import orden_sagas

# El motivo dice que ese libro se puede leer sin los anteriores: la recomendación vale aunque no sea el primero.
INDEPENDIENTE = re.compile(
    r'autoconclusiv|independiente|por separado|por su cuenta|historia (?:completa|cerrada)|se (?:puede )?lee[r]? (?:sola?|suelt[oa])|'
    r'sin (?:haber leido|necesidad de|conocer|leer)|no (?:hace falta|es necesario|requiere|exige|necesita)|'
    r'primer[ao]? (?:novela |libro |obra |titulo |entrega )?(?:que (?:publico|escribio)|publicad[oa])')
ROTULOS = re.compile(r'\b(?:libro|tomo|vol|volumen|volume|num|numero|n|no|nº|manga|comic)\b')


# Grupos del catálogo (`book_group`) según lo que hace falta para decir que un tomo no es por donde se empieza. Una guía
# o un ensayo numerados («París de cerca 8») se leen sueltos. En cómic e infantil hay muchas series sin orden («Superman»,
# biografías de deportistas): ahí solo cuenta el número escrito en el título («Witch watch, vol 22»).
CON_ORDEN = frozenset(('novela', 'juvenil'))
CON_NUMERO_ESCRITO = frozenset(('comic', 'infantil'))


def _igual(titulo):
    """Título sin mayúsculas ni espacios de más. Con `_plain` todos los títulos en japonés eran el mismo: ''."""
    return ' '.join(titulo.casefold().split())


class Obras:
    """Lo que el catálogo declara de los libros de un autor.

    `grupo`: función libro → grupo del catálogo (`book_group`); sin ella, todos son novela."""

    def __init__(self, libros, edition_key, colecciones=frozenset(), grupo=None):
        self.clave, self.explicitos, self.titulos, self.catalogo = edition_key, {}, {}, set()
        self.nombres, numeros, sub = {}, {}, orden_sagas.subseries(libros)
        self.confirmadas, self.grupos, dichos = set(), {}, []
        for libro in libros:
            titulo = libro['titulo']
            if orden_sagas.es_pack(titulo):
                continue
            obra, amazon = edition_key(titulo), orden_sagas._amazon(libro)
            if not obra:
                continue
            self.catalogo.add(obra)
            self.grupos.setdefault(obra, grupo(libro) if grupo else 'novela')
            if amazon and (amazon[0] in colecciones or amazon[0].startswith('biblioteca ')):  # «Biblioteca Italo Calvino» no es una saga
                dicho = orden_sagas.del_titulo(titulo)
                dicho = None if dicho and dicho[0] in (*colecciones, amazon[0]) else dicho
            else:
                dicho = orden_sagas.numero_explicito(libro, sub)
                if amazon and dicho == amazon:
                    self.confirmadas.add(amazon[0])
                    self.nombres.setdefault(amazon[0], orden_sagas.nombre_saga(libro['saga_amazon']['nombre'], orden_sagas.textos_de(libro)))
            dichos.append((titulo, dicho))
            if dicho:
                self.explicitos.setdefault((obra, dicho[0]), dicho[1])
                self.titulos.setdefault(dicho, titulo)
                numeros.setdefault(dicho[0], set()).add(dicho[1])
        for titulo, _ in dichos:  # el título, cuando Amazon habla de otra serie: «The Defender (Dioses del juego, 2)»
            if (escrito := orden_sagas.del_titulo(titulo)) and escrito[0] not in colecciones and not escrito[0].startswith('biblioteca '):
                self.explicitos.setdefault((edition_key(titulo), escrito[0]), escrito[1])
        orden_sagas.suma_sin_subtitulo(dichos, self.explicitos, self.catalogo, edition_key)
        # Un número en un solo título no hace una serie: «Fahrenheit 451».
        self.confirmadas |= {k for k, n in numeros.items() if len(n) > 1}

    def con_orden(self, titulo, clave):
        """¿Consta que este tomo se lee después de los anteriores? De un título sin ficha se toma el grupo habitual del autor."""
        grupos = list(self.grupos.values())
        grupo = self.grupos.get(self.clave(titulo)) or (max(sorted(set(map(str, grupos))), key=grupos.count) if grupos else 'novela')
        escrito = orden_sagas.del_titulo(titulo)
        return grupo in CON_ORDEN or (grupo in CON_NUMERO_ESCRITO and bool(escrito) and escrito[0] == clave)

    def numeros(self, saga, texto=None):
        return orden_sagas.numeros_de_lista(saga, self.clave, self.explicitos, self.catalogo, texto)

    def numero_de(self, titulo):
        """(nombre de la saga, número) que el catálogo declara de un libro que se lee en orden, o None."""
        obra = self.clave(titulo)
        for (o, clave), n in self.explicitos.items():
            if o == obra and clave in self.confirmadas and self.con_orden(titulo, clave):
                return self.nombres.get(clave) or clave.capitalize(), n
        return None

    def entrega(self, titulo, texto):
        """(clave de la serie, nombre, número real) de un título del texto de este autor, o None si no se sabe."""
        obra = self.clave(titulo)
        if not obra:
            return None
        for s in texto.get('sagas') or []:
            for x, n in zip(s['libros'], self.numeros(s, texto)):
                if n and self.clave(x) == obra:
                    return orden_sagas.nombre_serie(s['nombre']), orden_sagas.nombre_visible(s['nombre']), n
        dicho = orden_sagas._dice(titulo)
        propias = [(k, n) for (o, k), n in self.explicitos.items() if o == obra] + ([dicho[:2]] if dicho else [])
        de_texto = {orden_sagas.nombre_serie(s['nombre']): s['nombre'] for s in texto.get('sagas') or []}
        for clave, n in propias:
            if clave in self.confirmadas or clave in de_texto:
                nombre = de_texto.get(clave) or self.nombres.get(clave) or (dicho[2] if dicho and dicho[0] == clave else clave.capitalize())
                return clave, orden_sagas.nombre_visible(nombre), n
        return None


def solo_numero(titulo, clave):
    """¿El título es solo la serie y el número («Witch watch, vol 22»)? «La asistenta te vigila (La asistenta 3)» no."""
    resto = orden_sagas._plain(titulo)
    resto = ROTULOS.sub(' ', re.sub(r'[^a-z0-9]+', ' ', resto))
    return re.sub(r'\d+', '', orden_sagas.nombre_serie(resto)).split() == clave.split()


PARENTESIS_FINAL = re.compile(r'[(\[][^()\[\]]*[)\]]$')
EDICION = re.compile(r'\b(?:edici[oó]n|ediciones)\b.*', re.I)


def sin_edicion(nombre):
    """«Harry Potter (edición ilustrada)» y «Harry Potter, edición ilustrada» son «Harry Potter»."""
    return EDICION.sub('', PARENTESIS_FINAL.sub('', nombre.strip())).rstrip(' :,–-')


def primera_obra(nombre, obras):
    """Título del catálogo que es el libro 1 de esa saga, también si la tienda numera aparte una de sus ediciones:
    «Harry Potter (edición ilustrada)» es la misma saga que «Harry Potter». None si no lo tenemos."""
    for n in dict.fromkeys((nombre, sin_edicion(nombre))):
        if n and (titulo := obras.titulos.get((orden_sagas.nombre_serie(n), 1))):
            return titulo
    return None


def contradice(titulo, nombre, numero):
    """¿El título escribe otro número junto al nombre de la serie («Serie Bevilacqua y Chamorro: 7» y la tienda dice 8)?"""
    serie = re.sub(r'[^a-z0-9]+', ' ', orden_sagas._plain(nombre)).strip()
    dicho = re.search(r'\b' + re.escape(serie) + r' (?:(?:libro|vol|volumen|tomo|n|no|num) )?0*(\d{1,3})\b',
                      re.sub(r'[^a-z0-9]+', ' ', orden_sagas._plain(titulo))) if serie else None
    return dicho is not None and int(dicho[1]) != numero


def primero_conocido(clave, nombre, texto, obras):
    """(título, está en el catálogo) del libro 1 de esa serie, o None si no se sabe cómo se titula."""
    for s in texto.get('sagas') or []:
        if orden_sagas.nombre_serie(s['nombre']) == clave:
            for x, n in zip(s['libros'], obras.numeros(s, texto)):
                if n == 1:
                    return x, obras.clave(x) in obras.catalogo
    if titulo := obras.titulos.get((clave, 1)):
        return titulo, True
    return None


def inicios_intermedios(texto, obras):
    """[(entrada de por_donde_empezar, clave, nombre, número)] de las que mandan empezar por un tomo que no es el primero.

    No cuentan las que explican que se lee por separado ni las que se publicaron antes que el libro 1 (una precuela
    numerada delante: ahí hay dos órdenes legítimos y manda el de publicación)."""
    anio = {obras.clave(w['titulo']): w['anio'] for w in texto.get('obras') or [] if type(w.get('anio')) is int}
    salida, vistos = [], set()
    for x in texto.get('por_donde_empezar') or []:
        dicho = obras.entrega(x['titulo'], texto)
        if not dicho:
            continue
        clave, nombre, n = dicho
        if n == 1:
            vistos.add(clave)
        if n <= 1 or clave in vistos or not obras.con_orden(x['titulo'], clave) or INDEPENDIENTE.search(orden_sagas._plain(x['motivo'])):
            continue
        uno = primero_conocido(clave, nombre, texto, obras)
        suyo, primero = anio.get(obras.clave(x['titulo'])), uno and anio.get(obras.clave(uno[0]))
        if suyo is not None and primero is not None and suyo < primero:
            continue
        salida.append((x, clave, nombre, n))
    return salida


def _inicio(texto, obras):
    malos = {id(x): (clave, nombre, n) for x, clave, nombre, n in inicios_intermedios(texto, obras)}
    if not malos:
        return texto['por_donde_empezar']
    salida, detras, puestas = [], [], set()
    unos = {}
    for x in texto['por_donde_empezar']:
        if (dicho := obras.entrega(x['titulo'], texto)) and dicho[2] == 1:
            unos.setdefault(dicho[0], x)
    for clave, nombre, _ in malos.values():  # «Sandokán. Los tigres de Mompracem» ya es el libro 1, aunque se titule de otro modo
        if clave not in unos and (uno := primero_conocido(clave, nombre, texto, obras)):
            for x in texto['por_donde_empezar']:
                corto, largo = sorted((orden_sagas._plain(uno[0]), orden_sagas._plain(x['titulo'])), key=len)
                if id(x) not in malos and len(corto) > 7 and corto in largo:
                    unos.setdefault(clave, x)
    for x in texto['por_donde_empezar']:
        if id(x) not in malos:
            if not any(x is unos.get(c) for c in puestas):
                salida.append(x)
            continue
        clave, nombre, n = malos[id(x)]
        if clave not in puestas:
            puestas.add(clave)
            if clave in unos:
                salida.append(unos[clave])
            elif uno := primero_conocido(clave, nombre, texto, obras) or (solo_numero(x['titulo'], clave) and (f'{nombre} 1', False)):
                titulo, tenemos = uno
                salida.append({'titulo': titulo, 'motivo': f'Es el libro 1 de la saga «{nombre}»: el orden de lectura empieza aquí.'
                                                           + ('' if tenemos else ' Todavía no tiene ficha en nuestro catálogo.'),
                               **({} if tenemos else {'sin_ficha': True})})
            else:  # se sabe que no es el primero, pero no cómo se titula el que lo es: se dice, sin inventarlo
                detras.append({**x, 'sin_primero': True, 'motivo': f'Es el libro {n} de la saga «{nombre}», no el primero. ' + x['motivo']})
                continue
        if not solo_numero(x['titulo'], clave):
            detras.append({**x, 'motivo': f'Es el libro {n} de la saga «{nombre}». ' + x['motivo']})
    return (salida + detras)[:3]


def ordena_sagas(texto, obras):
    """Las sagas sin títulos repetidos, cada una con sus `numeros`. Se reordena solo si todos los títulos llevan el suyo
    escrito; si la numeración de la tienda contradice el orden del texto, no se sabe cuál acierta y va sin números."""
    salida = []
    for s in texto.get('sagas') or []:
        vistos, libros = set(), []
        for x in s['libros']:
            k = _igual(x)
            if k not in vistos:
                vistos.add(k)
                libros.append(x)
        s = {**s, 'libros': libros}
        numeros = obras.numeros(s, texto)
        escritos = [(orden_sagas.del_titulo(x) or (None, None))[1] for x in libros]
        if None not in numeros and numeros == escritos and len(set(numeros)) == len(numeros):
            pares = sorted(zip(numeros, libros), key=lambda p: p[0])
            numeros, s['libros'] = [n for n, _ in pares], [x for _, x in pares]
        dados = [n for n in numeros if n is not None]
        if any(b <= a for a, b in zip(dados, dados[1:])):
            numeros = [None] * len(numeros)
        salida.append({**s, 'numeros': numeros})
    return salida


def limpia_obras(texto, obras):
    """Una obra por línea: sin la misma obra dos veces en el mismo año ni «X, vol. 21» con el año de la serie «X».
    «Perfectos mentirosos 2», de otro año, es otra novela y se queda."""
    lista, vistas, salida = texto.get('obras') or [], set(), []
    enteras = {(orden_sagas.nombre_serie(w['titulo']), w['anio']) for w in lista}
    for w in lista:
        obra, dicho = (_igual(w['titulo']), w['anio']), orden_sagas.del_titulo(w['titulo'])
        if obra in vistas or (dicho and dicho[1] > 1 and dicho in {(k, dicho[1]) for k, a in enteras if a == w['anio']}
                              and solo_numero(w['titulo'], dicho[0])):
            continue
        vistas.add(obra)
        salida.append(w)
    return salida


HABLA_DEL_CATALOGO = re.compile(r'\b(?:catalogo|seleccion|referencia|disponibles?|figuran?|listado|recogid[oa]s?)\b')
NOMBRA_PRIMERO = re.compile(r'\b(?:primer[ao]?|desde el principio|(?:tomo|volumen|libro|vol\.?|numero|#) ?0?1|uno)\b')


def limpia_faq(texto):
    """Las preguntas de por dónde empezar o en qué orden sin las que responden con tomos sueltos («figuran el 8 y el 9»)."""
    salida = []
    for f in texto.get('faq') or []:
        p, r = orden_sagas._plain(f['pregunta']), orden_sagas._plain(f['respuesta'])
        if re.search(r'\b(?:orden|empezar|empiez|primero)', p) and HABLA_DEL_CATALOGO.search(r) and not NOMBRA_PRIMERO.search(r):
            tomos = [(r.index(t), n) for w in _titulos(texto) if (d := orden_sagas.del_titulo(w)) and (n := d[1])
                     and solo_numero(w, d[0]) and (t := orden_sagas._plain(w)) in r]
            if tomos and min(tomos)[1] > 1 and all(n > 1 for _, n in tomos):
                continue
        salida.append(f)
    return salida


def _titulos(texto):
    return {*(x['titulo'] for x in texto['por_donde_empezar']), *(w['titulo'] for w in texto.get('obras') or []),
            *(x for s in texto.get('sagas') or [] for x in s['libros'])}


def normaliza(texto, obras):
    """Copia del texto de autor sin contradicciones con los números reales de sus sagas. No toca lo que no sabe."""
    if not texto or not isinstance(texto.get('por_donde_empezar'), list):  # texto a medias: al menos, sus números
        return {**texto, 'sagas': ordena_sagas(texto, obras)} if texto and texto.get('sagas') else texto
    return {**texto, 'por_donde_empezar': _inicio(texto, obras), 'obras': limpia_obras(texto, obras), 'sagas': ordena_sagas(texto, obras),
            'faq': limpia_faq(texto)}


def faltan(numeros):
    """Del 1 al último que se conoce, los números que la lista no trae; [] si no se sabe el de todos."""
    if not numeros or None in numeros:
        return []
    return [n for n in range(1, max(numeros) + 1) if n not in numeros]
