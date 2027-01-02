#!/usr/bin/env python3
import argparse, html, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from iconos_herramientas import icono  # noqa: E402
from site_shell import inject_shell_auto  # noqa: E402

# Cuatro grupos, los mismos en las pastillas y en la página: clave, título, frase y las categorías de
# data/tools-hub.json que recoge. Con más grupos salían secciones de una sola tarjeta y filas a medias.
GRUPOS = (
    ("revisar", "Revisar el texto", "Pega un capítulo o el manuscrito entero y encuentra lo que se te escapa al releer.",
     ("revisar-manuscrito", "revisar-texto")),
    ("estructura", "Personajes y estructura", "Mira de un vistazo quién es quién y cómo se reparte la historia.",
     ("personajes-estructura",)),
    ("publicar", "Publicar y promocionar", "Tu página, la prensa, las presentaciones y los clubes de lectura.",
     ("lectura-eventos", "publicar-promocionar", "publicar-web")),
    ("leer", "Recuerdos y lectura", "Para guardar la historia de tu familia y para conocerte como lector.",
     ("investigar-recordar", "lectores")),
)
CATEGORIES = {categoria for grupo in GRUPOS for categoria in grupo[3]}
PRIVACY = ("local", "network-required")


def validate_internal_href(href):
    if (
        not isinstance(href, str)
        or not href.startswith('/')
        or href.startswith('//')
        or not href.endswith('/')
        or '//' in href
        or any(char in href for char in ('?', '#', '\\', '%', ':', '<', '>', '"', "'"))
        or any(ord(char) < 33 or ord(char) == 127 for char in href)
        or any(segment in ('.', '..') for segment in href.split('/'))
    ):
        raise ValueError(f"ruta interna inválida: {href!r}")
    return href


def validate(data):
    if data.get("schema_version") != 1:
        raise ValueError("schema_version debe ser 1")
    tools = data.get("tools")
    if not isinstance(tools, list) or len(tools) < 5:
        raise ValueError("se esperan al menos 5 herramientas")
    seen_slug, seen_href = set(), set()
    for i, tool in enumerate(tools, 1):
        for key in ("slug", "name", "href", "category", "summary", "privacy", "input", "source_doc"):
            if not isinstance(tool.get(key), str) or not tool[key].strip():
                raise ValueError(f"herramienta {i}: falta {key}")
        if tool["slug"] in seen_slug:
            raise ValueError(f"slug duplicado: {tool['slug']}")
        if tool["href"] in seen_href:
            raise ValueError(f"href duplicado: {tool['href']}")
        if tool["category"] not in CATEGORIES:
            raise ValueError(f"categoría desconocida: {tool['category']}")
        if tool["privacy"] not in PRIVACY:
            raise ValueError(f"privacy desconocida: {tool['privacy']}")
        validate_internal_href(tool["href"])
        # The hub must not list itself as one of the tools it indexes.
        if tool["href"] == "/herramientas/":
            raise ValueError("el hub no puede listarse a sí mismo como herramienta")
        seen_slug.add(tool["slug"]); seen_href.add(tool["href"])

    directories = data.get("directories", [])
    if not isinstance(directories, list):
        raise ValueError("directories debe ser una lista")
    for i, entry in enumerate(directories, 1):
        for key in ("name", "href", "summary"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                raise ValueError(f"directorio {i}: falta {key}")
        validate_internal_href(entry["href"])
        if entry["href"] in seen_href:
            raise ValueError(f"href duplicado entre herramientas y directorios: {entry['href']}")

    return tools, directories


def tarjeta(clave, entry, extra=''):
    # El guion deja partir «JSON-LD» en dos líneas.
    nombre = html.escape(entry['name']).replace('JSON-LD', '<span class="hta-junto">JSON-LD</span>')
    return f'''<article class="hta-tarjeta"{extra}>
          <span class="hta-chapa">{icono(clave)}</span>
          <h3><a href="{html.escape(entry['href'])}">{nombre}</a></h3>
          <p>{html.escape(entry['summary'])}</p>
        </article>'''


def card(tool):
    # Las que calculan en el navegador se cuentan una vez, arriba; solo se avisa en la que no lo haga.
    if tool['privacy'] != 'local':
        tool = {**tool, 'summary': tool['summary'] + ' Consulta una dirección pública.'}
    return tarjeta(tool['slug'], tool, f' data-tool data-category="{html.escape(tool["category"])}" data-privacy="{html.escape(tool["privacy"])}"')


def directory_card(entry):
    return tarjeta('_' + entry['icon'], entry)


def rejilla(tarjetas):
    """Dos o tres van a lo ancho, con el icono al lado: en una rejilla de cuatro dejarían huecos."""
    clase = {2: 'hta-rejilla hta-rejilla--dos', 3: 'hta-rejilla hta-rejilla--tres'}.get(len(tarjetas), 'hta-rejilla')
    return f'''<div class="{clase}">
        {chr(10).join(tarjetas)}
      </div>'''


def featured_section(entry):
    """Tarjeta al lado del título (data/tools-hub.json, clave «featured»)."""
    if not entry:
        return ''
    href = validate_internal_href(entry['href'])
    return f'''      <aside class="hta-destacada" id="destacada" aria-labelledby="destacada-titulo">
        <img src="{html.escape(entry['image'])}" width="800" height="1131" alt="">
        <div>
          <p class="hta-destacada__tema">{html.escape(entry['eyebrow'])}</p>
          <h2 id="destacada-titulo">{html.escape(entry['name'])}</h2>
          <p>{html.escape(entry['summary'])}</p>
        </div>
        <a class="hta-destacada__boton" href="{html.escape(href)}">{html.escape(entry['action'])}</a>
      </aside>'''


def item_list_entry(i, tool):
    return json.dumps({"@type": "ListItem", "position": i, "url": "https://davidportodiaz.com" + tool["href"], "name": tool["name"]}, ensure_ascii=False)


def render(data, tools, directories):
    sections = []
    for key, title, desc, categorias in GRUPOS:
        subset = [t for c in categorias for t in tools if t['category'] == c]
        if not subset:
            continue
        sections.append(f'''    <section class="tools-section" data-tool-section data-grupo="{key}">
      <h2>{html.escape(title)}</h2>
      <p>{html.escape(desc)}</p>
      {rejilla([card(t) for t in subset])}
    </section>''')

    filter_buttons = '\n        '.join(
        f'<button type="button" data-filter="{grupo[0]}" aria-pressed="false">{html.escape(grupo[1])}</button>'
        for grupo in GRUPOS
    )

    directories_section = ''
    if directories:
        directories_section = f'''    <section class="tools-section" id="directorios" data-grupo="directorios">
      <h2>¿Buscas dónde enviar tu libro?</h2>
      <p>Dos listas que comprobamos en la web de cada convocatoria y de cada editorial.</p>
      {rejilla([directory_card(d) for d in directories])}
    </section>'''

    item_list_json = ','.join(item_list_entry(i, t) for i, t in enumerate(tools, 1))

    # El header/dialog/footer de abajo son placeholders minimos: apply_shell() en
    # build-site-shell.py los sustituye por completo (via HEADER_RE/DIALOG_RE/
    # FOOTER_RE) antes de que inject_shell_auto() devuelva el HTML, asi que
    # cualquier contenido real de aqui se descarta sin llegar nunca a escribirse
    # a disco. Mantenerlos vacios evita otra copia a mano de cabecera/Explorar/
    # pie -- ver scripts/site_shell.py.
    # data-herramientas-page: marca fija que usa herramientas-index.css en lugar
    # de html:has(main[data-family="tools-hub"]) (21 ms por escritura del DOM).
    destacada = featured_section(data.get('featured'))
    return f'''<!DOCTYPE html>
<html lang="es" class="v1" data-herramientas-page>
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="robots" content="index,follow,max-image-preview:large" />

  <title>Herramientas gratuitas para escritores | David Porto Díaz</title>
  <meta name="description" content="Herramientas gratuitas para revisar manuscritos, personajes, metadatos y webs de escritor. Sin registro y con procesamiento local en tu navegador." />
  <meta property="og:title" content="Herramientas gratuitas para escritores | David Porto Díaz" />
  <meta property="og:description" content="Herramientas gratuitas para revisar manuscritos, personajes, metadatos y webs de escritor. Sin registro y con procesamiento local en tu navegador." />
  <meta property="og:type" content="website" />
  <meta property="og:url" content="https://davidportodiaz.com/herramientas/" />
  <meta property="og:image" content="https://davidportodiaz.com/assets/compartir/herramientas.jpg" />
  <meta property="og:image:width" content="1200" />
  <meta property="og:image:height" content="630" />
  <meta property="og:image:alt" content="Herramientas gratuitas para escritores | David Porto Díaz" />
  <meta property="og:locale" content="es_ES" />
  <meta property="og:site_name" content="David Porto Díaz" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="Herramientas gratuitas para escritores | David Porto Díaz" />
  <meta name="twitter:description" content="Herramientas gratuitas para revisar manuscritos, personajes, metadatos y webs de escritor. Sin registro y con procesamiento local en tu navegador." />
  <meta name="twitter:image" content="https://davidportodiaz.com/assets/compartir/herramientas.jpg" />
  <meta name="twitter:image:alt" content="Herramientas gratuitas para escritores | David Porto Díaz" />

  <meta name="theme-color" content="#F4EFE7" />
  <link rel="preconnect" href="https://gc.zgo.at" /><link rel="preconnect" href="https://tracker.metricool.com" />
  <link rel="canonical" href="https://davidportodiaz.com/herramientas/" />
  <link rel="icon" href="/favicon.ico" sizes="any" />
  <link rel="apple-touch-icon" href="/assets/david-porto-favicon.png" />
  <link rel="manifest" href="/manifest.json" />

  <!-- V1 editorial system — índice de herramientas: grupos por tarea,
       buscador y tarjetas con icono. Generated by
       scripts/build-tools-hub.py from data/tools-hub.json — do not edit
       this file by hand; edit the JSON and regenerate. -->
  <link rel="stylesheet" href="/assets/v1-fonts.css?v=3" />
  <link rel="stylesheet" href="/assets/v1-tokens.css?v=4" />
  <link rel="stylesheet" href="/assets/v1-base.css?v=3" />
  <!-- v1-shell-preload:start (generated by scripts/add_v1_shell_preloads.py -- do not edit by hand) -->
  <link rel="preload" as="style" href="/assets/v1-shell-base.css?v=16" />
  <link rel="preload" as="style" href="/assets/v1-shell-lrb-v2.css?v=6" />
  <link rel="preload" as="style" href="/assets/v1-lrb-material-v2.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-home-editorial-v3.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-editorial-interior-v4.css?v=4" />
  <link rel="preload" as="style" href="/assets/v1-editorial-interactions-v4.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-site-cohesion-v6.css?v=2" />
  <link rel="preload" as="style" href="/assets/v1-reflow-hardening-v7.css?v=1" />
  <link rel="preload" as="style" href="/assets/v1-text-resilience-v8.css?v=1" />
  <!-- v1-shell-preload:end -->
  <link rel="stylesheet" href="/assets/v1-shell.css?v=23" />
  <link rel="stylesheet" href="/assets/v1-components.css?v=3" />
  <link rel="stylesheet" href="/assets/v1-families.css?v=2" />
  <link rel="stylesheet" href="/assets/herramientas-index.css?v=3" />

  <script type="application/ld+json">{{"@context":"https://schema.org","@type":"CollectionPage","name":"Herramientas gratuitas para escritores","url":"https://davidportodiaz.com/herramientas/","inLanguage":"es","breadcrumb":{{"@type":"BreadcrumbList","itemListElement":[{{"@type":"ListItem","position":1,"name":"Inicio","item":"https://davidportodiaz.com/"}},{{"@type":"ListItem","position":2,"name":"Herramientas","item":"https://davidportodiaz.com/herramientas/"}}]}},"mainEntity":{{"@type":"ItemList","numberOfItems":{len(tools)},"itemListElement":[{item_list_json}]}}}}</script>
</head>

<body data-back-to-top>
  <a href="#contenido" class="skip-link">Saltar al contenido</a>

  <header class="site-header" data-header></header>

  <dialog class="explore-dialog" id="explore-dialog" aria-labelledby="explore-title" data-explore-dialog></dialog>

  <main id="contenido" tabindex="-1" class="v1-main" data-family="tools-hub">
    <nav class="book-breadcrumb" aria-label="Ruta de navegación">
      <ol><li><a href="/">Inicio</a></li><li aria-current="page">Herramientas</li></ol>
    </nav>

    <div class="hta">
    <header class="hta-cabecera">
      <div>
        <h1>Herramientas gratis para escribir mejor</h1>
        <p class="hta-cabecera__texto">Revisa un capítulo, ordena a tus personajes o prepara la presentación de tu libro. Eliges una, pegas tu texto y ves el resultado al momento.</p>
        <ul class="hta-ventajas"><li>{len(tools)} herramientas</li><li>Sin registro</li><li>Tu texto no sale de tu navegador</li></ul>
      </div>
{destacada}
    </header>

    <section class="hta-buscador" aria-label="Encontrar una herramienta">
      <div class="tool-filters" role="group" aria-label="Filtrar herramientas">
        <button type="button" data-filter="all" aria-pressed="true">Todas</button>
        {filter_buttons}
      </div>
      <input class="hta-busca" type="search" enterkeyhint="search" data-tool-search autocomplete="off" aria-label="Buscar una herramienta" placeholder="Buscar: diálogo, calendario…">
      <p class="sr-only" data-tool-count aria-live="polite">{len(tools)} herramientas</p>
    </section>
    <p class="hta-vacio" data-tool-empty hidden>Ninguna herramienta coincide. Prueba con otra palabra.</p>

{chr(10).join(sections)}

{directories_section}

    <section class="hta-privado" id="metodo">
      <span class="hta-chapa">{icono('_candado')}</span>
      <div><h2>Tu manuscrito es tuyo</h2>
      <p>Las herramientas hacen los cálculos en tu propio navegador: el texto que pegas no se envía a nuestro servidor. Si alguna necesita consultar una dirección de internet, lo dice en su tarjeta.</p></div>
    </section>
    </div>
  </main>

  <footer class="site-footer"></footer>

  <script defer src="/assets/v1-shell.js?v=60"></script>
  <script defer src="/script.js?v=202610-launch-39"></script>
  <script src="/assets/herramientas-hub.js?v=20270102-1" defer></script>
</body>
</html>
'''


def main():
    p = argparse.ArgumentParser(); p.add_argument('data'); p.add_argument('output'); p.add_argument('--check', action='store_true'); args = p.parse_args()
    data = json.loads(Path(args.data).read_text(encoding='utf-8')); tools, directories = validate(data); # El shell lo genera scripts/build-site-shell.py desde data/navigation.json;
    # la plantilla de este fichero ya no manda sobre cabecera, Explorar ni pie.
    out = inject_shell_auto(render(data, tools, directories)); target = Path(args.output)
    if args.check:
        if not target.exists() or target.read_text(encoding='utf-8') != out:
            print('OUTDATED', file=sys.stderr); return 2
        print(f'OK: {len(tools)} herramientas, {len(directories)} directorios'); return 0
    target.write_text(out, encoding='utf-8', newline="\n"); print(f'GENERATED: {len(tools)} herramientas, {len(directories)} directorios'); return 0

if __name__ == '__main__': raise SystemExit(main())
