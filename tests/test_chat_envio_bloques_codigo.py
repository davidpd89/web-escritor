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

sync_api = pytest.importorskip('playwright.sync_api')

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
