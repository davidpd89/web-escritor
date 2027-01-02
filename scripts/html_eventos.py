"""HTMLParser con caché de eventos: tokenizar cada página una vez por job, no una vez por test.

129 contratos recorren las ~18.700 páginas con `html.parser.HTMLParser` (7.441 s de 9.651 s de la puerta, 05/12).
Casi todo ese tiempo es el tokenizador (~14 ms por página); reproducir los eventos ya grabados cuesta ~1 ms.

    from html_eventos import HTMLParser   # en lugar de `from html.parser import HTMLParser`

Misma clase base (es una subclase de la de la biblioteca), mismos eventos, mismo orden y misma `getpos()`. Con la
variable HTML_EVENTOS_DIR apuntando a un directorio, `feed(texto)` busca los eventos de ese texto (clave: SHA-1 del
texto y de `convert_charrefs`); si no están, tokeniza con el HTMLParser real, los guarda y los reproduce. Sin la
variable se comporta exactamente como `html.parser.HTMLParser`.

Lo que se graba: starttag, startendtag, endtag, data, comment, decl, pi, unknown_decl, charref y entityref (estos
dos solo con convert_charrefs=False), cada uno con la posición (línea, columna) que devolvería getpos(). Los eventos
que el HTMLParser real emite en close() (texto pendiente al final) se reproducen también en close().

Fuera de ese contrato (subclases que llamen a get_starttag_text(), lean rawdata o cambien set_cdata_mode a mano) se
tokeniza de verdad: la clase lo detecta y desactiva la caché para esa subclase.

    python scripts/html_eventos.py --calentar [-j N]   # tokeniza en paralelo todo `*.html` del árbol publicado
"""
from __future__ import annotations

import functools
import hashlib
import marshal
import os
import re
import sys
import tempfile
import zlib
from html import parser as _hp
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV = 'HTML_EVENTOS_DIR'
VERSION = b'html-eventos-v2'
MIN_CHARS = 2048            # las fixtures de los tests no merecen un fichero de caché

# Códigos de evento: (código, línea, columna, *argumentos)
_START, _STARTEND, _END, _DATA, _COMMENT, _DECL, _PI, _UNKNOWN, _CHARREF, _ENTITYREF, _CLOSE, _FIN = range(12)
_HANDLERS = {_START: 'handle_starttag', _STARTEND: 'handle_startendtag', _END: 'handle_endtag',
             _DATA: 'handle_data', _COMMENT: 'handle_comment', _DECL: 'handle_decl', _PI: 'handle_pi',
             _UNKNOWN: 'unknown_decl', _CHARREF: 'handle_charref', _ENTITYREF: 'handle_entityref'}
# Lo que una subclase no puede usar sin que la caché cambie el resultado.
_FUERA_DE_CONTRATO = ('get_starttag_text', 'rawdata', 'set_cdata_mode', 'clear_cdata_mode', 'cdata_elem',
                      'goahead', 'parse_starttag', 'parse_endtag', 'interesting')


class _Grabador(_hp.HTMLParser):
    """El HTMLParser real; cada evento se apunta con la posición que vería el handler."""

    def __init__(self, convert_charrefs: bool):
        super().__init__(convert_charrefs=convert_charrefs)
        self.eventos: list[tuple] = []

    def _apuntar(self, codigo, *args):
        self.eventos.append((codigo, self.lineno, self.offset, *args))

    def handle_starttag(self, tag, attrs):
        self._apuntar(_START, tag, attrs)

    def handle_startendtag(self, tag, attrs):
        self._apuntar(_STARTEND, tag, attrs)

    def handle_endtag(self, tag):
        self._apuntar(_END, tag)

    def handle_data(self, data):
        self._apuntar(_DATA, data)

    def handle_comment(self, data):
        self._apuntar(_COMMENT, data)

    def handle_decl(self, decl):
        self._apuntar(_DECL, decl)

    def handle_pi(self, data):
        self._apuntar(_PI, data)

    def unknown_decl(self, data):
        self._apuntar(_UNKNOWN, data)

    def handle_charref(self, name):
        self._apuntar(_CHARREF, name)

    def handle_entityref(self, name):
        self._apuntar(_ENTITYREF, name)


def tokenizar(texto: str, convert_charrefs: bool = True) -> list[tuple]:
    """Eventos del HTMLParser real para `texto` (feed + marca + close)."""
    g = _Grabador(convert_charrefs)
    g.feed(texto)
    g.eventos.append((_CLOSE, g.lineno, g.offset))
    g.close()
    g.eventos.append((_FIN, g.lineno, g.offset))   # getpos() tras close()
    return g.eventos


def _clave(texto: str, convert_charrefs: bool) -> str:
    h = hashlib.sha256(VERSION)
    h.update(sys.version.encode())   # html.parser cambia entre parches de Python (comentarios, script)
    h.update(b'1' if convert_charrefs else b'0')
    h.update(texto.encode('utf-8', 'surrogatepass'))
    return h.hexdigest()


def _ruta(directorio: Path, clave: str) -> Path:
    return directorio / clave[:2] / f'{clave}.z'


def eventos(texto: str, convert_charrefs: bool = True, directorio: Path | None = None,
            grabar: bool = True) -> list[tuple] | None:
    """Eventos de `texto`, de la caché si existe; si no, tokeniza y guarda (escritura atómica). Con `grabar=False`,
    None si no están (quien llama tokeniza sin grabar: ver HTMLParser.SOLO_LEER)."""
    if directorio is None:
        return tokenizar(texto, convert_charrefs)
    ruta = _ruta(directorio, _clave(texto, convert_charrefs))
    try:
        # Caché propia: solo la escribe este módulo en un directorio del runner (o del usuario), nunca datos de fuera.
        return marshal.loads(zlib.decompress(ruta.read_bytes()))  # skipcq: BAN-B302
    except (OSError, ValueError, EOFError, TypeError, zlib.error):
        pass   # ausente o corrupto: se tokeniza y se reescribe
    if not grabar:
        return None
    evs = tokenizar(texto, convert_charrefs)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ruta.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as fh:
            # 31/12: nivel 1 (4 ms por ficha frente a 11 con el 6, y 19 KB frente a 16; leer cuesta lo mismo).
            fh.write(zlib.compress(marshal.dumps(evs), 1))
        os.replace(tmp, ruta)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return evs


def _directorio() -> Path | None:
    valor = os.environ.get(ENV, '').strip()
    return Path(valor) if valor else None


def _cacheable(cls) -> bool:
    for nombre in _FUERA_DE_CONTRATO:
        for base in cls.__mro__:
            if base in (HTMLParser, _hp.HTMLParser, object):
                break
            if nombre in vars(base):
                return False
    return True


_VACIAS = ('meta', 'link', 'img', 'input', 'source', 'base')


@functools.lru_cache(maxsize=None)
def _patron(etiquetas):
    partes = [rf'<(?:{"|".join(t)})\b{resto}' for t, resto in (
        ([e for e in etiquetas if e in _VACIAS], r'[^>]*>'),) if t]
    partes += [rf'<{e}\b[^>]*>.*?</{e}\s*>' for e in etiquetas if e not in _VACIAS]
    # Comentarios, guiones y estilos se saltan enteros: dentro puede haber texto que parezca una etiqueta.
    salto = '|'.join([r'<!--.*?-->'] + [rf'<{e}\b[^>]*>.*?</{e}\s*>' for e in ('script', 'style') if e not in etiquetas])
    return re.compile(f'(?:{salto})|({"|".join(partes)})', re.S | re.I)


def solo(texto: str, etiquetas) -> str:
    """Solo los elementos `etiquetas` de una página, enteros y en su orden. 27/12: diez contratos troceaban 36.000
    páginas de 80 KB para mirar un guión o un enlace, y en main dos ya no acababan en 900 s. Vale para HTML bien
    cerrado y con `>` escapado en los atributos, el que escriben los constructores (tests/test_html_eventos.py)."""
    return '\n'.join(m for m in _patron(tuple(etiquetas)).findall(texto) if m)


class HTMLParser(_hp.HTMLParser):
    """`html.parser.HTMLParser` que reproduce los eventos de la caché cuando puede.

    Una subclase que solo mira unas etiquetas las declara en `SOLO`: ve los mismos eventos de esas etiquetas y de su
    contenido, sin trocear el resto de la página (getpos() no vale entonces).

    Con `SOLO_LEER = True` reproduce lo que ya esté en la caché, pero una página que no esté se tokeniza de verdad sin
    grabarla: grabar cuesta más que tokenizar (grabar los eventos, comprimirlos y escribir: 31 s frente a 10 s en
    1.500 fichas) y solo compensa si otro contrato vuelve a leer esa página. 02/01: el de referencias semánticas, el
    primero en arrancar y el único que recorre las 71.000 páginas, no acababa en sus 900 s con la caché fría."""

    SOLO: tuple[str, ...] = ()
    SOLO_LEER: bool = False

    def __init__(self, *, convert_charrefs: bool = True):
        super().__init__(convert_charrefs=convert_charrefs)
        self.__convert = convert_charrefs
        self.__pendientes: list[tuple] | None = None
        self.__real = False      # ya se usó el tokenizador real en esta instancia

    def reset(self):
        super().reset()
        self.__pendientes = None
        self.__real = False

    def feed(self, data):
        if self.SOLO:
            self.__real = True
            return super().feed(solo(data, self.SOLO))
        directorio = _directorio()
        if (self.__real or self.__pendientes is not None or directorio is None or len(data) < MIN_CHARS
                or not _cacheable(type(self))):
            self.__real = True
            return super().feed(data)
        evs = eventos(data, self.__convert, directorio, grabar=not self.SOLO_LEER)
        if evs is None:            # SOLO_LEER y la página no está en la caché
            self.__real = True
            return super().feed(data)
        corte = next((i for i, e in enumerate(evs) if e[0] == _CLOSE), None)
        if corte is None:          # caché sin marca de cierre (versión distinta): se tokeniza de verdad
            self.__real = True
            return super().feed(data)
        self.__pendientes = evs[corte + 1:]
        self.__reproducir(evs[:corte])
        # lineno/offset son de ParserBase (los crea reset()); se restauran como los dejaría el tokenizador real.
        self.lineno, self.offset = evs[corte][1], evs[corte][2]  # skipcq: PYL-W0201
        return None

    def close(self):
        if self.__pendientes is None:
            return super().close()
        pendientes, self.__pendientes = self.__pendientes, []
        self.__reproducir(pendientes)
        return None

    def __reproducir(self, evs):
        handlers = {codigo: getattr(self, nombre) for codigo, nombre in _HANDLERS.items()}
        for e in evs:
            self.lineno, self.offset = e[1], e[2]  # skipcq: PYL-W0201
            if e[0] != _FIN:
                handlers[e[0]](*e[3:])


def _calentar_uno(args):
    ruta, convert, directorio = args
    try:
        texto = Path(ruta).read_text(encoding='utf-8')
    except (OSError, UnicodeDecodeError):
        return 0
    if len(texto) < MIN_CHARS:
        return 0
    eventos(texto, convert, Path(directorio))
    return 1


def calentar(directorio: Path, root: Path = ROOT, procesos: int | None = None) -> int:
    """Tokeniza en paralelo todas las páginas del árbol publicado (las dos variantes de convert_charrefs no: solo
    True, la que usan 127 de los 129 contratos; las otras se graban al primer uso)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import arbol_publicado
    from concurrent.futures import ProcessPoolExecutor
    paginas = [str(root / rel) for rel in arbol_publicado.listar(root, '*.html')]
    trabajo = [(p, True, str(directorio)) for p in paginas]
    with ProcessPoolExecutor(max_workers=procesos or os.cpu_count() or 2) as pool:
        return sum(pool.map(_calentar_uno, trabajo, chunksize=64))


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    ap.add_argument('--calentar', action='store_true', help='tokenizar todo *.html del árbol publicado')
    ap.add_argument('-j', type=int, default=None, help='procesos (por defecto, todos los núcleos)')
    a = ap.parse_args(argv)
    directorio = _directorio()
    if not a.calentar:
        ap.print_help()
        return 2
    if directorio is None:
        print(f'{ENV} sin definir: nada que calentar')
        return 0
    import time
    t = time.time()
    n = calentar(directorio, procesos=a.j)
    print(f'html_eventos: {n} páginas en caché ({directorio}) en {time.time() - t:.0f} s')
    return 0 if n else 1   # sin páginas no hay caché: el guion avisa


if __name__ == '__main__':
    sys.exit(main())
