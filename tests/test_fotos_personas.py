"""Las fotos de quien actúa, dirige o pone música: de quién son, cuándo se buscan y dónde se ven.

01/01/2027: reparto, dirección y música salían sin cara. Buscarlos por el nombre traía a otros (John Williams, el de Stoner)."""
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts'))
import fotos_personas as fp  # noqa: E402


def cargar(nombre, fichero):
    spec = importlib.util.spec_from_file_location(nombre, RAIZ / 'scripts' / fichero)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


m = cargar('constructor_fotos', 'build-reading-catalogue.py')
ids = cargar('ids_fotos', 'check-canonical-entity-ids.py')
HOY = dt.date(2027, 1, 1)
FOTO = {'url': '/assets/reading-covers/persona-john-williams-0123456789.webp', 'ancho': 400, 'alto': 500, 'autor': 'Ana Foto',
        'licencia': 'CC BY-SA 4.0', 'licencia_url': 'https://creativecommons.org/licenses/by-sa/4.0', 'fuente_url': 'https://commons.wikimedia.org/wiki/File:JW.jpg'}


def fila(pieza, persona, nombre, img='Retrato.jpg'):
    return {'f': pieza, 'p': persona, 'l': nombre, 'img': 'http://commons.wikimedia.org/wiki/Special:FilePath/' + img}


GENTE = {'john-williams': {'nombre': 'John Williams', 'piezas': {'Q1', 'Q2', 'Q3'}}}


def test_manda_quien_sale_en_mas_de_sus_peliculas():
    filas = [fila('Q1', 'Q10', 'John Williams', 'El%20bueno.jpg'), fila('Q2', 'Q10', 'John Williams', 'El%20bueno.jpg'),
             fila('Q3', 'Q99', 'John Williams'), fila('Q1', 'Q50', 'Otra Persona')]
    assert fp.candidatas(GENTE, filas) == {'john-williams': ('Q10', 'El bueno.jpg')}


def test_si_dos_empatan_no_se_elige():
    assert fp.candidatas(GENTE, [fila('Q1', 'Q10', 'John Williams'), fila('Q2', 'Q99', 'John Williams')]) == {}


def test_el_mismo_nombre_en_una_pelicula_ajena_no_vale():
    assert fp.candidatas(GENTE, [fila('Q7', 'Q10', 'John Williams')]) == {}


def test_sin_foto_se_repasa_a_los_noventa_dias():
    datos = {'fotos': {}, 'sin_foto': {'john-williams': '2026-12-01'}}
    assert fp.pendientes(GENTE, datos, HOY) == {}
    assert fp.pendientes(GENTE, datos, dt.date(2027, 3, 15)) == GENTE


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    (tmp_path / 'data').mkdir()
    piezas = [{'id': i, 'musica': ['John Williams'], 'reparto': ['Solo Una'] if i == 'Q1' else []} for i in ('Q1', 'Q2')]
    (tmp_path / fp.PANTALLA).write_text(json.dumps({'libros': {}, 'obras': {'O': {'piezas': piezas}}}), encoding='utf-8')
    monkeypatch.setattr(fp.cover_store, 'exists', lambda url, root=None: True)
    return tmp_path


FILAS = [fila('Q1', 'Q10', 'John Williams'), fila('Q2', 'Q10', 'John Williams')]


def test_la_pasada_guarda_persona_y_foto_y_no_la_repite(raiz):
    pedidas = []
    fp.run(raiz, hoy=HOY, filas=FILAS, bajar=lambda f, s, r: pedidas.append((f, s)) or FOTO)
    assert fp.leer(raiz) == {'fotos': {'john-williams': {'nombre': 'John Williams', 'qid': 'Q10', 'foto': FOTO}}, 'sin_foto': {}}
    assert pedidas == [('File:Retrato.jpg', 'persona-john-williams')]
    assert fp.run(raiz, hoy=HOY, filas=FILAS, bajar=lambda *_: pytest.fail('ya la tenía'))['pendientes'] == 0


@pytest.mark.parametrize('fichero, vale', [
    ('Байкове кладовище (діячі кіно) 08.jpg', False), ('Freaks (1932 film poster).jpg', False),
    ('Busto de Manuel Esperón G. (2024).jpg', False), ('Cmentarz Powązkowski.jpg', False),
    (sorted(fp.DESCARTADAS)[0], False), ('Rachel McAdams - Walk of Fame.jpg', True)])
def test_una_tumba_un_cartel_o_un_busto_no_son_su_cara(raiz, fichero, vale):
    filas = [{**f, 'img': 'http://x/' + fp.urllib.parse.quote(fichero)} for f in FILAS]
    fp.run(raiz, hoy=HOY, filas=filas, bajar=lambda *_: FOTO)
    assert bool(fp.leer(raiz)['fotos']) is vale


def test_una_foto_diminuta_no_se_publica(raiz):
    fp.run(raiz, hoy=HOY, filas=FILAS, bajar=lambda *_: {**FOTO, 'ancho': 72, 'alto': 96})
    assert fp.leer(raiz) == {'fotos': {}, 'sin_foto': {'john-williams': HOY.isoformat()}}


def test_solo_se_pregunta_por_quien_tiene_un_oficio_de_cine_o_musica(monkeypatch):
    pedidas = []
    monkeypatch.setattr(fp.libros_en_pantalla, 'consulta', lambda cuerpo: pedidas.append(cuerpo) or [])
    fp.preguntar({'Q1'})
    assert len(pedidas) == 3 and all('wdt:P106' in c and fp.OFICIO in c and c.count('{') == c.count('}') for c in pedidas)


def test_una_descarga_caida_no_cuenta_como_sin_foto(raiz):
    def caida(*_):
        raise OSError('sin red')
    assert fp.run(raiz, hoy=HOY, filas=FILAS, bajar=caida, log=lambda _: None)['errores'] == 1
    assert fp.leer(raiz) == {'fotos': {}, 'sin_foto': {}}
    fp.run(raiz, hoy=HOY, filas=FILAS, bajar=lambda *_: None)
    assert fp.leer(raiz)['sin_foto'] == {'john-williams': '2027-01-01'}


AUTOR = {'nombre': 'John Williams', 'slug': 'john-williams', 'wikidata': 'Q77', 'foto': {**FOTO, 'autor': 'Otro Fotógrafo'}}
MUSICO = {'nombre': 'John Williams', 'slug': 'john-williams', 'oficio': 'musicos', 'url': '/recomendaciones/musicos/john-williams/'}


def datos(qid='Q10', foto=FOTO):
    return {'libros': [], 'fotos': {'john-williams': {'nombre': 'John Williams', 'qid': qid, 'foto': foto}}}


@pytest.fixture(autouse=True)
def fotos_de_prueba(request, monkeypatch):
    if 'tmp_path' not in request.fixturenames:
        monkeypatch.setattr(m, 'personas_fotos', lambda data: data['fotos'])
        monkeypatch.setattr(m, 'oficios_fotos', lambda data: data.get('oficios', {}))


def nodo(monkeypatch, p, data):
    monkeypatch.setattr(m, 'oficios', lambda _: {'traductores': [{**p, 'oficio': 'traductores', 'url': '/recomendaciones/traductores/john-williams/'}]})
    monkeypatch.setattr(m, 'gente_pantalla', lambda _: {'musicos': [p]})
    return m.persona_jsonld(p, data, {'John Williams': AUTOR}, 'Música')


def test_el_tocayo_de_un_autor_no_lleva_su_foto_ni_su_identidad(monkeypatch):
    data, autores = datos(), {'John Williams': AUTOR}
    assert m.autor_de_persona(MUSICO, data, autores) is None
    assert m.foto_de_persona(MUSICO, data, autores) == FOTO
    n = nodo(monkeypatch, MUSICO, data)
    assert n['@id'] == m.SITE + MUSICO['url'] + '#persona' and n['disambiguatingDescription'] and FOTO['url'].rsplit('/', 1)[-1] in json.dumps(n['image'])
    assert m.foto_de_persona(MUSICO, datos(foto=None), autores) is None


def test_si_wikidata_dice_que_es_la_misma_persona_es_la_de_su_ficha_de_autor(monkeypatch):
    n = nodo(monkeypatch, MUSICO, datos('Q77'))
    assert n['@id'] == m.SITE + m.author_url(AUTOR) + '#person' and 'disambiguatingDescription' not in n
    assert m.foto_de_persona(MUSICO, datos('Q77', None), {'John Williams': AUTOR}) is AUTOR['foto']


def test_quien_traduce_sigue_siendo_el_autor_de_su_nombre():
    traductor = {**MUSICO, 'oficio': 'traductores'}
    assert m.autor_de_persona(traductor, datos(), {'John Williams': AUTOR}) is AUTOR
    assert m.foto_de_persona(traductor, datos(), {'John Williams': AUTOR}) is AUTOR['foto']


def test_la_foto_dice_de_quien_es_y_su_licencia():
    credito = m.persona_foto_credito(MUSICO, datos(), {})
    assert 'Ana Foto' in credito and FOTO['fuente_url'] in credito and FOTO['licencia_url'] in credito and 'CC BY-SA 4.0' in credito
    assert 'creditos-fotos/#john-williams' in m.persona_foto_credito(MUSICO, datos('Q77', None), {'John Williams': AUTOR})
    assert m.persona_foto_credito(MUSICO, datos(foto=None), {}) == ''


def test_una_foto_sin_su_fichero_no_se_ensena_pero_conserva_quien_es(tmp_path, monkeypatch):
    (tmp_path / 'data').mkdir()
    fp.guardar({'fotos': {'john-williams': {'nombre': 'John Williams', 'qid': 'Q10', 'foto': FOTO}}, 'sin_foto': {}}, tmp_path)
    monkeypatch.setattr(m.cover_store, 'exists', lambda url, root=None: False)
    assert m.personas_fotos({'libros': []}, tmp_path) == {'john-williams': {'nombre': 'John Williams', 'qid': 'Q10', 'foto': None}}


def test_el_comprobador_de_identidades_admite_al_tocayo_declarado():
    persona, vistos = {'@type': 'Person', '@id': 'https://x/#persona', 'name': 'John Williams'}, []
    ids.walk({'@graph': [{**persona, 'disambiguatingDescription': 'El de las bandas sonoras.'}]}, vistos)
    assert vistos == []
    ids.walk({'@graph': [persona]}, vistos)
    assert vistos == [('John Williams', 'https://x/#persona')]


# 02/01/2027: 1.880 personas que traducen, ilustran o narran salían sin cara.
SAENZ = {'miguel-saenz': {'nombre': 'Miguel Sáenz', 'oficios': ['traductores', 'narradores'], 'libros': 9}}


def retrato(persona, oficio, nombre='Miguel Sáenz'):
    return {'l': nombre, 'p': persona, 'img': 'http://commons.wikimedia.org/wiki/Special:FilePath/Miguel%20S.jpg', 'ol': oficio}


def test_de_los_oficios_entra_quien_es_unico_y_tiene_ese_oficio():
    filas = [retrato('Q10', 'translator'), retrato('Q10', 'military officer')]
    assert fp.candidatas_de_oficio(SAENZ, filas, [{'l': 'Miguel Sáenz', 'p': 'Q10'}]) == {'miguel-saenz': ('Q10', 'Miguel S.jpg', ['traductores'])}


def test_de_los_oficios_no_entra_quien_tiene_un_tocayo_ni_quien_se_dedica_a_otra_cosa():
    assert fp.candidatas_de_oficio(SAENZ, [retrato('Q10', 'translator')], [{'l': 'Miguel Sáenz', 'p': 'Q11'}]) == {}
    assert fp.candidatas_de_oficio(SAENZ, [retrato('Q10', 'association football player')], []) == {}


def libros_de(nombre, n=3):
    return [{'id': f'{nombre}-{i}', 'titulo': f'Libro {i} de {nombre}', 'autores': [f'Autora Única{i}'], 'traductores': [nombre]} for i in range(n)]


def test_un_nombre_corriente_no_se_busca():
    corrientes = [b for a in ('Pérez', 'Gómez', 'Ruiz', 'Sanz') for p in ('Ana', 'Luis', 'Juan', 'Eva') for b in libros_de(f'{p} {a}')]
    gente = fp.gente_de_oficio([*libros_de('Kirsti Baggethun'), *corrientes], set())
    assert 'kirsti-baggethun' in gente and 'ana-perez' not in gente
    assert fp.gente_de_oficio([*libros_de('Kirsti Baggethun'), *corrientes], {'kirsti-baggethun'}).get('kirsti-baggethun') is None


def test_la_pasada_de_oficios_guarda_aparte_y_la_del_cine_no_la_borra(raiz):
    filas = ([retrato('Q20', 'translator', 'Kirsti Baggethun')], [])
    pedidas = []
    fp.run_oficios([*libros_de('Kirsti Baggethun'), *libros_de('Ana Pérez'), *libros_de('Luis Ruiz')], raiz, hoy=HOY, filas=filas, bajar=lambda f, s, r: pedidas.append(s) or FOTO)
    suya = {'nombre': 'Kirsti Baggethun', 'qid': 'Q20', 'foto': FOTO, 'oficios': ['traductores']}
    assert pedidas == ['oficio-kirsti-baggethun'] and fp.leer(raiz)['oficios'] == {'kirsti-baggethun': suya}
    fp.run(raiz, hoy=HOY, filas=FILAS, bajar=lambda *_: FOTO)
    assert fp.leer(raiz)['oficios'] == {'kirsti-baggethun': suya} and 'john-williams' in fp.leer(raiz)['fotos']


def test_la_foto_de_un_oficio_solo_sale_en_ese_oficio_y_manda_la_de_autor():
    data = {**datos(), 'oficios': {'john-williams': {'oficios': ['traductores'], 'foto': FOTO}}}
    traductor = {**MUSICO, 'oficio': 'traductores'}
    assert m.foto_de_persona(traductor, data, {}) is FOTO
    assert m.foto_de_persona({**MUSICO, 'oficio': 'narradores'}, data, {}) is None
    assert m.foto_de_persona(traductor, data, {'John Williams': AUTOR}) is AUTOR['foto']
