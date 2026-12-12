import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import texto_proveedores as tp  # noqa: E402


class Reloj:
    def __init__(self):
        self.t = 1000.0
        self.dormido = []

    def ahora(self):
        return self.t

    def dormir(self, s):
        self.dormido.append(s)
        self.t += s


def entorno(monkeypatch, funciones):
    monkeypatch.setattr(tp, 'PROVEEDORES', {n: (f, ('K_' + n,)) for n, f in funciones.items()})
    return {'K_' + n: 'x' for n in funciones}


def test_429_rota_al_siguiente_y_no_reintenta_el_aparcado(monkeypatch, tmp_path):
    llamadas = []

    def a(env, prompt, maximo):
        llamadas.append('a')
        raise tp.Limite(30)

    def b(env, prompt, maximo):
        llamadas.append('b')
        return 'ok-b', {'completion_tokens': 7}, {}

    env = entorno(monkeypatch, {'a': a, 'b': b})
    con = tp.abrir(tmp_path / 'c.sqlite3')
    tp.encolar(con, '1', 'p')
    tp.encolar(con, '2', 'p')
    r = Reloj()
    assert tp.procesar(con, env, ahora=r.ahora, dormir=r.dormir, log=lambda *_: None) == 2
    assert llamadas == ['a', 'b', 'b']  # a queda aparcado 30 s: el segundo trabajo ni lo intenta
    assert con.execute("SELECT proveedor, respuesta, tokens_salida FROM trabajos WHERE id='1'").fetchone() == ('b', 'ok-b', 7)


def test_todos_aparcados_espera_el_retry_after(monkeypatch, tmp_path):
    estado = {'n': 0}

    def a(env, prompt, maximo):
        estado['n'] += 1
        if estado['n'] == 1:
            raise tp.Limite(12)
        return 'ok', {}, {}

    env = entorno(monkeypatch, {'a': a})
    con = tp.abrir(tmp_path / 'c.sqlite3')
    tp.encolar(con, '1', 'p')
    r = Reloj()
    assert tp.procesar(con, env, ahora=r.ahora, dormir=r.dormir, log=lambda *_: None) == 1
    assert r.dormido and 12 <= r.dormido[0] <= 13


def test_espera_larga_corta_la_pasada_y_la_cola_persiste(monkeypatch, tmp_path):
    def a(env, prompt, maximo):
        raise tp.Limite(7200)

    env = entorno(monkeypatch, {'a': a})
    con = tp.abrir(tmp_path / 'c.sqlite3')
    tp.encolar(con, '1', 'p')
    r = Reloj()
    assert tp.procesar(con, env, espera_max=900, ahora=r.ahora, dormir=r.dormir, log=lambda *_: None) == 0
    assert r.dormido == []
    assert con.execute("SELECT estado FROM trabajos WHERE id='1'").fetchone() == ('pendiente',)


def test_error_que_no_es_429_no_se_reintenta_en_el_mismo_proveedor(monkeypatch, tmp_path):
    n = {'a': 0}

    def a(env, prompt, maximo):
        n['a'] += 1
        raise tp.Fallo('HTTP 500')

    env = entorno(monkeypatch, {'a': a})
    con = tp.abrir(tmp_path / 'c.sqlite3')
    tp.encolar(con, '1', 'p')
    r = Reloj()
    tp.procesar(con, env, ahora=r.ahora, dormir=r.dormir, log=lambda *_: None)
    assert n['a'] == 1
    assert con.execute("SELECT estado FROM trabajos WHERE id='1'").fetchone() == ('fallido',)


def test_espera_lee_retry_after_y_el_texto_del_cuerpo():
    assert tp._espera({'Retry-After': '17'}) == 17
    assert abs(tp._espera({}, 'Please try again in 1m2.5s.') - 62.5) < 0.01
    assert tp._espera({}, 'retry in 8.28s') == 8.28
    assert tp._espera({}, '') == 60.0


def test_sin_clave_el_proveedor_queda_desactivado(monkeypatch):
    monkeypatch.setattr(tp, 'PROVEEDORES', {'a': (None, ('K_a',)), 'b': (None, ('K_b',))})
    assert tp.activos({'K_a': 'x'}) == ['a']
    assert tp.activos({'K_a': 'x', 'K_b': 'y', 'TEXTO_PROVEEDORES': 'b'}) == ['b']
