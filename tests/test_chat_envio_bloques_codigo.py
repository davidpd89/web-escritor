"""La lectura de respuestas saca el código de los visores de bloque (Gemini «JSON / Tree / Código»).

El 18/12/2026 Gemini empezó a pintar los bloques ```json en un visor que arranca en el árbol: innerText solo
daba el árbol plegado y todos los lotes de Gemini acababan «sin respuesta». Se prueba en Chromium real porque
innerText depende del pintado (display: none).
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import chat_envio  # noqa: E402

_spec = importlib.util.spec_from_file_location('reading_texts_bloques', ROOT / 'scripts/reading-texts.py')
_rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_rt)
extract_json = _rt.extract_json


def test_un_json_mal_cerrado_no_pierde_el_lote():
    a, b = ({'id': i, 'clasificacion': {'genero': 'Ensayo'}, 'bloques': [{'texto': 'con {llaves}', 'evidencias': ['x']}]} for i in 'ab')
    bueno = json.dumps({'fichas': [a, b]})
    assert _rt.rescatar_fichas(bueno) == [a, b]
    assert extract_json(bueno[:-2] + '}]}') is None  # el cierre de Meta del 26/12, con una llave de más
    assert _rt.rescatar_fichas('JSON' + bueno[:-2] + '}]}') == [a, b]
    assert _rt.rescatar_fichas(bueno[:-30]) == [a]  # cortado: la entera se queda
    assert _rt.rescatar_fichas(bueno.replace('"genero": "Ensayo"', '"genero" "Ensayo"', 1)) == [b]  # rota la primera
    assert _rt.rescatar_fichas('lo siento') is None

FICHAS = {'fichas': [{'id': 'x1', 'bloques': [{'modulo': 'a', 'texto': 'hola'}]}]}
CRUDO = json.dumps(FICHAS, ensure_ascii=False)

# Estructura copiada (reducida) del DOM de Gemini del 18/12/2026.
VISOR_GEMINI = f'''<model-response><message-content><div>
<p>Aquí tienes:</p>
<code-block><div class="header"><span>JSON</span><span>Tree</span><span>Código</span></div>
<div class="tree"><div>{{</div><div>fichas</div><div>:</div><div>[ … ]</div><div>1 elemento</div></div>
<pre style="display: none;"><code data-code-language="json">{CRUDO}</code></pre>
<pre style="display: none;"><code class="language-json" data-code-language="json">{CRUDO}</code></pre>
</code-block>
<p>Fin.</p>
</div></message-content></model-response>'''

BLOQUE_NORMAL = f'''<model-response><message-content><div>
<pre><code class="language-json">{CRUDO}</code></pre>
</div></message-content></model-response>'''


def _leer(html):
    # Por prueba y no al importar: sin Playwright el fichero sigue ejecutando la prueba sin navegador.
    sync_api = pytest.importorskip('playwright.sync_api')
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:  # sin Chromium instalado en este entorno
            pytest.skip(f'Chromium no disponible: {exc}')
        try:
            page = browser.new_page()
            page.set_content(f'<html><body>{html}</body></html>')
            return chat_envio.ultima_respuesta(page, 'model-response message-content')
        finally:
            browser.close()


def test_visor_en_arbol_devuelve_el_json_completo():
    leido = _leer(VISOR_GEMINI)
    assert leido['n'] == 1
    assert extract_json(leido['text']) == FICHAS['fichas']
    assert 'Aquí tienes' in leido['text'] and 'Fin.' in leido['text']
    assert leido['text'].count(CRUDO) == 1


def test_bloque_visible_no_se_duplica():
    leido = _leer(BLOQUE_NORMAL)
    assert leido['text'].count(CRUDO) == 1
    assert extract_json(leido['text']) == FICHAS['fichas']


def test_visor_de_copilot_que_solo_pinta_las_primeras_lineas():
    """26/12: Copilot escribía las 20 fichas, su visor dejaba 2 a la vista y se le pedían otra vez las otras 18."""
    def respuesta(oculto, visible):
        copia = f'<span style="display:none">{oculto}</span>' if oculto else ''
        return _leer(f'''<model-response><message-content><div>{copia}<div role="group"><div
            class="scriptor-component-code-block" style="white-space:pre">{visible}</div></div></div></message-content></model-response>''')['text']
    assert respuesta(CRUDO, CRUDO[:20]) == f'```json\n{CRUDO}\n```'
    assert respuesta('', CRUDO) == CRUDO, 'mientras escribe no hay copia oculta: vale lo visible'
    assert respuesta(CRUDO, CRUDO) == CRUDO, 'si ya se ve entero no se repite'


def test_la_lectura_toma_el_codigo_oculto_de_los_visores():
    """Sin navegador: el JS de lectura recorre los bloques de código y usa textContent (que incluye lo oculto)."""
    js = chat_envio.RESPUESTAS_JS
    assert "querySelectorAll('code-block, pre')" in js
    assert 'code[data-code-language]' in js
    assert 'textContent' in js


def test_respuesta_nueva_se_detecta_aunque_la_pagina_quite_las_antiguas():
    """18/12/2026: Copilot deja en la página solo los 3 últimos turnos. Con n = cuántas respuestas hay, el cuarto
    turno nunca superaba al anterior (3 -> 3), se agotaba el plazo y la corrección buena se perdía."""
    sync_api = pytest.importorskip('playwright.sync_api')
    with sync_api.sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:  # sin Chromium instalado en este entorno
            pytest.skip(f'Chromium no disponible: {exc}')
        try:
            page = browser.new_page()
            page.set_content('<html><body><div id="chat"></div></body></html>')
            turno = '''t => { const c = document.getElementById('chat');
                c.insertAdjacentHTML('beforeend', `<div class="r">respuesta ${t}</div>`);
                while (c.children.length > 3) c.firstElementChild.remove(); }'''
            vistos = []
            for t in range(1, 6):
                antes = chat_envio.ultima_respuesta(page, '.r')['n']
                page.evaluate(turno, t)
                leido = chat_envio.ultima_respuesta(page, '.r')
                assert leido['n'] > antes, (t, antes, leido)
                vistos.append(leido['text'])
            assert vistos == [f'respuesta {t}' for t in range(1, 6)]
            assert chat_envio.ultima_respuesta(page, '.r')['n'] == 5  # releer no inventa respuestas nuevas
        finally:
            browser.close()
