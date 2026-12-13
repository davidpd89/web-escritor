"""Un orquestador en rojo dice en su registro qué ejecución hija falló (run 48666552883, 11/12).

weekly-full-audit escribía el veredicto de cada auditoría solo en GITHUB_STEP_SUMMARY, que `gh run view --log-failed`
no devuelve: la autorreparación veía «exit code 1», no sabía cuál de las 9 había fallado y gastó cuatro intentos
adivinando. Contrato: toda hija que no acaba en success sale por la salida estándar como «<workflow>.yml failed (<id>)»,
el formato que scripts/night-autorepair.py sigue hasta el registro y los pasos de la hija.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
# Antes de cargar el módulo: todo su estado local a una carpeta temporal.
os.environ['AUTOREPAIR_ESTADO_DIR'] = tempfile.mkdtemp(prefix='autorepair-test-')
spec =importlib.util.spec_from_file_location('night_autorepair', ROOT / 'scripts' / 'night-autorepair.py')
na = importlib.util.module_from_spec(spec)
spec.loader.exec_module(na)

AUDITORIA = ROOT / '.github' / 'workflows' / 'weekly-full-audit.yml'


def buscar_bash():
    """En Windows la puerta local corre sin Git Bash en el PATH (y `bash` del PATH puede ser WSL): se usa el bash
    que trae Git, junto a git.exe, como tests/test_almacen_clave_crlf.py."""
    if os.name != 'nt':
        return shutil.which('bash')
    git = shutil.which('git')
    rutas = [p / 'bin' / 'bash.exe' for p in Path(git).resolve().parents] if git else []
    rutas.append(Path(r'C:\Program Files\Git\bin\bash.exe'))
    return next((str(r) for r in rutas if r.is_file()), None)


BASH = buscar_bash()

# `gh` falso: la respuesta ya filtrada por --jq, según el workflow pedido.
GH_FALSO = r'''
gh() {
  case "$*" in
    *"--json createdAt,status "*) echo completed ;;
    *rota.yml*) printf 'completed\tfailure\thttps://github.com/o/r/actions/runs/111\n' ;;
    *cancelada.yml*) printf 'completed\tcancelled\thttps://github.com/o/r/actions/runs/222\n' ;;
    *colgada.yml*) printf 'in_progress\t-\thttps://github.com/o/r/actions/runs/333\n' ;;
    *ausente.yml*) : ;;
    *caida.yml*) return 1 ;;
    *) printf 'completed\tsuccess\thttps://github.com/o/r/actions/runs/999\n' ;;
  esac
}
'''


def script_de_comprobar() -> str:
    pasos = yaml.safe_load(AUDITORIA.read_text(encoding='utf-8'))['jobs']['comprobar']['steps']
    return pasos[0]['run']


class AuditoriaNocturnaTest(unittest.TestCase):
    def ejecutar(self, workflows):
        self.assertTrue(BASH, 'hace falta bash para ejecutar el paso real del workflow')
        with tempfile.TemporaryDirectory() as tmp:
            resumen = Path(tmp) / 'resumen.md'
            env = {**os.environ, 'WORKFLOWS': workflows, 'DESDE': '2026-12-10T22:52:24Z', 'ESPERAR_MIN': '0',
                   'GITHUB_STEP_SUMMARY': resumen.as_posix()}
            r = subprocess.run([BASH, '-e', '-c', GH_FALSO + script_de_comprobar()], env=env, cwd=tmp,
                               capture_output=True, encoding='utf-8', errors='replace', timeout=60)
            return r, resumen.read_text(encoding='utf-8', errors='replace')

    def test_el_registro_nombra_cada_hija_que_fallo(self):
        r, resumen = self.ejecutar('verde.yml rota.yml cancelada.yml')
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(na.RE_QA_HIJO.findall(r.stdout), [('rota.yml', '111'), ('cancelada.yml', '222')])
        for flujo in ('verde.yml', 'rota.yml', 'cancelada.yml'):
            self.assertIn(flujo, r.stdout)
            self.assertIn(flujo, resumen)

    def test_lo_que_no_se_pudo_juzgar_tambien_sale_en_el_registro(self):
        r, _ = self.ejecutar('colgada.yml ausente.yml caida.yml')
        self.assertEqual(r.returncode, 1, r.stderr)
        for texto in ('colgada.yml`: sin terminar', 'ausente.yml`: sin ejecución', 'caida.yml`: no se pudo consultar'):
            self.assertIn(texto, r.stdout)

    def test_todo_verde(self):
        r, _ = self.ejecutar('verde.yml otra.yml')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(na.RE_QA_HIJO.findall(r.stdout), [])


class MotivoSoloEnElResumenTest(unittest.TestCase):
    """La clase: en ningún workflow el motivo de un rojo va únicamente al resumen del paso."""

    MALO = re.compile(r'>>\s*"?\$\{?GITHUB_STEP_SUMMARY\}?"?\s*;[^\n]*(?:failed=1|exit\s+(?:1|\$))')

    def test_ningun_workflow_esconde_el_motivo(self):
        malos = []
        for f in sorted((ROOT / '.github' / 'workflows').glob('*.yml')):
            texto = re.sub(r'\\\n\s*', ' ', f.read_text(encoding='utf-8'))
            malos += [f'{f.name}: {linea.strip()[:140]}' for linea in texto.splitlines() if self.MALO.search(linea)]
        self.assertEqual(malos, [], 'usar `| tee -a "$GITHUB_STEP_SUMMARY"`: el registro no incluye el resumen')

    def test_la_guarda_ve_la_forma(self):
        self.assertTrue(self.MALO.search('echo "x" >> "$GITHUB_STEP_SUMMARY"; failed=1; continue'))
        self.assertTrue(self.MALO.search('echo x >> $GITHUB_STEP_SUMMARY; exit 1'))
        self.assertFalse(self.MALO.search('echo x | tee -a "$GITHUB_STEP_SUMMARY"; failed=1'))


class SeguirHijasTest(unittest.TestCase):
    """La autorreparación sigue las hijas de cualquier orquestador, no solo las de la carga."""

    def setUp(self):
        guardado = {k: getattr(na, k) for k in ('registro_fallo', 'gh_json', 'log')}
        self.addCleanup(lambda: [setattr(na, k, v) for k, v in guardado.items()])
        na.log = lambda m: None

    def test_pasos_de_las_hijas_de_la_auditoria(self):
        vistos = []
        na.gh_json = lambda *a: vistos.append(a[2]) or {'jobs': []}
        na.pasos_de_las_ejecuciones('weekly-full-audit.yml', {'databaseId': 1},
                                    '##[error]rota.yml failed (111)', ROOT)
        self.assertEqual(vistos, ['1', '111'])

    def test_varias_hijas_caben_en_el_recorte_del_prompt(self):
        na.registro_fallo = lambda run_id, lineas=250, run=None: 'x' * 24000 + f' fin {run_id}'
        texto = '\n'.join(f'qa-{n}.yml failed ({n})' for n in range(1, 4))
        hijas = na.registro_qa_hijo(texto)
        self.assertLessEqual(len(hijas), 28000)
        for n in range(1, 4):
            self.assertIn(f'--- fallo en qa-{n}.yml', hijas)
            self.assertIn(f'fin {n}', hijas)


if __name__ == '__main__':
    unittest.main()
