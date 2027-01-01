"""Contratos del catálogo: fixtures aisladas, nunca libros públicos inventados."""
import copy
import base64
import importlib.util
import json
import sys
import tempfile
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_autopublicado  # noqa: E402
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_catalogue', ROOT / 'scripts/build-reading-catalogue.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def fixture(root):
    data = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    data['libros'] = [{
        'id': 'contrato-uno', 'slug': 'contrato-uno', 'titulo': 'Título de prueba técnica',
        'autores': ['Autora técnica'], 'estado': 'publicado',
        'descripcion_breve': 'Descripción original de prueba para verificar la plantilla sin publicar un libro inventado.',
        'descripcion_original_confirmada': True, 'edicion': 'Edición técnica de prueba',
        'portada_local': '/assets/reading-covers/contrato-uno.png',
        'portada_fuente_url': 'https://fuente.invalid/cubierta',
        'portada_edicion_verificada': True, 'autorizacion_o_base_uso': 'Fixture aislada de QA',
        'portada_fecha_revision': '2026-10-20', 'portada_ancho': 120, 'portada_alto': 180,
        'fuente_bibliografica_url': 'https://fuente.invalid/edicion',
        'fecha_verificacion': '2026-10-20', 'fecha_actualizacion': '2026-10-20',
        'fecha_publicacion': '2026-10-15', 'fuente_publicacion_url': 'https://fuente.invalid/publicacion',
        'edad_recomendada': 'Desde 14 años', 'fuente_edad_url': 'https://fuente.invalid/edad',
        'isbn13': '9780140328721', 'resenas': [{'titulo': 'Referencia técnica externa', 'url': 'https://fuente.invalid/resena', 'fecha_verificacion': '2026-10-20'}]
    }]
    data['libro_categorias'] = [{'libro_id': 'contrato-uno', 'categoria_id': c} for c in ('fantasia', 'romantasy', 'humor', 'juvenil')]
    folder = root / 'assets/reading-covers'
    folder.mkdir(parents=True)
    Image.new('RGB', (120, 180), 'navy').save(folder / 'contrato-uno.png')
    return data


def rejected(data, root, mutate, label):
    bad = copy.deepcopy(data)
    mutate(bad)
    try:
        m.validate(bad, root)
    except m.ValidationError:
        return
    raise AssertionError('Se aceptó: ' + label)


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    data = fixture(root)
    assert len(m.validate(data, root)) == 1
    original = catalogue_store.load(ROOT / 'data/reading-catalogue.json')
    # En la web solo los publicados con portada real: los de portada provisional esperan fuera (portada_provisional.en_la_web).
    from portada_provisional import en_la_web  # noqa: E402
    assert len(m.validate(original, ROOT)) == sum(en_la_web(b) for b in original['libros'])
    # La marca guardada es la que da el detector: si alguien lo cambia sin recalcularla, el sello que leen los QA de
    # navegador y el de la web se separan (01/01: 269 libros de RBA en la web y 267 esperados).
    viejas = [b['id'] for b in original['libros'] if (b.get('autopublicado') is True) != bool(reading_autopublicado.motivo(b))]
    assert not viejas, f'marca «autopublicado» sin recalcular (reading_quarantine.repair_autopublicado): {viejas[:10]}'
    template = (ROOT / 'scripts/templates/reading-catalogue.html.tmpl').read_text(encoding='utf-8')
    assert 'tag=davidporto-21' in m.fuente_enlazada('https://www.amazon.es/dp/1439138737', 'Ficha')  # editoriales, 25/12
    assert 'sponsored' in m.fuente_enlazada('https://www.amazon.es/dp/1439138737', 'Ficha')
    assert 'tag=' not in m.fuente_enlazada('https://www.icariaeditorial.com/', 'Web')
    publicados = m.validate(original, ROOT)
    m.preparar_estado(ROOT, original, publicados)  # lo mismo que hace render_outputs antes de pintar
    assert m.render_hub(original, publicados, template) == (ROOT / 'recomendaciones/index.html').read_text(encoding='utf-8')
    b = data['libros'][0]
    for field, value in [
        ('portada_edicion_verificada', False), ('descripcion_original_confirmada', False),
        ('portada_local', '/assets/reading-covers/../../secret.png'),
        ('portada_local', '/assets/reading-covers/ausente.png'),
        ('fecha_verificacion', '2026-02-30'),
        ('fecha_actualizacion', 'ayer'), ('isbn13', '9780140328722'),
        ('lectura_personal_confirmada', True), ('fuente_bibliografica_url', 'javascript:alert(1)'),
        ('fuente_publicacion_url', ''), ('fuente_edad_url', ''),
        ('url_amazon_afiliada', 'https://www.amazon.es/dp/B000000001'),
        ('url_amazon_afiliada', 'https://www.amazon.es.evil.invalid/dp/B000000001?tag=prueba-21'),
        ('url_amazon_afiliada', 'https://www.amazon.es@evil.invalid/dp/B000000001?tag=prueba-21'),
        ('estado', 'public'), ('slug', '../escape'), ('nota_privada', 'no publicar'),
    ]:
        rejected(data, root, lambda d, f=field, v=value: d['libros'][0].__setitem__(f, v), field)
    # Medidas declaradas distintas de la imagen: manda la imagen, no se rechaza el libro (#2687).
    off = copy.deepcopy(data)
    off['libros'][0]['portada_ancho'] = 100
    assert len(m.validate(off, root)) == 1 and off['libros'][0]['portada_ancho'] == 120
    rejected(data, root, lambda d: d['libros'].append(copy.deepcopy(b)), 'duplicado id/slug')
    rejected(data, root, lambda d: d['libro_categorias'].append({'libro_id': 'contrato-uno', 'categoria_id': 'no-existe'}), 'categoría inexistente')
    rejected(data, root, lambda d: d['libro_categorias'].append(copy.deepcopy(d['libro_categorias'][0])), 'relación duplicada')
    rejected(data, root, lambda d: d.__setitem__('libro_categorias', []), 'sin categoría')
    multi = copy.deepcopy(data)
    second = copy.deepcopy(b)
    second.update(id='contrato-dos', slug='contrato-dos', titulo='Segundo título técnico', isbn13='9780140449136', descripcion_breve='Otra descripción original y suficientemente larga para el segundo libro de prueba técnica.')
    multi['libros'].append(second)
    rejected(multi, root, lambda d: None, 'portada duplicada')
    multi['libros'][1]['portada_local'] = '/assets/reading-covers/otra.png'
    (root / 'assets/reading-covers/otra.png').write_bytes((root / b['portada_local'].lstrip('/')).read_bytes())
    rejected(multi, root, lambda d: None, 'bytes de cubierta duplicados')
    for state in ('listo', 'borrador'):
        draft = copy.deepcopy(data)
        draft['libros'][0]['estado'] = state
        assert m.validate(draft, root) == []
    b['url_amazon_afiliada'] = 'https://www.amazon.es/dp/B000000001?tag=contrato-21'
    assert len(m.validate(data, root)) == 1
    book = m.render_book(data, b, template)
    hub = m.render_hub(data, [b], template)
    expected = m.SITE + m.url(b)
    assert '<link rel="canonical" href="' + expected + '"' in book
    assert 'rel="sponsored nofollow noopener noreferrer"' in book
    assert 'Criterio editorial y afiliación' in book
    assert 'compras adscritas' not in book and 'Esta comprobación no implica' not in book
    assert '"@type": "Book"' in book and '"@type": "BreadcrumbList"' in book
    assert 'aggregateRating' not in book and '"@type": "Review"' not in book
    assert 'og:image" content="' + m.SITE + b['portada_local'] in book
    assert 'data-catalogue-speak' not in book and '<audio' not in book and 'Referencia técnica externa' in book
    assert 'Fixture aislada de QA' not in book
    assert hub.count('data-catalogue-book ') == 1
    # Con enlace de Amazon, portada y título van a Amazon y solo «Ver ficha» apunta a la ficha.
    assert hub.count('href="' + m.url(b) + '"') == (1 if m.amazon_destination(b) else 3)
    assert all(c in hub for c in ('fantasia', 'romantasy', 'juvenil'))
    assert 'halloween' not in hub, 'temporada: regla propia, ni etiqueta ni filtro (David, 08/11)'
    assert len(m.registry_entries([b])) == 1
    human_map = m.render_map('<main><a href="/cuaderno/">Cuaderno</a></main>', [b])
    # El mapa enlaza los listados, no libro a libro (4 MB y pa11y agotado el 07/12): crece por páginas.
    assert m.url(b) not in human_map and 'href="/recomendaciones/"' in human_map
    assert m.render_map(human_map, [b]) == human_map
    real_authors = m.author_records(ROOT)
    real_books = m.validate(original, ROOT)
    real_map = m.render_map('<main></main>', real_books, real_authors)
    assert '/recomendaciones/autores/neil-gaiman/' not in real_map and 'href="/recomendaciones/autores/"' in real_map
    assert len(real_map) < 200_000 + 100 * len(real_books), 'el mapa no puede crecer libro a libro'
    assert m.render_map(real_map, m.validate(original, ROOT), real_authors) == real_map
    sitemap_spec = importlib.util.spec_from_file_location('reading_sitemap', ROOT / 'scripts/build-sitemap.py')
    sitemap = importlib.util.module_from_spec(sitemap_spec)
    sitemap_spec.loader.exec_module(sitemap)
    pagefile = root / (m.url(b).lstrip('/') + 'index.html')
    pagefile.parent.mkdir(parents=True)
    pagefile.write_text(book, encoding='utf-8')
    assert expected in sitemap.collect_urls(root)
    for hidden in ('.ci/browser/Default', '.qa-edge-profile', '.claude/worktrees/debug'):
        debug = root / hidden / 'debug.html'
        debug.parent.mkdir(parents=True, exist_ok=True)
        debug.write_text('<html><head><link rel="canonical" href="https://davidportodiaz.com/debug-leak/"></head></html>', encoding='utf-8')
        assert sitemap.should_skip_file(debug, root)
    assert set(sitemap.collect_urls(root)) == {expected}, 'Local profiles must never enter the public sitemap'
    del b['url_amazon_afiliada']
    without = m.render_book(data, b, template)
    # The global header has its own existing affiliate CTA. Check the book article.
    article = without[without.index('<article class="catalogue-book-layout"'):without.index('</article>')]
    assert 'Ver en Amazon' not in article and 'affiliate-disclosure' not in article
    b['titulo'] = '<script>alert("x")</script>'
    escaped = m.render_book(data, b, template)
    assert '<script>alert' not in escaped and '\\u003cscript' in escaped
    assert m.book_group([{'id': 'cocina'}]) == 'cocina' and m.book_group([{'id': 'adultos'}, {'id': 'fantasia'}]) == 'novela'
    assert m.book_group([{'id': 'cocina'}, {'id': 'desarrollo-personal'}]) == 'cocina' and m.book_group([{'id': 'adultos'}]) == 'ensayo'
    assert m.book_group([{'id': 'poesia'}]) == 'poesia' and m.book_group([{'id': 'tema-viajes'}]) == 'viajes'
    assert m.book_group([{'id': 'biografias-y-memorias'}]) == 'historia' and m.book_group([{'id': 'tema-amor-y-pareja'}]) == 'novela'
    # «Ensayo, historia y memorias» desglosado (David, 20/12): historia, religión, manuales e infantil/juvenil propios.
    assert m.book_group([{'id': 'historia'}]) == 'historia' and m.book_group([{'id': 'ensayo'}]) == 'ensayo'
    assert m.book_group([{'id': 'derecho'}]) == 'manuales' and m.book_group([{'id': 'economia-y-empresa'}]) == 'manuales'
    assert m.book_group([{'id': 'religion-y-espiritualidad'}]) == 'religion' and m.book_group([{'id': 'desarrollo-personal'}]) == 'crecimiento'
    assert m.book_group([{'id': 'infantil'}]) == 'infantil' and m.book_group([{'id': 'narrativa-juvenil'}]) == 'juvenil'
    # «Solo mostrar» (David, 21/12): casillas arriba en este orden, que se suman; por defecto sale todo mezclado.
    assert m.SHOW_ONLY_GROUPS == ('comic', 'infantil', 'juvenil', 'religion', 'manuales')
    assert set(m.SHOW_ONLY_GROUPS) <= {g for g, _, _ in m.BOOK_GROUPS}
    bar = m.show_only_bar(m.group_options({g for g, _, _ in m.BOOK_GROUPS}), m.SHOW_ONLY_GROUPS)
    assert bar.count('data-show-only disabled') == 5 and bar.index('value="comic"') < bar.index('value="manuales"') and 'name=' not in bar
    assert m.show_only_bar([('novela', 'Novela')], m.SHOW_ONLY_GROUPS) == ''
    # Las casillas se activan antes de hidratar (enableControls): su reflejo en el panel debe existir ya entonces,
    # o el primer clic tras recargar se pierde (Cómic no filtraba hasta quitarlo y ponerlo, 21/12).
    js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
    mirror = js.index("showOnly.forEach(s => s.addEventListener('change'")
    assert js.count("showOnly.forEach(s => s.addEventListener('change'") == 1
    assert mirror < js.index('\n  if (!hydrated) {') and mirror < js.index('const enableControls')
    # Crecimiento personal solo autoayuda y crianza (21/12): psicología, ocio y videojuegos tienen tipo propio.
    assert m.book_group([{'id': 'psicologia'}]) == 'psicologia' and m.book_group([{'id': 'desarrollo-personal'}, {'id': 'psicologia'}]) == 'crecimiento'
    assert m.book_group([{'id': 'tema-ocio-y-tiempo-libre'}]) == 'ocio' and m.book_group([{'id': 'infantil'}, {'id': 'tema-ocio-y-tiempo-libre'}]) == 'infantil'
    assert m.book_group([{'id': 'ocio-y-aficiones'}, {'id': 'tema-economia-y-empresa'}]) == 'ocio'
    vj = [{'id': 'tema-economia-y-empresa'}, {'id': 'tema-arte-y-diseno'}, {'id': 'ocio-y-aficiones'}]
    assert m.book_group(vj, {'titulo': 'World of Warcraft. El gran rol online | Colección Videojuegos Legendarios | Libro XXI'}) == 'videojuegos'
    assert m.book_group([{'id': 'tema-arte-y-diseno'}], {'titulo': 'The Witcher. La cumbre del rol inmersivo: XIX (Videojuegos legendarios)'}) == 'videojuegos'
    assert m.book_group([{'id': 'guias-y-referencia'}], {'titulo': 'The Elder Scrolls: Guía oficial de supervivencia en Tamriel'}) == 'videojuegos'
    assert m.book_group([{'id': 'infantil'}, {'id': 'guias-y-referencia'}], {'titulo': 'Enciclopedia Pokémon'}) == 'infantil'
    assert m.book_group([{'id': 'fantasia'}, {'id': 'aventuras'}], {'titulo': 'Ruination. Una novela de League of Legends'}) == 'novela'
    assert m.book_group([{'id': 'aventuras'}, {'id': 'infantil'}], {'titulo': 'Los Gamers Piratas 1'}) == 'infantil'
    assert m.book_group([{'id': 'comic-y-novela-grafica'}], {'titulo': 'Minecraft 10'}) == 'comic'
    assert dict(m.group_options({'videojuegos': 1, 'ocio': 1}))['videojuegos'] == 'Videojuegos'
    # Cómic: grupo propio y con prioridad (antes caía en «Ensayo»); también por título si la fuente no lo etiquetó.
    # Ficción con un tema de no ficción es novela; relatos es novela y teatro va con la poesía (09/12).
    assert m.book_group([{'id': 'narrativa'}, {'id': 'tema-poder-y-politica'}]) == 'novela'
    assert m.book_group([{'id': 'ciencia-ficcion'}, {'id': 'historia'}]) == 'novela'
    assert m.book_group([{'id': 'relatos'}]) == 'novela' and m.book_group([{'id': 'teatro'}]) == 'poesia'
    assert m.book_group([{'id': 'narrativa'}, {'id': 'biografias-y-memorias'}]) == 'historia'
    assert m.book_group([{'id': 'humor'}, {'id': 'ensayo'}]) == 'ensayo'
    assert m.book_group([{'id': 'comic-y-novela-grafica'}, {'id': 'historia'}]) == 'comic'
    assert m.book_group([{'id': 'comic-y-novela-grafica'}, {'id': 'infantil'}]) == 'comic'
    assert m.book_group([{'id': 'ciencia-ficcion'}], {'titulo': 'Star Wars Thrawn 01 (manga)'}) == 'comic'
    assert m.book_group([{'id': 'narrativa'}], {'titulo': 'Mangas verdes', 'coleccion': 'Novela gráfica'}) == 'comic'
    assert m.book_group([{'id': 'narrativa'}], {'titulo': 'La comicidad', 'coleccion': None}) == 'novela'
    # La palabra suelta no es formato (Codex, #1846): infantil de «Manga por Hombro», novela ligera de colección «… Manga».
    assert m.book_group([{'id': 'infantil'}], {'titulo': 'El reino de Manga por Hombro (Busca y encuentra en el castillo)'}) == 'infantil'
    assert m.book_group([{'id': 'fantasia'}], {'titulo': 'Gryphoon (novela ligera)', 'coleccion': 'Kitsune Manga'}) == 'novela'
    assert m.book_group([{'id': 'historia'}], {'titulo': 'Breve historia del cómic'}) == 'historia'
    assert m.book_group([{'id': 'narrativa'}], {'titulo': 'Berserk: manga'}) == 'comic'
    assert m.book_group([{'id': 'narrativa'}], {'titulo': 'Akira (edición en manga)'}) == 'comic'
    assert m.book_group([{'id': 'narrativa'}], {'titulo': 'Astro Royale 1 (Shônen): Universo Manga'}) == 'comic'
    assert m.book_group([{'id': 'infantil'}], {'titulo': 'Spider-Man. Equipos titánicos: Mi primer cómic 3'}) == 'comic'
    assert m.book_group([{'id': 'narrativa'}], {'titulo': 'Planeta Manga: Aten'}) == 'comic'
    # «Nutrición y bienestar» sola no manda a Cocina una novela, un cuento infantil o un poemario (Estuche Time Keeper).
    weak = {'id': 'nutricion-y-bienestar'}
    assert m.book_group([weak, {'id': 'fantasia'}, {'id': 'romance'}]) == 'novela' and m.book_group([weak, {'id': 'infantil'}]) == 'infantil'
    assert m.book_group([weak]) == 'cocina' and m.book_group([weak, {'id': 'desarrollo-personal'}]) == 'cocina'
    assert m.book_group([weak, {'id': 'cocina'}, {'id': 'fantasia'}]) == 'cocina'
    future = copy.deepcopy(b)
    future.update(fecha_publicacion='2999-01-01', fecha_actualizacion='2026-10-21')
    page = m.render_book(data, future, template)
    assert '"datePublished": "2999-01-01"' not in page, 'una publicacion futura no puede declararse como ya publicada'
    past = copy.deepcopy(b)
    past.update(fecha_publicacion='2026-10-01', fecha_actualizacion='2026-10-21')
    assert '"datePublished": "2026-10-01"' in m.render_book(data, past, template)
    # Calendario de lanzamientos: determinista (no usa el reloj) y solo con fechas completas posteriores a los datos.
    soon, shown = copy.deepcopy(b), copy.deepcopy(b)
    soon.update(id='contrato-futuro', slug='contrato-futuro', titulo='Lanzamiento, con coma; y punto y coma', fecha_publicacion='2999-01-01', fecha_actualizacion='2026-10-20')
    ics = m.render_release_ics([shown, soon])
    assert ics.count('BEGIN:VEVENT') == 1 and 'DTSTART;VALUE=DATE:29990101' in ics and 'DTEND;VALUE=DATE:29990102' in ics
    BS, CRLF = chr(92), chr(13) + chr(10)
    assert 'Lanzamiento' + BS + ', con coma' + BS + '; y punto' in ics.replace(CRLF + ' ', ''), 'el texto del evento debe escaparse'
    assert ics == m.render_release_ics([shown, soon]) and all(len(line.encode()) <= 75 for line in ics.split(CRLF))
    assert 'Añadir al calendario' in m.render_book({**data, 'libros': [shown, soon]}, soon, template)
    assert 'Añadir al calendario' not in m.render_book({**data, 'libros': [shown, soon]}, shown, template)
    if '--browser-fixture' in sys.argv:
        # Only serialize synthetic HTML for interception in a browser test.
        b['titulo'] = 'Título de prueba técnica'
        second = copy.deepcopy(b)
        second.update(id='contrato-dos', slug='contrato-dos', titulo='Lectura clásica técnica', autores=['Otro autor'], fecha_publicacion='1990-01-01')
        # Desde #3352 Kindle y audiolibro los declara el HTML (data-formats), no el mercado del navegador.
        digital = {**b, 'formato_edicion': 'ebook'}
        old_data = copy.deepcopy(data)
        old_data['libros'].append(second)
        old_data['libro_categorias'].append({'libro_id': 'contrato-dos', 'categoria_id': 'clasicos'})
        payload = {'hub': m.render_hub(old_data, [digital, second], template), 'book': m.render_book(data, b, template), 'cover': base64.b64encode((root / b['portada_local'].lstrip('/')).read_bytes()).decode()}
        Path(sys.argv[sys.argv.index('--browser-fixture') + 1]).write_text(json.dumps(payload), encoding='utf-8')
    # Comparación de afines (own_block_html): un título que es subcadena de otro (p. ej. «Japón 2027-2028» dentro
    # de «Explora Japón 2027-2028 (Guías Explora Lonely Planet)») no anida un <a> dentro del <a> ya insertado
    # para el otro afín (test-dom-integrity.py lo rechaza; isbn-9788408329534, 18/11).
    live_afines = {
        'afin-corto': {'id': 'afin-corto', 'slug': 'afin-corto', 'titulo': 'Japón 2027-2028'},
        'afin-largo': {'id': 'afin-largo', 'slug': 'afin-largo', 'titulo': 'Explora Japón 2027-2028 (Guías Explora Lonely Planet)'},
    }
    solapado = {'modulo': 'lecturas_afines', 'enlaces': ['afin-largo', 'afin-corto'],
                'texto': 'Explora Japón 2027-2028 (Guías Explora Lonely Planet) también aborda un destino asiático.'}
    html_solapado = m.own_block_html(solapado, live_afines)
    # 18/12: el afín se cita como en su tarjeta (display_title), sin la colección entre paréntesis.
    assert '<a href="/recomendaciones/libros/afin-largo/">Explora Japón 2027-2028</a> también' in html_solapado
    assert 'Lonely Planet' not in html_solapado
    assert html_solapado.count('<a ') == 1, 'ningún <a> debe anidarse dentro del <a> ya insertado: ' + html_solapado
    # El título propio y el afín copiados con la etiqueta de Amazon salen limpios y el afín sigue enlazado.
    live_campana = {'afin-campana': {'id': 'afin-campana', 'slug': 'afin-campana', 'titulo': 'Bajo el muérdago (Campaña | Black Friday)'}}
    campana = {'modulo': 'lecturas_afines', 'enlaces': ['afin-campana'],
               'texto': 'Si te gustó El mago de Oz (OZ MAXI), Bajo el muérdago (Campaña | Black Friday) es otra opción.'}
    html_campana = m.own_block_html(campana, live_campana, 'El mago de Oz (OZ MAXI)')
    assert 'Campaña' not in html_campana and 'OZ MAXI' not in html_campana, html_campana
    assert 'Si te gustó El mago de Oz, <a href="/recomendaciones/libros/afin-campana/">Bajo el muérdago</a> es otra' in html_campana, html_campana
    # Dos títulos que sí aparecen por separado siguen enlazándose ambos, en el orden del texto.
    separados = {'modulo': 'lecturas_afines', 'enlaces': ['afin-largo', 'afin-corto'],
                 'texto': 'Japón 2027-2028 y Explora Japón 2027-2028 (Guías Explora Lonely Planet) tratan el mismo país.'}
    html_separado = m.own_block_html(separados, live_afines)
    assert html_separado.count('<a ') == 2
    assert html_separado.index('afin-corto') < html_separado.index('afin-largo')
    # Señales editoriales (SEO P1, 12/12): fecha real del precio, método y afiliación; sin fecha no se afirma ninguna.
    assert m.fecha_es('2026-12-12') == '12 de diciembre de 2026' and m.fecha_es('basura') == ''
    con_fecha = m.editorial_signals({'id': 'x', 'pvp_fecha_verificacion': '2026-10-21'})
    # 27/12 (#3337): el bloque dice que la afiliación no decide y enlaza la metodología; sin jerga («rel="sponsored"»).
    assert '21 de octubre de 2026' in con_fecha and 'la afiliación no decide' in con_fecha and '#como-se-verifica' in con_fecha
    assert 'rel="sponsored"' not in con_fecha, con_fecha
    sin_fecha = m.editorial_signals({'id': 'y'})
    assert 'comprobado por última vez' not in sin_fecha and 'No mostramos precio actualizado' in sin_fecha
print('PASS catálogo: validación, estados, duplicados, metadatos, afiliación y HTML estático.')
