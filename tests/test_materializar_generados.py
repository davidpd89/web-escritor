import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import materializar_generados as mat  # noqa: E402

# Builders de la cadena que escriben en la raíz sin --out/--output: sus rutas también van en la caché de generados.
SALIDAS_SIN_FLAG = {'build-atlas-pages.py': ('atlas-literario', 'data/atlas-routes-manifest.json')}


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class UnaSolaCadena(unittest.TestCase):
    def test_los_llamadores_usan_el_modulo(self):
        for file in ('rebase-regenerando.py', 'merge-main.py', 'refresh-reading-catalogue.py'):
            texto = (ROOT / 'scripts' / file).read_text(encoding='utf-8')
            self.assertIn('materializar.construir(ROOT', texto, file)
            self.assertNotIn("('build-pagefind-index.py',)", texto, f'{file} vuelve a copiar la cadena')

    def test_las_paginas_del_atlas_se_regeneran_en_un_conflicto(self):
        """25/12, #3055: un conflicto en el hub del Atlas abortaba regenerar-pr aunque build-atlas-pages lo rehace."""
        self.assertTrue(mat.regenerable('atlas-literario/index.html'))
        self.assertTrue(mat.regenerable('atlas-literario/madrid/index.html'))
        self.assertFalse(mat.generado('atlas-literario/index.html'))   # versionadas: no se ignoran
        self.assertFalse(mat.regenerable('data/atlas/catalogue.json'))  # sus datos sí son un conflicto real
        rebase = (ROOT / 'scripts' / 'rebase-regenerando.py').read_text(encoding='utf-8')
        self.assertIn("('build-atlas-pages.py'", rebase, 'regenerable sin builder que las rehaga tras el rebase')

    def test_la_carga_no_avisa_de_lo_que_rehace_cada_montaje(self):
        """#3362: el atlas y las convocatorias salían en cada carga como «sin permiso para publicarse»."""
        for pagina in ('atlas-literario/index.html', 'atlas-literario/paris/index.html', *mat.DEL_DIA):
            self.assertTrue(mat.rehecho(pagina), pagina)
        for perdida in ('data/atlas/catalogue.json', 'data/radar-opportunities.json', 'scripts/nuevo.py'):
            self.assertFalse(mat.rehecho(perdida), perdida)
        # Un conflicto en las convocatorias sigue siendo un conflicto: el rebase no las rehace.
        self.assertFalse(mat.regenerable('convocatorias-escritores/index.html'))
        versionado = subprocess.run(['git', 'ls-files', 'convocatorias-escritores'], cwd=ROOT, capture_output=True,
                                    text=True, check=True).stdout.split()
        self.assertEqual(set(versionado), set(mat.DEL_DIA), 'fichero de convocatorias sin declarar en DEL_DIA')

    def test_el_codigo_de_recomendaciones_no_es_generado(self):
        self.assertFalse(mat.generado('recomendaciones/reading-catalogue.js'))
        self.assertTrue(mat.generado('recomendaciones/libro/x/index.html'))
        # El registro y el mapa los reescribe un builder pero llevan contenido a mano: siguen en git y solo se
        # resuelven solos en un conflicto (regenerable), no se ignoran.
        self.assertFalse(mat.generado('data/content-registry.json'))
        self.assertTrue(mat.regenerable('data/content-registry.json'))
        for pagina in mat.A_MANO:
            self.assertFalse(mat.generado(pagina), pagina)
        # Todo lo versionado en carpetas generadas sale de un builder: ninguno queda fuera de la regeneración.
        versionado = subprocess.run(['git', 'ls-files', 'recomendaciones', 'editoriales', 'mapa-del-sitio', 'pagefind'],
                                    cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
        # Tras el corte (ADR 0002) lo generado no está en git: lo que queda en esas carpetas es código o a mano.
        self.assertEqual([p for p in versionado if mat.generado(p)], [])
        self.assertIs(_load('rr', 'rebase-regenerando.py').generado, mat.regenerable)

    def test_gitignore_cubre_lo_generado_y_no_lo_escrito_a_mano(self):
        import subprocess
        muestras = ['recomendaciones/libros/x/index.html', 'recomendaciones/index.html', 'editoriales/x/index.html',
                    'editoriales-sitemap.xml', 'sitemap-libros-a.xml', 'assets/page-order.generated.js',
                    'recomendaciones/ofertas.json', 'recomendaciones/feed.xml', 'pagefind/pagefind.js']
        for m in muestras:
            self.assertTrue(mat.generado(m), m)
        r = subprocess.run(['git', 'check-ignore', '--no-index', *muestras, *mat.A_MANO], cwd=ROOT,
                           capture_output=True, text=True)
        self.assertEqual(sorted(r.stdout.split()), sorted(muestras))
        self.assertFalse(mat.versionado(ROOT))

    def test_los_indexadores_van_despues_de_crear_rutas(self):
        nombres = [b[0] for b in mat.BUILDERS]
        for indexa in ('build-site-shell.py', 'build-pagefind-index.py'):
            self.assertGreater(nombres.index(indexa), nombres.index('build-page-order.py'))


ACCION = './.github/actions/materializar'


class AccionMaterializar(unittest.TestCase):
    def test_la_accion_usa_la_cadena_unica(self):
        texto = (ROOT / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        self.assertIn('scripts/materializar_generados.py --asegurar', texto)
        self.assertIn('actions/cache/restore', texto)
        self.assertIn("steps.build.outputs.construido == 'true'", texto)

    def test_no_restaura_si_lo_generado_viene_en_el_checkout(self):
        """CI-017: el restore depende del estado de git, que sale del mismo testigo que asegurar()."""
        texto = (ROOT / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        self.assertLess(texto.index('materializar_generados.py --versionado'), texto.index('actions/cache/restore'))
        self.assertIn("if: steps.estado.outputs.versionado != 'true'", texto.split('- id: restore')[1].split('- id:')[0])

    def test_versionado_sigue_al_indice_no_al_disco(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            subprocess.run(['git', 'init', '-q'], cwd=repo, check=True)
            testigo = repo / mat.TESTIGO
            testigo.parent.mkdir(parents=True)
            testigo.write_text('x', encoding='utf-8')
            self.assertFalse(mat.versionado(repo))           # solo en disco
            subprocess.run(['git', 'add', mat.TESTIGO], cwd=repo, check=True)
            self.assertTrue(mat.versionado(repo))            # versionado
            subprocess.run(['git', 'rm', '-q', '--cached', mat.TESTIGO], cwd=repo, check=True)
            self.assertFalse(mat.versionado(repo))           # tras el corte, aunque siga en disco
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(subprocess.CalledProcessError):
                mat.versionado(Path(d))                      # git no responde: falla, no adivina

    def test_todo_workflow_que_lee_lo_generado_materializa_antes(self):
        """Paso 2/4: sirve el árbol (http.server) o construye la distribución (build-public-dist) → la acción va
        antes, en el mismo job. Un workflow nuevo sin ella falla aquí; `python scripts/adoptar_materializar.py` la pone."""
        import importlib.util
        spec = importlib.util.spec_from_file_location('adoptar', ROOT / 'scripts/adoptar_materializar.py')
        adoptar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adoptar)
        self.assertEqual(adoptar.pendientes(ROOT), [])
        flujo = (ROOT / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8')
        comun = './.github/actions/construir-como-despliegue'
        self.assertLess(flujo.index(comun), flujo.index('build-public-dist.py --out .preview-dist'))
        self.assertIn(ACCION, (ROOT / comun[2:] / 'action.yml').read_text(encoding='utf-8'))
        self.assertIn('materializar_generados.py --asegurar', flujo.split('git worktree add')[1].split('build-public-dist')[0])

    def test_asegurar_construye_solo_si_cambia_la_huella(self):
        """Sin construir de verdad (la cadena son minutos): versionado no hace nada; la huella decide el resto."""
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            construidos = []
            with mock.patch.object(mat, 'construir', lambda r, *a, **k: construidos.append(r)), \
                    mock.patch.object(mat, 'huella', lambda r=None: 'h1'):
                with mock.patch.object(mat, 'versionado', lambda r=None: True):
                    self.assertFalse(mat.asegurar(root))      # antes del corte: el checkout ya lo trae
                with mock.patch.object(mat, 'versionado', lambda r=None: False):
                    self.assertTrue(mat.asegurar(root))       # tras el corte, sin marca: construye
                    (root / mat.TESTIGO).parent.mkdir(parents=True, exist_ok=True)
                    (root / mat.TESTIGO).write_text('x', encoding='utf-8')
                    self.assertFalse(mat.asegurar(root))      # misma huella: no repite
                    with mock.patch.object(mat, 'huella', lambda r=None: 'h2'):
                        self.assertTrue(mat.asegurar(root))   # cambió una fuente o el día de Madrid
            self.assertEqual(len(construidos), 2)

    def test_la_huella_cambia_con_el_dia_de_madrid(self):
        import os
        from unittest import mock
        # Con un repositorio de un fichero: sobre el real leía dos veces las 68.000 fuentes (12 min en el pre-push, 31/12).
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            (root / 'index.html').write_text('<p>uno</p>', encoding='utf-8')
            subprocess.run(['git', 'add', 'index.html'], cwd=root, check=True)
            with mock.patch.dict(os.environ, {'CATALOGO_HOY': '2026-12-07'}):
                a, otra_vez = mat.huella(root), mat.huella(root)
            with mock.patch.dict(os.environ, {'CATALOGO_HOY': '2026-12-08'}):
                b = mat.huella(root)
        self.assertEqual(a, otra_vez)
        self.assertNotEqual(a, b)

    def test_adoptar_inserta_antes_del_primer_lector_y_hereda_la_condicion(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('adoptar', ROOT / 'scripts/adoptar_materializar.py')
        adoptar = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adoptar)
        flujo = """on: push
jobs:
  qa:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - uses: actions/setup-python@v6
      - name: Servir
        if: steps.sel.outputs.run == 'true'
        run: python -m http.server 4173 &
  otro:
    runs-on: ubuntu-latest
    steps:
      - run: echo hola
"""
        nuevo = adoptar.adoptar(flujo)
        self.assertEqual(adoptar.adoptar(nuevo), nuevo)
        qa = nuevo.split('  otro:')[0]
        self.assertLess(qa.index('setup-python'), qa.index(ACCION))
        self.assertLess(qa.index(ACCION), qa.index('http.server'))
        self.assertIn("        if: steps.sel.outputs.run == 'true'\n        uses: " + ACCION, qa)
        self.assertNotIn(ACCION, nuevo.split('  otro:')[1])

    def test_la_clave_de_cache_es_la_huella_y_viaja_la_marca(self):
        """07/12: hashFiles('**/*.html', ...) dio tres claves para un mismo SHA (dependía del árbol: node_modules, pasos
        previos) y cada job reconstruía. La clave es la huella de git (día + FUENTES versionadas), igual en todo job,
        y la marca .local/ va en la caché para que un asegurar() posterior (arbol_publicado) no reconstruya."""
        texto = (ROOT / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        self.assertIn('key: generados-v4-${{ steps.huella.outputs.huella }}', texto)
        self.assertIn('python3 scripts/materializar_generados.py --huella', texto)
        # restore, restore2 (tras esperar al productor, ADR 0003 fase 1c) y save
        for marca in (mat.HUELLA, mat.HUELLA_DESPUES):
            self.assertEqual(texto.count('          ' + marca.as_posix() + chr(10)), 3)
        self.assertNotIn("hashFiles('data/**'", texto)

    def test_la_cache_lleva_las_carpetas_de_salida_de_la_cadena(self):
        """19/12: el radar escribe en convocatorias-escritores/ y depende del día; la caché no la llevaba y tras
        medianoche cada job restauraba el pagefind de hoy junto al HTML del commit (pagefind/ is stale en toda PR).
        Toda carpeta --out/--output de la cadena (salvo la raíz) va en las tres listas de rutas, y las tres son iguales."""
        import re
        texto = (ROOT / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        listas = [b for b in re.findall(r'path: \|\n((?:          \S.*\n)+)', texto) if 'pagefind' in b and 'recomendaciones' in b]
        self.assertEqual(len(listas), 3)
        self.assertEqual(len(set(listas)), 1, 'restore, restore2 y save deben guardar lo mismo')
        rutas = {linea.strip() for linea in listas[0].splitlines()}
        for builder in mat.BUILDERS:
            for flag in ('--out', '--output'):
                if flag in builder:
                    salida = builder[builder.index(flag) + 1]
                    if salida != '.':
                        self.assertIn(salida, rutas, f'{builder[0]} escribe en {salida}/ y la caché no lo lleva')
        # 28/12 (run 52325056899): build-atlas-pages escribe en la raíz sin --out; con acierto de caché quedaba el
        # atlas-literario/ del commit (París enlazaba un libro autopublicado) junto al pagefind de la regenerada.
        nombres = {b[0] for b in mat.BUILDERS}
        for builder, salidas in SALIDAS_SIN_FLAG.items():
            self.assertIn(builder, nombres, f'{builder} ya no está en la cadena: quítalo de SALIDAS_SIN_FLAG')
            for salida in salidas:
                self.assertIn(salida, rutas, f'{builder} escribe {salida} y la caché no lo lleva')

    def test_salidas_sin_flag_son_las_que_escribe_el_atlas(self):
        """Si build-atlas-pages empieza a escribir otra ruta, SALIDAS_SIN_FLAG (y la caché) la deben llevar."""
        import re
        texto = (ROOT / 'scripts/build-atlas-pages.py').read_text(encoding='utf-8')
        escritas = set(re.findall(r'outputs\[f?"(?!data/)([^"/{]+)/', texto)) | set(re.findall(r'outputs\["(data/[^"]+)"\]', texto))
        cubiertas = set(SALIDAS_SIN_FLAG['build-atlas-pages.py']) | {'mapa-del-sitio'}
        self.assertTrue(escritas, 'no se encontraron salidas en build-atlas-pages.py')
        self.assertLessEqual(escritas, cubiertas)

    def test_fuentes_son_el_cierre_de_imports_de_los_builders(self):
        import ast
        import fnmatch
        import re
        locales = {p.name: p for p in (ROOT / 'scripts').glob('*.py')}
        dinamicas = {'spec_from_file_location', 'run_path', 'import_module', 'SourceFileLoader'}

        def deps(path):
            out = set()
            for n in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(n, ast.Import):
                    out |= {a.name.split('.')[0] + '.py' for a in n.names}
                elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                    out.add(n.module.split('.')[0] + '.py')
                elif isinstance(n, ast.Call) and getattr(n.func, 'attr', getattr(n.func, 'id', '')) in dinamicas:
                    for c in ast.walk(n):  # cargas por ruta: 'build-x.py', 'modulo', ROOT / 'scripts' / 'x.py'
                        if isinstance(c, ast.Constant) and isinstance(c.value, str):
                            out |= set(re.findall(r'([A-Za-z0-9_\-]+\.py)', c.value)) | {c.value + '.py'}
            return {d for d in out if d in locales}

        cierre, pendientes = set(), [b[0] for b in mat.BUILDERS] + ['materializar_generados.py']
        while pendientes:
            m = pendientes.pop()
            if m not in cierre:
                cierre.add(m)
                pendientes += deps(locales[m]) - cierre
        cubre = lambda nombre: any(fnmatch.fnmatch('scripts/' + nombre, f) for f in mat.FUENTES)
        self.assertEqual(sorted(m for m in cierre if not cubre(m)), [], 'un builder importa algo fuera de FUENTES')
        # build-*.py va entero a propósito (todo builder es entrada); el resto debe ser cierre exacto.
        sobran = sorted(n for n in locales if cubre(n) and n not in cierre and not n.startswith('build-'))
        self.assertEqual(sobran, [], 'FUENTES cubre scripts que ningún builder carga (falsos StaleMerge)')
        self.assertFalse(cubre('reading-texts.py'))  # radar run 46933948762: StaleMerge falso tras 75 min


    def test_pagefind_fuera_de_git_con_cache_propia(self):
        """pagefind/ no se versiona: la acción lo construye con `pagefind: 'true'` y su clave sigue al HTML."""
        import re
        self.assertIn('/pagefind/', (ROOT / '.gitignore').read_text(encoding='utf-8').splitlines())
        texto = (ROOT / '.github/actions/materializar/action.yml').read_text(encoding='utf-8')
        self.assertIn("default: 'false'", texto.split('outputs:')[0])
        self.assertRegex(texto, r"key: pagefind-v\d+-\$\{\{ hashFiles\('\*\*/\*\.html'")
        self.assertIn('python3 scripts/build-pagefind-index.py', texto)
        # Todo job que exige pagefind-ui.js (--check-contents) o lee pagefind/ en los contratos lo materializa antes.
        lectores = {'required-merge-gate.yml': 'Run Python contracts',
                    'assistant-hardening-qa.yml': 'run: python3 tests/test-build-pagefind-index.py'}
        # Clase, no lista: todo workflow que ejecuta --check-contents (salvo el deploy, que construye como producción).
        for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
            if f.name != 'deploy-pages.yml' and re.search(r'build-public-dist\.py[^\n]*--check-contents',
                                                          f.read_text(encoding='utf-8')):
                lectores.setdefault(f.name, '--check-contents')
        # El contrato del artefacto es un job de la puerta (06/12): su propio materializar va antes de su --check-contents.
        self.assertFalse((ROOT / '.github/workflows/public-artifact-contract.yml').exists())
        puerta = (ROOT / '.github/workflows/required-merge-gate.yml').read_text(encoding='utf-8')
        job = re.search(r'^  public-artifact-contract:\n((?:    .*\n|\s*\n)*)', puerta, re.M)
        self.assertIsNotNone(job)
        self.assertLess(job.group(1).index('uses: ./.github/actions/materializar'), job.group(1).index('--check-contents'))
        for wf, lector in lectores.items():
            y = (ROOT / '.github/workflows' / wf).read_text(encoding='utf-8')
            m = re.search(r"uses: \./\.github/actions/materializar\n\s+with:\n(?:\s+#[^\n]*\n)*\s+pagefind:([^\n]+)", y)
            self.assertIsNotNone(m, wf)
            self.assertNotEqual(m.group(1).strip("'"), 'false', wf)
            self.assertLess(m.start(), y.index(lector), wf)
        radar = (ROOT / '.github/workflows/radar-clock-refresh.yml').read_text(encoding='utf-8')
        self.assertNotIn('build-pagefind-index', radar)

    def test_job_que_ejecuta_lectores_de_pagefind_lo_materializa(self):
        """05/12: production-focus-contract materializaba sin pagefind y su prueba recibía 404 en pagefind.js.

        Clase: todo job que materializa y ejecuta un script (node/python) que lee /pagefind/ pide `pagefind`.
        """
        import re
        sin_pagefind = []
        for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
            for job in re.split(r'\n  (?=[A-Za-z0-9_-]+:\n)', f.read_text(encoding='utf-8'))[1:]:
                if 'actions/materializar' not in job:
                    continue
                m = re.search(r"uses: \./\.github/actions/materializar\n\s+with:\n(?:\s+#[^\n]*\n)*\s+pagefind:([^\n]+)", job)
                if m and m.group(1).strip().strip("'") != 'false':
                    continue
                for script in re.findall(r"\b(?:node|python3?)\s+((?:qa|tests|scripts)/[\w./-]+\.(?:mjs|js|py))", job):
                    path = ROOT / script
                    if script == 'tests/test-radar-publication.py':
                        continue  # solo busca el texto «pagefind/» en un workflow; no lee el índice
                    if path.is_file() and re.search(r'pagefind(?:\\?/|\.js)', path.read_text(encoding='utf-8', errors='replace')):
                        sin_pagefind.append(f"{f.name}:{job.split(':')[0]} -> {script}")
        self.assertEqual(sin_pagefind, [])

    def test_lector_de_generados_va_despues_de_materializar(self):
        """07/12, corte: Professional resources QA leía editoriales-data.json y explore-territories el sitemap antes de
        materializar (o sin hacerlo). Clase: un paso que ejecuta un script que lee del disco el sitemap o las editoriales
        generadas va, en su job, detrás de la acción materializar. Fuera: los que construyen lo que leen (build-*), los
        que materializan solos (arbol_publicado) y los que leen producción por HTTP."""
        import re
        lee = re.compile(r'sitemap_urls|SITEMAP_PATH|editoriales/editoriales-data\.json')
        por_http = {'tests/test-staging-smoke.mjs', 'scripts/gsc_sitemaps.py', 'scripts/gsc_rendimiento.py'}
        fuera = []
        for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
            for job in re.split(r'\n  (?=[A-Za-z0-9_-]+:\n)', f.read_text(encoding='utf-8'))[1:]:
                mats = [i for i in (job.find('uses: ./.github/actions/materializar'),
                                    job.find('uses: ./.github/actions/construir-como-despliegue')) if i >= 0]
                mat = min(mats) if mats else -1
                for m in re.finditer(r"\b(?:node|python3?)\s+((?:qa|tests|scripts)/[\w./-]+\.(?:mjs|js|py))", job):
                    script = m.group(1)
                    path = ROOT / script
                    if script in por_http or Path(script).name.startswith('build-') or not path.is_file():
                        continue
                    texto = path.read_text(encoding='utf-8', errors='replace')
                    if 'arbol_publicado' in texto or 'editorials_root' in texto or not lee.search(texto):
                        continue
                    if mat < 0 or mat > m.start():
                        fuera.append(f"{f.name}:{job.split(':')[0]} -> {script}")
        self.assertEqual(sorted(set(fuera)), [])

    def test_check_de_constructor_de_generados_va_despues_de_materializar(self):
        """07/12, corte: Ferias corría build-sitemap.py --check sin materializar y la carcasa build-site-shell --check.
        Clase: el --check de un constructor de la cadena compara con su salida en disco, que tras el corte no viene en
        el checkout: va detrás de materializar en su job (o no va)."""
        import re
        # build-radar-opportunities.py --check solo valida los datos (no lee la salida en disco): puede ir antes.
        constructores = sorted({paso[0] for paso in (*mat.CREAN_RUTAS, *mat.INDEXAN)} - {'build-radar-opportunities.py'})
        pat = re.compile(r"scripts/(" + '|'.join(map(re.escape, constructores)) + r")[^\n]*--check")
        fuera = []
        for f in sorted((ROOT / '.github/workflows').glob('*.yml')):
            for job in re.split(r'\n  (?=[A-Za-z0-9_-]+:\n)', f.read_text(encoding='utf-8'))[1:]:
                mats = [i for i in (job.find('uses: ./.github/actions/materializar'),
                                    job.find('uses: ./.github/actions/construir-como-despliegue')) if i >= 0]
                mat_i = min(mats) if mats else -1
                fuera += [f"{f.name}:{job.split(':')[0]} -> {m.group(1)}" for m in pat.finditer(job)
                          if mat_i < 0 or mat_i > m.start()]
        self.assertEqual(sorted(set(fuera)), [])


class DependenciasDeLaCadena(unittest.TestCase):
    def test_sin_binario_de_pagefind_la_cadena_hace_npm_ci(self):
        """07/12, corte: check-links y check-asset-versions materializan vía arbol_publicado sin npm ci y Pagefind
        caía con «npx canceled due to missing packages». Clase: la cadena instala lo que necesita (como Pillow)."""
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'package-lock.json').write_text('{}', encoding='utf-8')
            with mock.patch.object(mat.subprocess, 'run') as run:
                mat.asegurar_dependencias(root)
            npm = [c for c in run.call_args_list if 'ci' in c.args[0] and c.args[0][0].startswith('npm')]
            self.assertEqual(len(npm), 1)
            self.assertIn('--ignore-scripts', npm[0].args[0])

    def test_con_binario_no_reinstala(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'package-lock.json').write_text('{}', encoding='utf-8')
            b = root / 'node_modules' / '.bin'
            b.mkdir(parents=True)
            (b / ('pagefind.cmd' if mat.os.name == 'nt' else 'pagefind')).write_text('', encoding='utf-8')
            with mock.patch.object(mat.subprocess, 'run') as run:
                mat.asegurar_dependencias(root)
            self.assertFalse([c for c in run.call_args_list if c.args[0][0].startswith('npm')])


class AsegurarAntesDeLaSuite(unittest.TestCase):
    """Paso 3: la suite lee lo generado del árbol; tras el corte se materializa una vez, no test a test."""

    def _repo(self, d, versionar_generado):
        root = Path(d)
        git = lambda *a: subprocess.run(['git', *a], cwd=root, check=True, capture_output=True)
        git('init', '-q')
        (root / 'data').mkdir()
        (root / 'data/reading-books.json').write_text('[]', encoding='utf-8')
        (root / 'assets').mkdir()
        if versionar_generado:
            (root / mat.TESTIGO).write_text('//', encoding='utf-8')
        git('add', '.')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'x')
        return root, git

    def _asegurar(self, root, construidas):
        from unittest import mock
        def construir(r, antes_de_indexar=None):
            construidas.append(r)
            (r / mat.TESTIGO).write_text('//', encoding='utf-8')
        with mock.patch.object(mat, 'construir', construir):
            return mat.asegurar(root)

    def test_versionado_no_construye(self):
        with tempfile.TemporaryDirectory() as d:
            root, _ = self._repo(d, versionar_generado=True)
            construidas = []
            self.assertFalse(self._asegurar(root, construidas))
            self.assertEqual(construidas, [])

    def test_tras_el_corte_construye_solo_si_cambian_las_fuentes(self):
        with tempfile.TemporaryDirectory() as d:
            root, git = self._repo(d, versionar_generado=False)
            construidas = []
            self.assertTrue(self._asegurar(root, construidas))
            self.assertFalse(self._asegurar(root, construidas))     # mismas fuentes: nada
            (root / 'data/reading-books.json').write_text('[{}]', encoding='utf-8')
            self.assertTrue(self._asegurar(root, construidas))      # cambió un dato (aún sin commitear)
            (root / mat.TESTIGO).unlink()
            self.assertTrue(self._asegurar(root, construidas))      # falta lo generado: se rehace
            self.assertEqual(len(construidas), 3)

    def test_una_fuente_que_reescribe_la_cadena_no_obliga_a_construir_dos_veces(self):
        """31/12: la cadena pone el día en convocatorias-escritores/index.html (versionado y fuente). El despliegue
        restauraba la caché de main y, con ese fichero ya cambiado, lo volvía a construir todo."""
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root, git = self._repo(d, versionar_generado=False)
            pagina = root / mat.DEL_DIA[0]
            pagina.parent.mkdir()
            pagina.write_text('ayer', encoding='utf-8')
            git('add', '.')
            construidas = []
            def construir(r):
                construidas.append(r)
                (r / mat.TESTIGO).write_text('//', encoding='utf-8')
                pagina.write_text('hoy', encoding='utf-8')
            with mock.patch.object(mat, 'construir', construir):
                clave = mat.huella(root)
                self.assertTrue(mat.asegurar(root))
                self.assertEqual((root / mat.HUELLA).read_text(encoding='utf-8'), clave)  # la clave de la caché no cambia
                self.assertFalse(mat.asegurar(root))      # el árbol restaurado es el resultado: nada que hacer
                pagina.write_text('editada a mano', encoding='utf-8')
                self.assertTrue(mat.asegurar(root))       # una edición sí se construye
            self.assertEqual(len(construidas), 2)


class RutasNuevas(unittest.TestCase):
    def test_una_ficha_nueva_la_ve_ls_files_antes_de_indexar(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            git = lambda *a: subprocess.run(['git', *a], cwd=root, check=True, capture_output=True, text=True).stdout
            git('init', '-q')
            (root / 'recomendaciones' / 'libro' / 'nuevo').mkdir(parents=True)
            (root / 'recomendaciones' / 'libro' / 'nuevo' / 'index.html').write_text('<p>x</p>', encoding='utf-8')
            (root / 'recomendaciones' / 'borrador.txt').write_text('x', encoding='utf-8')
            self.assertEqual(git('ls-files', '*.html'), '')
            nuevas = mat.registrar_rutas_nuevas(root)
            self.assertEqual(nuevas, ['recomendaciones/libro/nuevo/index.html'])
            self.assertEqual(git('ls-files', '*.html').split(), nuevas)
            # Solo intención: el contenido no entra en el índice hasta el `git add` del llamador.
            self.assertEqual(git('diff', '--cached', '--name-only'), '')

    def test_una_ficha_con_tilde_tambien_se_registra(self):
        """#1312: sin -z git entrecomillaba «niño.html» y la ruta no acababa en .html."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            (root / 'recomendaciones').mkdir()
            (root / 'recomendaciones' / 'niño.html').write_text('<p>x</p>', encoding='utf-8')
            self.assertEqual(mat.registrar_rutas_nuevas(root), ['recomendaciones/niño.html'])

    def test_la_huella_cambia_con_el_html_de_autor(self):
        """#1312: Pagefind indexa el HTML de autor; si no entra en la huella, asegurar() no reconstruye."""
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            (root / 'index.html').write_text('<p>uno</p>', encoding='utf-8')
            subprocess.run(['git', 'add', 'index.html'], cwd=root, check=True)
            antes = mat.huella(root)
            (root / 'index.html').write_text('<p>dos</p>', encoding='utf-8')
            self.assertNotEqual(mat.huella(root), antes)


class FalloDeUnBuilder(unittest.TestCase):
    """17/12: refresh.log guarda la cola de stderr (400 caracteres); con el traceback de este script al final, el error
    del builder quedaba fuera y el fallo diario de build-reading-catalogue.py llevaba días sin causa visible."""

    def test_la_cola_de_stderr_nombra_el_builder_y_conserva_su_error(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / 'scripts').mkdir()
            (root / 'scripts' / 'build-x.py').write_text(
                'import sys\nprint("CAUSA_REAL_DEL_BUILDER", file=sys.stderr)\nsys.exit(3)\n', encoding='utf-8')
            codigo = ('import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); '
                      'import materializar_generados as m; '
                      'm.main = lambda argv: m._py(Path(sys.argv[2]), "build-x.py"); sys.exit(m.cli([]))')
            r = subprocess.run([sys.executable, '-c', codigo, str(ROOT / 'scripts'), str(root)],
                               capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(r.returncode, 3)
        self.assertNotIn('Traceback', r.stderr)
        lineas = r.stderr.strip().splitlines()
        self.assertEqual(lineas[0], 'CAUSA_REAL_DEL_BUILDER')
        self.assertEqual(lineas[-1], 'FALLO build-x.py rc=3')

    def test_sin_fallo_devuelve_lo_de_main(self):
        original = mat.main
        try:
            mat.main = lambda argv: 0
            self.assertEqual(mat.cli([]), 0)
        finally:
            mat.main = original


if __name__ == '__main__':
    unittest.main()
