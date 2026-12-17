"""ADR 0008 F2 (CI02): una PR en borrador no gasta runners pesados y no puede fusionarse sin la CI completa.

- Cada workflow obligatorio pesado escucha `ready_for_review` (si no, `gh pr ready` no relanzaría la CI) y
  `converted_to_draft` (vuelve a borrador = cancela la CI en curso por concurrency).
- En borrador el check obligatorio FALLA, no se salta: un check saltado cuenta como superado y, al pasar a lista,
  el auto-merge podría fusionar antes de que arranque la CI de verdad.
- Los jobs pesados no corren en borrador (ci-plan da run=false).
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github' / 'workflows'
PESADOS = ('required-merge-gate.yml', 'content-index-check.yml', 'pa11y-baseline.yml', 'lighthouse-ci.yml',
           'sitewide-reflow-qa.yml', 'visual-regression-qa.yml')
TIPOS = {'opened', 'synchronize', 'reopened', 'ready_for_review', 'converted_to_draft'}
# Job que da el contexto obligatorio en cada workflow que usa ci-plan.
CONTEXTO = {
    'content-index-check.yml': 'omitido',
    'pa11y-baseline.yml': 'pa11y-baseline',
    'lighthouse-ci.yml': 'lighthouse',
    'sitewide-reflow-qa.yml': 'reflow-sitewide',
    'visual-regression-qa.yml': 'compare',
}


def cargar(nombre: str) -> dict:
    return yaml.safe_load((WORKFLOWS / nombre).read_text(encoding='utf-8')) or {}


def on(datos: dict) -> dict:
    return datos.get(True, datos.get('on')) or {}


VIVO = 'pulls/${PR_NUMBER}'
RESPALDO = re.compile(r'\s*DRAFT_PAYLOAD:\s*\$\{\{\s*github\.event\.pull_request\.draft\s*\}\}\s*$')


def lee_estado_vivo(paso: dict) -> bool:
    """El paso consulta la PR con la API (estado vivo) y deja el payload solo como respaldo (DRAFT_PAYLOAD)."""
    env = paso.get('env') or {}
    return (paso.get('if') == "github.event_name == 'pull_request'"
            and 'gh api' in str(paso.get('run', '')) and VIVO in str(paso.get('run', ''))
            and 'pull_request.draft' in str(env.get('DRAFT_PAYLOAD', ''))
            and bool(env.get('GH_TOKEN')) and bool(env.get('PR_NUMBER')))


def falla_en_borrador(job: dict, condicion: str) -> bool:
    for paso in job.get('steps') or []:
        if condicion in str(paso.get('if', '')) and 'exit 1' in str(paso.get('run', '')):
            return True
    return False


class Borradores(unittest.TestCase):
    def test_obligatorios_escuchan_ready_for_review(self) -> None:
        for nombre in PESADOS:
            if 'pull_request' not in on(cargar(nombre)):
                continue  # ADR 0009: la QA pesada ya no escucha la PR
            with self.subTest(nombre):
                tipos = set((on(cargar(nombre)).get('pull_request') or {}).get('types') or [])
                self.assertTrue(TIPOS <= tipos, f'{nombre}: pull_request.types debe incluir {sorted(TIPOS - tipos)}')

    def test_ci_plan_marca_el_borrador(self) -> None:
        datos = cargar('ci-plan.yml')
        self.assertIn('borrador', on(datos)['workflow_call']['outputs'])
        job = datos['jobs']['plan']
        self.assertIn('steps.borrador.outputs.run', job['outputs']['run'])
        paso = next(p for p in job['steps'] if p.get('id') == 'borrador')
        self.assertTrue(lee_estado_vivo(paso), 'el borrador se lee del estado vivo de la PR (gh api), no del payload')
        self.assertIn('run=false', paso['run'])
        # Los pasos siguientes deciden por la salida del paso, no por su outcome (que ahora es success siempre).
        for p in job['steps']:
            if p.get('id') in ('plan',) or p.get('name', '').startswith('Checkout'):
                self.assertIn("steps.borrador.outputs.borrador != 'true'", p['if'])

    def test_grupos_de_borrador_son_la_matriz_por_defecto(self) -> None:
        paso = next(p for p in cargar('ci-plan.yml')['jobs']['plan']['steps'] if p.get('id') == 'borrador')
        omitidos = json.loads(paso['run'].split("omitidos=", 1)[1].split("'", 1)[0])
        matriz = cargar('content-index-check.yml')['jobs']['grupo']['strategy']['matrix']['grupo']
        por_defecto = json.loads(matriz.split("|| '", 1)[1].split("'", 1)[0])
        self.assertEqual(omitidos, por_defecto)

    def test_contexto_obligatorio_falla_en_borrador(self) -> None:
        for nombre, job_id in CONTEXTO.items():
            with self.subTest(nombre):
                job = cargar(nombre)['jobs'][job_id]
                self.assertTrue(falla_en_borrador(job, "needs.plan.outputs.borrador == 'true'"),
                                f'{nombre}: el job {job_id} debe fallar en borrador (saltado = superado)')
                condicion = str(job.get('if', 'always()'))
                # `omitido` corre en borrador porque ci-plan le pasa los tres grupos en `omitidos`.
                self.assertTrue(any(c in condicion for c in ('always()', "borrador == 'true'", 'outputs.omitidos')),
                                f'{nombre}: el job {job_id} no debe saltarse en borrador')

    def test_puerta_falla_en_borrador(self) -> None:
        # 17/12: previa, orden y construir son un solo job (nivel 1); el paso de borrador sigue siendo el primero.
        previa = cargar('required-merge-gate.yml')['jobs']['construir']
        primero = previa['steps'][0]
        self.assertTrue(lee_estado_vivo(primero), 'el paso de borrador va el primero y lee el estado vivo de la PR')
        self.assertIn('exit 1', primero['run'], 'la puerta debe fallar en borrador')
        self.assertIn('borrador', primero['run'])
        self.assertEqual(previa['permissions'].get('pull-requests'), 'read')

    def test_ningun_workflow_decide_por_el_payload(self) -> None:
        """El payload puede estar viejo (#2412, 17/12): solo vale como respaldo DRAFT_PAYLOAD junto a la consulta viva."""
        errores = []
        for f in sorted(WORKFLOWS.glob('*.y*ml')):
            texto = f.read_text(encoding='utf-8')
            for n, linea in enumerate(texto.splitlines(), 1):
                if 'pull_request.draft' not in linea or linea.lstrip().startswith('#'):
                    continue
                if RESPALDO.match(linea) and 'gh api' in texto and VIVO in texto:
                    continue
                errores.append(f'{f.name}:{n}: decide por github.event.pull_request.draft sin estado vivo')
        self.assertFalse(errores, chr(10).join(errores))

    def test_jobs_pesados_no_corren_en_borrador(self) -> None:
        grupo = cargar('content-index-check.yml')['jobs']['grupo']
        self.assertIn("borrador != 'true'", grupo['if'])
        for nombre, jobs in (('pa11y-baseline.yml', ['pa11y-shard']), ('sitewide-reflow-qa.yml', ['rotation'])):
            for job_id in jobs:
                with self.subTest(f'{nombre}:{job_id}'):
                    self.assertIn("needs.plan.outputs.run != 'false'", cargar(nombre)['jobs'][job_id]['if'])


if __name__ == '__main__':
    unittest.main()
