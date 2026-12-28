"""Los recuentos del atlas y los veredictos se unen cuando main avanza mientras se monta una tanda (#3384, 28/12)."""
import importlib.util
import json
import subprocess
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _modulo(nombre, ruta):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rr = _modulo('rebase_recuentos', 'scripts/rebase-regenerando.py')
bpi = _modulo('bpi_bloques', 'scripts/build-pagefind-index.py')


def escribe(valor):
    return json.dumps(valor, ensure_ascii=False, indent=1, sort_keys=True) + '\n'


def une(base, main, rama):
    texto = rr.unir_recuento(escribe(base), escribe(main), escribe(rama))
    assert texto == escribe(json.loads(texto))  # mismo formato que main
    return json.loads(texto)


def test_ciudad_arreglada_en_main_y_libros_nuevos_en_la_rama():
    libro = {'id': 'isbn-1', 'fuente': None}
    base = {'fecha': '27', 'ciudades': [{'slug': 'madrid', 'n': 1, 'libros': [libro]}]}
    main = {'fecha': '28', 'ciudades': [{'slug': 'madrid', 'n': 1, 'libros': [{**libro, 'fuente': 'https://a'}]},
                                        {'slug': 'lugo', 'n': 1, 'libros': []}]}
    rama = {'fecha': '28', 'ciudades': [{'slug': 'cuenca', 'n': 1, 'libros': []},
                                        {'slug': 'madrid', 'n': 2, 'libros': [{'id': 'isbn-2', 'fuente': 'https://b'}, libro]}]}
    out = une(base, main, rama)
    assert [c['slug'] for c in out['ciudades']] == ['cuenca', 'madrid', 'lugo']
    madrid = out['ciudades'][1]
    assert madrid['n'] == 2
    assert madrid['libros'] == [{'id': 'isbn-2', 'fuente': 'https://b'}, {'id': 'isbn-1', 'fuente': 'https://a'}]


def test_lo_quitado_por_un_lado_no_vuelve():
    base = {'coincidencias': [{'ciudad': 'Q1', 'libro': 'a', 'regla': 'x'}, {'ciudad': 'Q1', 'libro': 'b', 'regla': 'x'}]}
    main = {'coincidencias': base['coincidencias'][:1]}
    rama = {'coincidencias': [*base['coincidencias'], {'ciudad': 'Q2', 'libro': 'a', 'regla': 'x'}]}
    assert [(f['ciudad'], f['libro']) for f in une(base, main, rama)['coincidencias']] == [('Q1', 'a'), ('Q2', 'a')]


def test_veredictos_una_linea_por_libro():
    linea = rr._una_linea_por_clave
    base, main, rama = {'a': {'v': 1}}, {'a': {'v': 1}, 'b': {'v': 1}}, {'a': {'v': 2}, 'c': {'v': 1}}
    texto = rr.unir_recuento(linea(base), linea(main), linea(rama))
    assert texto == linea({'a': {'v': 2}, 'b': {'v': 1}, 'c': {'v': 1}})


def test_un_veredicto_es_de_un_lado_o_del_otro():
    """Con el género de main y la huella de la rama, el libro no volvería a revisarse nunca."""
    linea = rr._una_linea_por_clave
    base, main, rama = ({'a': {'gen': [g], 'h': h}} for g, h in (('romance', 'b'), ('misterio', 'm'), ('romance', 'r')))
    assert rr.unir_recuento(linea(base), linea(main), linea(rama), rr.VEREDICTOS) == linea(rama)
    assert rr.unir_recuento(linea(base), linea(main), linea({}), rr.VEREDICTOS) == linea(main)
    assert rr.unir_recuento(linea(base), linea(base), linea({}), rr.VEREDICTOS) == linea({})


def test_un_vacio_no_gana_a_un_dato():
    def lado(fuente):
        return {'ciudades': [{'slug': 'a', 'libros': [{'id': 'x', 'fuente': fuente}]}]}
    assert une({'ciudades': []}, lado('https://a'), lado(None)) == lado('https://a')


@pytest.mark.parametrize('cambiada, falla, esperado', [('', False, False), (rr.CIUDADES, False, True), (rr.CIUDADES, True, False)])
def test_las_ciudades_se_recuentan_solo_si_la_rama_trae_las_suyas(monkeypatch, cambiada, falla, esperado):
    ordenes, guiones = [], []

    def py(root, script, *args):
        guiones.append((script, *args))
        if falla:
            raise subprocess.CalledProcessError(1, script)

    monkeypatch.setattr(rr, 'git', lambda *a, **k: ordenes.append(a) or types.SimpleNamespace(stdout=cambiada, returncode=0))
    monkeypatch.setattr(rr.materializar, '_py', py)
    assert rr.recontar_atlas('f' * 40) is esperado
    assert guiones == ([('atlas_ciudades.py', 'construir')] if cambiada else [])
    assert (('checkout', '--', 'data/atlas') in ordenes) is falla


def test_formato_desconocido_lo_resuelve_una_persona():
    assert rr.unir_recuento('{}', '{"a":   1}', '{"b": 1}') is None
    assert rr.unir_recuento(None, '{}', '{}') is None


def test_los_ficheros_reales_se_reescriben_igual():
    """Si alguno cambia de formato, la unión dejaría de funcionar en silencio."""
    for ruta in sorted(rr.RECUENTOS):
        texto = (ROOT / ruta).read_text(encoding='utf-8')
        valor = json.loads(texto)
        otro = {**valor, 'zz-prueba': {'v': 1}}
        assert rr.unir_recuento(texto, texto, json.dumps(otro)) is not None, ruta


def test_buscador_no_pega_bloques():
    pagina = ('<ul><li><p>33,46 €</p></li><li><a href="/x"><span class="catalogue-badge catalogue-badge--proximo">Próximamente'
              '</span><img src="y"></a><a>Por la libre</a></li></ul><script>var a="<p>x</p><p>y</p>";</script><p>con<b>ten</b>ido</p>')
    out = bpi.separate_blocks(pagina)
    assert 'Próximamente</span> <img' in out and '€</p> </li> <li>' in out
    assert '<script>var a="<p>x</p><p>y</p>";</script>' in out
    assert 'con<b>ten</b>ido' in out
    assert bpi.separate_blocks(out) == out
