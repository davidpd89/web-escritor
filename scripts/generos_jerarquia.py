"""Árbol de géneros del catálogo (David, D6, 23/12/2026; ADR 0012): Tipo de libro > Género > Subgénero > Sub-subgénero.

Lee `config/generos-jerarquia.json` (único sitio con los tipos, los grupos grandes, los sinónimos y las edades) y
convierte un camino del árbol de categorías de amazon.es (departamento, género, subgéneros…) en los niveles que pinta
el catálogo. Lo usan `amazon_rutas_catalogo.py` (rutas) y `build-reading-catalogue.py` (edad de cada libro).

- Sinónimos: primero el mapa explícito; después, los nombres que solo cambian en plural, género gramatical, tildes,
  mayúsculas u orden de palabras («Gótica»/«Gótico», «Magos y brujas»/«Brujas y magos») se juntan solos en uno, salvo
  los pares de `distintos`. El nombre que queda es el destino del mapa o, si no, el más corto (desempate alfabético).
- Poesía y Teatro son tipos (al nivel de Novela): un camino de Novela que pasa por ellos sale de Novela.
- Primer nivel por tipo: «grupos» (los de la configuración; sin grupo, el propio género), «departamento» (el de
  Amazon) o «edad» (tramo de edad; el builder lo calcula por libro con `banda_edad`).
- Un nivel con el mismo nombre que su tipo o su grupo sobra (Misterio y thriller > Misterio y thriller) y se salta.
"""
from __future__ import annotations

import functools
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'config' / 'generos-jerarquia.json'
# Edad dicha con todas sus letras en el título o la sinopsis: «(Castellano - A PARTIR DE 3 AÑOS - ÁLBUMES)», «para niños y
# niñas de 8 a 11 años», «lectores de +7 años». Sin «los» en la primera («a partir de los 12 años vivió en…» es biografía)
# y con quién lee delante en la segunda.
_EDAD_TEXTO = (re.compile(r'\ba partir de (\d{1,2}) anos\b'),
               re.compile(r'\b(?:ninos|ninas|lectores|lectoras|peques|edades|recomendado|recomendada)(?: y ninas| y ninos)?(?: a partir)?(?: de| entre| desde)*(?: los)? ?\+? ?(\d{1,2})(?: ?(?:a|y|-) ?\d{1,2})? anos\b'))
_VACIAS = frozenset('y e de del la el los las a en por para'.split())


_FUERA_DE_LATIN = re.compile('[^\x00-\u02ff]')  # las tildes sueltas (Mn) empiezan en U+0300


def plano(texto):
    # Solo se mira letra a letra lo que puede ser una tilde: pasar las 30.000 sinopsis enteras costaba medio minuto en
    # cada construcción de la web y en cada turno de textos (25/12/2026).
    p = unicodedata.normalize('NFD', (texto or '').casefold())
    return p if p.isascii() else _FUERA_DE_LATIN.sub(lambda m: '' if unicodedata.category(m.group()) == 'Mn' else m.group(), p)


def clave(nombre):
    """Clave de parecido: sin tildes ni mayúsculas, sin palabras vacías, sin plural ni -o/-a final, palabras ordenadas."""
    palabras = []
    for t in re.findall(r'[a-z0-9]+', plano(nombre)):
        if t in _VACIAS:
            continue
        for suf in ('es', 's'):
            if len(t) > 4 and t.endswith(suf):
                t = t[:-len(suf)]
                break
        if len(t) > 3 and t[-1] in 'oa':
            t = t[:-1]
        palabras.append(t)
    return ' '.join(sorted(palabras))


@functools.cache
def cargar(ruta=CONFIG):
    return json.loads(Path(ruta).read_text(encoding='utf-8'))


class Jerarquia:
    def __init__(self, config=None, nombres=()):
        """`nombres`: todos los nombres del árbol de Amazon, para elegir siempre el mismo representante de cada clave."""
        self.cfg = config or cargar()
        self.max = int(self.cfg['max_primer_nivel'])
        self.tipos = {t['slug']: t for t in self.cfg['tipos']}
        self.sin = dict(self.cfg.get('sinonimos') or {})
        self.distintos = {n for par in self.cfg.get('distintos') or () for n in par}
        # Un sinónimo vale también para sus variantes («Thrillers y suspense» como «Thriller y suspense»).
        self._sin_clave = {clave(s): t for s, t in self.sin.items()}
        destinos = set(self.sin.values())
        por_clave = {}
        for n in {*nombres, *self.sin, *destinos}:
            n = self._directo(n)
            if n in self.distintos:
                continue
            por_clave.setdefault(clave(n), set()).add(n)
        # Representante: el destino de un sinónimo si lo hay; si no, el más corto, el que lleva tildes («Fútbol», no
        # «Futbol») y el alfabético.
        tildes = lambda n: sum(a != b for a, b in zip(n.casefold(), plano(n)))
        self.rep = {k: min(v, key=lambda n: (n not in destinos, len(n), -tildes(n), plano(n), n)) for k, v in por_clave.items()}
        self.desde_genero = {self.canon(g): slug for slug, t in self.tipos.items() for g in t.get('desde_genero') or ()}

    def _directo(self, nombre):
        if nombre in self.distintos:
            return nombre
        return self.sin.get(nombre) or self._sin_clave.get(clave(nombre)) or nombre

    def canon(self, nombre):
        n = self._directo(nombre)
        return n if n in self.distintos else self.rep.get(clave(n), n)

    def _grupo(self, tipo, depto, nombres):
        for g in tipo.get('grupos') or ():
            if depto in (g.get('departamentos') or ()):
                return g
        primero = nombres[0] if nombres else ''
        for g in tipo.get('grupos') or ():
            if primero and primero in {self.canon(x) for x in g.get('generos') or ()}:
                return g
        return None

    def niveles(self, tipo_slug, depto, nombres):
        """(tipo de libro, [primer nivel, segundo, tercero…]) de un camino de Amazon: `depto` es el departamento
        (nombre corto) y `nombres` los nodos de debajo del género incluido, en orden. Para el tipo de primer nivel
        «edad» el primer nivel es el departamento (Infantil/Juvenil): el builder lo cambia por el tramo de edad."""
        tipo = self.tipos.get(tipo_slug)
        if not tipo:
            return tipo_slug, []
        nombres = [self.canon(n) for n in nombres]
        for i, n in enumerate(nombres):
            if n in self.desde_genero and tipo_slug == 'novela':
                tipo_slug = self.desde_genero[n]
                tipo, nombres = self.tipos[tipo_slug], nombres[i + 1:]
                break
        modo = tipo.get('primer_nivel')
        if tipo.get('desde_genero'):
            primero, resto = (nombres[0], nombres[1:]) if nombres else ('', [])
        elif modo in ('departamento', 'edad'):
            primero, resto = (tipo.get('renombrar') or {}).get(depto, depto), nombres
        else:
            # Un nivel «transparente» (Cómic > Ficción literaria > Terror) deja subir a sus hijos al primer nivel.
            transparentes = {self.canon(x) for x in tipo.get('transparentes') or ()}
            while len(nombres) > 1 and nombres[0] in transparentes:
                nombres = nombres[1:]
            g = self._grupo(tipo, depto, nombres)
            if g:
                primero = g['nombre']
                resto = ([depto] if depto in (g.get('departamento_como_nivel') or ()) else []) + nombres
            elif nombres:
                primero, resto = (tipo.get('por_defecto') or nombres[0]), nombres
            else:
                primero, resto = '', []
        fuera, out = {self.canon(tipo['nombre']), self.canon(primero)}, []
        for n in resto:
            if n not in fuera and n not in out:
                out.append(n)
        return tipo_slug, ([primero] + out) if primero else []

    # Edad (Infantil y juvenil) ------------------------------------------------------------------------------------
    def bandas(self):
        return self.cfg['edad']['bandas']

    def edad_de_coleccion(self, libro):
        """Edad que dice la colección del libro (23/12, Jimmy Olsen de «DC Young Adults» caía en Infantil): «A partir de
        12 años» si alguna colección lleva una palabra de `edad.colecciones` («Juvenil», «Young adults», «Libros para
        adolescentes») sin otra de `colecciones_ambiguas` («Cómic infantil juvenil» no dice tramo); '' si no.
        Colecciones: el campo `coleccion`, los paréntesis del título («… (LITERATURA JUVENIL)», como los pone Amazon) y el
        prefijo «Colección. Título». Solo palabras, no números: «(Mundo 3D)» no es una edad."""
        e = self.cfg['edad']
        palabras, ambiguas = e.get('colecciones') or {}, e.get('colecciones_ambiguas') or ()
        titulo = libro.get('titulo') or ''
        textos = [libro.get('coleccion') or '', *re.findall(r'\(([^()]*)\)', titulo), titulo.split('. ', 1)[0] if '. ' in titulo else '']
        hay = lambda p, t: re.search(r'\b' + re.escape(plano(p)) + r'\b', t)
        edades = [v for t in map(plano, textos) if t and not any(hay(a, t) for a in ambiguas)
                  for k, v in palabras.items() if hay(k, t)]
        return f'A partir de {min(edades)} años' if edades else ''

    def edad_de_texto(self, libro):
        """Edad que dicen el título o la sinopsis de un libro para niños (24/12: 163 libros «sin indicar» la llevaban en
        el título); '' si no la dicen o pasa de 16 años. La menor de las que aparezcan."""
        edades = [n for campo in ('titulo', 'sinopsis_completa') if ' anos' in (t := plano(libro.get(campo) or ''))
                  for rx in _EDAD_TEXTO for m in rx.finditer(t) if (n := int(m.group(1))) <= 16]
        return f'A partir de {min(edades)} años' if edades else ''

    def banda_edad(self, texto, depto=''):
        """Tramo de edad (slug) de un libro: por su edad recomendada (la de la ficha de Amazon o la editorial: «De 3 a
        5 años», «A partir de 7 años», «Juvenil», «18 meses»; el builder pasa aquí la de la colección si no hay otra)
        y, sin ella, por el departamento de Amazon: Juvenil es tramo; Infantil sin más señal queda «sin indicar»."""
        e = self.cfg['edad']
        desde = None
        t = plano(texto)
        if t:
            m = re.search(r'(\d+)\s*(mes(?:es)?|anos?)?', t)
            if m:
                desde = int(m.group(1)) // 12 if (m.group(2) or '').startswith('mes') else int(m.group(1))
            else:
                desde = next((v for k, v in (e.get('palabras') or {}).items() if k in t), None)
        if desde is not None:
            con_tope = [b for b in e['bandas'] if b.get('desde') is not None]
            elegida = [b for b in con_tope if b['desde'] <= desde]
            return (elegida[-1] if elegida else con_tope[0])['slug']
        return (e.get('por_departamento') or {}).get(depto, '')

    def errores_arbol(self, rutas_por_tipo):
        """Contratos sobre {tipo: {primer nivel: nº de libros}}: ningún tipo con más de `max_primer_nivel`."""
        return [f'{t}: {len(v)} géneros de primer nivel (máximo {self.max}): {", ".join(sorted(v))}'
                for t, v in rutas_por_tipo.items() if len(v) > self.max]
