"""Logos de las editoriales: que sea el suyo, que se vea y que una web caída no pare la pasada."""
import datetime as dt
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import editoriales_logos as logos  # noqa: E402

HOY = dt.date(2027, 1, 1)


def dibujo(tinta=(20, 20, 20, 255), fondo=(0, 0, 0, 0), caja=(300, 120), formato='PNG'):
    imagen = Image.new('RGBA', caja, fondo)
    ImageDraw.Draw(imagen).rectangle((40, 30, 259, 89), fill=tinta)
    ImageDraw.Draw(imagen).rectangle((120, 50, 180, 70), fill=fondo)
    salida = io.BytesIO()
    imagen.save(salida, formato)
    return salida.getvalue()


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    for variable in ('READING_COVERS_STORE_DIR', 'READING_COVERS_STORE_URL'):
        monkeypatch.delenv(variable, raising=False)
    (tmp_path / 'data/reading-publisher-texts').mkdir(parents=True)
    (tmp_path / 'assets/reading-covers').mkdir(parents=True)
    escribir = lambda ruta, x: (tmp_path / ruta).write_text(json.dumps(x), encoding='utf-8')  # noqa: E731
    escribir('data/reading-publishers.json', {'editoriales': [{'slug': 'faro', 'nombre': 'Faro'}, {'slug': 'nube', 'nombre': 'Nube'}]})
    escribir('data/editoriales.json', {'publishers': [{'slug': 'faro', 'name': 'Faro', 'website_url': 'https://www.editorialfaro.com/'},
                                                      {'slug': 'nube', 'name': 'Nube', 'website_url': 'https://nube.es/'}]})
    escribir('data/editoriales-wikidata.json', {'editoriales': {}})
    return tmp_path


def red(url):
    if url.startswith('https://www.editorialfaro.com'):
        if url.endswith('.png'):
            return dibujo(), url
        return b'<header><a href="/"><img src="/img/logo-faro.png" alt="Faro"></a></header>', url
    raise OSError('sin respuesta')


def test_la_web_caida_no_para_a_las_demas_y_se_reintenta_antes(raiz):
    cuenta = logos.run(raiz, hoy=HOY, traer=red, log=lambda _: None)
    datos = logos.leer(raiz)
    assert cuenta == {'mirados': 2, 'logos': 1, 'web_sin_respuesta': 1}
    assert (datos['logos']['faro']['ancho'], datos['logos']['faro']['alto']) == (220, 60)
    assert (raiz / datos['logos']['faro']['url'].lstrip('/')).is_file()
    assert logos.run(raiz, hoy=HOY, traer=red, log=lambda _: None) == {'mirados': 0}
    assert logos.run(raiz, hoy=HOY + dt.timedelta(days=8), traer=red, log=lambda _: None)['mirados'] == 1


@pytest.mark.parametrize('web,nombre,suya', [
    ('https://www.edicionesurano.com/', 'Urano', True), ('https://www.edhasa.es', 'Edhasa', True),
    ('https://www.todostuslibros.com/editorial/urano', 'Urano', False), ('https://www.planetadelibros.com/editorial/booket/5', 'Booket', False)])
def test_solo_vale_la_web_que_se_llama_como_el_sello(web, nombre, suya):
    assert logos.se_llama(web, nombre) is suya


def test_no_se_confunde_con_los_logos_ajenos_de_la_cabecera():
    pagina = '''<header><a href="/"><img class="logo" src="/a/marca-faro.svg" alt="Faro"></a>
      <a href="/"><img src="/a/logo-kit-digital.png"></a><a href="https://x.test"><img src="/a/facebook-logo.png"></a></header>
      <footer><a href="/"><img class="logo" src="/a/pie-logo.png"></a></footer>'''
    assert logos.candidatos(pagina, 'https://faro.es/', 'Faro') == ['https://faro.es/a/marca-faro.svg']


def test_la_web_que_declara_su_logo_manda():
    pagina = '<script type="application/ld+json">{"@type":"Organization","logo":{"@type":"ImageObject","url":"https:\\/\\/faro.es\\/logo.png"}}</script>'
    assert logos.candidatos(pagina, 'https://faro.es/', 'Faro') == ['https://faro.es/logo.png']


def test_un_logo_blanco_pide_fondo_oscuro_y_uno_diminuto_no_entra():
    assert logos.preparar(dibujo((255, 255, 255, 255)), None)[3] == 'oscuro'
    assert logos.preparar(dibujo(), None)[3] == ''
    assert logos.preparar(dibujo(fondo=(255, 255, 255, 255)), None)[1:3] == (220, 60)
    salida = io.BytesIO()
    Image.new('RGBA', (16, 16), (200, 0, 0, 255)).save(salida, 'PNG')
    assert logos.preparar(salida.getvalue(), None) is None


def test_el_logo_que_trae_su_caja_blanca_no_pide_fondo_oscuro():
    imagen = Image.open(io.BytesIO(dibujo(fondo=(255, 255, 255, 255))))
    imagen.putpixel((0, 0), (0, 0, 0, 0))
    salida = io.BytesIO()
    imagen.save(salida, 'PNG')
    assert logos.preparar(salida.getvalue(), None)[3] == ''


def test_el_nombre_en_blanco_junto_a_un_dibujo_de_color_pide_fondo_oscuro():
    imagen = Image.new('RGBA', (300, 100), (0, 0, 0, 0))
    ImageDraw.Draw(imagen).rectangle((10, 10, 90, 90), fill=(220, 90, 60, 255))
    ImageDraw.Draw(imagen).rectangle((110, 35, 290, 65), fill=(255, 255, 255, 255))
    salida = io.BytesIO()
    imagen.save(salida, 'PNG')
    assert logos.preparar(salida.getvalue(), None)[3] == 'oscuro'


def test_un_dominio_aparcado_no_presta_su_logo():
    pagina = '<header><a href="/"><img class="logo" alt="Namecheap Logo" src="logo.svg"></a></header>'
    assert logos.candidatos(pagina, 'https://www.sello.com/', 'Sello') == []


@pytest.mark.parametrize('titulo,es', [
    ('ECC99 \u0e40\u0e27\u0e47\u0e1a\u0e2b\u0e27\u0e22', True), ('Situs Judi Slot Gacor', True), ('sello.com domain is for sale', True),
    ('Editorial Faro | Libros', False), ('Nube · Apuestas literarias de otoño', False), ('El dominio del alma — Faro', False), ('', False),
])
def test_un_dominio_que_ahora_es_de_otro_se_reconoce_por_su_titulo(titulo, es):
    assert logos.ocupada(f'<html><head><title>{titulo}</title></head></html>'.encode()) is es


def test_la_ficha_deja_de_enlazar_la_web_que_ahora_es_de_otro_y_la_recupera(raiz, monkeypatch):
    ruta = raiz / 'data/editoriales-wikidata.json'
    ruta.write_text(json.dumps({'editoriales': {'faro': {'web': 'https://www.editorialfaro.com/'}, 'nube': {'web': 'https://nube.es/'}}}), encoding='utf-8')
    ajena = lambda u: ('<title>Casino Faro</title>'.encode(), u) if 'faro' in u else red(u)  # noqa: E731
    enlace = lambda slug: (monkeypatch.setattr(logos.editoriales_wikidata, '_CACHE', {}), logos.editoriales_wikidata.web_oficial(slug, raiz))[1]  # noqa: E731
    cuenta = logos.run(raiz, hoy=HOY, webs=True, traer=ajena, log=lambda _: None)
    assert 'logos' not in cuenta
    assert logos.leer(raiz)['webs_ocupadas'] == {'editorialfaro.com': '2027-01-01'}
    assert (enlace('faro'), enlace('nube')) == ('', 'https://nube.es/')
    logos.run(raiz, hoy=HOY, webs=True, traer=red, log=lambda _: None)
    assert enlace('faro') == 'https://www.editorialfaro.com/'


def test_un_logo_descartado_a_mano_no_vuelve(raiz):
    logos.guardar({'logos': {}, 'sin_logo': {}, 'descartados': {'faro': 'es una foto'}}, raiz)
    assert 'logos' not in logos.run(raiz, hoy=HOY, traer=red, log=lambda _: None)
    assert logos.leer(raiz)['descartados'] == {'faro': 'es una foto'}


def test_sin_navegador_el_svg_queda_para_otra_pasada(raiz):
    class Roto(logos.Pintor):
        def __call__(self, svg):
            raise logos.SinNavegador
    original, logos.Pintor = logos.Pintor, Roto
    try:
        cuenta = logos.run(raiz, hoy=HOY, solo=('faro',), log=lambda _: None, traer=lambda u: (b'<svg xmlns="http://www.w3.org/2000/svg"/>', u) if u.endswith('.png') else red(u))
    finally:
        logos.Pintor = original
    assert cuenta == {'mirados': 1, 'web_sin_respuesta': 1}


def test_se_carga_sin_librerias_de_terceros():
    """El generador del catálogo y la CI importan estos módulos sin tener bs4, requests ni PIL instalados."""
    codigo = ('import sys; sys.modules.update(dict.fromkeys(("bs4", "requests", "PIL", "lxml"))); '
              f'sys.path.insert(0, {str(Path(logos.__file__).parent)!r}); import editoriales_logos, editoriales_web')
    hecho = subprocess.run([sys.executable, '-c', codigo], capture_output=True, text=True, timeout=60)
    assert hecho.returncode == 0, hecho.stderr
