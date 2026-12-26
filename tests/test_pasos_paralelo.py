"""pasos_paralelo.py: todos corren aunque falle uno, logs sin mezclar y lista de fallos (05/12)."""
import contextlib
import io
import re
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts' / 'ci'))
import pasos_paralelo  # noqa: E402


@unittest.skipUnless(shutil.which('bash'), 'necesita bash')
class PasosParalelo(unittest.TestCase):
    @staticmethod
    def correr(*cmds, jobs=3):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            rc = pasos_paralelo.main(['--jobs', str(jobs), *cmds])
        return rc, salida.getvalue()

    def test_todos_corren_y_se_listan_los_fallos(self):
        rc, out = self.correr('echo uno; exit 3', 'echo dos', 'echo tres; exit 1')
        self.assertEqual(rc, 1)
        for texto in ('uno', 'dos', 'tres'):
            self.assertIn(texto, out)
        self.assertIn('PASO FALLIDO: echo uno; exit 3', out)
        self.assertIn('PASO FALLIDO: echo tres; exit 1', out)
        self.assertNotIn('PASO FALLIDO: echo dos', out)
        self.assertIn('rc=3', out)

    def test_grupos_no_se_mezclan(self):
        cmds = [f'for i in 1 2 3 4 5; do echo c{n}-$i; sleep 0.02; done' for n in range(4)]
        rc, out = self.correr(*cmds, jobs=4)
        self.assertEqual(rc, 0)
        for bloque in re.findall(r'::group::(.*?)::endgroup::', out, re.S):
            n = re.search(r'echo c(\d)-', bloque).group(1)
            self.assertEqual(re.findall(r'^c(\d)-\d$', bloque, re.M), [n] * 5)

    def test_todo_bien_sale_con_0(self):
        rc, out = self.correr('true', jobs=1)
        self.assertEqual(rc, 0)
        self.assertIn('Más lentos:', out)


    def test_paso_colgado_vence_su_plazo_y_los_demas_siguen(self):
        """CI-024: un paso colgado ya no se come el job; cuenta como fallido (rc 124) y se nombra."""
        import time
        inicio = time.monotonic()
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            rc = pasos_paralelo.main(['--jobs', '2', '--plazo', '2', 'echo antes; sleep 60', 'echo otro'])
        out = salida.getvalue()
        self.assertLess(time.monotonic() - inicio, 45)
        self.assertEqual(rc, 1)
        self.assertIn('rc=124', out)
        self.assertIn('sin terminar en 2 s', out)
        self.assertIn('PASO FALLIDO: echo antes; sleep 60', out)
        self.assertNotIn('PASO FALLIDO: echo otro', out)
        self.assertIn('antes', out)


class SupervisorComun(unittest.TestCase):
    """CI-024: todo proceso de contratos y pasos tiene plazo y pasa por el supervisor común."""

    def test_los_scripts_python_no_lanzan_procesos_por_su_cuenta(self):
        import ast
        for ruta in ('scripts/ci/pasos_paralelo.py', 'scripts/confirmar_fallos.py'):
            arbol = ast.parse((ROOT / ruta).read_text(encoding='utf-8'))
            directos = [n.lineno for n in ast.walk(arbol) if isinstance(n, ast.Attribute)
                        and n.attr in ('run', 'Popen', 'call', 'check_output')
                        and isinstance(n.value, ast.Name) and n.value.id == 'subprocess']
            self.assertEqual(directos, [], f'{ruta}: usar scripts/ci/proceso.py')

    def test_cada_contrato_de_la_puerta_lleva_plazo(self):
        for ruta in ('scripts/run-python-contracts.sh', 'scripts/run-node-contracts.sh'):
            texto = (ROOT / ruta).read_text(encoding='utf-8')
            lanzan = [ln for ln in texto.splitlines() if re.search(r'(python|node) ("\$f"|-m unittest)', ln)]
            self.assertTrue(lanzan, ruta)
            for ln in lanzan:
                self.assertIn('timeout -k 30 "$plazo"', ln, f'{ruta}: contrato sin plazo: {ln.strip()}')


class Partes(unittest.TestCase):
    """26/12: el paso se reparte en N jobs (--parte K/N). Ninguna comprobación se pierde ni se repite."""

    def test_las_partes_juntas_son_la_lista_entera(self):
        cmds = [f'c{i}' for i in range(34)]
        for n in (1, 2, 3, 4, 7):
            partes = [pasos_paralelo.parte(cmds, k, n) for k in range(1, n + 1)]
            self.assertEqual(sorted(c for p in partes for c in p), sorted(cmds), n)
            self.assertLessEqual(max(map(len, partes)) - min(map(len, partes)), 1, n)
            # Cada parte conserva el orden (del más lento al más rápido) y la primera vuelta da un lento a cada una.
            for k, p in enumerate(partes):
                self.assertEqual(p, sorted(p, key=cmds.index))
                self.assertEqual(p[0], cmds[k])

    def test_serpiente_reparte_parejo(self):
        pesos = [600, 500, 400, 300, 200, 100]
        cmds = [f'sleep {p}' for p in pesos]
        sumas = [sum(int(c.split()[1]) for c in pasos_paralelo.parte(cmds, k, 3)) for k in (1, 2, 3)]
        self.assertEqual(sumas, [700, 700, 700])

    def test_parte_fuera_de_rango(self):
        with self.assertRaises(ValueError):
            pasos_paralelo.parte(['a'], 4, 3)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            pasos_paralelo.main(['--parte', '0/3', 'true'])

    @unittest.skipUnless(shutil.which('bash'), 'necesita bash')
    def test_main_solo_corre_su_parte(self):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida):
            rc = pasos_paralelo.main(['--jobs', '2', '--parte', '2/2', 'echo p-uno', 'echo p-dos', 'echo p-tres'])
        out = salida.getvalue()
        self.assertEqual(rc, 0)
        self.assertIn('Parte 2/2: 2 de 3 comandos', out)
        self.assertIn('p-dos', out)
        self.assertIn('p-tres', out)
        self.assertNotIn('::group::echo p-uno', out)


class WorkflowUsaElEjecutor(unittest.TestCase):
    def test_la_matriz_y_las_partes_coinciden(self):
        import yaml
        ruta = ROOT / '.github' / 'workflows' / 'recommendations-browser-qa.yml'
        wf = yaml.safe_load(ruta.read_text(encoding='utf-8'))
        job = wf['jobs']['recommendations']
        partes = job['strategy']['matrix']['parte']
        self.assertEqual(partes, list(range(1, len(partes) + 1)))
        self.assertFalse(job['strategy']['fail-fast'])   # una parte en rojo no cancela las otras: lista completa
        texto = ruta.read_text(encoding='utf-8')
        self.assertIn(f'--parte "${{{{ matrix.parte }}}}/{len(partes)}"', texto)
        # Lo materializado viene de `construir` y se comprueba que es de las mismas fuentes antes de usarlo.
        self.assertEqual(job['needs'], 'construir')
        self.assertIn('needs.construir.outputs.huella', texto)
        self.assertIn('CATALOGO_HOY: ${{ needs.construir.outputs.dia }}', texto)
        # Cada parte guarda su artefacto y su caché de portadas (con nombre común chocarían).
        self.assertIn('name: recommendations-qa-${{ matrix.parte }}', texto)
        self.assertIn('parte: ${{ matrix.parte }}', texto)
        # Ninguna sección de los perfiles se queda fuera al partirlos por dispositivo.
        for seccion in ('estable', 'tipo', 'solo', 'generos', 'otros'):
            self.assertIn(f'$perfiles={seccion}"', texto)
        for seccion in ('perfiles', 'botones'):
            for disp in ('escritorio', 'movil'):
                self.assertIn(f'$perfiles={seccion} --dispositivo={disp}"', texto)
        perfiles = (ROOT / 'qa' / 'catalogue-user-profiles.mjs').read_text(encoding='utf-8')
        self.assertEqual(sorted(set(re.findall(r"ONLY [!=]== '(\w+)'", perfiles))),
                         sorted(('estable', 'tipo', 'solo', 'perfiles', 'botones', 'generos', 'otros')))


    def test_cada_script_del_paso_existe(self):
        texto = (ROOT / '.github' / 'workflows' / 'recommendations-browser-qa.yml').read_text(encoding='utf-8')
        self.assertIn('python scripts/ci/pasos_paralelo.py', texto)
        rutas = set(re.findall(r'(?:node|python) ((?:qa|tests|scripts)/[\w./-]+\.(?:mjs|py))', texto))
        self.assertGreater(len(rutas), 20)
        self.assertEqual(sorted(r for r in rutas if not (ROOT / r).exists()), [])


if __name__ == '__main__':
    unittest.main()
