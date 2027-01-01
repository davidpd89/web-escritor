"""Carriles de textos: cada IA en su proceso, todas a la vez si hay memoria (25/12/2026, David), y lo próximo antes."""
import importlib.util
import sys
import types
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import textos_carril_unico as cu  # noqa: E402


def cargar(nombre, rel):
    spec = importlib.util.spec_from_file_location(nombre, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rt = cargar('rt_carril_unico', 'scripts/reading-texts.py')


@pytest.fixture(autouse=True)
def con_memoria(monkeypatch):
    monkeypatch.setattr(cu.servir, '__defaults__', (*cu.servir.__defaults__[:-1], lambda: 8000))


class Hijo:
    def __init__(self, cmd):
        self.ia = next(x for x in cmd if x.startswith('--ia=')).split('=')[1]
        self.fin, self.pid = None, 0

    def poll(self):
        return self.fin

    def wait(self, timeout=None):
        self.fin = 0
        return 0


def test_todas_las_ia_a_la_vez_y_la_que_cae_se_relanza(tmp_path):
    reloj, lanzados, vivos = [0.0], [], []

    def dormir(s):
        reloj[0] += s
        vivos.append(sum(h.poll() is None for h in lanzados))
        if 300 < reloj[0] < 320:
            lanzados[1].fin = 1
    cu.supervisar(types.SimpleNamespace(hasta=0.5, out=tmp_path), lanzar=lambda cmd, **k: lanzados.append(Hijo(cmd)) or lanzados[-1],
                  reloj=lambda: reloj[0], dormir=dormir)
    assert max(vivos) == len(cu.IAS) == 4
    assert [h.ia for h in lanzados] == nombres(cu.IAS) + [cu.IAS[1].nombre]


def test_sin_memoria_no_se_abre_otro_turno_y_al_haberla_si(tmp_path, monkeypatch):
    monkeypatch.setattr(cu, 'LOCAL', tmp_path)
    monkeypatch.setattr(cu, 'Control', lambda puerto: types.SimpleNamespace(remaining=lambda: 0))
    reloj, visto = [0.0], []

    def turno(ia, out, horas):
        visto.append(reloj[0])
        reloj[0] += 3600
        return 0
    cu.servir(types.SimpleNamespace(hasta=1, out=tmp_path), ias=cu.IAS[1:2], turno=turno, reloj=lambda: reloj[0],
              dormir=lambda s: reloj.__setitem__(0, reloj[0] + s), memoria=lambda: 300 if reloj[0] < 600 else 2000)
    assert visto == [600]


def test_memoria_libre_se_puede_leer():
    libre = cu.memoria_libre_mb()
    assert libre is None or libre > 0


def nombres(ias):
    return [ia.nombre for ia in ias]


def test_orden_de_david():
    assert nombres(cu.IAS)[:3] == ['meta', 'gemini', 'chatgpt']


def test_sin_cupo_pasa_a_la_siguiente_y_vuelve_a_la_primera():
    pausas = {}
    meta, gemini = cu.IAS[0], cu.IAS[1]
    assert cu.elegir(cu.IAS, pausas, 0) is meta
    assert cu.anotar(meta, cu.SIN_CUPO, pausas, 0) == cu.PAUSA_CUPO_S
    assert cu.elegir(cu.IAS, pausas, 10) is gemini
    assert cu.elegir(cu.IAS, pausas, cu.PAUSA_CUPO_S + 1) is meta


def test_respeta_la_pausa_que_pide_el_servicio():
    assert cu.anotar(cu.IAS[0], cu.SIN_CUPO, {}, 0, resto=3 * 3600) == 3 * 3600


def test_los_fallos_repetidos_descansan_cada_vez_mas_y_un_turno_bueno_lo_borra():
    pausas, ia = {}, cu.IAS[0]
    esperas = [cu.anotar(ia, 125, pausas, 0) for _ in range(6)]
    assert esperas[:3] == [cu.PAUSA_PRIMER_FALLO_S, cu.PAUSA_FALLO_S, 2 * cu.PAUSA_FALLO_S]
    assert max(esperas) == cu.PAUSA_MAX_S
    assert cu.anotar(ia, 0, pausas, 0) == 0 and not pausas


def test_un_carril_con_varias_ia_las_turna_y_si_todas_descansan_espera(tmp_path, monkeypatch):
    monkeypatch.setattr(cu, 'LOCAL', tmp_path)
    monkeypatch.setattr(cu, 'Control', lambda puerto: types.SimpleNamespace(remaining=lambda: 0))
    reloj, visto, activos = [0.0], [], []

    def turno(ia, out, horas):
        assert not activos
        activos.append(ia)
        visto.append(ia.nombre)
        reloj[0] += 60
        activos.pop()
        return cu.SIN_CUPO

    def dormir(s):
        reloj[0] += s
    cu.servir(types.SimpleNamespace(hasta=0.9, out=tmp_path), turno=turno, reloj=lambda: reloj[0], dormir=dormir)
    assert visto == nombres(cu.IAS)  # una vuelta entera; luego espera sin martillear a ninguna


def test_un_edge_que_no_abre_no_para_el_carril(tmp_path, monkeypatch):
    monkeypatch.setattr(cu, 'LOCAL', tmp_path)
    monkeypatch.setattr(cu, 'Control', lambda puerto: types.SimpleNamespace(remaining=lambda: 0))
    reloj, visto = [0.0], []

    def turno(ia, out, horas):
        visto.append(ia.nombre)
        reloj[0] += 3600
        if ia.nombre == 'meta':
            raise RuntimeError('el Edge no responde')
        return 0
    cu.servir(types.SimpleNamespace(hasta=2, out=tmp_path), turno=turno, reloj=lambda: reloj[0],
              dormir=lambda s: reloj.__setitem__(0, reloj[0] + s))
    assert visto[:2] == ['meta', 'gemini'] or visto[:2] == ['meta', 'meta']


def test_la_orden_la_entiende_reading_texts(monkeypatch):
    vistos = []
    monkeypatch.setattr(rt, 'loop', lambda args: vistos.append(args) or 76)
    monkeypatch.setattr(rt, 'cargar_catalogo', lambda path: {'libros': []})
    monkeypatch.setattr(rt.catalogue, 'index_categories', lambda data: None)
    for ia in cu.IAS:
        cmd = cu.orden(ia, Path('out'), 1.0)
        assert rt.main(cmd[cmd.index('run'):]) == 76  # el código llega al supervisor
    assert all(a.salir_sin_cupo and a.intercalar == cu.INTERCALAR and a.agrupar_autor for a in vistos)
    assert [a.batch for a in vistos] == [ia.lote for ia in cu.IAS]


def libro(i, fecha, autor='A', sinopsis='Una historia.'):
    return {'id': i, 'titulo': i, 'autores': [autor], 'fecha_publicacion': fecha, 'sinopsis_completa': sinopsis,
            'descripcion_breve': f'{i}, de {autor}. Edición de X en castellano.'}  # la plantilla la tienen todos


def test_presente_y_futuro_antes_que_pasado():
    hoy = date(2026, 12, 24)
    libros = [libro('viejo', '2019-05-01'), libro('manana', '2026-12-25'), libro('marzo', '2027-03-01'),
              libro('hace20', '2026-12-04'), libro('noviembre', '2026-11-01'), libro('sin', None),
              libro('mudo', '2026-10-01', sinopsis=None), libro('mudo-manana', '2026-12-26', sinopsis=None)]
    orden = sorted(libros, key=lambda b: rt.urgencia(b, hoy), reverse=True)
    assert [b['id'] for b in orden] == ['manana', 'marzo', 'hace20', 'noviembre', 'viejo', 'sin', 'mudo-manana', 'mudo']


def test_agrupar_por_autor_no_adelanta_libros_viejos():
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    cola = [libro('a-hoy', hoy, 'A'), libro('b-hoy', hoy, 'B'), libro('a-viejo', '2010-01-01', 'A')]
    assert [b['id'] for b in rt.next_batch(cola, set(), 2, agrupar_autor=True)] == ['a-hoy', 'b-hoy']


def test_agrupar_por_autor_no_pierde_ningun_grupo():
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date().isoformat()
    cola = [libro('con', hoy, 'A'), libro('sin', hoy, 'B', sinopsis=None), libro('viejo', '2010-01-01', 'C'),
            libro('viejo-sin', '2010-01-01', 'D', sinopsis=None)]
    assert [b['id'] for b in rt.next_batch(cola, set(), 4, agrupar_autor=True)] == ['con', 'viejo', 'sin', 'viejo-sin']


def test_el_bucle_sale_en_vez_de_dormir(monkeypatch):
    class SinCupo(RuntimeError):
        segundos = 7200
    monkeypatch.setattr(rt, 'consult_with_fallback', lambda *a: (_ for _ in ()).throw(SinCupo('x')))
    monkeypatch.setattr(rt, 'esperar', lambda *a, **k: pytest.fail('no debe dormir'))
    args = types.SimpleNamespace(salir_sin_cupo=True)
    assert rt.consult_batch([{'id': 'x'}], {}, args) is rt.SIN_SESION
    assert args.espera_s


def test_intercala_autor_y_editorial_con_el_catalogo_ya_cargado(monkeypatch, tmp_path):
    vistos = []

    def falso(nombre):
        return types.SimpleNamespace(una_ficha=lambda *a, datos=None, **k: vistos.append((nombre, datos)) or True)
    monkeypatch.setattr(rt, '_AUTORES', {script: falso(tipo) for tipo, script in rt.FICHAS.items()})
    monkeypatch.setattr(rt, '_PREPARADAS', {})
    monkeypatch.setattr(rt, '_INTERCALADAS', {'n': 0})
    datos = {'libros': []}
    args = types.SimpleNamespace(send=None, port=1)
    for _ in range(len(rt.CICLO) + 1):
        assert rt.ficha_intercalada(args, tmp_path / 'reading-texts/out', datos)
    assert [v[0] for v in vistos] == [*rt.CICLO, rt.CICLO[0]] and all(v[1] is datos for v in vistos)
    assert set(rt.CICLO) == set(rt.FICHAS)  # ninguna clase de ficha se queda sin turno


class FalsoProceso:
    def __init__(self, codigo):
        self.codigo = codigo

    def poll(self):
        return self.codigo


def publicador(tmp_path, codigos, ahora):
    out = tmp_path / 'reading-texts/out'
    out.mkdir(parents=True)
    (out / 'x.json').write_text('{}', encoding='utf-8')
    falso = types.SimpleNamespace(PUBLISH_DEFERRED=75, PUBLISH_RETRY=1800, hora_fija_vigente=rt.hora_fija_vigente,
                                  unpublished_verdicts=lambda: 0, start_publish=lambda: FalsoProceso(codigos.pop(0)))
    return cu.Publicador(falso, out, tmp_path / 'pub.json', reloj=lambda: ahora[0]), out


def test_publica_a_su_hora_una_vez_y_reintenta_la_fallida(tmp_path):
    base = datetime(2030, 1, 10, 21, 5, tzinfo=ZoneInfo('Europe/Madrid')).timestamp()
    ahora = [base]
    p, _ = publicador(tmp_path, [1, 75, 0], ahora)
    assert p.paso() == 'lanzada' and p.paso() == 'fallida' and p.paso() == ''
    ahora[0] += p.REINTENTO_FALLO_S
    assert p.paso() == 'lanzada' and p.paso() == 'aplazada'
    ahora[0] += 1800
    assert p.paso() == 'lanzada' and p.paso() == 'publicada'
    ahora[0] += 60
    assert p.paso() == ''  # ya salió la de las 21 h


def test_pone_el_codigo_al_dia_antes_de_publicar(tmp_path):
    ahora = [datetime(2030, 1, 10, 21, 5, tzinfo=ZoneInfo('Europe/Madrid')).timestamp()]
    p, _ = publicador(tmp_path, [0], ahora)
    orden, lanzar = [], p.rt.start_publish
    p.al_dia = lambda: orden.append('al día')
    p.rt.start_publish = lambda: orden.append('publica') or lanzar()
    assert p.paso() == 'lanzada' and orden == ['al día', 'publica']


def test_un_reinicio_no_olvida_la_publicacion_a_medias(tmp_path):
    ahora = [datetime(2030, 1, 10, 21, 5, tzinfo=ZoneInfo('Europe/Madrid')).timestamp()]
    p, out = publicador(tmp_path, [75, 0], ahora)
    assert p.paso() == 'lanzada' and p.paso() == 'aplazada'
    otro = cu.Publicador(p.rt, out, p.ruta, reloj=lambda: ahora[0])  # el supervisor se reinicia antes del reintento
    assert otro.paso() == 'lanzada' and otro.paso() == 'publicada'
    assert cu.Publicador(p.rt, out, p.ruta, reloj=lambda: ahora[0]).paso() == ''


def test_sin_fichas_nuevas_no_publica(tmp_path):
    ahora = [datetime(2030, 1, 10, 21, 5, tzinfo=ZoneInfo('Europe/Madrid')).timestamp()]
    p, out = publicador(tmp_path, [], ahora)
    p.estado['hasta'] = (out / 'x.json').stat().st_mtime + 1
    assert p.paso() == ''


def test_editorial_y_autor_aceptan_el_catalogo_cargado(monkeypatch, tmp_path):
    pub = cargar('pub_carril', 'scripts/reading-publisher-texts.py')
    datos = {'libros': []}
    monkeypatch.setattr(pub, 'read_json', lambda *a, **k: {'editoriales': []} if len(a) == 1 else a[1])
    monkeypatch.setattr(pub, 'amazon_market', lambda root: {'ranks': {}, 'ratings': {}})
    assert pub.una_ficha(None, 1, 1, out=tmp_path, state_path=tmp_path / 's.json', datos=datos) is None
    assert 'mercado_amazon' not in datos  # no ensucia el catálogo del carril de libros


def test_el_edge_que_se_conserva_queda_en_su_pagina_y_nunca_sin_pestanas(monkeypatch):
    import io
    import json
    pasos = []

    def abrir(url, timeout):
        url = getattr(url, 'full_url', url)
        pasos.append(url.split('/json/')[1])
        if url.endswith('/list'):
            return io.BytesIO(json.dumps([{'id': 'A', 'type': 'page'}, {'id': 'B', 'type': 'iframe'}]).encode())
        return io.BytesIO(b'{"id": "N"}')
    monkeypatch.setattr(cu.meta_web.urllib.request, 'urlopen', abrir)
    assert cu.meta_web.vaciar_pestanas(9264, 'https://ejemplo.test/home')
    assert pasos == ['list', 'new?https://ejemplo.test/home', 'close/A']


def test_al_acabar_el_turno_copilot_conserva_su_edge_y_los_demas_no(monkeypatch, tmp_path):
    hecho = []
    monkeypatch.setattr(cu, 'abrir', lambda ia: None)
    monkeypatch.setattr(cu.subprocess, 'Popen', lambda *a, **k: FalsoProceso(0))
    monkeypatch.setattr(cu, 'esperar_hijo', lambda hijo, plazo: 0)
    monkeypatch.setattr(cu.meta_web, 'vaciar_pestanas', lambda puerto, url: hecho.append((url, puerto)))
    monkeypatch.setattr(cu.meta_web, 'cerrar_guardando', lambda puerto: hecho.append(('cierra', puerto)))
    for ia in cu.IAS:
        assert cu.turno(ia, tmp_path, 1) == 0
    assert hecho == [('cierra', 9239), ('cierra', 9267), ('https://copilot.cloud.microsoft/home', 9264)]


def test_resenas_entre_turnos_una_vez_por_hora_y_publican_una_vez_al_dia(tmp_path):
    ahora = [datetime(2030, 1, 10, 18, 0, tzinfo=ZoneInfo('Europe/Madrid')).timestamp()]
    r = cu.Resenas(tmp_path / 'r.json', lanzar=lambda accion, plazo: 0, reloj=lambda: ahora[0])
    assert r.paso(9999) == [('escanear', 0), ('transformar', 0)]
    ahora[0] += 600
    assert r.paso(9999) == []  # aún no ha pasado una hora
    ahora[0] += 2 * 3600
    assert [a for a, _ in r.paso(9999)] == ['escanear', 'transformar', 'publicar']
    ahora[0] += 3600
    assert [a for a, _ in cu.Resenas(tmp_path / 'r.json', lanzar=lambda a, p: 0, reloj=lambda: ahora[0]).paso(9999)] == [
        'escanear', 'transformar']  # ya publicado hoy, también tras reiniciar
    assert cu.Resenas(tmp_path / 'r.json', lanzar=lambda a, p: 0, reloj=lambda: ahora[0]).paso(9999) == []  # la hora también sobrevive
    assert cu.Resenas(tmp_path / 'x.json', lanzar=lambda a, p: 0, reloj=lambda: ahora[0]).paso(60) == []  # no cabe


def test_resenas_y_fichas_nunca_a_la_vez_y_un_fallo_no_para_el_carril(tmp_path, monkeypatch):
    monkeypatch.setattr(cu, 'LOCAL', tmp_path)
    monkeypatch.setattr(cu, 'Control', lambda puerto: types.SimpleNamespace(remaining=lambda: 0))
    reloj, visto = [0.0], []

    def turno(ia, out, horas):
        visto.append(ia.nombre)
        reloj[0] += 3600
        return 0

    class Falla:
        def paso(self, quedan):
            visto.append('resenas')
            raise RuntimeError('Edge')
    cu.servir(types.SimpleNamespace(hasta=2, out=tmp_path), turno=turno, reloj=lambda: reloj[0],
              dormir=lambda s: None, resenas=Falla())
    assert visto == ['resenas', 'meta', 'resenas', 'meta']


def test_las_ordenes_de_resenas_existen(monkeypatch):
    import resenas_lectores as rl
    monkeypatch.setattr(rl, 'cargar_config', lambda: (_ for _ in ()).throw(KeyboardInterrupt))  # solo se comprueba la orden
    for accion in ('escanear', 'transformar', 'publicar'):
        cmd = cu.orden_resenas(accion)
        with pytest.raises(KeyboardInterrupt):
            rl.main(cmd[cmd.index(accion):])


# ---------------------------------------------------------------- clasificación en el carril (26/12/2026)

def test_clasificacion_una_franja_por_hora_que_sobrevive_al_reinicio_y_solo_si_cabe(tmp_path):
    ahora, plazos = [1000.0], []

    def lanzar(plazo):
        plazos.append(plazo)
        return 0
    c = cu.Clasificacion(tmp_path / 'c.json', lanzar=lanzar, reloj=lambda: ahora[0], memoria=lambda: None)
    assert c.paso(99999) == [('clasificar', 0)]
    assert plazos == [cu.CLASIF_PLAZO_S]
    ahora[0] += 600
    assert c.paso(99999) == []  # aún no ha pasado una hora
    assert cu.Clasificacion(tmp_path / 'c.json', lanzar=lanzar, reloj=lambda: ahora[0], memoria=lambda: None).paso(99999) == []  # ni tras reiniciar
    ahora[0] += 3600
    assert cu.Clasificacion(tmp_path / 'x.json', lanzar=lanzar, reloj=lambda: ahora[0], memoria=lambda: None).paso(cu.CLASIF_PLAZO_S - 1) == []
    assert cu.CLASIF_PLAZO_S > cu.CLASIF_MIN * 60  # el último lote de la franja cabe en el plazo


def test_clasificacion_espera_a_tener_memoria_sin_gastar_la_franja(tmp_path):
    libre, lanzadas = [cu.CLASIF_MEMORIA_MB - 1], []
    c = cu.Clasificacion(tmp_path / 'c.json', lanzar=lambda plazo: lanzadas.append(plazo) or 0,
                         reloj=lambda: 1000.0, memoria=lambda: libre[0])
    assert c.paso(99999) == [] and not lanzadas
    libre[0] = cu.CLASIF_MEMORIA_MB
    assert c.paso(99999) == [('clasificar', 0)]


@pytest.mark.parametrize('falla', ['excepcion', 'codigo', 'sin_cupo'])
def test_un_fallo_de_la_clasificacion_no_para_los_textos(tmp_path, monkeypatch, falla):
    """La clasificación cae (no arranca, sale con error o sin cupo de ChatGPT): el carril sigue con turnos de fichas."""
    monkeypatch.setattr(cu, 'LOCAL', tmp_path)
    monkeypatch.setattr(cu, 'Control', lambda puerto: types.SimpleNamespace(remaining=lambda: 0))
    reloj, visto = [0.0], []

    def turno(ia, out, horas):
        visto.append(ia.nombre)
        reloj[0] += 3600
        return 0

    def lanzar(plazo):
        visto.append('clasificacion')
        reloj[0] += 60
        if falla == 'excepcion':
            raise OSError('no arranca')
        return 1 if falla == 'codigo' else 76
    c = cu.Clasificacion(tmp_path / 'c.json', lanzar=lanzar, reloj=lambda: reloj[0], memoria=lambda: None)
    cu.servir(types.SimpleNamespace(hasta=3, out=tmp_path), ias=(cu.IAS[2],), turno=turno, reloj=lambda: reloj[0],
              dormir=lambda s: None, clasificacion=c)
    assert visto == ['clasificacion', 'chatgpt'] * 3  # cada hora su turno de fichas, aunque la franja caiga
    assert not (tmp_path / 'carril-pausas-chatgpt.json').read_text(encoding='utf-8').strip('{}\n')  # sin pausa por ella


def test_la_franja_y_las_fichas_nunca_a_la_vez(tmp_path, monkeypatch):
    """Mismo proceso y en serie: mientras clasifica no hay turno de fichas abierto (un solo Edge, el 9240)."""
    monkeypatch.setattr(cu, 'LOCAL', tmp_path)
    monkeypatch.setattr(cu, 'Control', lambda puerto: types.SimpleNamespace(remaining=lambda: 0))
    reloj, abierto, solapes = [0.0], [], []

    def turno(ia, out, horas):
        abierto.append('fichas')
        reloj[0] += 3600
        abierto.pop()
        return 0

    def lanzar(plazo):
        solapes.append(list(abierto))
        return 0
    cu.servir(types.SimpleNamespace(hasta=3, out=tmp_path), ias=(cu.IAS[2],), turno=turno, reloj=lambda: reloj[0],
              dormir=lambda s: None, clasificacion=cu.Clasificacion(tmp_path / 'c.json', lanzar=lanzar, reloj=lambda: reloj[0], memoria=lambda: None))
    assert solapes and all(s == [] for s in solapes)


def test_la_orden_de_clasificacion_la_entiende_el_revisor(monkeypatch):
    va = cargar('va_orden_carril', 'scripts/reading-classification-verdicts.py')
    cmd = cu.orden_clasificacion()
    assert cmd[2].endswith('reading-classification-verdicts.py')
    visto = {}
    monkeypatch.setattr(va, 'run', lambda a: visto.setdefault('args', a) and 0)
    va.main(cmd[3:])
    assert visto['args'].carril and visto['args'].minutos == cu.CLASIF_MIN
    assert not any('9262' in x for x in cmd)  # ni el Edge 9262 ni ningún otro: el del carril


# ---------------------------------------------------------------- sinopsis documentada en el carril (26/12/2026)

def test_sinopsis_una_franja_por_hora_con_su_plazo(tmp_path):
    ahora, plazos = [1000.0], []
    s = cu.Sinopsis(tmp_path / 's.json', lanzar=lambda plazo: plazos.append(plazo) or 0, reloj=lambda: ahora[0],
                    memoria=lambda: None)
    assert s.paso(99999) == [('sinopsis', 0)] and plazos == [cu.SINOPSIS_PLAZO_S]
    ahora[0] += 600
    assert s.paso(99999) == []
    ahora[0] += cu.SINOPSIS_CADA_S
    assert s.paso(cu.SINOPSIS_PLAZO_S - 1) == []  # no cabe antes del fin del carril
    assert cu.Sinopsis(tmp_path / 'm.json', lanzar=lambda p: 0, reloj=lambda: ahora[0],
                       memoria=lambda: cu.CLASIF_MEMORIA_MB - 1).paso(99999) == []  # sin memoria, no carga el catálogo
    assert cu.SINOPSIS_PLAZO_S > cu.SINOPSIS_MIN * 60
    assert cu.Clasificacion.ACCION == 'clasificar'  # la clasificación sigue igual


def test_la_orden_de_sinopsis_la_entiende_su_script(monkeypatch):
    cmd = cu.orden_sinopsis()
    assert cmd[2].endswith('sinopsis_documentada.py') and not any('92' in x for x in cmd)  # ningún Edge propio
    sd = cargar('sd_orden_carril', 'scripts/sinopsis_documentada.py')
    visto = {}
    monkeypatch.setattr(sd, 'documentar', lambda *a, **k: visto.update(k) or ({}, {}))
    monkeypatch.setattr(sd.sa, 'abrir', lambda: {})
    monkeypatch.setattr(sd, 'ROOT', Path(__file__).resolve().parents[1])
    import reading_catalogue_store
    from ci import proceso
    monkeypatch.setattr(reading_catalogue_store, 'from_git', lambda *a: {'libros': []})
    monkeypatch.setattr(proceso, 'red', lambda *a, **k: None)
    assert sd.main(cmd[3:]) == 0
    assert visto['enviar'] is sd.enviar_carril and visto['segundos'] == cu.SINOPSIS_MIN * 60


def test_una_publicacion_en_marcha_al_acabar_el_dia_no_para_las_ia(tmp_path):
    vivo = types.SimpleNamespace(poll=lambda: None)
    publicador, horas = types.SimpleNamespace(proceso=vivo), []

    def supervisar(args):
        horas.append((args.hasta, args.out))
        if len(horas) == 3:
            publicador.proceso = None  # lo recogió su hilo
        return 0

    assert cu.turnos(types.SimpleNamespace(hasta=23.5, out=tmp_path), publicador, supervisar) == 0
    assert horas == [(23.5, tmp_path), (cu.PRORROGA_H, tmp_path), (cu.PRORROGA_H, tmp_path)]
    horas.clear()
    assert cu.turnos(types.SimpleNamespace(hasta=1, out=tmp_path), types.SimpleNamespace(proceso=None), supervisar) == 0
    assert len(horas) == 1  # sin publicación, el turno acaba y el lanzador renueva el código
