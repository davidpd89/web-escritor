"""Cola y respaldo bajo las reservas reales: sin red, navegador ni claves."""
import importlib.util
import json
import os
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import texto_proveedores as tp

spec = importlib.util.spec_from_file_location('texts_router_test', ROOT / 'scripts/reading-texts.py')
texts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(texts)


def entorno(monkeypatch, fn):
    monkeypatch.setattr(tp, 'PROVEEDORES', {'a': (fn, ('K',))})
    return {'K': 'prueba'}


def test_dos_conexiones_no_envian_el_mismo_trabajo(monkeypatch, tmp_path):
    dentro, salir = threading.Event(), threading.Event()
    llamadas, errores = [], []
    db = tmp_path / 'cola.db'

    def proveedor(*_):
        llamadas.append(1)
        dentro.set()
        assert salir.wait(10)
        return 'ok', {}, {}

    env = entorno(monkeypatch, proveedor)
    with closing(tp.abrir(db)) as con:
        tp.encolar(con, 'uno', 'p')

    def trabajador():
        try:
            with closing(tp.abrir(db)) as con:
                tp.procesar(con, env)
        except BaseException as exc:
            errores.append(exc)

    hilo = threading.Thread(target=trabajador)
    hilo.start()
    try:
        assert dentro.wait(10)
        with closing(tp.abrir(db)) as con:
            assert con.execute('SELECT estado FROM trabajos').fetchone() == ('en_curso',)
            assert tp.procesar(con, env) == 0
    finally:
        salir.set()
        hilo.join(10)
    assert not hilo.is_alive()
    assert not errores
    assert llamadas == [1]


def test_reinicio_no_roba_trabajo_con_resultado_desconocido(monkeypatch, tmp_path):
    fn = mock.Mock(return_value=('ok', {}, {}))
    env = entorno(monkeypatch, fn)
    db = tmp_path / 'cola.db'
    with closing(tp.abrir(db)) as con:
        tp.encolar(con, 'uno', 'p')
        assert tp.reclamar(con)
    with closing(tp.abrir(db)) as con:
        assert tp.procesar(con, env) == 0
    fn.assert_not_called()


def test_id_no_puede_ocultar_otro_prompt(tmp_path):
    with closing(tp.abrir(tmp_path / 'cola.db')) as con:
        tp.encolar(con, 'uno', 'p')
        with pytest.raises(ValueError):
            tp.encolar(con, 'uno', 'otro')


def test_adaptador_no_despacha_pendientes_ajenos_y_conserva_turnos(monkeypatch, tmp_path):
    prompts = []

    def proveedor(_env, prompt, _maximo):
        prompts.append(json.loads(prompt))
        return 'respuesta', {}, {}

    env = entorno(monkeypatch, proveedor)
    db = tmp_path / 'cola.db'
    with closing(tp.abrir(db)) as con:
        tp.encolar(con, 'ajeno', 'no enviar')
    send = tp.make_send(db, env)
    send('inicio', 0, 1, lambda _a, n: 'corrección' if n == 1 else None)
    assert len(prompts) == 2
    assert [m['role'] for m in prompts[1]] == ['user', 'assistant', 'user']
    with closing(tp.abrir(db)) as con:
        assert con.execute("SELECT estado FROM trabajos WHERE id='ajeno'").fetchone() == ('pendiente',)


def test_429_cancela_turno_antes_de_liberar_libros(monkeypatch, tmp_path):
    from llm_api import SinCupo

    def proveedor(*_):
        raise tp.Limite(3600)

    env = entorno(monkeypatch, proveedor)
    db = tmp_path / 'cola.db'
    with pytest.raises(SinCupo) as exc:
        tp.make_send(db, env)('inicio', 0, 1, lambda *_: None)
    assert exc.value.segundos > 3500
    with closing(tp.abrir(db)) as con:
        assert con.execute('SELECT estado FROM trabajos').fetchone() == ('cancelado',)
        assert tp.procesar(con, env) == 0


def test_429_del_adaptador_no_abre_ventana_reclamable(monkeypatch, tmp_path):
    from llm_api import SinCupo

    def proveedor(*_):
        raise tp.Limite(3600)

    env = entorno(monkeypatch, proveedor)
    db = tmp_path / 'cola.db'
    real = tp._procesar_reclamado
    observados = []

    def intercalar(*args, **kw):
        resultado = real(*args, **kw)
        # Segunda conexión justo después de aparcar y antes de volver a make_send.
        with closing(tp.abrir(db)) as otro:
            observados.append(otro.execute('SELECT estado FROM trabajos').fetchone()[0])
            assert tp.reclamar(otro) is None
        return resultado

    monkeypatch.setattr(tp, '_procesar_reclamado', intercalar)
    with pytest.raises(SinCupo):
        tp.make_send(db, env)('inicio', 0, 1, lambda *_: None)
    assert observados == ['cancelado']


def test_turno_privado_no_es_reclamable_antes_del_adaptador(tmp_path):
    db = tmp_path / 'cola.db'
    with closing(tp.abrir(db)) as con, closing(tp.abrir(db)) as otro:
        tp.encolar(con, 'turno', 'p', privado=True)
        assert tp.reclamar(otro) is None
        assert tp.reclamar(con, 'turno') == ('turno', 'p', '')


def test_pausa_solo_usa_retryinfo_estructurado():
    valido = {'error': {'details': [{'@type': 'type.googleapis.com/google.rpc.RetryInfo', 'retryDelay': '37.5s'}]}}
    assert tp._espera({}, json.dumps(valido)) == 37.5
    assert tp._espera({'Retry-After': '12'}, json.dumps(valido)) == 12
    assert tp._espera({}, json.dumps({'error': {'message': 'retry in 2h'}})) == 60
    assert tp._espera({}, json.dumps({'retryDelay': '200s'})) == 60


@pytest.mark.parametrize('funcion,cuerpo,env', [
    (tp.gemini, {'candidates': [{'content': {'parts': [None]}}]}, {'GEMINI_API_KEY': 'prueba'}),
    (tp.ollama, None, {}),
    (tp.groq, {'choices': [{'message': {'content': 'bien'}}], 'usage': ['inválido']}, {'GROQ_API_KEY': 'prueba'}),
])
def test_json_malformado_rota_al_siguiente(monkeypatch, tmp_path, funcion, cuerpo, env):
    monkeypatch.setattr(tp, '_post', lambda *_a, **_kw: (cuerpo, {}))
    monkeypatch.setattr(tp, 'PROVEEDORES', {'a': (funcion, ()), 'b': (lambda *_: ('bien', {}, {}), ())})
    with closing(tp.abrir(tmp_path / 'cola.db')) as con:
        tp.encolar(con, 'uno', 'consulta')
        assert tp.procesar(con, env) == 1
        assert con.execute('SELECT estado, proveedor FROM trabajos').fetchone() == ('hecho', 'b')


def test_diagnostico_principal_conserva_http_sin_cuerpo(monkeypatch, capsys):
    import io
    import urllib.error
    primary = mock.Mock()
    primary.origen = 'groq-api'
    fallback = mock.Mock()
    fallback.origen = 'enrutador-api'
    args = SimpleNamespace(send=primary, respaldo_send=fallback, port=0, wait_min=1)

    def converse(*_a, send):
        if send is primary:
            try:
                raise urllib.error.HTTPError('u', 413, 'SECRETO', {}, io.BytesIO(b'SECRETO'))
            except urllib.error.HTTPError as exc:
                raise RuntimeError('SECRETO') from exc
        return []

    monkeypatch.setattr(texts, 'converse', converse)
    assert texts.consult_with_fallback([{'id': 'a'}], {}, args) == []
    salida = capsys.readouterr().out
    assert 'RuntimeError' in salida
    assert 'HTTP 413' in salida
    assert 'SECRETO' not in salida


@pytest.mark.parametrize('falla,respaldo,esperado', [(False, True, 0), (True, False, 0), (True, True, 1)])
def test_respaldo_solo_tras_fallo_y_si_esta_activado(monkeypatch, falla, respaldo, esperado):
    primary = mock.Mock()
    primary.origen = 'meta-web'
    fallback = mock.Mock()
    fallback.origen = 'enrutador-api'
    args = SimpleNamespace(send=primary, respaldo_send=fallback if respaldo else None, port=0, wait_min=1)

    usados = []

    def converse(_p, _s, _port, _wait, send):
        usados.append(send)
        if send is primary and falla:
            raise RuntimeError('fallo simulado')
        return []  # respuesta sin fichas no activa el respaldo

    monkeypatch.setattr(texts, 'converse', converse)
    if falla and not respaldo:
        with pytest.raises(RuntimeError):
            texts.consult_with_fallback([{'id': 'a'}], {}, args)
    else:
        assert texts.consult_with_fallback([{'id': 'a'}], {}, args) == []
    assert args.origen_lote == ('enrutador-api' if esperado else 'meta-web')
    assert sum(s is fallback for s in usados) == esperado


@pytest.mark.parametrize('falla_guardado,ya_guardado', [(False, False), (True, False), (False, True)])
def test_loop_conserva_reservas_desde_meta_hasta_guardado(monkeypatch, tmp_path, falla_guardado, ya_guardado):
    import meta_web
    env = entorno(monkeypatch, lambda *_: ('respuesta', {}, {}))
    monkeypatch.setattr(tp, 'cargar_env', lambda: env)
    primary = mock.Mock(side_effect=RuntimeError('Meta no disponible'))
    primary.origen = 'meta-web'
    monkeypatch.setattr(meta_web, 'make_send', lambda *_: primary)
    monkeypatch.setattr(texts.catalogue_store, 'load', lambda *_a, **_kw: {})
    monkeypatch.setattr(texts.catalogue, 'index_categories', lambda *_: None)
    def pending(*_a, **kw):
        if ya_guardado:
            return [] if kw.get('only') or not (tmp_path / 'out/.reservas/a').exists() else [{'id': 'a'}]
        return [{'id': 'a'}]

    # Primera foto anterior al guardado de otro trabajador; revisión bajo reserva vacía.
    fotos = iter([[{'id': 'a'}], [], []])
    monkeypatch.setattr(texts, 'pending', (lambda *_a, **_kw: next(fotos, [])) if ya_guardado else pending)
    monkeypatch.setattr(texts, 'payload', lambda _d, b: b)
    monkeypatch.setattr(texts, 'STATE', tmp_path / 'semilla.json')

    def converse(_payloads, _state, _port, _wait, send):
        assert (tmp_path / 'out/.reservas/a').exists()
        assert texts.next_batch([{'id': 'a'}], set(), 1, out=tmp_path / 'out') == []
        send('consulta', 0, 1, lambda *_: None)
        return []

    def guardar(*_a, **kw):
        assert (tmp_path / 'out/.reservas/a').exists()
        assert kw['origen'] == 'enrutador-api'
        if falla_guardado:
            raise OSError('guardado simulado')
        return 0, 1

    monkeypatch.setattr(texts, 'converse', converse)
    monkeypatch.setattr(texts, 'save_results', guardar)
    args = SimpleNamespace(proveedor='meta', respaldo_proveedores=True, meta_port=0, out=tmp_path / 'out',
                           hours=1, max_books=1, batch=1, port=0, wait_min=1, publish_at=[], publish_every=0,
                           refresh_data=False)
    if falla_guardado:
        with pytest.raises(OSError):
            texts.loop(args)
    else:
        texts.loop(args)
    assert not list((tmp_path / 'out/.reservas').iterdir())
    if ya_guardado:
        primary.assert_not_called()


def test_opciones_no_activan_router_por_defecto(monkeypatch):
    monkeypatch.setattr(texts.catalogue_store, 'load', lambda *_a, **_kw: {})
    monkeypatch.setattr(texts.catalogue, 'index_categories', lambda *_: None)
    monkeypatch.setattr(texts.sys.stdout, 'reconfigure', lambda **_: None)
    loop = mock.Mock()
    monkeypatch.setattr(texts, 'loop', loop)
    texts.main(['run'])
    args = loop.call_args.args[0]
    assert args.proveedor == 'chatgpt'
    assert not args.respaldo_proveedores
    texts.main(['run', '--proveedor', 'enrutador'])
    assert loop.call_args.args[0].proveedor == 'enrutador'


def test_reserva_se_renueva_y_el_hilo_termina_incluso_tras_error(tmp_path, monkeypatch):
    assert texts.reservar(tmp_path, 'a')
    path = tmp_path / '.reservas/a'
    viejo = time.time() - texts.RESERVA_TTL - 60
    os.utime(path, (viejo, viejo))
    renovada = threading.Event()
    real = texts.os.utime

    def utime(*a, **kw):
        real(*a, **kw)
        renovada.set()

    monkeypatch.setattr(texts.os, 'utime', utime)
    with pytest.raises(RuntimeError):
        with texts.mantener_reservas(tmp_path, ['a'], intervalo=0.01):
            assert renovada.wait(5)
            assert not texts.reservar(tmp_path, 'a')
            raise RuntimeError('simulado')
    assert not any(t.name == 'reservas-proveedores' for t in threading.enumerate())
