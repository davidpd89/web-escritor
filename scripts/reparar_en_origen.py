"""Reparar en origen: un fallo de datos visto una vez no vuelve a pasar (14/12/2026).

El contrato de datos (scripts/check-reading-data.py → DATA_CONTRACTS) detecta y la cuarentena aparta. Eso es la red
de seguridad, no el método: el método es que lo REPARABLE se arregle al entrar el dato, antes de escribir data/ y
antes de la puerta. Este módulo es el único sitio donde se declara qué reglas del contrato se reparan y cómo.

Una regla = una función `detecta` + una función `repara`, y el contrato importa la MISMA función de detección
(reading_titles.grita_al_inicio, titulo_legible…): lo que el contrato rechaza es exactamente lo que se repara. Si la
regla no se puede reparar sola, `reparable=False` y consta el porqué: el libro sigue a cuarentena y el lote publica.

Cómo se enchufa:
- altas: catalogo_amazon y reading_intake_pipeline pasan por tidy_title y titulo_legible (mismos detectores).
- cada carga: reading_quarantine.REPAIRS → repair_normalizar → `reparar(...)` (esto), antes de aislar.
- control de clase: tests/test_reparar_en_origen.py recorre DATA_CONTRACTS y falla si un contrato nuevo no está
  clasificado aquí, o si una regla reparable no tiene reparador ni caso real que lo pruebe.

Aprender de cada cuarentena (paso 4): `registrar_reglas_nuevas` deja en data/reading-reglas-por-reparar.json una
entrada por regla (id, ejemplo, desde, veces) cuando el libro apartado NO lo cubre ninguna regla reparable de
aquí; el informe de la carga (`reading_quarantine.py --report`) la lista como «regla nueva por reparar». La PR
siguiente convierte el caso en una `Regla` de REGLAS con su caso real en tests/test_reparar_en_origen.py y borra
la entrada (la borra sola cuando el contrato deja de apartarlo).
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reading_normalizar  # noqa: E402
from reading_intake_core import _glue_colons  # noqa: E402
from reading_titles import grita_al_inicio, is_shouting, tidy_title, titulo_legible  # noqa: E402

REGISTRO = 'data/reading-reglas-por-reparar.json'


@dataclass
class Contexto:
    """Lo que el reparador puede consultar además del libro: la ficha previa por ISBN y recuperadores de otra
    fuente (callables libro → {'titulo':…, 'autores':…} o None; p. ej. todostuslibros por ISBN)."""
    previos: dict = field(default_factory=dict)
    recuperadores: tuple = ()


@dataclass
class Regla:
    id: str
    detecta: Callable[[dict], Optional[str]]  # motivo si el libro incumple, None si cumple
    repara: Optional[Callable[[dict, Contexto], int]]  # None = no reparable sola (va a cuarentena)
    motivo_sin_reparar: str = ''


def _titulo(book):
    return book.get('titulo') if isinstance(book.get('titulo'), str) else ''


def cambiar_titulo(book, nuevo):
    """Cambia el título y la descripción breve que lo repite al inicio («Título, de Autor. Edición de…»)."""
    viejo = _titulo(book)
    if nuevo == viejo:
        return 0
    book['titulo'] = nuevo
    breve = book.get('descripcion_breve')
    if isinstance(breve, str) and viejo and breve.startswith(viejo):
        book['descripcion_breve'] = nuevo + breve[len(viejo):]
    return 1


# --- gritos --------------------------------------------------------------------------------------------------------
def detecta_gritos(book):
    titulo = _titulo(book)
    if grita_al_inicio(titulo) or is_shouting(titulo):
        return f'título gritado: {titulo[:60]}'
    breve = book.get('descripcion_breve')
    if isinstance(breve, str) and grita_al_inicio(breve):
        return f'descripción que abre gritando: {breve[:60]}'
    return None


def repara_gritos(book, ctx):
    return cambiar_titulo(book, tidy_title(_titulo(book))) + reading_normalizar.normalizar_sinopsis(book)


# --- título/autor vacío o ilegible ---------------------------------------------------------------------------------
def detecta_titulo_vacio(book):
    if not titulo_legible(book.get('titulo')):
        return f'título vacío o ilegible: {book.get("titulo")!r}'
    return None


def _recuperar(book, ctx):
    """Primero la ficha previa (ya validada); después las fuentes por ISBN. Devuelve {'titulo','autores'} o None."""
    previo = ctx.previos.get(book.get('isbn13')) or {}
    if titulo_legible(previo.get('titulo')):
        return previo
    for recuperador in ctx.recuperadores:
        try:
            hallado = recuperador(book)
        except Exception:  # noqa: BLE001 — una fuente caída no tumba la carga: el libro sigue a cuarentena
            continue
        if hallado and titulo_legible(hallado.get('titulo')):
            return hallado
    return None


def repara_titulo_vacio(book, ctx):
    fuente = _recuperar(book, ctx)
    if not fuente:
        return 0
    cambios = cambiar_titulo(book, fuente['titulo'])
    autores = book.get('autores')
    if isinstance(fuente.get('autores'), list) and fuente['autores'] and (
            not isinstance(autores, list) or any(sum(c.isalpha() for c in str(a)) < 2 for a in autores)):
        viejos = ', '.join(str(a) for a in autores or [])
        book['autores'] = list(fuente['autores'])
        breve = book.get('descripcion_breve')
        if isinstance(breve, str) and viejos and f', de {viejos}.' in breve:
            book['descripcion_breve'] = breve.replace(f', de {viejos}.', f', de {", ".join(book["autores"])}.', 1)
        cambios += 1
    return cambios


def recuperador_ttl(consulta=None):
    """Recuperador de otra fuente: la ficha de todostuslibros por ISBN (título y autoría). `consulta` es
    reading_ttl_source.consulta_ttl() (una petición por segundo); sin red propia en los tests."""
    def recuperar(book):
        import reading_ttl_source as ttl
        nonlocal consulta
        consulta = consulta or ttl.consulta_ttl()
        isbn = book.get('isbn13')
        documento = consulta(isbn) if isbn else None
        if not documento:
            return None
        edicion = ttl.ttl_edition(documento, ttl.ttl_url(isbn))
        return {'titulo': edicion['titulo'], 'autores': edicion['autores']}
    return recuperar


# --- el resto de lo que ya arregla reading_normalizar ---------------------------------------------------------------
def _detecta_con(funcion):
    """Detecta «lo que normalizar cambiaría» sobre una copia: cero reglas duplicadas, la prueba es la reparación."""
    def detecta(book):
        copia = json.loads(json.dumps(book))
        return f'{funcion.__name__} cambiaría {funcion(copia)} campo(s)' if funcion(copia) else None
    return detecta


def _repara_con(funcion):
    return lambda book, ctx: funcion(book)


MOJIBAKE = re.compile('�|Ã[\u0080-¿]|â€')


def detecta_mojibake(book):
    for clave in ('titulo', 'descripcion_breve', 'sinopsis_breve'):
        if isinstance(book.get(clave), str) and MOJIBAKE.search(book[clave]):
            return f'mojibake en {clave}'
    if any(isinstance(a, str) and MOJIBAKE.search(a) for a in book.get('autores') or ()):
        return 'mojibake en autores'
    return None


PRECIO_MINIMO_CENTIMOS = 99    # 0,99 € es el mínimo real de un Kindle; el contrato (test_market_published_offer_chronology) importa este umbral


def _opciones_baratas(book):
    return [o for o in book.get('formatos_compra') or ()
            if isinstance(o, dict) and isinstance(o.get('precio_centimos'), (int, float))
            and not isinstance(o.get('precio_centimos'), bool) and o['precio_centimos'] < PRECIO_MINIMO_CENTIMOS]


def detecta_precio_sospechoso(book):
    """Un precio por debajo de 0,99 € es un error de lectura (0,00 / 0,01 de gratuitos o de la oferta rota de Amazon)."""
    return f'{len(baratas)} precio(s) por debajo de {PRECIO_MINIMO_CENTIMOS} céntimos' if (baratas := _opciones_baratas(book)) else None


def repara_precio_sospechoso(book, ctx):
    """Quita el precio dudoso (el enlace de compra se queda): el barrido nocturno trae el real si existe."""
    opciones = _opciones_baratas(book)
    for opcion in opciones:
        opcion.pop('precio_centimos', None)
        opcion.pop('precio_referencia_centimos', None)
    return len(opciones)


def detecta_dos_puntos(book):
    """Espacio antes de «:» en el título («tema :sub»). Mismo criterio que clean_title (_glue_colons): lo usa el
    contrato tests/test_titulo_dos_puntos.py, así que reparar y vetar nunca discrepan."""
    titulo = _titulo(book)
    return 'espacio antes de «:» en el título' if titulo and _glue_colons(titulo) != titulo else None


def repara_dos_puntos(book, ctx):
    return cambiar_titulo(book, _glue_colons(_titulo(book)))


REGLAS = {
    'precio_sospechoso': Regla('precio_sospechoso', detecta_precio_sospechoso, repara_precio_sospechoso),
    'gritos': Regla('gritos', detecta_gritos, repara_gritos),
    'dos_puntos': Regla('dos_puntos', detecta_dos_puntos, repara_dos_puntos),
    'titulo_vacio': Regla('titulo_vacio', detecta_titulo_vacio, repara_titulo_vacio,
                          'sin ficha previa ni otra fuente por ISBN no hay título que inventar'),
    'mojibake': Regla('mojibake', detecta_mojibake, _repara_con(reading_normalizar.normalizar_titulo)),
    'titulo_largo': Regla('titulo_largo', _detecta_con(reading_normalizar.normalizar_titulo),
                          _repara_con(reading_normalizar.normalizar_titulo)),
    'autores': Regla('autores', _detecta_con(reading_normalizar.normalizar_autores),
                     _repara_con(reading_normalizar.normalizar_autores)),
    'isbn': Regla('isbn', _detecta_con(reading_normalizar.normalizar_isbn),
                  _repara_con(reading_normalizar.normalizar_isbn)),
    'fechas_urls': Regla('fechas_urls', _detecta_con(lambda b: reading_normalizar.normalizar_fechas(b) + reading_normalizar.normalizar_urls(b)),
                         lambda b, ctx: reading_normalizar.normalizar_fechas(b) + reading_normalizar.normalizar_urls(b)),
}

# Clasificación de CADA contrato de DATA_CONTRACTS (scripts/check-reading-data.py): regla que lo repara al entrar,
# o None con el porqué. tests/test_reparar_en_origen.py falla si aparece un contrato sin decidir.
CONTRATOS = {
    'test_reading_editorial_shouting': 'gritos',
    'test_titulo_dos_puntos.DosPuntos.test_ningun_titulo_publicado_trae_espacio_antes_de_dos_puntos': 'dos_puntos',
    'test_reading_text_encoding': 'mojibake',
    'test_reading_author_split': 'autores',
    'test_published_book_author_parity': 'autores',
    'test_published_isbn_schema_parity': 'isbn',
    'test_reading_collection_lastmod': 'fechas_urls',
    'test_book_modified_date_parity.ModifiedDateParity.test_dates_match_published_pages': 'fechas_urls',
    'test_reading_display_title.DisplayTitleTest.test_siempre_prefijo_y_nunca_vacio_en_el_catalogo': 'titulo_vacio',
    'test_reading_intake_pipeline.ContractTests.test_catalogue_titles_are_bounded_distinct_and_name_the_author': 'titulo_largo',
    # Se repara al entrar en clean_title (reading_intake_core), no con una regla de este registro.
    'test_titulo_dos_puntos.DosPuntos.test_ningun_titulo_publicado_trae_espacio_antes_de_dos_puntos': None,
    # Sin reparación de entrada: comparan páginas, índices o relaciones DERIVADAS del catálogo (se regeneran), o
    # exigen una decisión editorial/comercial que ningún script puede tomar.
    'test_reading_affiliate_card_ux': None, 'test_reading_card_contract': None, 'test_reading_catalogue_geo': None,
    'test_reading_catalogue_navigation_ux': None, 'test_reading_formats': None,
    'test_reading_title_only_fiction.PublishedCatalogueTests': None, 'test_reading_full_synopsis_taxonomy': None,
    'test_reading_itemlist_detail_title_parity': None, 'test_reading_llms_index': None,
    'test_reading_multibook_ics_page_parity': None, 'test_reading_open_graph_book': None,
    'test_reading_pvp_coherence': None, 'test_reading_related_books': None, 'test_reading_taxonomy_derived': None,
    'test_published_book_jsonld_identity_parity': None, 'test_book_title_schema_consistency': None,
    'test_reading_category_invariants': None, 'test_book_heading_unique': None,
    'test_reading_texts.ReadingTextsTest.test_every_published_book_gets_its_own_reader_module': None,
    'test_reading_texts.ReadingTextsTest.test_families_and_modules_follow_the_evidence': None,
    'test_reading_texts.ReadingTextsTest.test_affines_share_audience_and_are_described_by_content_not_labels': None,
    'test_reading_texts.ReadingTextsTest.test_affines_survive_catalogue_growth': None,
    'test_atlas_integration_real_catalogue.RealCatalogueBridge.test_every_published_book_resolves_to_an_existing_page': None,
    'test_reading_taxonomy_children.ChildrenGenreTests.test_published_catalogue_has_no_adult_genre_on_children_or_seasons': None,
    'test_catalogue_index.CatalogueIndexTest.test_header_matches_the_pages': None,
    'test_catalogue_index.CatalogueIndexTest.test_every_row_has_the_attributes_of_its_static_card_at_the_same_position': None,
    'test_catalogue_index.CatalogueIndexTest.test_no_cover_flag_and_optional_columns_are_present': None,
}
# Familias (DATA_FAMILIES): humo y mercado por libro. Cada una dice qué regla repara lo que detecta.
FAMILIAS = {
    'test_amazon_published_copy_smoke': 'titulo_vacio',
    'test_market_*.py': 'precio_sospechoso',   # precios y mercado: el único que rechaza la entrada es el precio < 0,99 €
    'test_*_smoke.py': None,    # resto de humo: derivados o datos que solo un humano decide
}


def reparar(libros, previos=None, recuperadores=()):
    """Repara en su sitio todo lo reparable de cada libro. Devuelve {regla: libros reparados}.
    Idempotente: un libro limpio sale idéntico. Corre antes de escribir data/ y antes de la puerta."""
    contexto = Contexto(previos=previos or {}, recuperadores=tuple(recuperadores))
    cuenta = {}
    libros = [b for b in libros if isinstance(b, dict)]
    reading_normalizar.normalizar(libros)  # lo genérico (HTML, sinopsis, sustitución «�»…) ya probado por ensayo_carga
    for libro in libros:
        for regla in REGLAS.values():
            if regla.repara and regla.detecta(libro) and regla.repara(libro, contexto):
                cuenta[regla.id] = cuenta.get(regla.id, 0) + 1
    return cuenta


def sin_reparar(libro):
    """Reglas que el libro sigue incumpliendo tras reparar: lo que de verdad va a cuarentena."""
    return [(r.id, r.detecta(libro)) for r in REGLAS.values() if r.detecta(libro)]


# --- aprendizaje ---------------------------------------------------------------------------------------------------
def regla_de(causa):
    """Identificador estable de la regla que apartó un libro (la causa agrupable de reading_quarantine.cause)."""
    m = re.search(r'contrato de datos ([^:(]+)', causa or '')
    return m.group(1).strip() if m else re.sub(r'\W+', '-', (causa or 'sin-causa').lower())[:60].strip('-')


def reglas_nuevas(apartados):
    """De lo apartado en esta carga, lo que NINGUNA regla reparable explica: el libro sigue incumpliendo algo
    que aquí no se sabe reparar (o el contrato rechaza algo que `detecta` no ve: regla nueva por reparar)."""
    nuevas = {}
    for h in apartados:
        libro = h.get('libro') or {}
        if sin_reparar(libro):
            continue  # lo explica una regla de REGLAS (irreparable: sin fuente): ya está registrada la regla
        regla = regla_de(h.get('causa') or h.get('motivo'))
        entrada = nuevas.setdefault(regla, {'regla': regla, 'ejemplo': f'{libro.get("id", "?")}: {str(h.get("motivo"))[:200]}', 'veces': 0})
        entrada['veces'] += 1
    return nuevas


def registrar_reglas_nuevas(root, apartados, hoy):
    """Deja en data/reading-reglas-por-reparar.json una entrada por regla nueva (la vigente, no un histórico: lo
    que ya no se aparta desaparece). Devuelve el contenido para el informe."""
    ruta = Path(root) / REGISTRO
    previo = {}
    if ruta.exists():
        previo = {e['regla']: e for e in json.loads(ruta.read_text(encoding='utf-8')).get('reglas', [])}
    actual = reglas_nuevas(apartados)
    for regla, entrada in actual.items():
        entrada['desde'] = previo.get(regla, {}).get('desde', hoy)
    salida = sorted(actual.values(), key=lambda e: e['regla'])
    if salida or ruta.exists():
        texto = json.dumps({'schema_version': 1, 'reglas': salida}, ensure_ascii=False, indent=2) + '\n'
        if not ruta.exists() or ruta.read_text(encoding='utf-8') != texto:
            ruta.parent.mkdir(parents=True, exist_ok=True)
            ruta.write_text(texto, encoding='utf-8')
    return salida


def informe_reglas_nuevas(root):
    ruta = Path(root) / REGISTRO
    if not ruta.exists():
        return ''
    reglas = json.loads(ruta.read_text(encoding='utf-8')).get('reglas', [])
    return '\n'.join(f"[regla nueva por reparar] {e['regla']} × {e['veces']} (desde {e['desde']}): {e['ejemplo']}" for e in reglas)
