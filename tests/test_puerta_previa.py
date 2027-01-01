"""Contrato de scripts/puerta_previa.py: qué contratos elige para un cambio dado.

Los dos fallos de #1924 (07/12/2026) son el caso de prueba: un workflow nuevo debe alcanzar al contrato del
registro de departamentos aunque este no nombre el workflow, y un test tocado se elige siempre.
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import puerta_previa  # noqa: E402
pp = puerta_previa


def _repo(raiz: Path, ficheros: dict) -> Path:
    for ruta, texto in ficheros.items():
        (raiz / ruta).parent.mkdir(parents=True, exist_ok=True)
        (raiz / ruta).write_text(texto, encoding='utf-8')
    return raiz


def test_workflow_nuevo_alcanza_registro_y_transversales(tmp_path: Path) -> None:
    raiz = _repo(tmp_path, {
        'scripts/empleados_latido.py': "WF = ROOT / '.github' / 'workflows'\n",
        'tests/test_empleados_registro.py': 'import empleados_latido\n',
        'tests/test-recorre.py': "for f in Path('.github/workflows').glob('*.yml'): pass\n",
        'tests/test_ajeno.py': 'import json\n',
    })
    elegidos = puerta_previa.elegir(['.github/workflows/metodo-semanal.yml'], raiz)
    assert 'tests/test_empleados_registro.py' in elegidos, elegidos
    assert 'tests/test-recorre.py' in elegidos
    assert 'tests/test_ajeno.py' not in elegidos


def test_tocado_y_modulo_por_import(tmp_path: Path) -> None:
    raiz = _repo(tmp_path, {
        'scripts/agente/guarda.py': '',
        'scripts/cola_fusiones.py': '',
        'tests/test_corte_generados.py': '',
        'tests/test_guarda.py': 'from agente import guarda\n',
        'tests/test_cola.py': 'import cola_fusiones\n',
        # «guarda» suelto es una palabra corriente: no basta para elegir el contrato.
        'tests/test_palabra.py': '# se guarda el estado\n',
    })
    elegidos = puerta_previa.elegir(['tests/test_corte_generados.py', 'scripts/agente/guarda.py',
                                     'scripts/cola_fusiones.py'], raiz)
    assert elegidos['tests/test_corte_generados.py'] == 'tocado'
    assert 'tests/test_guarda.py' in elegidos and 'tests/test_cola.py' in elegidos
    assert 'tests/test_palabra.py' not in elegidos


def test_js_publico_corre_los_verificadores_que_la_pr_ya_no_corre(tmp_path: Path) -> None:
    """#1996 (09/12): un evento de analítica nuevo en v1-shell.js sin registrar solo lo vio la carcasa tras fusionar."""
    raiz = _repo(tmp_path, {'tests/test_ajeno.py': 'import json\n'})
    elegidos = puerta_previa.elegir(['assets/v1-shell.js'], raiz)
    assert 'scripts/check-analytics-taxonomy.py --check --solo-versionados' in elegidos, elegidos
    assert 'scripts/check-runtime-scoping.py' in elegidos
    registro = puerta_previa.elegir(['data/analytics-events.json'], raiz)
    assert list(registro) == ['scripts/check-analytics-taxonomy.py --check --solo-versionados'], registro
    assert not puerta_previa.elegir(['assets/reading-catalogue.css', 'assets/sub/x.js'], raiz)


def test_trozo_del_catalogo_corre_los_contratos_de_lote_aunque_se_recorte(tmp_path: Path) -> None:
    """#3218 (26/12): 256 sinopsis recuperadas en libros/*.json entraron con la PR en verde y 15 eran de otra obra de
    otro autor; el contrato (que nombra data/reading-catalogue.json) no se eligió y main quedó en rojo."""
    raiz = _repo(tmp_path, {c: "store.load(ROOT / 'data/reading-catalogue.json')\n"
                            for c in puerta_previa.CONTRATOS_DE_LOTE} | {'tests/test_ajeno.py': 'import json\n'})
    elegidos = puerta_previa.elegir(['data/reading-catalogue/libros/09.json'], raiz)
    assert set(elegidos) == set(puerta_previa.CONTRATOS_DE_LOTE), elegidos
    muchos = {**elegidos, **{f'tests/test_x{i}.py': 'nombra scripts/a.py' for i in range(30)}}
    propios, _ = puerta_previa.recortar(muchos, raiz, limite=1)
    assert set(puerta_previa.CONTRATOS_DE_LOTE) <= set(propios), propios
    assert not puerta_previa.elegir(['data/reading-catalogue/indice.json', 'data/otra/libros/09.json'], raiz)


def test_fichero_de_carpeta_recorrida_elige_su_contrato(tmp_path: Path) -> None:
    """#2076 (10/12): el ADR 0005 sin «## Alternativas» solo lo vio test_lecciones en la CI."""
    raiz = _repo(tmp_path, {'tests/test_lecciones.py': "carpeta = RAIZ / 'docs' / 'decisiones'\n",
                            'tests/test_barra.py': "Path('docs/decisiones').glob('*.md')\n",
                            'tests/test_docs.py': "Path('docs').glob('*.md')\n",
                            'tests/test_ajeno.py': 'import json\n'})
    elegidos = puerta_previa.elegir(['docs/decisiones/0005-x.md'], raiz)
    assert elegidos.get('tests/test_lecciones.py') == 'recorre docs/decisiones/', elegidos
    assert 'tests/test_barra.py' in elegidos
    assert 'tests/test_docs.py' not in elegidos and 'tests/test_ajeno.py' not in elegidos
    assert not puerta_previa.elegir(['docs/decisiones-viejas/x.md'], raiz)


def test_py_modificado_corre_los_trinquetes_de_su_carpeta(tmp_path: Path) -> None:
    """#2000 (09/12): un `git ls-files` suelto en un script ya existente solo lo vio el trinquete en la CI."""
    raiz = _repo(tmp_path, {'tests/test_trinquete.py': "for f in (ROOT / 'scripts').rglob('*.py'): pass\n",
                            'tests/test_ajeno.py': 'import json\n'})
    elegidos = puerta_previa.elegir(['scripts/viejo.py'], raiz)
    assert elegidos.get('tests/test_trinquete.py') == 'recorre scripts/ y cambia un fichero suyo', elegidos
    assert 'tests/test_ajeno.py' not in elegidos
    assert 'tests/test_trinquete.py' not in puerta_previa.elegir(['scripts/datos.json'], raiz)


def test_fichero_tocado_en_qa_o_assets_elige_los_contratos_que_recorren_la_carpeta(tmp_path: Path) -> None:
    """#2381 (17/12): un .mjs tocado en qa/ no arrastraba test_salida_qa_js.py (RECORRE_CARPETA solo cubria scripts/tests)."""
    raiz = _repo(tmp_path, {'tests/test_salida_qa_js.py': "for f in (ROOT / 'qa').glob('*.mjs'): pass\n",
                            'tests/test_assets.py': "for f in Path('assets').rglob('*.js'): pass\n",
                            'tests/test_ajeno.py': 'import json\n'})
    qa = puerta_previa.elegir(['qa/recorrido-clics-escritorio.mjs'], raiz)
    # 23/12: el .mjs de qa/ también lanza el lint (no-undef), que no vio el `s` sin declarar de recorrido-bugs-movil.
    assert qa == {'tests/test_salida_qa_js.py': 'recorre qa/ y cambia un fichero suyo',
                  'scripts/check-js-lint.py': 'verificador tras fusionar (ADR 0003), toca qa/recorrido-clics-escritorio.mjs'}, qa
    assets = puerta_previa.elegir(['assets/x.js'], raiz)
    assert assets.get('tests/test_assets.py') == 'recorre assets/ y cambia un fichero suyo', assets
    assert 'tests/test_ajeno.py' not in assets


def test_claves_de_un_modulo_de_paquete() -> None:
    assert puerta_previa.claves('scripts/agente/guarda.py') == [
        'scripts/agente/guarda.py', 'agente.guarda', 'from agente import guarda']
    assert puerta_previa.claves('data/expertos.json') == ['data/expertos.json', 'expertos.json']


def test_umbral_se_calcula_con_hilos_y_duracion_media(tmp_path: Path) -> None:
    """pp1 (17/12): #2425 listó 239 contratos y la puerta tardó >10 min; el umbral sale del tiempo, no es fijo."""
    pp = puerta_previa
    assert pp.umbral(8, 30.0) == pp.PRESUPUESTO_S * 8 // 30
    assert pp.umbral(8, 10.0) > pp.umbral(8, 30.0) > pp.umbral(4, 30.0)
    assert pp.umbral(1, 10_000.0) == pp.UMBRAL_MINIMO
    assert pp.duracion_media(tmp_path / 'no_existe.json') == pp.DURACION_DEFECTO_S
    pp.anotar_duraciones([10.0, 10.0], tmp_path / 'd.json')
    assert pp.duracion_media(tmp_path / 'd.json') == 10.0
    pp.anotar_duraciones([30.0], tmp_path / 'd.json')
    assert pp.duracion_media(tmp_path / 'd.json') == 20.0
    (tmp_path / 'roto.json').write_text('{', encoding='utf-8')
    assert pp.duracion_media(tmp_path / 'roto.json') == pp.DURACION_DEFECTO_S


def test_recortar_deja_lo_tocado_y_antes_de_cada_push(tmp_path: Path) -> None:
    raiz = _repo(tmp_path, {'tests/test_git_rutas_nul.py': '', 'tests/test_gh_listas.py': ''})
    elegidos = {f'tests/test_x{i}.py': 'nombra scripts/a.py' for i in range(7)}
    elegidos['tests/test_propio.py'] = 'tocado'
    elegidos['scripts/check-runtime-scoping.py'] = 'verificador tras fusionar (ADR 0003), toca assets/a.js'
    propios, delegados = puerta_previa.recortar(elegidos, raiz)
    assert set(propios) == {'tests/test_propio.py', 'scripts/check-runtime-scoping.py',
                            'tests/test_git_rutas_nul.py', 'tests/test_gh_listas.py'}, propios
    assert propios['tests/test_git_rutas_nul.py'] == 'ANTES DE CADA PUSH'
    assert delegados == 7


def test_recortar_llena_el_umbral_con_workflows_y_lo_que_nombra_lo_tocado(tmp_path: Path) -> None:
    """#2461 (18/12): test_workflow_policy y el contrato que nombraba el script tocado se delegaron y fallaron en CI."""
    raiz = _repo(tmp_path, {})
    elegidos = {f'tests/test_x{i}.py': 'nombra scripts/a.py' for i in range(5)}
    elegidos['tests/test_workflow_policy.py'] = 'recorre los workflows'
    elegidos['tests/test_lejos.py'] = 'importa b'
    elegidos['tests/test_propio.py'] = 'tocado'
    propios, delegados = puerta_previa.recortar(elegidos, raiz, 4)
    assert set(propios) == {'tests/test_propio.py', 'tests/test_workflow_policy.py', 'tests/test_x0.py', 'tests/test_x1.py'}
    assert delegados == 4
    assert 'tests/test_lejos.py' not in puerta_previa.recortar(elegidos, raiz, 100)[0]


def test_recortar_no_delega_la_norma_de_los_workflows(tmp_path: Path) -> None:
    """29/12: con el cupo lleno de contratos tocados, el de los workflows se quedaba fuera."""
    elegidos = {f'tests/test_p{i}.py': 'tocado' for i in range(5)}
    elegidos['tests/test_workflow_policy.py'] = 'recorre los workflows'
    assert 'tests/test_workflow_policy.py' in puerta_previa.recortar(elegidos, _repo(tmp_path, {}), 3)[0]


def test_recortar_prefiere_los_contratos_de_lo_que_nombran_pocos(tmp_path: Path) -> None:
    """26/12: en #3198 el contrato de un módulo pequeño quedaba detrás de los 40 del lector de Amazon."""
    elegidos = {f'tests/test_a{i}.py': 'nombra scripts/grande.py' for i in range(9)}
    elegidos['tests/test_z.py'] = 'nombra scripts/pequeno.py'
    assert 'tests/test_z.py' in puerta_previa.recortar(elegidos, _repo(tmp_path, {}), 2)[0]


def test_recortar_pone_delante_la_prueba_propia(tmp_path: Path) -> None:
    """#3600 (31/12): reading-texts.py rompió test_reading_texts_relevo, delegado por ir detrás en el alfabeto."""
    elegidos = {f'tests/test_a{i}.py': 'nombra scripts/reading-texts.py' for i in range(30)}
    elegidos['tests/test_reading_texts_relevo.py'] = 'nombra scripts/reading-texts.py'
    elegidos['tests/test_otro.py'] = 'nombra scripts/otro_script.py'
    assert 'tests/test_reading_texts_relevo.py' in puerta_previa.recortar(elegidos, _repo(tmp_path, {}), 1)[0]


def test_recortar_no_olvida_los_que_recorren_la_carpeta(tmp_path: Path) -> None:
    """#3216 (26/12): un servidor nuevo en qa/ rompió el contrato que recorre qa/ y la PR salió en verde."""
    elegidos = {f'tests/test_a{i}.py': 'nombra scripts/grande.py' for i in range(9)}
    elegidos['tests/test_servidores.py'] = 'recorre qa/ y hay ficheros nuevos'
    assert 'tests/test_servidores.py' in puerta_previa.recortar(elegidos, _repo(tmp_path, {}), 2)[0]


def _con_contrato(tmp_path: Path, monkeypatch, en_base: str, ahora: str) -> None:
    raiz = _repo(tmp_path, {'tests/test_algo.py': en_base, 'data/x.json': '{}', 'assets/x.css': '',
                            'scripts/run-unittest-contract.py': 'import runpy, sys\nrunpy.run_path(sys.argv[1])\n'})
    for orden in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 'base'], ['branch', 'base']):
        subprocess.run(['git', '-c', 'user.name=x', '-c', 'user.email=x@example.com', '-c', 'commit.gpgsign=false', *orden],
                       cwd=raiz, check=True)
    (raiz / 'tests/test_algo.py').write_text(ahora, encoding='utf-8')
    monkeypatch.setattr(puerta_previa, 'raiz_actual', lambda: raiz)
    monkeypatch.setattr(puerta_previa, 'tocados', lambda base, cwd: (['scripts/a.py'], []))
    monkeypatch.setattr(puerta_previa, 'elegir', lambda rutas, r, nuevos: {'tests/test_algo.py': 'tocado'})


def test_contra_base_no_para_por_lo_que_ya_fallaba(tmp_path: Path, monkeypatch, capsys) -> None:
    _con_contrato(tmp_path, monkeypatch, 'raise SystemExit(1)\n', 'raise SystemExit(1)\n')
    assert puerta_previa.main(['--base', 'base', '-j', '1']) == 1
    assert puerta_previa.main(['--base', 'base', '-j', '1', '--contra-base']) == 0
    assert 'ya fallan en base' in capsys.readouterr().out


def test_el_aviso_de_lo_generado_dice_el_motivo(tmp_path: Path, monkeypatch, capsys) -> None:
    """29/12, #3454: test_catalogue_index salió como aviso sin una línea de por qué."""
    falla = "print('falta recomendaciones/x.json: esperado 7')\nraise SystemExit(1)\n"
    _con_contrato(tmp_path, monkeypatch, 'pass\n', falla)
    assert puerta_previa.main(['--base', 'base', '-j', '1']) == 0
    assert 'esperado 7' in capsys.readouterr().out


def test_contra_base_para_por_lo_que_rompe_la_pr(tmp_path: Path, monkeypatch) -> None:
    _con_contrato(tmp_path, monkeypatch, 'pass\n', 'raise SystemExit(1)\n')
    assert puerta_previa.main(['--base', 'base', '-j', '1', '--contra-base']) == 1


def _salida_unittest(*fallos: str) -> str:
    return ''.join(f"print('=' * 70)\nprint({f!r})\n" for f in fallos) + 'raise SystemExit(1)\n'


def test_contra_base_un_contrato_ya_rojo_no_tapa_otra_prueba(tmp_path: Path, monkeypatch) -> None:
    """Un contrato que ya fallaba en main daba por heredado cualquier fallo nuevo suyo."""
    _con_contrato(tmp_path, monkeypatch, _salida_unittest('ERROR: test_a (m.T)'),
                  _salida_unittest('ERROR: test_a (m.T)', 'FAIL: test_b (m.T)'))
    assert puerta_previa.main(['--base', 'base', '-j', '1', '--contra-base']) == 1


def test_contra_base_lo_generado_no_tapa_otra_prueba(tmp_path: Path, monkeypatch) -> None:
    generado = 'ERROR: test_a (m.T)\nfalta recomendaciones/index.html'
    _con_contrato(tmp_path, monkeypatch, _salida_unittest(generado),
                  _salida_unittest(generado, 'FAIL: test_b (m.T)'))
    assert puerta_previa.main(['--base', 'base', '-j', '1', '--contra-base']) == 1


def test_recortar_reparte_el_cupo_entre_motivos(tmp_path: Path) -> None:
    """29/12, #3467: los contratos de workflows llenaron el cupo y el del JS tocado no se corrió."""
    elegidos = {f'tests/test_a{i:02}.py': 'recorre los workflows' for i in range(50)}
    elegidos |= {f'tests/test_z{i:02}.py': 'nombra assets/a.js' for i in range(60)}
    propios, _ = puerta_previa.recortar(elegidos, _repo(tmp_path, {}), 20)
    assert sum(m == 'nombra assets/a.js' for m in propios.values()) == 10, propios


def test_main_delega_en_actions_por_encima_del_umbral(tmp_path: Path, monkeypatch, capsys) -> None:
    """El mensaje y el recorte: con más contratos que el umbral solo se listan los propios; --completa lo fuerza."""
    raiz = _repo(tmp_path, {'tests/test_git_rutas_nul.py': ''})
    elegidos = {f'tests/test_x{i}.py': 'nombra scripts/a.py' for i in range(50)}
    elegidos['tests/test_propio.py'] = 'tocado'
    monkeypatch.setattr(puerta_previa, 'raiz_actual', lambda: raiz)
    monkeypatch.setattr(puerta_previa, 'tocados', lambda base, cwd: (['scripts/a.py'], []))
    monkeypatch.setattr(puerta_previa, 'elegir', lambda rutas, r, nuevos: dict(elegidos))
    monkeypatch.setattr(puerta_previa, 'duracion_media', lambda fichero=None: 30.0)
    assert puerta_previa.main(['--lista', '-j', '1']) == 0          # umbral = 480 // 30 = 16 < 51
    salida = capsys.readouterr().out
    assert 'RESTO DELEGADO A ACTIONS (36 contratos)' in salida, salida   # 16 en local: 2 propios + 14 que nombran (de 51)
    assert 'tests/test_propio.py' in salida and 'tests/test_git_rutas_nul.py' in salida
    assert 'tests/test_x1.py' in salida and 'tests/test_x9.py' not in salida
    assert puerta_previa.main(['--lista', '-j', '1', '--completa']) == 0
    completa = capsys.readouterr().out
    assert 'DELEGADO' not in completa and 'tests/test_x1.py' in completa
    assert puerta_previa.main(['--lista', '-j', '8']) == 0          # umbral = 128 > 51: todo en local
    assert 'DELEGADO' not in capsys.readouterr().out




def test_los_hilos_caben_en_la_memoria_libre() -> None:
    """24/12: 12 contratos a la vez dejaban el equipo sin RAM."""
    pp = puerta_previa
    assert pp.hilos_que_caben(12, 0.6) == 1
    assert pp.hilos_que_caben(12, 4.0) == 4
    assert pp.hilos_que_caben(4, 30.0) == 4
    assert pp.hilos_que_caben(12, None) == 12
    assert (pp.memoria_libre_gb() or 1) > 0


def test_una_pagina_se_nombra_por_su_carpeta():
    """27/12, #3262: «index.html» a secas elegía 587 contratos."""
    assert pp.claves('convocatorias-escritores/index.html') == ['convocatorias-escritores/index.html', 'convocatorias-escritores']
    assert pp.claves('index.html') == ['index.html', 'index.html']
    assert not any(pp._nombra("ROOT / 'autor/index.html'", c) for c in pp.claves('convocatorias-escritores/index.html'))
    assert any(pp._nombra("ROOT / 'convocatorias-escritores' / 'index.html'", c) for c in pp.claves('convocatorias-escritores/index.html'))


def test_al_agotar_el_plazo_no_quedan_nietos(tmp_path, monkeypatch):
    """Un contrato cortado deja de trabajar del todo: el nieto no llega a escribir su testigo."""
    import time
    testigo = tmp_path / 'vivo.txt'
    nieto = f"import time, pathlib; time.sleep(4); pathlib.Path({str(testigo)!r}).write_text('x')"
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'test-lento.py').write_text(
        f'import subprocess, sys\nsubprocess.run([sys.executable, "-c", {nieto!r}])\n', encoding='utf-8')
    monkeypatch.setattr(pp, 'PLAZO_S', 2)
    _, rc, _, _ = pp.correr_uno('tests/test-lento.py', tmp_path, tmp_path)
    assert rc == 124
    time.sleep(4)
    assert not testigo.exists()


def test_la_puerta_no_construye_la_web_en_actions(tmp_path, monkeypatch):
    import pytest
    import arbol_publicado
    subprocess.run(['git', 'init', '-q', str(tmp_path)], check=True)
    (tmp_path / 'scripts').mkdir()
    (tmp_path / 'scripts' / 'materializar_generados.py').write_text('raise SystemExit(3)\n', encoding='utf-8')
    monkeypatch.setenv('GITHUB_ACTIONS', 'true')
    monkeypatch.setenv('WEB_ESCRITOR_LLAMANTE', 'puerta_previa')
    with pytest.raises(RuntimeError) as aviso:
        arbol_publicado._materializar_si_falta(tmp_path)
    assert pp.LEE_GENERADO.search(str(aviso.value))


def test_el_recuento_final_sigue_a_sus_subpruebas() -> None:
    raya = '=' * 70 + '\n'
    sub = raya + "FAIL: test_a (m.C.test_a) (page='recomendaciones/libros/x/index.html')\nfalta ficha\n"
    eco = raya + 'FAIL: test_a (m.C.test_a)\nAssertionError: 0 not greater than 0 : No se revisó ninguna autoría\n'
    assert puerta_previa.solo_falta_lo_generado(sub + eco)
    assert not puerta_previa.solo_falta_lo_generado(eco)
    for malo in ('FAIL: test_a (m.C.test_a) (page=2)\nautor distinto\n', 'FAIL: test_b (m.C.test_b)\nrota\n'):
        assert not puerta_previa.solo_falta_lo_generado(sub + eco + raya + malo), malo


if __name__ == '__main__':
    import tempfile
    for prueba in (test_workflow_nuevo_alcanza_registro_y_transversales, test_tocado_y_modulo_por_import,
                   test_js_publico_corre_los_verificadores_que_la_pr_ya_no_corre,
                   test_py_modificado_corre_los_trinquetes_de_su_carpeta):
        with tempfile.TemporaryDirectory() as d:
            prueba(Path(d))
    test_claves_de_un_modulo_de_paquete()
    print('ok test_puerta_previa')
