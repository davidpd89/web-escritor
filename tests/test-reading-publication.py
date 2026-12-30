"""Generated-book boundaries, pagination and branch-policy checks; no mutations."""
import importlib.util
import json
import os
from pathlib import Path
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import reading_catalogue_store as catalogue_store  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_publication_test', ROOT / 'scripts/publish-reading-refresh.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

for path in ['data/reading-catalogue.json', 'recomendaciones/libros/obra-9780140328721/index.html',
             'recomendaciones/autores/autora/index.html', 'assets/reading-covers/isbn-9780140328721-320.webp',
             'editoriales/salamandra/index.html', 'pagefind/fragment/es_test.pf_fragment',
             'data/reading-publishers.json', 'recomendaciones/editoriales/debate/index.html',
             'recomendaciones/autores/index.html', 'recomendaciones/entrevistas/index.html', 'recomendaciones/entrevistas/ejemplo/index.html', 'recomendaciones/editoriales/index.html', 'recomendaciones/proximos-lanzamientos.ics', 'recomendaciones/llms.txt',
             'assets/page-order.generated.js', 'recomendaciones/pagina/2/index.html',
             'assets/reading-covers/isbn-9781021169068-v06df4a22.webp', 'assets/reading-covers/isbn-9781021169068-v06df4a22-320.webp']:
    assert m.allowed_path(path), path
# Portada propia de Kindle y audiolibro: el nombre que pone el lector tiene que caber (24/12: la publicación de Amazon de las
# 18 h abortó entera por las 51 primeras).
import reading_amazon_market as market  # noqa: E402
import reading_cover_store as cover_store  # noqa: E402
for general in ('/assets/reading-covers/isbn-9780140328721.webp', '/assets/reading-covers/isbn-9780140328721-v06df4a22.webp'):
    for fmt in market.FORMAT_COVER_FORMATS:
        propia = cover_store.fresh_name(market.format_cover_path({'portada_local': general}, fmt), b'imagen').lstrip('/')
        assert m.allowed_path(propia) and m.allowed_path(propia.replace('.webp', '-320.webp')), propia
# Contrato: todo lo que escribe build-reading-catalogue debe poder publicarlo la ingesta (la paginación de #1161
# no estaba admitida y la ejecución 41981533719 falló al ensamblar la PR).
builder_spec = importlib.util.spec_from_file_location('reading_builder_contract', ROOT / 'scripts/build-reading-catalogue.py')
builder = importlib.util.module_from_spec(builder_spec); builder_spec.loader.exec_module(builder)
# Sobre una muestra con todos los tipos de página (10/12): el catálogo entero costaba 514 s y crecía con él.
sys.path.insert(0, str(ROOT / 'tests'))
from reading_muestra import rutas_del_builder  # noqa: E402
builder_outputs = rutas_del_builder(builder, ROOT, catalogue_store.load(ROOT / 'data/reading-catalogue.json'))
rejected = sorted(p for p in builder_outputs if not m.allowed_path(p))
assert not rejected, 'El publicador rechazaría salidas del builder: ' + ', '.join(rejected)
for path in ['scripts/run.py', '.github/workflows/anything.yml', 'data/editoriales.json',
             'assets/reading-covers/inventada.webp', 'pagefind/../secrets', 'recomendaciones/../../scripts/run.py']:
    assert not m.allowed_path(path), path
with patch.object(m.publication, 'gh') as gh:
    for branch in ['main', 'automation/radar-clock-test', 'someone/reading-catalogue-test']:
        try:
            m.run(branch)
            raise AssertionError('Unexpected publication branch accepted')
        except ValueError:
            pass
    gh.assert_not_called()

for bad in [{'filename': 'scripts/dangerous.py'}, {'filename': 'pagefind/good.js', 'previous_filename': '.github/workflows/secret.yml'}]:
    calls = []
    def gh(*args):
        calls.append(args)
        if args[:2] == ('repo', 'view'):
            return 'owner/repo'
        if args[:2] == ('pr', 'view'):
            return json.dumps({'number': 1, 'headRefOid': 'expected', 'baseRefOid': 'base', 'baseRefName': 'main', 'state': 'OPEN'})
        if args[:3] == ('api', '--paginate', '--slurp'):
            return json.dumps([[{'filename': 'data/reading-catalogue.json'}], [bad]])
        raise AssertionError('No workflows or mutations allowed after rejected paths')
    with patch.object(m.publication, 'gh', gh):
        try:
            m.run('automation/reading-catalogue-test')
            raise AssertionError('Forbidden file on subsequent API page was ignored')
        except ValueError:
            pass
    assert not any(c[:2] == ('workflow', 'run') for c in calls)

# Árbol local de publicación (auditoría de Amazon y textos): un worktree nuevo no trae node_modules y sin él
# Pagefind no corre (07/11). Se enlaza al del checkout principal; repetirlo no hace nada.
import subprocess
import tempfile
with tempfile.TemporaryDirectory() as tmp:
    repo, tree = Path(tmp) / 'repo', Path(tmp) / 'repo/.local/main'
    repo.mkdir()
    quiet = {'cwd': repo, 'check': True, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    subprocess.run(['git', 'init', '-q'], **quiet)
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'x'], **quiet)
    (repo / 'node_modules/pagefind').mkdir(parents=True)
    (repo / 'node_modules/pagefind/package.json').write_text('{}', encoding='utf-8')
    subprocess.run(['git', 'worktree', 'add', '-q', '--detach', str(tree)], **quiet)
    m.link_node_modules(tree)
    m.link_node_modules(tree)
    assert (tree / 'node_modules/pagefind/package.json').exists()
    assert (repo / 'node_modules/pagefind/package.json').exists()
    if os.name == 'nt':
        os.rmdir(tree / 'node_modules')  # quitar la junction sin tocar su destino antes de borrar el temporal
    subprocess.run(['git', 'worktree', 'remove', '--force', str(tree)], **quiet)

# node_modules que existe pero no satisface el lockfile (vacío, a medias o desfasado): sin reinstalarlo antes de
# enlazarlo, `npx --no-install pagefind` caía con «npx canceled due to missing packages ... pagefind@1.6.0» y
# paraba la publicación (07/11, 08/11, 13/11). Se exige todo lo no-opcional del lockfile, en su versión.
LOCK = {'packages': {
    '': {'name': 'web-escritor-ci-tools'},
    'node_modules/pagefind': {'version': '1.6.0', 'dev': True},
    'node_modules/@pagefind/windows-x64': {'version': '1.6.0', 'dev': True, 'optional': True},
}}
def _marker(pagefind_version, with_platform=True):
    pkgs = {'node_modules/pagefind': {'version': pagefind_version}}
    if with_platform:
        pkgs['node_modules/@pagefind/windows-x64'] = {'version': '1.6.0'}
    return {'packages': pkgs}

with tempfile.TemporaryDirectory() as tmp:
    checkout = Path(tmp)
    lock = checkout / 'package-lock.json'
    lock.write_text(json.dumps(LOCK), encoding='utf-8')
    nm = checkout / 'node_modules'
    marker = nm / '.package-lock.json'

    # Carpeta node_modules vacía (el fallo real del 13/11): no satisface el lockfile.
    nm.mkdir()
    assert not m.node_modules_satisfies_lock(nm, lock), 'node_modules vacío no debe pasar por bueno'
    # Instalado en la versión del lockfile: satisface (falte o no el binario opcional de plataforma).
    marker.write_text(json.dumps(_marker('1.6.0')), encoding='utf-8')
    # #1312: la copia de npm dice 1.6.0 pero el paquete ya no está en disco: npx caería sin pagefind.
    assert not m.node_modules_satisfies_lock(nm, lock), 'un paquete borrado no debe pasar por instalado'
    (nm / 'pagefind').mkdir()
    (nm / 'pagefind' / 'package.json').write_text('{}', encoding='utf-8')
    assert m.node_modules_satisfies_lock(nm, lock)
    marker.write_text(json.dumps(_marker('1.6.0', with_platform=False)), encoding='utf-8')
    assert m.node_modules_satisfies_lock(nm, lock), 'un opcional de otra plataforma no debe exigirse'
    # Desfasado respecto al lockfile (1.5.2 instalado, 1.6.0 pedido): no satisface -> hay que reinstalar.
    marker.write_text(json.dumps(_marker('1.5.2')), encoding='utf-8')
    assert not m.node_modules_satisfies_lock(nm, lock)

    # Un sobrante del lockfile («extraneous») no lo instala npm ci: exigirlo reinstalaba en cada publicación (26/12).
    lock.write_text(json.dumps({'packages': {**LOCK['packages'], 'node_modules/sobra': {'version': '1.0.0', 'extraneous': True}}}), encoding='utf-8')
    marker.write_text(json.dumps(_marker('1.6.0')), encoding='utf-8')
    assert m.node_modules_satisfies_lock(nm, lock), 'un sobrante no debe exigirse'

# Con lockfile, el árbol usa la instalación compartida de SU versión: se instala una vez, no se toca la del checkout
# principal (otra publicación puede estar usándola) y un enlace viejo al principal se cambia.
import worktrees
with tempfile.TemporaryDirectory() as tmp:
    repo, tree = Path(tmp) / 'repo', Path(tmp) / 'repo/.local/main'
    repo.mkdir()
    quiet = {'cwd': repo, 'check': True, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    subprocess.run(['git', 'init', '-q'], **quiet)
    subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '--allow-empty', '-m', 'x'], **quiet)
    (repo / 'node_modules').mkdir()
    (repo / 'node_modules/vieja.txt').write_text('x', encoding='utf-8')
    subprocess.run(['git', 'worktree', 'add', '-q', '--detach', str(tree)], **quiet)
    m.link_node_modules(tree)  # sin lockfile: enlaza la del principal
    assert (tree / 'node_modules/vieja.txt').exists()
    (tree / 'package-lock.json').write_text(json.dumps(LOCK), encoding='utf-8')
    installs = []
    def fake_install(path, store):
        installs.append(store)
        (store / 'node_modules/pagefind').mkdir(parents=True)
        (store / 'node_modules/pagefind/package.json').write_text('{}', encoding='utf-8')
        (store / 'node_modules/.package-lock.json').write_text(json.dumps(_marker('1.6.0')), encoding='utf-8')
        return store / 'node_modules'
    with patch.object(worktrees, 'instalar_almacen', fake_install):
        m.link_node_modules(tree)
        m.link_node_modules(tree)
    assert len(installs) == 1, installs
    assert os.path.samefile(tree / 'node_modules', installs[0] / 'node_modules')
    assert (repo / 'node_modules/vieja.txt').exists(), 'la instalación del checkout principal no se toca'
    if os.name == 'nt':
        os.rmdir(tree / 'node_modules')
    subprocess.run(['git', 'worktree', 'remove', '--force', str(tree)], **quiet)

deploy = (ROOT / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8')
assert 'github.event.before || inputs.before_sha' in deploy
assert 'git merge-base --is-ancestor "$BEFORE_SHA" HEAD' in deploy
assert '[[ "$BEFORE_SHA" =~ ^[0-9a-f]{40}$ ]]' in deploy
print('PASS reading publication: branch policy, all file pages, rename origins and bounded IndexNow ancestor')
