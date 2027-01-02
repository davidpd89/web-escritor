#!/usr/bin/env python3
"""La imagen que sale al compartir cada página de la web.

Una tarjeta por sección, con la cabecera de la web (firma y foto) y, cuando la
sección va de libros, portadas reales. `aplicar()` la pone en la página y lo
llama build-site-shell.py, por donde pasan todas: así ninguna plantilla decide
su imagen por su cuenta. Las fichas de libro, autor o saga siguen con su
portada, que es la imagen que les corresponde.

    python scripts/tarjetas_compartir.py            # genera las que falten
    python scripts/tarjetas_compartir.py --todas    # las rehace todas
    python scripts/tarjetas_compartir.py kindle     # solo esa

Generar necesita Playwright y Edge; aplicar, solo la biblioteca estándar.
"""
from __future__ import annotations

import argparse
import base64
import html
import io
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = 'https://davidportodiaz.com'
CARPETA = 'assets/compartir'
ANCHO, ALTO = 1200, 630

# Imágenes que ya no se comparten: la general antigua («Fantasía y romantasy»)
# y cuatro ilustraciones, dos de ellas con las tildes rotas.
RETIRADAS = (
    '/assets/david-porto-imagen-compartir.jpg',
    '/assets/og-clubes-lectura-samuel-entre-mundos.jpg',
    '/assets/og-worldbuilding-noveris-ciudad-fantastica.jpg',
    '/assets/og-noveris2.jpg',
    '/assets/og-samuel.jpg',
)

_HP, _GREG, _TRONOS, _REYES, _PRINCIPITO = (
    '9788498382662', '9788498672220', '9788401032424', '9788466657662', '9788498381498')
_SOMBRA, _SAPIENS, _MOMO, _REINA, _HOBBIT = (
    '9788408163350', '9788466347518', '9788420482767', '9788466682367', '9788445017289')
_ESPIRITUS, _ORGULLO, _JUNCO, _CIEN = (
    '9788401042751', '9788467045642', '9788417860790', '9788420471839')
_ALICIA, _ULISES, _LUCES, _DUNE = (
    '9788437610924', '9788497945424', '9788467020489', '9788466363402')
SAMUEL = 'assets/samuel-entre-mundos.webp'
MANECILLAS = 'assets/portada-las-manecillas-del-recuerdo-512.webp'

# nombre: (título, subtítulo, portadas o icono)
TARJETAS = {
    'inicio': ('', 'Libros, recomendaciones y recursos para leer y escribir', ()),
    'catalogo': ('Libros recomendados', 'Por género, temática, edad y temporada', (_HP, _SOMBRA, _SAPIENS, _MOMO, _REINA)),
    'categorias': ('Libros por categoría', 'Novela, infantil, cómic, ensayo, cocina…', (_CIEN, _GREG, _JUNCO, _ALICIA, _DUNE)),
    'sagas': ('Sagas en orden', 'Qué libro va primero y dónde seguir', (_HP, _TRONOS, _REYES, _GREG, _DUNE)),
    'pantalla': ('Qué cambia del libro a la pantalla', 'Películas y series basadas en libros', (_DUNE, _ESPIRITUS, _HP, _HOBBIT, _REINA)),
    'musica': ('Leer con banda sonora', 'La música de las películas y series de cada libro', (_ORGULLO, _HP, _DUNE, _HOBBIT, _TRONOS)),
    'premios': ('Premios literarios', 'Los libros ganadores, año a año', (_JUNCO, _CIEN, _DUNE, _MOMO)),
    'novedades': ('Novedades de la semana', 'Los libros que salen estos días en España', 'calendario'),
    'proximos': ('Próximos lanzamientos', 'Los libros que vienen, con su fecha de salida', 'calendario'),
    'kindle': ('Libros en Kindle', 'Ebooks con su precio en Amazon', 'ebook'),
    'audiolibros': ('Audiolibros', 'Libros para escuchar, con su precio en Amazon', 'cascos'),
    'autores': ('Autores', 'Sus libros, sus sagas y por dónde empezar', (_SOMBRA, _CIEN, _ORGULLO, _HOBBIT, _ESPIRITUS)),
    'oficios': ('Quién hace los libros', 'Ilustradores, traductores y narradores', (_ALICIA, _PRINCIPITO, _HP, _ULISES, _MOMO)),
    'editoriales': ('Editoriales', 'Qué publican y cómo trabajan', (_JUNCO, _MOMO, _SAPIENS, _REYES, _ALICIA)),
    'atlas': ('Atlas literario', 'Ciudades, autores y los libros que pasan en ellas', (_ULISES, _SOMBRA, _LUCES, _HOBBIT)),
    'herramientas': ('Herramientas para escritores', 'Gratis, sin registro y en tu navegador', 'pluma'),
    'piktochart': ('Piktochart en español', 'Carteles, infografías y portadas para tu libro',
                   ('assets/piktochart/cartel-presentacion-libro.webp',)),
    'regalos': ('Regalos para lectores', 'Libros, Hogwarts, la Tierra Media y viajes', ('assets/guias/regalos/hp-maqueta.webp',)),
    'biblioteca': ('Tu biblioteca en casa', 'Estanterías, orden y cuidado de los libros', ('assets/guias/biblioteca/pared.webp',)),
    'viajes': ('Internet en tu viaje', 'eSIM para rutas literarias fuera de la UE', 'charla'),
    'idiomas': ('Aprender idiomas leyendo', 'Lecturas por nivel y práctica', 'ebook'),
    'mudanza': ('Mudarte con tus libros', 'Embalar y enviar cajas y maletas', 'calendario'),
    'conciertos': ('Música de cine en directo', 'Conciertos en el Auditorio Nacional de Madrid', 'charla'),
    'traductores': ('Traductor autónomo', 'Cómo conseguir clientes directos', 'pluma'),
    'concursos': ('Concursos literarios', 'Premios y becas con el plazo abierto', 'trofeo'),
    'cuaderno': ('Cuaderno', 'Escritura, lectura y proceso editorial', 'cuaderno'),
    'comunidad': ('Comunidad lectora', 'Novedades y recomendaciones en tus redes', 'charla'),
    'lectores-beta': ('Lectores beta', 'Lee antes que nadie y da tu opinión', 'charla'),
    'clubes': ('Clubes de lectura', 'Guías y preguntas para tu club', 'charla'),
    'samuel': ('Samuel entre mundos', 'Novela de fantasía juvenil', (SAMUEL,)),
    'samuel-club': ('Samuel entre mundos', 'Guía para tu club de lectura', (SAMUEL,)),
    'noveris': ('Noveris', 'La ciudad fantástica de Samuel entre mundos', (SAMUEL,)),
    'autor': ('Conoce al autor', 'Biografía, libros, prensa y eventos', (MANECILLAS, SAMUEL)),
}

# Se mira en orden: la primera que encaje. Acaba en «/»: la sección entera;
# si no, esa página exacta.
RUTAS = (
    ('recomendaciones/portal-fantasy-espanol/', 'cuaderno'),
    ('recomendaciones/magia-con-coste/', 'cuaderno'),
    ('recomendaciones/', 'catalogo'),
    ('atlas-literario/', 'atlas'),
    ('editoriales/', 'editoriales'),
    ('herramientas/piktochart/', 'piktochart'),
    ('herramientas/', 'herramientas'),
    ('publicar-web/', 'herramientas'),
    ('recursos/regalos-para-lectores/', 'regalos'),
    ('recursos/organizar-biblioteca-en-casa/', 'biblioteca'),
    ('recursos/internet-movil-en-el-extranjero-esim/', 'viajes'),
    ('recursos/aprender-idiomas-leyendo/', 'idiomas'),
    ('recursos/mudanza-erasmus-con-libros/', 'mudanza'),
    ('recursos/conciertos-musica-de-cine-madrid/', 'conciertos'),
    ('recursos/traductor-autonomo-clientes-directos/', 'traductores'),
    ('recursos/', 'herramientas'),
    ('convocatorias-escritores/', 'concursos'),
    ('cuaderno/worldbuilding-noveris-ciudad-magica/', 'noveris'),
    ('cuaderno/sistema-de-magia-noveris/', 'noveris'),
    ('cuaderno/', 'cuaderno'),
    ('comunidad/', 'comunidad'),
    ('redes-sociales/', 'comunidad'),
    ('lectores-beta/', 'lectores-beta'),
    ('clubes-de-lectura/samuel-entre-mundos/', 'samuel-club'),
    ('clubes-de-lectura/', 'clubes'),
    ('libros/samuel-entre-mundos/', 'samuel'),
    ('universo/', 'noveris'),
    ('david-porto-diaz/', 'autor'),
    ('autor.html', 'autor'),
    ('prensa.html', 'autor'),
    ('premios.html', 'autor'),
    ('eventos.html', 'autor'),
)

# Índices del catálogo: llevan siempre su tarjeta, aunque la plantilla ponga la
# portada del primer libro de la lista (cambia sola y no dice de qué va).
INDICES = {f'recomendaciones/{ruta}/index.html': nombre for ruta, nombre in {
    'categorias': 'categorias', 'sagas': 'sagas', 'en-pantalla': 'pantalla', 'peliculas': 'pantalla',
    'actores': 'pantalla', 'directores': 'pantalla', 'musica': 'musica', 'musicos': 'musica',
    'premios': 'premios', 'novedades-de-la-semana': 'novedades', 'proximos-lanzamientos': 'proximos',
    'kindle': 'kindle', 'audiolibros': 'audiolibros', 'autores': 'autores', 'ilustradores': 'oficios',
    'traductores': 'oficios', 'narradores': 'oficios', 'editoriales': 'editoriales'}.items()}
INDICES['recomendaciones/index.html'] = 'catalogo'

_META = re.compile(r'(<meta\s+(?:property|name)="(og:image|twitter:image)(:width|:height|:alt)?"\s+content=")([^"]*)(")')


def de_ruta(rel_path: str) -> str:
    """Nombre de la tarjeta que toca a una página."""
    if rel_path in INDICES:
        return INDICES[rel_path]
    return next((nombre for ruta, nombre in RUTAS
                 if rel_path == ruta or (ruta.endswith('/') and rel_path.startswith(ruta))), 'inicio')


def texto_alternativo(nombre: str) -> str:
    titulo, subtitulo, _ = TARJETAS[nombre]
    return f'{titulo}: {subtitulo[0].lower()}{subtitulo[1:]} — David Porto Díaz' if titulo else 'David Porto Díaz, escritor'


def aplicar(text: str, rel_path: str) -> str:
    """Pone la tarjeta en las páginas sin imagen propia. Repetirlo no cambia nada."""
    cabeza = text[:text.find('</head>') + 1] or text
    actual = next((m[4] for m in _META.finditer(cabeza) if m[2] == 'og:image' and not m[3]), '')
    ruta = actual.removeprefix(SITE)
    if rel_path not in INDICES and ruta not in RETIRADAS and not ruta.startswith(f'/{CARPETA}/'):
        return text
    nombre = de_ruta(rel_path)
    url = f'{SITE}/{CARPETA}/{nombre}.jpg'
    valores = {None: url, ':width': str(ANCHO), ':height': str(ALTO),
               ':alt': html.escape(texto_alternativo(nombre), quote=True)}
    nueva = _META.sub(lambda m: m[1] + valores[m[3]] + m[5], cabeza)
    text = nueva + text[len(cabeza):]
    for vieja in RETIRADAS:  # datos estructurados
        text = text.replace(SITE + vieja, url)
    return text


# --- Dibujar las tarjetas -------------------------------------------------

_TRAZO = 'fill="none" stroke="#1c4f97" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"'
_ORO = 'fill="none" stroke="#b8893b" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"'
ICONOS = {
    'calendario': f'<g {_TRAZO}><rect x="10" y="16" width="60" height="54" rx="6"/><path d="M10 32h60M26 8v14M54 8v14"/></g>'
                  f'<path {_ORO} d="M28 50l9 9 16-18"/>',
    'ebook': f'<g {_TRAZO}><rect x="17" y="6" width="46" height="68" rx="6"/><path d="M35 67h10"/></g>'
             f'<path {_ORO} d="M26 20h28M26 30h28M26 40h28M26 50h16"/>',
    'cascos': f'<g {_TRAZO}><path d="M12 50V42a28 28 0 0 1 56 0v8"/><rect x="8" y="46" width="14" height="24" rx="6"/>'
              f'<rect x="58" y="46" width="14" height="24" rx="6"/></g><path {_ORO} d="M33 52v10M40 46v22M47 52v10"/>',
    'pluma': f'<path {_TRAZO} d="M40 6L22 42l12 22h12l12-22zM40 6v32"/><circle cx="40" cy="43" r="5" {_TRAZO}/>'
             f'<path {_ORO} d="M28 72h24"/>',
    'trofeo': f'<g {_TRAZO}><path d="M24 10h32v18a16 16 0 0 1-32 0zM24 16H12c0 12 5 18 13 18M56 16h12c0 12-5 18-13 18M40 44v14"/></g>'
              f'<path {_ORO} d="M28 70h24M32 60h16"/>',
    'cuaderno': f'<g {_TRAZO}><path d="M40 18c-8-7-18-8-30-8v50c12 0 22 1 30 8 8-7 18-8 30-8V10c-12 0-22 1-30 8zM40 18v50"/></g>'
                f'<path {_ORO} d="M19 24c5 0 9 1 13 3M19 35c5 0 9 1 13 3M61 24c-5 0-9 1-13 3M61 35c-5 0-9 1-13 3"/>',
    'charla': f'<path {_TRAZO} d="M10 12h46v32H30L18 55V44h-8z"/><path {_ORO} d="M64 28h8v30h-8v10L53 58H38"/>',
}

_ESTILO = '''
@font-face{font-family:M;font-weight:400 800;src:url(%(manrope)s)}
@font-face{font-family:N;font-weight:400 600;src:url(%(newsreader)s)}
*{box-sizing:border-box;margin:0}
body{width:1200px;height:630px;background:linear-gradient(#fff 45%%,#eef4fc);color:#1c2b40;overflow:hidden;
 display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;border-bottom:12px solid #1c4f97}
.firma{display:flex;align-items:center;gap:24px}
.firma img{height:74px;mix-blend-mode:multiply}
.foto{width:var(--f,88px);height:var(--f,88px);border-radius:50%%;border:3px solid #1c4f97;background:#dfeafa;overflow:hidden;flex:none}
.foto img{width:100%%;height:auto;display:block;mix-blend-mode:normal;margin-top:6%%}
h1{font:800 62px/1.08 M;color:#1c4f97;letter-spacing:-.025em;margin-top:24px;max-width:1060px}
hr{width:150px;height:8px;border:0;border-top:3px solid #1c4f97;border-bottom:2px solid #b8893b;margin:18px 0 14px}
p{font:400 31px/1.25 N;max-width:900px}
.libros{display:flex;gap:20px;align-items:flex-end;margin-top:26px}
.libros img{height:232px;border-radius:4px;box-shadow:0 8px 20px #1c4f9740}
svg{width:190px;height:190px;margin-top:30px;padding:28px;background:#fff;border-radius:28px;box-shadow:0 8px 24px #1c4f9726}
.inicio{--f:270px}.inicio .firma{flex-direction:column;gap:26px}.inicio .firma img.nombre{height:128px}
'''


def _incrusta(datos: bytes, tipo: str) -> str:
    return f'data:{tipo};base64,{base64.b64encode(datos).decode()}'


def _fichero(ruta: str) -> str:
    tipo = {'.webp': 'image/webp', '.png': 'image/png', '.woff2': 'font/woff2'}[Path(ruta).suffix]
    return _incrusta((ROOT / ruta).read_bytes(), tipo)


def _portada(ref: str) -> str:
    if '/' in ref:
        return _fichero(ref)
    import reading_cover_store as almacen
    return _incrusta(almacen.read_bytes(f'/assets/reading-covers/isbn-{ref}.webp'), 'image/webp')


def _firma() -> str:
    """La firma de la cabecera, sin los márgenes en blanco del fichero."""
    from PIL import Image
    with Image.open(ROOT / 'assets/david-porto-diaz-escritor-banner.png') as banner:
        limpia = banner.convert('L').point(lambda v: 255 if v > 240 else v)
        caja = limpia.point(lambda v: 255 - v).getbbox()
        salida = io.BytesIO()
        banner.convert('RGB').point(lambda v: 255 if v > 240 else v).crop(caja).save(salida, 'PNG')
    return _incrusta(salida.getvalue(), 'image/png')


def pagina(nombre: str) -> str:
    titulo, subtitulo, adorno = TARJETAS[nombre]
    estilo = _ESTILO % {'manrope': _fichero('assets/fonts/mr-normal-400-700-latin.woff2'),
                        'newsreader': _fichero('assets/fonts/nr-normal-400-600-latin.woff2')}
    firma = (f'<div class="firma"><span class="foto"><img src="{_fichero("assets/david-porto-foto-portada-sinfondo.webp")}"></span>'
             f'<img class="nombre" src="{_firma()}"></div>')
    if isinstance(adorno, str):
        pie = f'<svg viewBox="0 0 80 80">{ICONOS[adorno]}</svg>'
    else:
        pie = f'<div class="libros">{"".join(f"<img src={_portada(p)!r}>" for p in adorno)}</div>' if adorno else ''
    cabecera = f'<h1>{html.escape(titulo)}</h1>' if titulo else ''
    return (f'<!doctype html><meta charset="utf-8"><style>{estilo}</style><body class="{nombre}">'
            f'{firma}{cabecera}<hr><p>{html.escape(subtitulo)}</p>{pie}')


def generar(nombres: list[str]) -> None:
    from playwright.sync_api import sync_playwright
    (ROOT / CARPETA).mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        navegador = p.chromium.launch(channel='msedge')
        hoja = navegador.new_page(viewport={'width': ANCHO, 'height': ALTO})
        for nombre in nombres:
            hoja.set_content(pagina(nombre))
            hoja.evaluate('document.fonts.ready')
            hoja.screenshot(path=str(ROOT / CARPETA / f'{nombre}.jpg'), type='jpeg', quality=86)
            print(f'{CARPETA}/{nombre}.jpg')
        navegador.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('nombres', nargs='*', help='tarjetas a rehacer')
    parser.add_argument('--todas', action='store_true')
    args = parser.parse_args()
    ajenas = [n for n in args.nombres if n not in TARJETAS]
    if ajenas:
        parser.error(f'no existen: {", ".join(ajenas)}')
    generar(args.nombres or [n for n in TARJETAS if args.todas or not (ROOT / CARPETA / f'{n}.jpg').is_file()])
    return 0


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT / 'scripts'))
    raise SystemExit(main())
