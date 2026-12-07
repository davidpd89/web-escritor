"""CI-033 (auditoría 06/12): política común de workflows, en un solo contrato con funciones puras.

1. todo job (que no llame a un workflow reutilizable) lleva timeout-minutes y ninguno pasa de 360;
2. permissions explícitas, a nivel de workflow o de cada job;
3. continue-on-error solo en la lista tests/workflow-politica-excepciones.json (con motivo y fecha de revisión;
   una revisión vencida avisa, no tumba main) y sin entradas muertas;
4. CI-036: lo que corre tras un despliegue (workflow_run) no cancela la ejecución en curso salvo excepción: con
   despliegues seguidos la auditoría de producción no terminaba nunca (19 de 45 runs cancelados). Sin cancelar,
   Actions deja una sola pendiente por grupo: la que corre acaba y la última espera;
5. los workflows de checks obligatorios no filtran pull_request por paths (un check que no arranca deja la PR
   esperando para siempre; el plan de CI decide dentro del job);
6. ninguna acción externa por rama (@main/@master) ni sin versión.

La concurrencia por PR y los crons de madrugada siguen en tests/test-ci-pr-concurrency.py.
"""
import datetime
import json
import re
import unittest
import warnings
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github' / 'workflows'
ACCIONES = ROOT / '.github' / 'actions'
EXCEPCIONES = ROOT / 'tests' / 'workflow-politica-excepciones.json'
TOPE_MIN = 360  # límite de un job alojado en GitHub; igual que TOPE_RUNNER en test_gate_espera.py
# Los que emiten los checks obligatorios del ruleset (pro-resources-qa emite lighthouse-pro-resources, que no lo es).
OBLIGATORIOS = ('required-merge-gate.yml', 'sitewide-reflow-qa.yml', 'pa11y-baseline.yml', 'lighthouse-ci.yml',
                'visual-regression-qa.yml', 'pr-marcadores.yml', 'content-index-check.yml')


def eventos(wf):
    on = wf.get(True, wf.get('on')) or {}
    if isinstance(on, str):
        return {on: {}}
    if isinstance(on, list):
        return {k: {} for k in on}
    return {k: (v or {}) for k, v in on.items()}


def jobs_propios(wf):
    return {j: v for j, v in (wf.get('jobs') or {}).items() if isinstance(v, dict) and 'uses' not in v}


def fallos_timeout(nombre, wf):
    fallos = []
    for j, v in jobs_propios(wf).items():
        t = v.get('timeout-minutes')
        if t is None:
            fallos.append(f'{nombre}:{j} sin timeout-minutes')
            continue
        numeros = [t] if isinstance(t, int) else [int(n) for n in re.findall(r'\b\d+\b', str(t))]
        if not numeros or max(numeros) > TOPE_MIN:
            fallos.append(f'{nombre}:{j} timeout {t!r} fuera de 1..{TOPE_MIN}')
    return fallos


def fallos_permisos(nombre, wf):
    if 'permissions' in wf:
        return []
    return [f'{nombre}:{j} sin permissions' for j, v in (wf.get('jobs') or {}).items() if 'permissions' not in v]


def continue_on_error(nombre, wf):
    claves = []
    for j, v in jobs_propios(wf).items():
        if v.get('continue-on-error'):
            claves.append(f'{nombre}|{j}')
        for s in v.get('steps') or []:
            if s.get('continue-on-error'):
                claves.append(f'{nombre}|{j}|{s.get("name") or s.get("uses") or s.get("id")}')
    return claves


def cancela_en(cip, evento):
    """¿Puede cancel-in-progress valer true en ese evento? Lo que no se sabe leer cuenta como sí."""
    if isinstance(cip, bool) or cip is None:
        return bool(cip)
    texto = str(cip).strip()
    m = re.fullmatch(r"\$\{\{\s*github\.event_name\s*(==|!=)\s*'(\w+)'\s*\}\}", texto)
    if m:
        return (m.group(2) == evento) == (m.group(1) == '==')
    return texto.lower() != 'false'


def fallos_cancelacion(nombre, wf, permitidos=()):
    if 'workflow_run' not in eventos(wf) or nombre in permitidos:
        return []
    grupos = [('workflow', wf.get('concurrency'))]
    grupos += [(j, v.get('concurrency')) for j, v in jobs_propios(wf).items()]
    return [f'{nombre}:{donde} cancela la ejecución en curso en workflow_run'
            for donde, c in grupos if isinstance(c, dict) and cancela_en(c.get('cancel-in-progress'), 'workflow_run')]


def fallos_paths(nombre, wf):
    pr = eventos(wf).get('pull_request')
    if pr is None:
        return [f'{nombre} obligatorio sin pull_request']
    return [f'{nombre} filtra pull_request por {k}' for k in ('paths', 'paths-ignore') if k in pr]


def usos(datos):
    """Todos los `uses:` de pasos (workflow o acción compuesta) y de jobs."""
    encontrados = []
    if isinstance(datos, dict):
        for k, v in datos.items():
            if k == 'uses' and isinstance(v, str):
                encontrados.append(v)
            else:
                encontrados += usos(v)
    elif isinstance(datos, list):
        for v in datos:
            encontrados += usos(v)
    return encontrados


def fallos_acciones(origen, datos):
    fallos = []
    for u in usos(datos):
        if u.startswith(('./', 'docker://')):
            continue
        accion, _, ref = u.partition('@')
        if not ref or ref in ('main', 'master', 'HEAD', 'latest'):
            fallos.append(f'{origen}: {u} sin versión fija')
    return fallos


def cargar(ruta):
    return yaml.safe_load(Path(ruta).read_text(encoding='utf-8')) or {}


def excepciones(ruta=EXCEPCIONES):
    return json.loads(Path(ruta).read_text(encoding='utf-8'))


def vencidas(entradas, hoy):
    return [e['clave'] for e in entradas if datetime.date.fromisoformat(e['revisa']) < hoy]


class PoliticaRepoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wfs = {p.name: cargar(p) for p in sorted(WORKFLOWS.glob('*.yml'))}
        cls.exc = excepciones()

    def test_timeout_en_todo_job(self):
        self.assertEqual([f for n, wf in self.wfs.items() for f in fallos_timeout(n, wf)], [])

    def test_permisos_explicitos(self):
        self.assertEqual([f for n, wf in self.wfs.items() for f in fallos_permisos(n, wf)], [])

    def test_continue_on_error_solo_en_lista(self):
        reales = {c for n, wf in self.wfs.items() for c in continue_on_error(n, wf)}
        lista = {e['clave'] for e in self.exc['continue-on-error']}
        self.assertEqual(sorted(reales - lista), [], 'continue-on-error nuevo: arreglar o anotarlo con motivo')
        self.assertEqual(sorted(lista - reales), [], 'entrada muerta en la lista de excepciones')

    def test_excepciones_completas_y_revision_solo_avisa(self):
        todas = self.exc['continue-on-error'] + self.exc['cancela-en-workflow_run']
        for e in todas:
            self.assertTrue(all(isinstance(e.get(c), str) and e[c] for c in ('clave', 'motivo', 'responsable', 'revisa')), e)
            datetime.date.fromisoformat(e['revisa'])
        caducas = vencidas(todas, datetime.date.today())
        if caducas:
            warnings.warn(f'excepciones con la revisión vencida: {caducas}')

    def test_auditoria_de_produccion_no_se_cancela(self):
        permitidos = {e['clave'] for e in self.exc['cancela-en-workflow_run']}
        self.assertEqual([f for n, wf in self.wfs.items() for f in fallos_cancelacion(n, wf, permitidos)], [])
        for clave in permitidos:
            self.assertIn('workflow_run', eventos(self.wfs[clave]), f'excepción muerta: {clave}')

    def test_checks_obligatorios_sin_paths(self):
        self.assertEqual([f for n in OBLIGATORIOS for f in fallos_paths(n, self.wfs[n])], [])

    def test_acciones_con_version(self):
        fallos = [f for n, wf in self.wfs.items() for f in fallos_acciones(n, wf)]
        fallos += [f for p in sorted(ACCIONES.glob('*/action.y*ml')) for f in fallos_acciones(p.parent.name, cargar(p))]
        self.assertEqual(fallos, [])


class MutacionesTest(unittest.TestCase):
    """Cada regla detecta su fallo en YAML sintético (si una función devolviera siempre [], esto fallaría)."""

    def test_timeout(self):
        wf = yaml.safe_load('jobs:\n  a: {runs-on: x}\n  b: {timeout-minutes: 400}\n  c: {timeout-minutes: 30}\n'
                            "  d: {timeout-minutes: \"${{ inputs.x && 120 || 20 }}\"}\n  e: {uses: ./.github/workflows/r.yml}\n")
        self.assertEqual(fallos_timeout('w', wf), ['w:a sin timeout-minutes', 'w:b timeout 400 fuera de 1..360'])

    def test_permisos(self):
        self.assertEqual(fallos_permisos('w', {'permissions': {}, 'jobs': {'a': {}}}), [])
        self.assertEqual(fallos_permisos('w', {'jobs': {'a': {'permissions': {}}, 'b': {}}}), ['w:b sin permissions'])

    def test_continue_on_error(self):
        wf = yaml.safe_load('jobs:\n  a:\n    continue-on-error: true\n    steps:\n      - {name: X, continue-on-error: true}\n'
                            '      - {name: Y}\n')
        self.assertEqual(continue_on_error('w', wf), ['w|a', 'w|a|X'])

    def test_cancelacion(self):
        self.assertTrue(cancela_en(True, 'workflow_run'))
        self.assertFalse(cancela_en(False, 'workflow_run'))
        self.assertFalse(cancela_en("${{ github.event_name == 'pull_request' }}", 'workflow_run'))
        self.assertTrue(cancela_en("${{ github.event_name == 'workflow_run' }}", 'workflow_run'))
        self.assertTrue(cancela_en("${{ github.event_name != 'push' }}", 'workflow_run'))
        self.assertTrue(cancela_en('${{ algo raro }}', 'workflow_run'), 'lo ilegible cuenta como cancelar')
        malo = {'on': {'workflow_run': {}}, 'concurrency': {'group': 'g', 'cancel-in-progress': "${{ github.event_name == 'workflow_run' }}"}}
        self.assertEqual(len(fallos_cancelacion('w', malo)), 1)
        self.assertEqual(fallos_cancelacion('w', malo, {'w'}), [])
        self.assertEqual(fallos_cancelacion('w', {**malo, 'on': {'push': {}}}), [], 'sin workflow_run no aplica')

    def test_paths(self):
        self.assertEqual(fallos_paths('w', {'on': {'pull_request': {'paths': ['a/**']}}}), ['w filtra pull_request por paths'])
        self.assertEqual(fallos_paths('w', {'on': {'pull_request': None, 'push': {'paths': ['a']}}}), [])
        self.assertEqual(fallos_paths('w', {'on': {'push': {}}}), ['w obligatorio sin pull_request'])

    def test_acciones(self):
        wf = yaml.safe_load('jobs:\n  a:\n    steps:\n      - uses: actions/checkout@v6\n      - uses: org/x@main\n'
                            '      - uses: org/y\n      - uses: ./.github/actions/z\n  b: {uses: org/r/.github/workflows/w.yml@master}\n')
        self.assertEqual(fallos_acciones('w', wf), ['w: org/x@main sin versión fija', 'w: org/y sin versión fija',
                                                   'w: org/r/.github/workflows/w.yml@master sin versión fija'])

    def test_vencidas(self):
        entradas = [{'clave': 'a', 'revisa': '2026-01-01'}, {'clave': 'b', 'revisa': '2027-01-01'}]
        self.assertEqual(vencidas(entradas, datetime.date(2026, 6, 1)), ['a'])


if __name__ == '__main__':
    unittest.main()
