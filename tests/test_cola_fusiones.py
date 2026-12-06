"""Contrato de la cola de fusiones: main no se mueve durante la carga nocturna de libros.

18/11: la cola local fusionó #1433 con el lote 2 en curso (tope de espera que acababa fusionando) y el publicador
tuvo que cerrar su PR y repetir la CI. Aquí se fija la regla y que toda puesta al día y toda fusión pasan por ella.
"""
import ast
import datetime as dt
import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('cola_fusiones', ROOT / 'scripts/cola_fusiones.py')
cola = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cola)


def a(hhmm):
    h, m = map(int, hhmm.split(':'))
    return dt.datetime(2026, 11, 18, h, m, tzinfo=dt.timezone.utc)


def test_ventana_de_carga_bloquea_aunque_no_haya_carga():
    for hora in ('00:00', '00:17', '03:17', '05:29'):
        assert not cola.main_puede_moverse(a(hora), 0), hora


def test_carga_viva_bloquea_de_dia_y_sin_tope():
    for vivas in (1, 2):
        assert not cola.main_puede_moverse(a('09:00'), vivas)
    assert not cola.main_puede_moverse(a('09:00'), None), 'si gh falla no se sabe si hay carga: no se mueve main'
    assert cola.main_puede_moverse(a('05:30'), 0)
    assert cola.main_puede_moverse(a('23:59'), 0)


def test_crons_de_la_carga_caen_en_la_ventana():
    wf = yaml.safe_load((ROOT / '.github/workflows/reading-catalogue-sync.yml').read_text(encoding='utf-8'))
    disparos = (wf.get('on') or wf.get(True))['schedule']
    inicio, fin = cola.VENTANA_CARGA
    for d in disparos:
        minuto, hora = d['cron'].split()[:2]
        t = dt.time(int(hora), int(minuto))
        assert inicio <= t < fin, f'cron {d["cron"]} fuera de VENTANA_CARGA: amplía la ventana o mueve el cron'


def test_toda_puesta_al_dia_y_fusion_espera_a_main_libre():
    arbol = ast.parse((ROOT / 'scripts/cola_fusiones.py').read_text(encoding='utf-8'))
    for f in (n for n in ast.walk(arbol) if isinstance(n, ast.FunctionDef)):
        espera = None
        for nodo in sorted((n for n in ast.walk(f) if isinstance(n, ast.Call)), key=lambda n: (n.lineno, n.col_offset)):
            nombre = getattr(nodo.func, 'id', getattr(nodo.func, 'attr', ''))
            if nombre == 'esperar_main_libre':
                espera = nodo.lineno
            args = [x.value for x in nodo.args if isinstance(x, ast.Constant)]
            if nombre == 'gh' and ('merge' in args or 'update-branch' in args):
                assert espera is not None, f'{f.name}:{nodo.lineno} mueve main sin esperar_main_libre antes'
                espera = None  # cada movimiento necesita su propia espera (la carga puede empezar entre medias)


def test_estado_checks_requerido_ausente_es_pendiente():
    req = {'A', 'B'}
    assert cola.estado_checks([{'name': 'A', 'status': 'COMPLETED', 'conclusion': 'SUCCESS'}], req) == 'pendiente B'
    rollup = [{'name': 'A', 'status': 'COMPLETED', 'conclusion': 'FAILURE', 'startedAt': '1'},
              {'name': 'A', 'status': 'COMPLETED', 'conclusion': 'SUCCESS', 'startedAt': '2'},
              {'context': 'B', 'state': 'SUCCESS'}]
    assert cola.estado_checks(rollup, req) == 'verde'
    rollup[2] = {'context': 'B', 'state': 'FAILURE'}
    assert cola.estado_checks(rollup, req) == 'roja B=FAILURE'



# --- CI-023: la cola no fusiona con una rama vieja ni convierte un estado inseguro en éxito -------------------------
import subprocess  # noqa: E402
import types  # noqa: E402

import pytest  # noqa: E402

HEAD, MAIN = 'a' * 40, 'b' * 40


class GhFalso:
    """Responde a las llamadas de procesar(); `fotos` son las lecturas sucesivas de la PR (head, estado, main, atrás)."""

    def __init__(self, fotos, update_rc=0, checks='verde', merge_rc=0):
        self.fotos, self.update_rc, self.checks, self.merge_rc = list(fotos), update_rc, checks, merge_rc
        self.actual = None
        self.llamadas = []

    def __call__(self, *args, check=True):
        self.llamadas.append(args)
        out, rc = '', 0
        if args[:2] == ('pr', 'update-branch'):
            rc = self.update_rc
        elif args[:2] == ('pr', 'view'):
            self.actual = self.fotos.pop(0) if len(self.fotos) > 1 else self.fotos[0]
            out = '{"headRefOid": "%s", "mergeStateStatus": "%s", "baseRefName": "main"}' % self.actual[:2]
        elif args[0] == 'api' and '/commits/' in args[1]:
            out = self.actual[2]
        elif args[0] == 'api' and '/compare/' in args[1]:
            out = str(self.actual[3])
        elif args[:2] == ('pr', 'merge'):
            rc = self.merge_rc
        return types.SimpleNamespace(returncode=rc, stdout=out, stderr='error simulado' if rc else '')

    def fusiono(self):
        return any(a[:2] == ('pr', 'merge') for a in self.llamadas)


@pytest.fixture
def entorno(monkeypatch, tmp_path):
    def montar(falso):
        monkeypatch.setattr(cola, 'gh', falso)
        monkeypatch.setattr(cola, 'estado_pr', lambda n: falso.checks)
        monkeypatch.setattr(cola, 'esperar_main_libre', lambda que, plazo=None: None)
        monkeypatch.setattr(cola.time, 'sleep', lambda s: None)
        monkeypatch.setattr(cola, 'LOG', tmp_path / 'cola.log')
        monkeypatch.setattr(cola, 'ROJAS', tmp_path / 'rojas.txt')
        return falso
    return montar


def test_camino_normal_fusiona_con_la_cabeza_validada(entorno):
    g = entorno(GhFalso([(HEAD, 'CLEAN', MAIN, 0)]))
    assert cola.procesar(7) == 'fusionada'
    merge = [a for a in g.llamadas if a[:2] == ('pr', 'merge')][0]
    assert merge[merge.index('--match-head-commit') + 1] == HEAD


@pytest.mark.parametrize('fotos, update_rc, motivo', [
    ([(HEAD, 'BEHIND', MAIN, 3)], 1, 'update-branch falló'),          # update-branch falla y sigue atrasada
    ([(HEAD, 'UNKNOWN', MAIN, 0)], 1, 'update-branch falló'),         # falla y no consta al día
    ([(HEAD, 'CLEAN', MAIN, 2)], 0, 'por detrás'),                     # strict=false: CLEAN pero atrasada
    ([(HEAD, 'DIRTY', MAIN, 0)], 0, 'DIRTY'),
    ([(HEAD, 'BEHIND', MAIN, 0)], 0, 'BEHIND'),
    ([(HEAD, 'UNKNOWN', MAIN, 0)], 0, 'UNKNOWN'),
    ([(HEAD, 'BLOCKED', MAIN, 0)], 0, 'BLOCKED'),
    ([(HEAD, 'CLEAN', MAIN, 0), (HEAD, 'CLEAN', MAIN, 0), (HEAD, 'CLEAN', 'c' * 40, 0)], 0, 'main avanzó'),
    ([(HEAD, 'CLEAN', MAIN, 0), ('d' * 40, 'CLEAN', MAIN, 0)], 0, 'cabeza cambió'),   # checks de otro SHA
])
def test_estado_inseguro_difiere_y_no_fusiona(entorno, fotos, update_rc, motivo):
    g = entorno(GhFalso(fotos, update_rc=update_rc))
    with pytest.raises(cola.Diferida, match=motivo):
        cola.procesar(7)
    assert not g.fusiono()


def test_update_branch_falla_pero_ya_estaba_al_dia_sigue(entorno):
    g = entorno(GhFalso([(HEAD, 'CLEAN', MAIN, 0)], update_rc=1))
    assert cola.procesar(7) == 'fusionada'
    assert g.fusiono()


def test_merge_rechazado_difiere(entorno):
    entorno(GhFalso([(HEAD, 'CLEAN', MAIN, 0)], merge_rc=1))
    with pytest.raises(cola.Diferida, match='merge falló'):
        cola.procesar(7)


def test_checks_rojos_apartan_y_pendientes_difieren(entorno):
    entorno(GhFalso([(HEAD, 'CLEAN', MAIN, 0)], checks='roja X=FAILURE'))
    assert cola.procesar(7) == 'apartada'
    g = entorno(GhFalso([(HEAD, 'CLEAN', MAIN, 0)], checks='pendiente X'))
    with pytest.raises(cola.Diferida, match='sin terminar'):
        cola.procesar(7)
    assert not g.fusiono()


def test_diferida_conserva_la_pr_en_cola_y_sale_con_codigo_propio(monkeypatch, tmp_path):
    lista = tmp_path / 'cola.txt'
    lista.write_text('7\n8\n', encoding='utf-8')
    monkeypatch.setattr(cola, 'LISTA', lista)
    monkeypatch.setattr(cola, 'LOG', tmp_path / 'cola.log')

    def diferir(n):
        raise cola.Diferida('main avanzó')
    monkeypatch.setattr(cola, 'procesar', diferir)
    assert cola.bucle() == cola.DIFERIDA != 0
    assert lista.read_text(encoding='utf-8').split() == ['7', '8']


def test_espera_de_main_libre_tiene_plazo(monkeypatch, tmp_path):
    monkeypatch.setattr(cola, 'cargas_vivas', lambda: 1)
    monkeypatch.setattr(cola, 'LOG', tmp_path / 'cola.log')
    monkeypatch.setattr(cola.time, 'sleep', lambda s: None)
    with pytest.raises(cola.Diferida, match='no quedó libre'):
        cola.esperar_main_libre('fusiono #7', plazo=0)


def test_gh_colgado_no_espera_para_siempre(monkeypatch):
    def colgado(*a, **k):
        assert k.get('timeout') == cola.GH_TIMEOUT
        raise subprocess.TimeoutExpired(a[0], k['timeout'])
    monkeypatch.setattr(cola.subprocess, 'run', colgado)
    with pytest.raises(RuntimeError, match='sin respuesta'):
        cola.gh('pr', 'view', '7')
