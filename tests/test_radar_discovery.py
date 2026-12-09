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


def fake_get(convoca=None, bdns=None, fail=()):
    def get(url):
        if any(name in url for name in fail):
            raise TimeoutError
        if 'convocaliteraria' in url:
            return {'contests': convoca or []}
        return {'content': bdns or []}
    return get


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
    assert text.count('\n- **') == 2 and '… y 2 más' in text


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
    print('ok')
