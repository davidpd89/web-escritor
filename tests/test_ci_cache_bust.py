"""CI-035: una PR que solo sube el ?v= de un asset compartido no arranca las QA de cada carpeta de páginas."""
import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[1]


def _cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / 'scripts' / fichero)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nombre] = mod
    spec.loader.exec_module(mod)
    return mod


cb = _cargar('ci_cache_bust', 'ci_cache_bust.py')
ci_plan = _cargar('ci_plan', 'ci_plan.py')

SHELL = '<script src="/assets/v1-shell.js?v={}" defer></script>'
CSS = '<link rel="stylesheet" href="/assets/v1-base.css?v={}">'
MANIFIESTO = {'v1-shell.js': {'version': '37', 'sha256': 'x'}, 'v1-base.css': {'version': '9', 'sha256': 'y'}}


def hunk(fichero, quitadas, anadidas):
    cuerpo = ''.join(f'-{x}\n' for x in quitadas) + ''.join(f'+{x}\n' for x in anadidas)
    return (f'diff --git a/{fichero} b/{fichero}\nindex 111..222 100644\n--- a/{fichero}\n+++ b/{fichero}\n'
            f'@@ -10 +10 @@ <head>\n{cuerpo}')


def con_cambio_real(diff, fichero='eventos.html'):
    """Añade a la página un segundo hunk que cambia contenido."""
    cabecera = f'+++ b/{fichero}\n@@ -10 +10 @@ <head>\n-{SHELL.format(36)}\n+{SHELL.format(37)}\n'
    assert cabecera in diff
    return diff.replace(cabecera, cabecera + '@@ -40 +40 @@ <main>\n-<h1>Eventos</h1>\n+<h1>Agenda</h1>\n', 1)


def caso_1893(paginas=('eventos.html', 'ferias/index.html', 'premios/index.html')):
    """Como #1893: el asset sube 36→37, el manifiesto lo acompaña y cada página solo cambia el ?v=."""
    estados = {'assets/v1-shell.js': 'M', cb.MANIFIESTO: 'M', **{p: 'M' for p in paginas}}
    diff = ''.join(hunk(p, [SHELL.format(36)], [SHELL.format(37)]) for p in paginas)
    return estados, diff


class Clasificar(unittest.TestCase):
    def test_bump_de_version_es_ruido(self):
        estados, diff = caso_1893()
        clase = cb.clasificar(estados, diff, MANIFIESTO)
        self.assertEqual(clase['assets'], {'assets/v1-shell.js': ('36', '37')})
        self.assertEqual(len(clase['paginas']), 3)
        self.assertEqual(sorted(cb.efectivos(estados, clase)), sorted(['assets/v1-shell.js', cb.MANIFIESTO]))

    def test_pagina_con_cambio_real_sigue_en_el_diff(self):
        estados, diff = caso_1893()
        clase = cb.clasificar(estados, con_cambio_real(diff), MANIFIESTO)
        self.assertEqual(sorted(clase['paginas']), ['ferias/index.html', 'premios/index.html'])
        self.assertIn('eventos.html', cb.efectivos(estados, clase))

    def test_pagina_nueva_o_borrada_nunca_es_ruido(self):
        for letra in ('A', 'D'):
            estados, diff = caso_1893()
            estados['ferias/index.html'] = letra
            clase = cb.clasificar(estados, diff, MANIFIESTO)
            self.assertNotIn('ferias/index.html', clase['paginas'], letra)

    def test_asset_sin_cambio_o_manifiesto_que_no_cuadra(self):
        estados, diff = caso_1893()
        sin_asset = {k: v for k, v in estados.items() if k != 'assets/v1-shell.js'}
        self.assertIsNone(cb.clasificar(sin_asset, diff, MANIFIESTO))
        sin_manifiesto = {k: v for k, v in estados.items() if k != cb.MANIFIESTO}
        self.assertIsNone(cb.clasificar(sin_manifiesto, diff, MANIFIESTO))
        self.assertIsNone(cb.clasificar(estados, diff, {'v1-shell.js': {'version': '38'}}))
        self.assertIsNone(cb.clasificar(estados, diff, None))

    def test_dos_versiones_nuevas_del_mismo_asset_no_cuadran(self):
        estados, diff = caso_1893()
        diff = diff.replace(f'+{SHELL.format(37)}', f'+{SHELL.format(38)}', 1)
        self.assertIsNone(cb.clasificar(estados, diff, MANIFIESTO))

    def test_diff_ilegible_o_cabeceras_raras(self):
        estados, diff = caso_1893()
        self.assertIsNone(cb.clasificar(estados, 'basura\n' + diff, MANIFIESTO))
        raro = diff.replace('index 111..222 100644', 'old mode 100644\nnew mode 100755', 1)
        self.assertIsNone(cb.clasificar(estados, raro, MANIFIESTO))
        # El diff no cubre todas las páginas de la PR.
        self.assertIsNone(cb.clasificar({**estados, 'otra.html': 'M'}, diff, MANIFIESTO))

    def test_cambio_de_asset_referenciado_no_es_solo_version(self):
        estados, diff = caso_1893()
        # eventos.html es la primera página del diff: pasa a cargar otro fichero, no solo otra versión.
        diff = diff.replace(f'+{SHELL.format(37)}', '+' + SHELL.format(37).replace('v1-shell', 'v1-shell2'), 1)
        clase = cb.clasificar(estados, diff, MANIFIESTO)
        self.assertEqual(sorted(clase['paginas']), ['ferias/index.html', 'premios/index.html'])

    def test_demasiadas_paginas_no_se_clasifican(self):
        paginas = [f'p{i}/index.html' for i in range(cb.MAX_HTML + 1)]
        estados, diff = caso_1893(paginas)
        self.assertIsNone(cb.clasificar(estados, diff, MANIFIESTO))

    def test_dos_assets_a_la_vez(self):
        estados, _ = caso_1893(('a.html',))
        estados['assets/v1-base.css'] = 'M'
        diff = hunk('a.html', [SHELL.format(36), CSS.format(8)], [SHELL.format(37), CSS.format(9)])
        clase = cb.clasificar(estados, diff, MANIFIESTO)
        self.assertEqual(clase['assets'], {'assets/v1-shell.js': ('36', '37'), 'assets/v1-base.css': ('8', '9')})


class Filtros(unittest.TestCase):
    def test_globs_de_actions(self):
        casos = [
            ('eventos.html', 'eventos.html', True),
            ('ferias/**', 'ferias/2026/index.html', True),
            ('ferias/*', 'ferias/2026/index.html', False),
            ('**/index.html', 'index.html', True),
            ('**/index.html', 'a/b/index.html', True),
            ('*.html', 'a/b.html', False),
            ('assets/v1-*.css', 'assets/v1-base.css', True),
            ('docs/[ab].md', 'docs/a.md', True),
        ]
        for patron, fichero, esperado in casos:
            self.assertEqual(cb.coincide([patron], fichero), esperado, (patron, fichero))

    def test_negacion_gana_el_ultimo(self):
        self.assertFalse(cb.coincide(['ferias/**', '!ferias/viejas/**'], 'ferias/viejas/x.html'))
        self.assertTrue(cb.coincide(['ferias/**', '!ferias/viejas/**', 'ferias/viejas/y.html'], 'ferias/viejas/y.html'))

    def test_dispara(self):
        filtro = {'paths': ['eventos.html', 'assets/v1-events.css']}
        self.assertFalse(cb.dispara(filtro, ['assets/v1-shell.js', cb.MANIFIESTO]))
        self.assertTrue(cb.dispara(filtro, ['eventos.html']))
        self.assertFalse(cb.dispara({'paths-ignore': ['docs/**']}, ['docs/a.md']))
        self.assertTrue(cb.dispara({'paths-ignore': ['docs/**']}, ['docs/a.md', 'x.py']))
        # Ante la duda, sí.
        for raro in (None, {}, {'paths': 'eventos.html'}, {'paths': ['[sin-cerrar']}):
            self.assertTrue(cb.dispara(raro, ['x']), raro)

    def test_lector_sin_yaml_igual_que_pyyaml(self):
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            texto = wf.read_text(encoding='utf-8')
            datos = yaml.safe_load(texto)
            on = datos.get(True, datos.get('on'))
            if not isinstance(on, dict) or not isinstance(on.get('pull_request'), dict):
                continue
            esperado = {k: v for k, v in on['pull_request'].items() if k in ('paths', 'paths-ignore')}
            try:
                leido = cb._filtro_sin_yaml(texto)
            except ValueError:
                continue  # el lector mínimo se rinde: plan corre el workflow
            self.assertEqual({k: v for k, v in leido.items() if k in ('paths', 'paths-ignore')}, esperado, wf.name)


class PlanCacheBust(unittest.TestCase):
    WF = '.github/workflows/eventos-browser-qa.yml'
    TEXTO = "on:\n  pull_request:\n    paths:\n      - 'eventos.html'\n      - 'assets/v1-events.css'\n"

    def plan(self, estados, diff, texto=TEXTO, manifiesto=MANIFIESTO):
        return ci_plan.plan_cache_bust('base', 'head', workflow=self.WF, leer=lambda p: texto, estados=estados,
                                       diff=diff, manifiesto=manifiesto)

    def test_solo_version_no_corre(self):
        r = self.plan(*caso_1893())
        self.assertFalse(r['run'])
        self.assertIn('v1-shell.js 36→37', r['reason'])

    def test_asset_en_sus_paths_corre(self):
        texto = self.TEXTO + "      - 'assets/v1-shell.js'\n"
        self.assertNotIn('run', self.plan(*caso_1893(), texto=texto))

    def test_su_pagina_con_cambio_real_corre(self):
        estados, diff = caso_1893()
        self.assertNotIn('run', self.plan(estados, con_cambio_real(diff)))
        # Otra página con cambio real que no es suya: no corre.
        self.assertFalse(self.plan(estados, con_cambio_real(diff, 'ferias/index.html'))['run'])

    def test_sin_paginas_o_sin_workflow_corre(self):
        self.assertNotIn('run', self.plan({'x.py': 'M'}, ''))
        with mock.patch.dict('os.environ', {'WORKFLOW_REF': ''}):
            self.assertNotIn('run', ci_plan.plan_cache_bust('b', 'h', leer=lambda p: '', estados={}, diff=''))

    def test_errores_de_git_corren(self):
        def falla(_):
            raise subprocess.CalledProcessError(128, 'git show')
        estados, diff = caso_1893()
        r = ci_plan.plan_cache_bust('b', 'h', workflow=self.WF, leer=falla, estados=estados, diff=diff,
                                    manifiesto=MANIFIESTO)
        self.assertNotIn('run', r)

    def test_workflow_de(self):
        ref = 'davidpd89/web-escritor/.github/workflows/eventos-browser-qa.yml@refs/pull/1/merge'
        self.assertEqual(ci_plan.workflow_de(ref), self.WF)
        self.assertIsNone(ci_plan.workflow_de(''))

    def test_suite_en_plan_y_fuera_de_pr(self):
        r = ci_plan.plan('cache-bust', 'push', '', '', 'main')
        self.assertTrue(r['run'])
        r = ci_plan.plan('cache-bust', 'pull_request', 'b', 'h', 'r', files=['scripts/ci_cache_bust.py'], lane='full')
        self.assertTrue(r['run'] and r['force'])


class Workflows(unittest.TestCase):
    """Cada workflow con la puerta: la llama solo en PR y sus jobs no se saltan cuando la puerta no corre."""

    def test_puerta_bien_cableada(self):
        con = 0
        for wf in sorted((ROOT / '.github/workflows').glob('*.yml')):
            jobs = (yaml.safe_load(wf.read_text(encoding='utf-8')) or {}).get('jobs') or {}
            if 'puerta' not in jobs:
                continue
            con += 1
            p = jobs['puerta']
            self.assertEqual(p.get('uses'), './.github/workflows/ci-plan.yml', wf.name)
            self.assertEqual(p.get('with'), {'suite': 'cache-bust'}, wf.name)
            self.assertEqual(p.get('if'), "github.event_name == 'pull_request'", wf.name)
            for nombre, job in jobs.items():
                if nombre == 'puerta':
                    continue
                cond = str(job.get('if', ''))
                # Sin !cancelled(), la puerta saltada (push, schedule) saltaría el job.
                self.assertIn('!cancelled()', cond, f'{wf.name}:{nombre}')
                if job.get('needs') == 'puerta':
                    self.assertIn("needs.puerta.outputs.run != 'false'", cond, f'{wf.name}:{nombre}')
                else:
                    self.assertIn(f"needs.{job.get('needs')}.result == 'success'", cond, f'{wf.name}:{nombre}')
        self.assertGreater(con, 40)

    def test_ci_plan_pasa_el_workflow(self):
        texto = (ROOT / '.github/workflows/ci-plan.yml').read_text(encoding='utf-8')
        self.assertIn('WORKFLOW_REF: ${{ github.workflow_ref }}', texto)


if __name__ == '__main__':
    unittest.main()
