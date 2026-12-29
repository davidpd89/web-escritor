"""Piezas del panel de filtros del catálogo: buscador, casillas, orden y conmutador de vista.

Las usan el catálogo, autores y editoriales (scripts/build-reading-catalogue.py) y los concursos
(scripts/build-radar-opportunities.py). Viven aparte porque los concursos se regeneran a diario en un trabajo que no
instala lo que necesita el catálogo (Pillow). El comportamiento es de assets/reading-catalogue.js, el mismo para todos.
"""
from __future__ import annotations

import html


def esc(value):
    return html.escape(str(value), quote=True)


# El id de una casilla no puede ser «tipo=fantasia»: con ese filtro la dirección acaba en #tipo=fantasia y el navegador lo
# toma por un ancla. Al volver atrás (o al llegar desde un enlace) la página saltaba hasta la casilla.
ID_CASILLA = 'casilla-'  # = input.id de assets/reading-catalogue.js

FIXED_FACET_ORDER = ('grupo', 'edad', 'formato', 'idioma', 'premio', 'plazo')  # = FIXED_ORDER de assets/reading-catalogue.js


def facet_group(key, label, options, opened=False, counts=None, sections=None):
    def badge(v):
        # mismo separador de miles que la web al filtrar (assets/reading-catalogue.js: fmt): «(19.980)», no «(19980)»
        return f'({counts.get((key, v), 0):,})'.replace(',', '.') if counts is not None else ''
    # Dos nombres pueden dar el mismo valor («Grupo Anaya» y una variante): una casilla por valor, la primera,
    # o el id del input se repite (pa11y, #2042) y el filtro marca dos casillas a la vez.
    seen = set()
    options = [(v, t) for v, t in options if not (v in seen or seen.add(v))]
    # Mismo orden que el JS al cargar (renderFacets: de más a menos libros, salvo tipo, edad y formato, de orden fijo).
    # En otro orden, la lista de «Género» cambiaba a los pocos segundos de abrirla (David 20/12).
    if counts is not None and key not in FIXED_FACET_ORDER:
        options.sort(key=lambda o: -counts.get((key, o[0]), 0))
    def box(v, t, section=''):
        attr = f' data-section="{esc(section)}"' if section else ''
        return f'<label class="catalogue-check"{attr}><input type="checkbox" id="{ID_CASILLA}{key}={esc(v)}" name="{key}" value="{esc(v)}" data-facet="{key}"><span>{esc(t)}</span><small data-facet-count>{badge(v)}</small></label>'
    if sections:
        # Géneros bajo su tipo de libro (David, 21/12): subtítulo por tipo en el orden del panel y, dentro, de más a
        # menos libros. El JS conserva este orden (renderFacets) y oculta los subtítulos sin casillas visibles.
        names, of = sections
        boxes = ''
        for gid, name in names:
            own = [(v, t) for v, t in options if of.get(v) == gid]
            if own:
                boxes += f'<p class="catalogue-facet__section" data-section-head="{esc(gid)}">{esc(name)}</p>' + ''.join(box(v, t, gid) for v, t in own)
        rest = [(v, t) for v, t in options if of.get(v) not in {gid for gid, _n in names}]
        if rest:
            boxes += '<p class="catalogue-facet__section" data-section-head="otros">Otros</p>' + ''.join(box(v, t, 'otros') for v, t in rest)
    else:
        boxes = ''.join(box(v, t) for v, t in options)
    return f'<details class="catalogue-facet" data-facet-group="{key}"' + (' open' if opened else '') + f'><summary>{esc(label)} <small data-facet-selected></small></summary><div class="catalogue-facet__options">{boxes}</div></details>'


def filter_panel(search, facets, controls, quick=''):
    """Un panel para libros, autores y sellos; los motores conservan sus propios filtros."""
    form_id = 'catalogue-search-form'
    attributes = 'data-catalogue-filters'
    # El buscador vive fuera del <fieldset disabled>: sin JavaScript tiene que declararse deshabilitado él mismo
    # (reading-catalogue.js lo habilita con el resto en enableControls) o aparenta buscar y solo recarga la página.
    search = search.replace('<input ', f'<input form="{form_id}" disabled ')
    rail = ''.join(f'<button type="button" data-catalogue-unfold="{key}" aria-label="Abrir {label}" title="{label}">{icon}</button>'
                   for key, label, icon in [('tipo', 'Tipo de libro', '☷'), ('gen', 'Género', '▤'), ('sub', 'Subgénero', '▥'), ('grupo', 'Tipo de libro', '☷'), ('genero', 'Género', '▤'), ('formato', 'Formato y precio', '€'), ('paginas', 'Páginas', '≡'),
                                                 ('edad', 'Edad del lector', '◔'), ('epoca', 'Época', '⌛'), ('editorial', 'Grupo editorial', '⌂'),
                                                 ('premio', 'Premio', '€'), ('plazo', 'Plazo', '◔'), ('participa', 'Quién puede participar', '☺'), ('envio', 'Cómo se envía', '✉'), ('modalidad', 'Tipo de convocatoria', '☷')]
                   if (f'data-facet-group="{key}"' in facets and f'data-facet-group="{key}" data-facet-offstage' not in facets) or f'data-panel-section="{key}"' in facets + controls)
    return ('<div class="catalogue-search-area">' + search + quick + '</div>'
            '<aside class="catalogue-sidebar">'
            '<nav class="catalogue-filter-rail" aria-label="Filtros plegados"><button type="button" data-catalogue-unfold="" aria-label="Desplegar filtros" title="Desplegar filtros">»</button>' + rail + '</nav>'
            f'<form id="{form_id}" class="catalogue-filters" {attributes}><fieldset disabled><legend class="sr-only">Filtros</legend>'
            '<div class="catalogue-refine" id="catalogue-refine" data-catalogue-refine aria-label="Filtros">'
            '<div class="catalogue-panel-head"><strong>☷ Filtros</strong><button type="button" data-catalogue-fold aria-controls="catalogue-refine" aria-expanded="true" aria-label="Plegar filtros" title="Plegar filtros">«</button>'
            '<button type="button" class="catalogue-panel-apply" data-catalogue-apply>Ver resultados</button></div>'
            '<div class="catalogue-facets">' + facets + '</div><div class="catalogue-filter-grid">' + controls + '</div>'
            '<div class="catalogue-filter-actions"><button type="submit">Aplicar filtros</button><button type="reset" disabled>Restablecer</button></div>'
            '</div></fieldset></form></aside>'
            '<div class="catalogue-mobile-tools"><button type="button" data-catalogue-mobile-sort disabled>Ordenar</button>'
            '<button type="button" class="catalogue-refine-toggle" aria-expanded="false" aria-controls="catalogue-refine" data-catalogue-refine-toggle disabled>Filtrar <span data-catalogue-refine-count></span></button></div>')


def search_box(label, placeholder):
    """Buscador del panel: el mismo en el catálogo, autores y sellos (rótulo solo para lectores de pantalla)."""
    return (f'<label class="catalogue-search"><span class="sr-only">{label}</span><input type="search" name="q" data-filter="q" maxlength="200"'
            f' autocomplete="off" placeholder="{placeholder}"></label>')


def view_switch(label='Incluir próximamente', title='Añade los libros que todavía no han salido'):
    """Conmutador «Incluir próximamente» (20/12, David): alterna publicados ↔ todos y conserva los demás filtros. El mismo
    en el catálogo, autores y sellos; «solo próximos» y «novedades» siguen como enlaces profundos (#estado=…)."""
    return ('<a href="#estado=todos" role="switch" aria-checked="false" data-catalogue-view="todos" data-catalogue-toggle '
            f'title="{esc(title)}"><span class="catalogue-views__switch" aria-hidden="true"></span>{esc(label)}</a>')


def sort_select(options, extra=''):
    """«Ordenar por»: el mismo control en el catálogo, autores y sellos; cambian las opciones."""
    return ('<label class="catalogue-sort"><span class="sr-only">Ordenar por</span><select name="orden" data-filter="orden" form="catalogue-search-form" disabled>'
            + ''.join(f'<option value="{v}">{esc(t)}</option>' for v, t in options) + extra + '</select></label>')


def filter_section(key, label, content, opened=False):
    return f'<details class="catalogue-facet" data-panel-section="{key}"' + (' open' if opened else '') + f'><summary>{label}</summary><div class="catalogue-panel-fields">{content}</div></details>'


DATE_LABELS = ('Publicado desde', 'Publicado hasta')


def date_fields(labels=DATE_LABELS, title='Fecha de publicación'):
    """«Fecha de publicación» con desde y hasta. En autores y sellos el JS compara con su último libro
    (catalogueRules.bounds lee data-published), así que el rótulo lo dice."""
    dates = ''.join(f'<label>{label}<input type="date" name="{key}" data-filter="{key}" min="1000-01-01" max="2100-12-31"></label>'
                    for key, label in zip(('desde', 'hasta'), labels))
    return filter_section('fechas', title, dates)
