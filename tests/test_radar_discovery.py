"""Descubridor de convocatorias del radar (scripts/radar_discovery.py), sin red."""
import importlib.util
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('radar_discovery', ROOT / 'scripts' / 'radar_discovery.py')
rd = importlib.util.module_from_spec(spec)
sys.modules['radar_discovery'] = rd
spec.loader.exec_module(rd)

TODAY = date(2026, 12, 9)
KNOWN = {'items': [{'id': 'max-aub', 'title': 'Premio Internacional de Cuentos Max Aub',
                    'source_url': 'https://maxaub.org/premio-internacional-de-cuentos/'}], 'watchlist': []}


def contest(i, title, deadline='2027-01-31', **extra):
    base = {'id': str(i), 'title': title, 'language_codes': ['es'], 'status': 'open', 'deadline': deadline,
            'entity': 'Entidad', 'country': 'España', 'source_url': f'https://www.escritores.org/x/{i}',
            'sources': [], 'official_record': None, 'eligibility': {}, 'fee': {'free': True}}
    base.update(extra)
    return base


def fake_get(convoca=None, bdns=None, fail=(), boe=None):
    def get(url):
        if any(name in url for name in fail):
            raise TimeoutError
        if 'convocaliteraria' in url:
            return {'contests': convoca or []}
        if 'boe.es' in url:
            day = url.rstrip('/').rsplit('/', 1)[-1]
            if boe and day in boe:
                return boe[day]
            raise FileNotFoundError  # día sin boletín
        return {'content': bdns or []}
    return get


def boe_summary(items_by_section):
    """Sumario con la forma de la API de datos abiertos: un departamento con item suelto (dict) y otro con lista."""
    sections = []
    for code, items in items_by_section.items():
        departments = [{'nombre': 'AYUNTAMIENTO', 'epigrafe': {'nombre': 'Premios', 'item': items[0]}}]
        if items[1:]:
            departments.append({'nombre': 'OTROS', 'texto': {'item': items[1:]}})
        sections.append({'codigo': code, 'nombre': f'Sección {code}', 'departamento': departments})
    return {'data': {'sumario': {'diario': [{'numero': '1', 'seccion': sections}]}}}


def boe_item(ident, title):
    return {'identificador': ident, 'titulo': title, 'url_html': f'https://www.boe.es/diario_boe/txt.php?id={ident}'}


def test_ya_conocida_por_titulo_o_url_no_se_repite():
    convoca = [contest(1, 'XLI Premio Internacional de Cuentos Max Aub 2027'),
               contest(2, 'Otro nombre', sources=[{'url': 'https://maxaub.org/premio-internacional-de-cuentos'}]),
               contest(3, 'Certamen de Poesía Nueva Luna')]
    report = rd.discover(KNOWN, fake_get(convoca), TODAY)
    assert [c['title'] for c in report['candidates']] == ['Certamen de Poesía Nueva Luna']


def test_filtra_idioma_plazo_cercano_y_nominacion():
    convoca = [contest(1, 'Premi en catala', language_codes=['ca']),
               contest(2, 'Cierra mañana', deadline='2026-12-10'),
               contest(3, 'Premio por propuesta', eligibility={'by_nomination': True}),
               contest(4, 'Fecha rota', deadline='pronto'),
               contest(5, 'Concurso de microrrelatos Brújula')]
    titles = [c['title'] for c in rd.discover({}, fake_get(convoca), TODAY)['candidates']]
    assert titles == ['Concurso de microrrelatos Brújula']


def test_fuente_oficial_primero_y_agregadores_o_redes_no_cuentan():
    convoca = [contest(1, 'Solo agregador Uno', deadline='2026-12-20'),
               contest(2, 'Solo Instagram Dos', deadline='2026-12-20', sources=[{'url': 'https://www.instagram.com/p/x/'}]),
               contest(3, 'Con bases Tres', deadline='2027-03-01', sources=[{'url': 'https://ayto.example.es/bases.pdf'}])]
    cands = rd.discover({}, fake_get(convoca), TODAY)['candidates']
    assert cands[0]['title'] == 'Con bases Tres' and cands[0]['official_url'] == 'https://ayto.example.es/bases.pdf'
    assert all(not c['official_url'] for c in cands[1:])


def test_bdns_descarta_subvenciones_para_organizar_y_lo_antiguo():
    rows = [{'numeroConvocatoria': '1', 'descripcion': 'XLIX CERTAMEN LITERARIO COMARCAL', 'fechaRecepcion': '2026-12-02', 'nivel3': 'AYTO'},
            {'numeroConvocatoria': '2', 'descripcion': 'Subvención nominativa para organización de Certamen literario', 'fechaRecepcion': '2026-11-18'},
            {'numeroConvocatoria': '3', 'descripcion': 'Premio literario viejo', 'fechaRecepcion': '2025-01-01'},
            {'numeroConvocatoria': '4', 'descripcion': 'Premio de fotografía', 'fechaRecepcion': '2026-12-01'},
            {'numeroConvocatoria': '1', 'descripcion': 'XLIX CERTAMEN LITERARIO COMARCAL', 'fechaRecepcion': '2026-12-02'}]
    cands = rd.discover({}, fake_get(bdns=rows), TODAY)['candidates']
    assert [c['external_id'] for c in cands] == ['bdns:1']
    assert cands[0]['official_url'].endswith('/convocatorias/1')


def test_una_fuente_caida_no_tumba_las_demas():
    report = rd.discover({}, fake_get([contest(1, 'Premio Superviviente')], fail=('infosubvenciones',)), TODAY)
    assert report['errors'] == {'bdns': 'TimeoutError'}
    assert [c['title'] for c in report['candidates']] == ['Premio Superviviente']
    assert 'bdns (TimeoutError)' in rd.markdown(report)


def test_informe_acotado_y_determinista():
    convoca = [contest(i, f'Premio número {w}') for i, w in enumerate(['alfa', 'beta', 'gamma', 'delta'])]
    first = rd.discover({}, fake_get(convoca), TODAY)
    assert first == rd.discover({}, fake_get(convoca), TODAY)
    text = rd.markdown(first, limit=2)
    assert text.count('\n- [') == 2 and '… y 2 más' in text


def test_bdns_acepta_subvencion_en_concurrencia_y_descarta_la_directa():
    rows = [{'numeroConvocatoria': '7', 'descripcion': 'Subvención en régimen de concurrencia competitiva: Premio literario de novela corta', 'fechaRecepcion': '2026-12-03'},
            {'numeroConvocatoria': '8', 'descripcion': 'Subvención directa para la celebración del certamen literario', 'fechaRecepcion': '2026-12-03'},
            {'numeroConvocatoria': '9', 'descripcion': 'Convenio con la asociación para el concurso literario', 'fechaRecepcion': '2026-12-03'}]
    cands = rd.discover({}, fake_get(bdns=rows), TODAY)['candidates']
    assert [c['external_id'] for c in cands] == ['bdns:7']


def test_nueva_edicion_de_una_ficha_cerrada_se_conserva():
    known = {'items': [{'id': 'nueva-luna-2026', 'title': 'XX Certamen de Poesía Nueva Luna 2026', 'deadline': '2026-05-31',
                        'source_url': 'https://nuevaluna.example/2026'},
                       {'id': 'brujula', 'title': 'Concurso de microrrelatos Brújula', 'deadline': '2027-02-01',
                        'source_url': 'https://brujula.example'}], 'watchlist': []}
    convoca = [contest(1, 'XXI Certamen de Poesía Nueva Luna 2027'), contest(2, 'II Concurso de microrrelatos Brújula')]
    cands = rd.discover(known, fake_get(convoca), TODAY)['candidates']
    assert [(c['title'], c.get('new_edition_of')) for c in cands] == [('XXI Certamen de Poesía Nueva Luna 2027', 'nueva-luna-2026')]
    assert 'nueva edición de `nueva-luna-2026`' in rd.markdown({'today': '2026-12-09', 'candidates': cands, 'errors': {},
                                                               'counts': {'convoca': 1}})


def test_niveles_lista_primero_y_motivos_de_revision():
    convoca = [contest(1, 'Premio con cuota Alfa', fee={'free': False}, sources=[{'url': 'https://a.example.es/bases'}]),
               contest(2, 'Premio limpio Beta', sources=[{'url': 'https://b.example.es/bases'}]),
               contest(3, 'Premio agregado Gamma')]
    cands = rd.discover({}, fake_get(convoca), TODAY)['candidates']
    by_title = {c['title']: c for c in cands}
    assert cands[0]['title'] == 'Premio limpio Beta' and cands[0]['tier'] == 'lista' and cands[0]['flags'] == []
    assert by_title['Premio agregado Gamma']['tier'] == 'revisar' and 'solo agregador' in by_title['Premio agregado Gamma']['flags']
    assert all(c['tier'] == 'revisar' for c in cands[1:])
    text = rd.markdown({'today': '2026-12-09', 'candidates': cands, 'errors': {}, 'counts': {'convoca': 3}})
    assert '[lista] **Premio limpio Beta**' in text and '[revisar: solo agregador' in text


def test_boe_convocatorias_literarias_sin_fallos_ni_concesiones():
    day = boe_summary({'5B': [boe_item('BOE-B-2026-1', 'Anuncio del Ayuntamiento de Ronda por el que se convoca el Premio de Novela Corta Serranía 2027'),
                              boe_item('BOE-B-2026-2', 'Extracto de la resolución por la que se conceden los Premios Nacionales de Literatura 2026'),
                              boe_item('BOE-B-2026-3', 'Anuncio por el que se convoca el premio de pintura rápida'),
                              boe_item('BOE-B-2026-1', 'Anuncio del Ayuntamiento de Ronda por el que se convoca el Premio de Novela Corta Serranía 2027')],
                       '1': [boe_item('BOE-A-2026-9', 'Resolución por la que se convoca el premio de poesía Ignorada')]})
    report = rd.discover({}, fake_get(boe={'20261208': day}), TODAY)
    boe = [c for c in report['candidates'] if c['origin'] == 'boe']
    assert [c['external_id'] for c in boe] == ['boe:BOE-B-2026-1']
    assert boe[0]['official_url'].endswith('BOE-B-2026-1') and 'plazo en las bases' in boe[0]['flags']
    assert report['counts']['boe'] == 1 and 'boe' not in report['errors']
    assert 'BOE 1' in rd.markdown(report)


def test_bdns_ficha_da_plazo_bases_y_senales():
    rows = [{'numeroConvocatoria': str(n), 'descripcion': f'Certamen literario {name}', 'fechaRecepcion': '2026-12-02'}
            for n, name in ((11, 'Plazo'), (12, 'Directa'), (13, 'Cierra ya'), (14, 'Caída'), (15, 'Vanity'))]
    details = {
        '11': {'tipoConvocatoria': 'Concurrencia competitiva - canónica', 'fechaFinSolicitud': '2027-02-28',
               'documentos': [{'id': 99, 'nombreFic': 'BASES.pdf'}],
               'anuncios': [{'texto': '<p>La participación es gratuita.</p><p>Podrán participar mayores de 18 años.</p>'}]},
        '12': {'tipoConvocatoria': 'Concesión directa - instrumental', 'fechaFinSolicitud': '2027-02-28'},
        '13': {'tipoConvocatoria': 'Concurrencia competitiva - canónica', 'fechaFinSolicitud': '2026-12-12'},
        '15': {'fechaFinSolicitud': '2027-03-01', 'anuncios': [{'texto': 'Cuota de inscripción de 10 euros. El ganador se compromete a comprar 50 ejemplares y la cesión en exclusiva.'}]},
    }

    def get(url):
        if 'numConv=' in url:
            number = url.rsplit('=', 1)[1]
            if number == '14':
                raise TimeoutError
            return details.get(number, {})
        return fake_get(bdns=rows)(url)

    report = rd.discover({}, get, TODAY)
    by_id = {c['external_id']: c for c in report['candidates']}
    assert sorted(by_id) == ['bdns:11', 'bdns:14', 'bdns:15'] and 'bdns' not in report['errors']
    ok = by_id['bdns:11']
    assert ok['deadline'] == '2027-02-28' and ok['fee'] == 'gratis' and ok['restricted']
    assert ok['bases_url'].endswith('idDocumento=99')
    assert by_id['bdns:14']['deadline'] == '' and 'plazo en las bases' in by_id['bdns:14']['flags']
    vanity = by_id['bdns:15']
    assert vanity['fee'] == 'de pago' and any(f.startswith('posible vanity') for f in vanity['flags'])
    assert 'bases: https://www.infosubvenciones.es' in rd.markdown(report)


def test_senales_de_texto_sin_falsos_positivos_obvios():
    assert rd.text_signals('La inscripción es gratuita.')['fee'] == 'gratis'
    assert rd.text_signals('Sin cuota de inscripción')['fee'] == 'gratis'
    assert rd.text_signals('Se abonará una cuota de inscripción de 5 €')['fee'] == 'de pago'
    clean = rd.text_signals('El autor conserva los derechos. Se editarán 500 ejemplares para el autor.')
    assert clean['vanity'] == [] and not clean['restricted']


def test_regresion_lenteja_gratis_pero_cesion_de_derechos_va_a_revisar():
    """Caso real 2026: bases gratuitas, premios de 300/200/100 € y condiciones amplias de derechos en la p. 4."""
    text = ('La participación es gratuita. Se otorgarán tres premios de 300, 200 y 100 euros. '
            'Los autores de las obras ganadoras y finalistas ceden a la organización los derechos de reproducción '
            'y publicación de sus obras sin contraprestación.')
    signals = rd.text_signals(text)
    assert signals['fee'] == 'gratis' and signals['rights'] and signals['vanity'] == []
    assert rd.text_signals('El autor conserva los derechos de su obra.')['rights'] is False
    cand = {'official_url': 'https://ayto.example.es/bases.pdf', 'deadline': '2026-12-17', 'fee': 'gratis',
            'restricted': False, 'rights': True}
    assert rd.tier(cand) == ('revisar', ['cesión de derechos: leer alcance'])


def test_regresion_gerald_brenan_cuota_no_consta_no_es_lista():
    """Caso real 2026: Convoca enlaza el PDF oficial y el plazo, pero no dice nada de cuota."""
    convoca = [contest(1, 'XXIII Premio de Relato «Gerald Brenan»', deadline='2026-12-18', fee={'free': False},
                       sources=[{'url': 'https://alhauringr.example/BASES-XXIII-PREMIO-GERALD-BRENAN.pdf'}])]
    cand = rd.discover({}, fake_get(convoca), TODAY)['candidates'][0]
    assert cand['fee'] == 'no consta' and cand['tier'] == 'revisar' and cand['flags'] == ['gratuidad sin acreditar']


def test_misma_entidad_otro_genero_no_es_el_mismo_premio():
    known = {'items': [{'id': 'ateneo-micro', 'title': 'I Certamen de Microrrelatos «Ateneo de Mairena del Aljarafe» 2026',
                        'deadline': '2026-06-01', 'source_url': 'https://ateneo.example/micro'}], 'watchlist': []}
    convoca = [contest(1, 'I Certamen de Cómic «Ateneo de Mairena del Aljarafe» 2026'),
               contest(2, 'II Certamen de Microrrelatos «Ateneo de Mairena del Aljarafe» 2027')]
    cands = {c['title']: c for c in rd.discover(known, fake_get(convoca), TODAY)['candidates']}
    assert 'new_edition_of' not in cands['I Certamen de Cómic «Ateneo de Mairena del Aljarafe» 2026']
    assert cands['II Certamen de Microrrelatos «Ateneo de Mairena del Aljarafe» 2027']['new_edition_of'] == 'ateneo-micro'


def test_boe_caido_no_tumba_las_demas():
    def get(url):
        if 'boe.es' in url:
            raise TimeoutError
        return fake_get([contest(1, 'Premio Superviviente')])(url)
    report = rd.discover({}, get, TODAY)
    assert [c['title'] for c in report['candidates']] == ['Premio Superviviente']


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
    print('ok')
