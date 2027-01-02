#!/usr/bin/env python3
"""Validación rápida de los datos reales del catálogo: lo que una carga sin cambios de código puede romper.

La ingesta solo cambia datos (fichas, precios, portadas) y las páginas que se derivan de ellos. El código lo prueba
el Required merge gate en cada PR con la batería completa; repetirla dentro de la ingesta costaba 21 minutos y, si
fallaba, perdía el lote. Aquí van solo los contratos que leen data/reading-catalogue.json o las páginas generadas
(ISBN, autor, formato, precio, enlaces, títulos ≤75, paridad de fichas e índices). build-reading-catalogue.py ya
valida cada libro al construir; esto cubre lo que se ve entre páginas.

    python scripts/check-reading-data.py
    python scripts/check-reading-data.py --fallos f.json   # además deja los fallos en JSON (la carga aparta sus libros)
    python scripts/check-reading-data.py --solo a.B.c,tests/test-x.py --fallos f.json   # solo esos contratos
    python scripts/check-reading-data.py --amplia --fallos f.json   # los tests de código que leen datos reales
                                                                    # y las comprobaciones del artefacto
    python scripts/check-reading-data.py --sin-paginas --aplazados a.json   # antes de construir: todo lo que no
                                                                    # toca páginas; en a.json, lo que sí
    python scripts/check-reading-data.py --con-paginas a.json   # tras construir: solo lo aplazado
"""
import importlib.util
import json
import os
import re
import shlex
import subprocess
import tempfile
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

if str(Path(__file__).parent) not in sys.path:  # las pruebas cargan este módulo por su ruta, sin scripts/ en el camino
    sys.path.insert(0, str(Path(__file__).parent))
import guardia_paginas

ROOT = Path(__file__).resolve().parents[1]
DATA_CONTRACTS = (
    'test_reading_affiliate_card_ux', 'test_reading_card_contract', 'test_reading_catalogue_geo',
    'test_reading_catalogue_navigation_ux', 'test_reading_collection_lastmod', 'test_reading_editorial_shouting',
    'test_reading_title_editorial.EditorialEnElTitulo.test_tras_reparar_ningun_libro_del_catalogo_conserva_su_editorial_en_el_titulo',
    'test_reading_title_edition_label.EtiquetaDeEdicion.test_tras_reparar_ningun_titulo_publicado_lleva_etiqueta_de_idioma_o_formato',
    'test_reading_title_traduccion_inglesa.TraduccionInglesa.test_tras_reparar_ningun_titulo_publicado_lleva_su_traduccion_inglesa',
    'test_reading_title_coleccion_cozy.ColeccionCozy.test_ningun_titulo_publicado_lleva_la_coleccion',
    'test_reading_title_campana.CampanaEnTitulo.test_tras_reparar_ningun_titulo_publicado_lleva_campana_ni_contiene_repetido',
    'test_reading_title_articulo_pospuesto.ArticuloPospuesto.test_tras_reparar_ningun_titulo_publicado_lo_lleva_detras',
    'test_reading_title_sentence_case.MayusculaTrasPunto.test_tras_reparar_ningun_titulo_publicado_sigue_en_minuscula_tras_punto',
    'test_editorial_grafia_unica.GrafiaUnica.test_tras_reparar_ningun_sello_publicado_conserva_dos_grafias',
    'test_reading_formats', 'test_reading_format_pages', 'test_reading_text_encoding', 'test_reading_title_only_fiction.PublishedCatalogueTests', 'test_reading_full_synopsis_taxonomy', 'test_reading_itemlist_detail_title_parity',
    'test_reading_llms_index', 'test_reading_multibook_ics_page_parity', 'test_reading_open_graph_book',
    'test_titulo_dos_puntos.DosPuntos.test_ningun_titulo_publicado_trae_espacio_antes_de_dos_puntos', 'test_reading_pvp_coherence', 'test_rutas_amazon_sin_bucles.RutasYaGuardadas.test_la_carga_repara_todo_el_catalogo', 'test_reading_related_books', 'test_reading_taxonomy_derived',
    'test_reading_intake_pipeline.ContractTests.test_catalogue_titles_are_bounded_distinct_and_name_the_author',
    'test_reading_sinopsis_cortada', 'test_reading_sinopsis_idioma', 'test_reading_author_split', 'test_author_names.DatosReales', 'test_published_book_author_parity', 'test_published_book_jsonld_identity_parity',
    'test_published_isbn_schema_parity', 'test_book_title_schema_consistency', 'test_reading_category_invariants', 'test_book_heading_unique',
    # 16/11: la carga 43805010918 salió roja en la QA de la PR por un libro con un solo módulo (isbn-9791388205675)
    # que esta puerta no miraba, y se perdió el lote entero en vez de apartar ese libro. Los métodos que recorren
    # el catálogo real con aserciones por libro entran aquí; tests/test_check_reading_data_cobertura.py lo vigila.
    'test_reading_display_title.DisplayTitleTest.test_siempre_prefijo_y_nunca_vacio_en_el_catalogo',
    'test_reading_texts.ReadingTextsTest.test_every_published_book_gets_its_own_reader_module',
    'test_reading_texts.ReadingTextsTest.test_families_and_modules_follow_the_evidence',
    'test_reading_texts.ReadingTextsTest.test_affines_share_audience_and_are_described_by_content_not_labels',
    'test_reading_texts.ReadingTextsTest.test_affines_survive_catalogue_growth',
    'test_atlas_integration_real_catalogue.RealCatalogueBridge.test_every_published_book_resolves_to_an_existing_page',
    'test_book_modified_date_parity.ModifiedDateParity.test_dates_match_published_pages',
    'test_reading_taxonomy_children.ChildrenGenreTests.test_published_catalogue_has_no_adult_genre_on_children_or_seasons',
    'test_catalogue_index.CatalogueIndexTest.test_header_matches_the_pages',
    'test_catalogue_index.CatalogueIndexTest.test_every_row_has_the_attributes_of_its_static_card_at_the_same_position',
    'test_catalogue_index.CatalogueIndexTest.test_no_cover_flag_and_optional_columns_are_present',
    'test_ficha_lector_exploratorio.CatalogoRealTest',
)
# Familias que solo leen datos: entran todas, también las que se añadan, para que esta lista no se quede atrás de la
# puerta (faltaban las de mercado y una PR nocturna salió roja por precios sin precios_amazon_revision).
DATA_FAMILIES = ('test_market_*.py', 'test_*_smoke.py')
# Contratos en script (tests/test-*.py, no unittest) que leen el catálogo o lo generado a partir de él. 23/11: la carga
# de las 00:17 abrió su PR con un título de ficha de 206 caracteres; tests/test-page-order.py (solo en la puerta de
# la PR) lo rechazó 2,5 h después y se perdió la noche. Entran todos los que lean estos rastros, también los que se
# añadan; SCRIPTS_CODIGO son los que prueban código con datos propios o tardan minutos (el código lo prueba la puerta).
SCRIPT_RASTROS = ('reading-catalogue', 'catalogue_store', 'page-order', 'recomendaciones')
SCRIPTS_CODIGO = {
    'test-reading-publication.py', 'test-reading-import.py', 'test-reading-catalogue.py',
    'test-publish-pages-superseded.py', 'test-publish-qa-refresh.py', 'test-ci-content-lane.py',
}
SCRIPT_LIMITE = 900  # segundos por script
# Lo que la carga exporta para escribir en servicios reales: un test no lo hereda (28/11, Codex/CodeRabbit en #1634:
# un fixture de ingesta llamaba a cover_store.put() con una portada sintética y el almacén vivo la habría publicado).
VIVOS = ('READING_COVERS_STORE', 'GH_TOKEN', 'GITHUB_TOKEN')
SECRETOS = ('_PRIVATE_KEY', '_CLIENT_SECRET', '_API_KEY')
# El plazo del job que corre la puerta tampoco: con PUBLICAR_HASTA ya vencido, la bisección de los tests de
# biseccion_carga abandonaba por SinTiempo y cuatro contratos fallaban solo dentro de Precios Amazon (run 50297179798).
PLAZOS = ('PUBLICAR_HASTA',)


def entorno_de_prueba(**extra):
    """Entorno de los procesos de test: el de este, sin almacén de portadas vivo, credenciales ni plazo del job."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(VIVOS) and not k.endswith(SECRETOS) and k not in PLAZOS}
    return {**env, 'PYTHONIOENCODING': 'utf-8', **extra}


def script_contracts(root=ROOT):
    return sorted(f.name for f in (root / 'tests').glob('test-*.py')
                  if f.name not in SCRIPTS_CODIGO
                  and any(r in f.read_text(encoding='utf-8', errors='ignore') for r in SCRIPT_RASTROS))


# 25/12: la pasada amplia de una carga tardó 27 min en 27 comprobaciones y el registro no decía cuáles.
TIEMPOS = {}  # {comprobación: segundos} de esta ejecución


def cronometrada(funcion):
    """`funcion(nombre)` apuntando en TIEMPOS lo que tarda."""
    def medida(nombre):
        inicio = time.monotonic()
        try:
            return funcion(nombre)
        finally:
            TIEMPOS[nombre] = time.monotonic() - inicio
    return medida


def mas_lentas(n=8):
    """Una línea con las n comprobaciones más lentas y borra lo apuntado; '' si no hay ninguna de 10 s o más."""
    lentas = sorted(((t, k) for k, t in TIEMPOS.items() if t >= 10), reverse=True)[:n]
    TIEMPOS.clear()
    return '  más lentas: ' + ', '.join(f'{k} {t:.0f}s' for t, k in lentas) if lentas else ''


# Fuera de Actions, cuántos hijos a la vez según la memoria libre: cada uno carga el catálogo (unos 700 MB). 26/12: en
# local abría uno por CPU (12) y dejó el equipo con 0,2 GB libres y al lector de Amazon sin responder. En Actions
# (máquina propia) y con PUERTA_PROCESOS, lo de siempre.
MB_POR_PROCESO = 900
MB_RESERVA = 1024  # lo que se deja libre para los demás procesos del equipo


def procesos(por_defecto, libre_mb=None):
    """Hijos a la vez: `por_defecto` en Actions; fuera, los que caben en la memoria libre menos MB_RESERVA (al menos 1)."""
    if os.environ.get('PUERTA_PROCESOS'):
        return int(os.environ['PUERTA_PROCESOS'])
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        return por_defecto
    if libre_mb is None:
        try:
            import psutil
            libre_mb = psutil.virtual_memory().available / 2 ** 20
        except ImportError:
            return por_defecto
    return max(1, min(por_defecto, int((libre_mb - MB_RESERVA) // MB_POR_PROCESO)))


def run_scripts(root=ROOT, names=None, workers=None, aplazados=None):
    """Corre los contratos en script de 4 en 4; devuelve [{test, texto}] de los que fallan (vacío si pasan). Con
    `aplazados` (una lista), corren con la guardia de páginas y ahí quedan los que las necesitan."""
    def one(name):
        with tempfile.TemporaryDirectory() as tmp:
            fichero = Path(tmp) / 'libros.json'
            guion = str(root / 'tests' / name)
            orden = [guion] if aplazados is None else [str(ROOT / 'scripts/guardia_paginas.py'), guion]
            env = entorno_de_prueba(CONTRATO_LIBROS_FICHERO=str(fichero))
            try:
                done = subprocess.run([sys.executable, *orden], cwd=root, capture_output=True,
                                      text=True, encoding='utf-8', errors='replace', timeout=SCRIPT_LIMITE, env=env)
            except subprocess.TimeoutExpired:
                return {'test': 'tests/' + name, 'tipo': TIEMPO, 'texto': f'sin terminar en {SCRIPT_LIMITE} s'}
            if aplazados is not None and done.returncode == guardia_paginas.APLAZADO:
                aplazados.append('tests/' + name)
                return None
            if done.returncode == 0:
                return None
            libros = json.loads(fichero.read_text(encoding='utf-8')) if fichero.is_file() else {}
            return {'test': 'tests/' + name, 'tipo': FALLO, 'texto': (done.stdout + done.stderr)[-1500:], **libros}
    with ThreadPoolExecutor(workers or procesos(4)) as pool:
        puesto = orden_de_lentos(root)
        names = sorted(script_contracts(root) if names is None else names, key=lambda n: puesto.get(Path(n).stem, len(puesto)))
        return [f for f in pool.map(cronometrada(one), names) if f]


# 28/11: seis tests de código de test_reading_texts tomaban el primer libro del catálogo real como ejemplo y dos
# lotes (992 libros) se perdieron en la QA de la PR, sin que ningún fallo nombrara un libro. La pasada amplia corre
# una vez antes de abrir la PR los módulos que leen el catálogo o lo generado y no están ya enteros en la puerta;
# lo que falle sin nombrar libros lo atribuye la carga por bisección (scripts/biseccion_carga.py).
AMPLIA_RASTROS = ('reading-catalogue.json', 'data/reading', 'recomendaciones/')


def amplia(root=ROOT):
    enteros = {n for n in contracts() if '.' not in n}
    return sorted(f.stem for f in (root / 'tests').glob('test_*.py')
                  if f.stem not in enteros and any(r in f.read_text(encoding='utf-8', errors='ignore') for r in AMPLIA_RASTROS))


# 07/12: la PR de datos #1926 cayó en «Comprobaciones del artefacto» (release-readiness) por una meta description
# repetida entre dos fichas nuevas (check-seo-meta-quality.py); ese check no corría en la carga y se perdió el lote
# en vez de apartar los dos libros. La pasada amplia corre también los comprobadores en script de esa lista (una
# sola fuente: scripts/release-readiness.py, también los que se añadan); sus fallos citan la ruta de la ficha (slug
# e ISBN) y la cuarentena aparta esos libros. Los de tests/ ya entran por SCRIPT_RASTROS y los de node no leen
# catálogo propio.
ARTEFACTO_PREFIJO = 'scripts/'
ARTEFACTO_TEXTO = 20000  # caracteres de salida que se guardan: los fallos de un comprobador sitewide son muchas líneas


def comprobaciones_del_artefacto(root=None):
    """Comandos `scripts/x.py [args]` de release-readiness que son Python (el id con que --solo los repite)."""
    root = root or ROOT  # en ejecución: los tests cambian ROOT
    spec = importlib.util.spec_from_file_location('release_readiness', root / 'scripts' / 'release-readiness.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out = []
    for _, cmd in mod.CHECKS:
        args = shlex.split(cmd)
        if args[:1] == ['python'] and len(args) > 1 and args[1].startswith(ARTEFACTO_PREFIJO):
            out.append(' '.join(args[1:]))
    return list(dict.fromkeys(out))


def run_artefacto(names, root=None, workers=None):
    """Corre esos comprobadores; [{test, tipo, texto}] de los que fallan. El texto lleva la salida entera (hasta
    ARTEFACTO_TEXTO): cada libro se atribuye por su propia línea (reading_quarantine.split_flagged)."""
    root = root or ROOT
    def one(name):
        try:
            done = subprocess.run([sys.executable, *shlex.split(name)], cwd=root, capture_output=True, text=True,
                                  encoding='utf-8', errors='replace', timeout=SCRIPT_LIMITE, env=entorno_de_prueba())
        except subprocess.TimeoutExpired:
            return {'test': name, 'tipo': TIEMPO, 'texto': f'sin terminar en {SCRIPT_LIMITE} s'}
        if done.returncode == 0:
            return None
        return {'test': name, 'tipo': FALLO, 'texto': (done.stdout + done.stderr)[-ARTEFACTO_TEXTO:]}
    with ThreadPoolExecutor(workers or procesos(4)) as pool:
        return [f for f in pool.map(cronometrada(one), names) if f]


def contracts():
    found = {f.stem for pattern in DATA_FAMILIES for f in (ROOT / 'tests').glob(pattern)}
    return list(DATA_CONTRACTS) + sorted(found - set(DATA_CONTRACTS))


# 24/12 (run 51485895680): un título «A» se vio tras construir 29.607 páginas y el buscador, y costó una vuelta entera de
# montaje. Antes de construir (`--sin-paginas`) corren todos los contratos con la guardia de scripts/guardia_paginas.py:
# el que necesita algo generado se aplaza, prueba a prueba, y tras construir corre solo eso (`--con-paginas a.json`) si el
# catálogo no cambió entre medias. Ningún contrato deja de correr.


def contrato_libros():
    """El módulo que importan los contratos, el mismo objeto: vive en tests/, que entra en sys.path al arrancar."""
    return importlib.import_module('contrato_libros')


class ReglaIncumplida:
    """Una de las reglas que una prueba declaró con `incumplen`: un fallo por regla, con el id de su prueba."""

    def __init__(self, test):
        self.test_case = test

    def id(self):
        return self.test_case.id()

    def shortDescription(self):
        return None

    def __str__(self):
        return str(self.test_case)


class Resultado(unittest.TextTestResult):
    """Guarda los libros que declara cada contrato con `contrato_libros.incumplen` (R4-2b), por objeto de test:
    dos subTests con los mismos parámetros comparten `test.id()` y uno pisaría los libros del otro."""

    guardia = None  # la de guardia_paginas en la pasada previa: decide qué pruebas se aplazan

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.libros = {}
        self.tipos = {}
        self.aplazados = []
        self.clases = set()  # su setUpClass ya tocó páginas: ninguna de sus pruebas vale todavía

    def startTest(self, test):
        if self.guardia and self.guardia.recoger():
            self.clases.add(type(test))
        contrato_libros().RECOGIDOS = []
        super().startTest(test)

    def stopTest(self, test):
        recogidos, contrato_libros().RECOGIDOS = contrato_libros().RECOGIDOS or [], None
        for error in recogidos:
            regla = ReglaIncumplida(test)
            self.libros[id(regla)] = {'regla': error.regla, 'libros': error.libros}
            self.failures.append((regla, f'{type(error).__name__}: {error}'))
        if self.guardia and (self.guardia.recoger() or type(test) in self.clases):
            self.aplazados.append(test.id())
        super().stopTest(test)

    def _consecuencia(self, err):
        """¿Falla después de una regla ya declarada? Sin recogerla no se habría llegado hasta ahí, y como fallo aparte no
        nombraría ningún libro. Se deja escrito; si no era consecuencia, sale en cuanto se corrija la regla."""
        if err is None or not contrato_libros().RECOGIDOS:
            return False
        print(f'(tras una regla incumplida) {err[0].__name__}: {str(err[1])[:300]}', file=sys.stderr)
        return True

    def _guardar(self, test, err):
        Incumplen = contrato_libros().Incumplen
        # unittest convierte un módulo que no importa en un _FailedTest que relanza la excepción: el tipo de fallo sale
        # de la clase de la excepción, no del texto del traceback (Codex #1634)
        if err is not None and isinstance(test, unittest.loader._FailedTest) and issubclass(err[0], NO_CARGA):
            self.tipos[id(test)] = NO_CARGO
        if err is not None and isinstance(err[1], Incumplen):
            self.libros[id(test)] = {'regla': err[1].regla, 'libros': err[1].libros}

    def addFailure(self, test, err):
        if self._consecuencia(err):
            return
        self._guardar(test, err)
        super().addFailure(test, err)

    def addError(self, test, err):  # también un `incumplen` desde setUpClass
        if self._consecuencia(err):
            return
        self._guardar(test, err)
        if self.guardia and not isinstance(test, unittest.TestCase):
            self.guardia.recoger()  # el setUpClass cortado es de su clase (aplazar_huecos), no de la prueba que venga detrás
        super().addError(test, err)

    def addSubTest(self, test, subtest, err):
        if self._consecuencia(err):
            return
        self._guardar(subtest, err)
        super().addSubTest(test, subtest, err)


def fallos(result):
    """[{test, texto}] y, si el contrato los declaró, {regla, libros: {id: motivo}}. Los de una prueba aplazada no
    cuentan: se cortó a medias y se repite con las páginas."""
    fuera = set(result.aplazados)
    return [{'test': test.id(), 'tipo': result.tipos.get(id(test), FALLO), 'texto': text, **result.libros.get(id(test), {})}
            for test, text in result.failures + result.errors
            if getattr(test, 'test_case', test).id() not in fuera]


HUECO = re.compile(r'^(?:setUpClass|setUpModule|tearDownClass|tearDownModule) \((.+)\)$')


def aplazar_huecos(result, guardia):
    """setUpClass o setUpModule que se cortó: unittest no llega a correr sus pruebas y lo apunta con el nombre de la clase o
    del módulo. Se aplaza eso entero."""
    guardia.recoger()
    quedan = []
    for test, texto in result.errors:
        hueco = HUECO.match(test.id())
        if hueco and 'NecesitaPaginas' in texto:
            result.aplazados.append(hueco[1])
        else:
            quedan.append((test, texto))
    result.errors[:] = quedan


def orden_de_lentos(root=None):
    """{módulo o script: puesto} de tests/contratos-lentos.txt, el orden que ya usa run-python-contracts.sh."""
    try:
        lineas = ((root or ROOT) / 'tests/contratos-lentos.txt').read_text(encoding='utf-8').splitlines()
    except OSError:
        return {}
    return {Path(x.strip()).stem: i for i, x in enumerate(lineas) if x.strip() and not x.startswith('#')}


def grupos(names):
    """Un grupo por módulo (el setUpClass y las cachés se pagan una vez), los lentos primero: uno de 5 min que empieza el
    último deja tres procesos parados."""
    por_modulo = {}
    for name in names:
        por_modulo.setdefault(name.split('.')[0], []).append(name)
    puesto = orden_de_lentos()
    return [g for _, g in sorted(por_modulo.items(), key=lambda x: puesto.get(x[0], len(puesto)))]


# Tipo de cada fallo, puesto por quien lo produce: la carga decide con él, nunca leyendo el texto (Codex #1634).
# TIEMPO: no terminó a tiempo; NO_CARGO: el módulo no llegó a importarse; FALLO: el contrato evaluó y falló.
TIEMPO, NO_CARGO, FALLO = 'tiempo', 'no_carga', 'fallo'
NO_CARGA = (ImportError, SyntaxError)  # ModuleNotFoundError e IndentationError son subclases

GRUPO_LIMITE = 1800  # segundos por módulo; uno colgado no debe comerse las 4 h de la carga


def eco(text):
    """Imprime sin que una consola cp1252 tumbe la puerta por un carácter del registro de un hijo."""
    enc = getattr(sys.stdout, 'encoding', None) or 'utf-8'
    print(text.encode(enc, errors='replace').decode(enc), flush=True)


def run_units(names, workers=None, root=None, aplazados=None):
    """Corre los contratos unittest en subprocesos, un módulo por proceso (28/11: en un solo proceso tardaban
    17-18 min por pasada y la carga repite la puerta en cada vuelta de cuarentena). Devuelve (corridos, fallos).
    Un proceso que muere sin dejar su JSON es un fallo sin libros: la carga lo trata como error de código. Con
    `aplazados` (una lista) corren con la guardia de páginas y ahí quedan los que las necesitan."""
    root = root or ROOT
    modo = '--grupo' if aplazados is None else '--grupo-sin-paginas'

    # el hijo ve los mismos módulos que este proceso (rutas añadidas en ejecución incluidas): un contrato que aquí
    # carga no puede fallar allí por no encontrarse
    env = entorno_de_prueba(PYTHONPATH=os.pathsep.join(p for p in sys.path if p and Path(p).exists()))

    def one(group):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'grupo.json'
            cmd = [sys.executable, str(root / 'scripts' / 'check-reading-data.py'), modo, str(out), *group]
            try:
                done = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding='utf-8',
                                      errors='replace', timeout=GRUPO_LIMITE,
                                      env=env)
            except subprocess.TimeoutExpired:
                return 0, [{'test': group[0], 'tipo': TIEMPO, 'texto': f'sin terminar en {GRUPO_LIMITE} s'}], ''
            if not out.is_file():
                return 0, [{'test': group[0], 'tipo': FALLO, 'texto': (done.stdout + done.stderr)[-3000:]}], ''
            data = json.loads(out.read_text(encoding='utf-8'))
            if done.returncode and not data['fallos']:  # p. ej. un expectedFailure que pasa: no es «verde»
                data['fallos'] = [{'test': group[0], 'tipo': FALLO, 'texto': f'salida {done.returncode} sin fallos listados: '
                                                              + done.stderr[-2000:]}]
            if aplazados is not None:
                aplazados.extend(data['aplazados'])
            return data['corridos'], data['fallos'], (done.stderr if data['fallos'] else '')
    corridos, todos = 0, []
    workers = workers or procesos(max(2, os.cpu_count() or 2))
    with ThreadPoolExecutor(workers) as pool:
        def medido(group):
            return cronometrada(lambda _: one(group))(group[0].split('.')[0])
        for run, found, log in pool.map(medido, grupos(names)):
            corridos += run
            todos += found
            if log:
                eco(log[-6000:])
    return corridos, todos


def solo_scripts(names):
    """¿Son todos módulos en script (aserciones al importar, sin TestCase)? Ya pasaron al cargarlos sin error; cero
    tests corridos es lo normal en ellos (28/11: test_reading_itemlist_detail_title_parity es así)."""
    def script(name):
        mod = sys.modules.get(name)
        return mod is not None and not any(isinstance(v, type) and issubclass(v, unittest.TestCase)
                                           for v in vars(mod).values())
    return all(script(n) for n in names)


def load(names):
    """(suite, [{test, texto}] de los que no cargan). Uno por uno: 28/11 la carga 46117573426 murió sin escribir
    sus fallos porque un contrato importaba un script que hacía sys.exit(1) al importarse; ni ese contrato apartó
    sus libros ni los demás pudieron apartar los suyos. Un contrato que no carga es un fallo más, no el final."""
    suite, broken = unittest.TestSuite(), []
    for name in names:
        try:
            suite.addTests(unittest.defaultTestLoader.loadTestsFromName(name))
        except (Exception, SystemExit) as exc:  # SystemExit no es Exception; Ctrl+C sí debe parar
            # una aserción al importar un módulo en script es su contrato (FALLO); un sys.exit o un import roto, no
            broken.append({'test': name, 'tipo': NO_CARGO if isinstance(exc, (SystemExit, *NO_CARGA)) else FALLO,
                           'texto': f'no carga: {type(exc).__name__}: {exc}'[:1500]})
    return suite, broken


def run_group(out, names, sin_paginas=False):
    """Modo hijo: corre `names` en este proceso y deja {corridos, fallos, aplazados} en `out`."""
    guardia, al_cargar = None, []
    if sin_paginas:
        guardia = guardia_paginas.instalar(ROOT)
        # Uno que se corta al importarse (o que ya leyó páginas al hacerlo) se aplaza entero, sin contarlo como fallo.
        cargan = []
        for name in names:
            load([name])
            (al_cargar if guardia.recoger() else cargan).append(name)
        names = cargan
    suite, broken = load(names)
    clase = type('ResultadoGuardado', (Resultado,), {'guardia': guardia})
    result = unittest.TextTestRunner(verbosity=1, resultclass=clase).run(suite)
    if guardia:
        aplazar_huecos(result, guardia)
    result.aplazados += al_cargar
    found = broken + fallos(result)
    if names and not result.testsRun and not found and not result.aplazados and not solo_scripts(names):  # una selección que no corre nada no es «pasa» (la bisección
        found = [{'test': names[0], 'tipo': FALLO, 'texto': f'ningún test corrido para {", ".join(names)[:300]}'}]  # la tomaría por arreglo)
    Path(out).write_text(json.dumps({'corridos': result.testsRun, 'fallos': found, 'aplazados': result.aplazados},
                                    ensure_ascii=False), encoding='utf-8')
    if guardia:
        return 1 if found else 0
    return 0 if result.wasSuccessful() and not found else 1


def elegidos(argv):
    """`--solo a,b` limita la pasada a esos contratos (ids de unittest o tests/test-x.py): la carga, tras apartar
    libros, solo repite lo que falló antes de la pasada completa final. Devuelve (unittest, scripts de tests/,
    comprobadores del artefacto); None en scripts = todos los que lean el catálogo."""
    if '--amplia' in argv:
        return amplia(), [], comprobaciones_del_artefacto()
    if '--con-paginas' in argv:  # tras construir, si lo demás ya pasó con este mismo catálogo
        names = json.loads(Path(argv[argv.index('--con-paginas') + 1]).read_text(encoding='utf-8'))
    elif '--solo' in argv:
        names = [n for n in argv[argv.index('--solo') + 1].split(',') if n]
    else:
        return contracts(), None, []
    return ([n for n in names if not n.startswith(('tests/', ARTEFACTO_PREFIJO))],
            [n[len('tests/'):] for n in names if n.startswith('tests/')],
            [n for n in names if n.startswith(ARTEFACTO_PREFIJO)])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sys.path.insert(0, str(ROOT / 'tests'))
    if argv[:1] in (['--grupo'], ['--grupo-sin-paginas']):
        return run_group(argv[1], argv[2:], sin_paginas=argv[0] == '--grupo-sin-paginas')
    aplazados = [] if '--sin-paginas' in argv else None  # antes de construir: lo que necesite páginas se aplaza
    units, scripts_solo, artefacto = elegidos(argv)
    # Cada página se trocea una vez para todos los contratos (scripts/html_eventos.py), como en run-python-contracts.sh.
    # 27/12: aquí faltaba y la pasada de main se fue a 45 min, con dos contratos sin acabar en 900 s.
    if os.environ.get('RUNNER_TEMP'):
        os.environ.setdefault('HTML_EVENTOS_DIR', str(Path(os.environ['RUNNER_TEMP']) / 'html-eventos'))
    start = time.monotonic()
    corridos, unit_fallos = run_units(units, aplazados=aplazados) if units else (0, [])
    for f in unit_fallos:
        eco(f"FALLA {f['test']}:\n{f['texto'][-1500:]}")
    print(f'datos del catálogo: {corridos} contratos en {time.monotonic() - start:.0f}s' + mas_lentas())
    start = time.monotonic()
    scripts = run_scripts(names=scripts_solo, aplazados=aplazados) if scripts_solo is None or scripts_solo else []
    for f in scripts:
        # Un script que no termina a tiempo no es un fallo determinista: sin «FALLA» la puerta sí lo reintenta.
        marca = 'TIEMPO' if f.get('tipo') == TIEMPO else 'FALLA'
        eco(f"{marca} {f['test']}:\n{f['texto']}")
    print(f'datos del catálogo: {len(scripts_solo if scripts_solo is not None else script_contracts())} contratos en script en {time.monotonic() - start:.0f}s' + mas_lentas())
    start = time.monotonic()
    comprobados = run_artefacto(artefacto) if artefacto else []
    for f in comprobados:
        eco(f"{'TIEMPO' if f.get('tipo') == TIEMPO else 'FALLA'} {f['test']}:\n{f['texto'][-3000:]}")
    if artefacto:
        print(f'artefacto: {len(artefacto)} comprobaciones en {time.monotonic() - start:.0f}s' + mas_lentas())
    todos = unit_fallos + scripts + comprobados
    if aplazados is not None:
        print(f'aplazados hasta tener las páginas: {len(aplazados)}')
        if '--aplazados' in argv:
            Path(argv[argv.index('--aplazados') + 1]).write_text(json.dumps(sorted(set(aplazados)), indent=1), encoding='utf-8')
    if '--fallos' in argv:
        path = Path(argv[argv.index('--fallos') + 1])
        path.write_text(json.dumps(todos, ensure_ascii=False, indent=1), encoding='utf-8')
    return 0 if not todos else 1

if __name__ == '__main__':
    raise SystemExit(main())
