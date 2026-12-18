"""El buscador del catálogo no aparenta funcionar sin JavaScript (lección «buscador-fuera-del-fieldset»).

Clase: todo control con data-filter que el panel coloca FUERA del <fieldset disabled> debe llevar `disabled` en el
HTML estático y reading-catalogue.js debe habilitarlo con el resto (enableControls). Desde #2134 el buscador va
en .catalogue-search-area, fuera del fieldset; sin JS quedaba activo y la QA de resiliencia falló en main 37 veces.

Sin red ni navegador: usa filter_panel real y el código fuente del JS.
"""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("catalogo_buscador_sin_js", ROOT / "scripts/build-reading-catalogue.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

BUSCADOR = ('<label class="catalogue-search"><span class="sr-only">Buscar</span>'
            '<input type="search" name="q" data-filter="q" maxlength="200" autocomplete="off"></label>')


class BuscadorSinJs(unittest.TestCase):
    def test_controles_fuera_del_fieldset_nacen_deshabilitados(self):
        html = builder.filter_panel(BUSCADOR, '', '')
        fuera = html.split('<fieldset', 1)[0]
        controles = re.findall(r'<(?:input|select|textarea|button)\b[^>]*data-filter="[^"]+"[^>]*>', fuera)
        self.assertTrue(controles, 'el buscador debe seguir fuera del fieldset (si vuelve dentro, este test sobra)')
        for control in controles:
            self.assertRegex(control, r'\sdisabled(?=[\s>])', f'{control} aparenta funcionar sin JavaScript')
        self.assertIn('<fieldset disabled>', html)

    def test_el_js_habilita_y_deshabilita_el_buscador_con_el_resto(self):
        js = (ROOT / 'assets/reading-catalogue.js').read_text(encoding='utf-8')
        cuerpo = js.split('const enableControls = on => {', 1)[1].split('\n  };', 1)[0]
        self.assertIn("dataset.filter === 'q'", cuerpo)
        self.assertIn('.disabled = !on', cuerpo)

    def test_la_qa_de_resiliencia_exige_buscador_deshabilitado_y_abre_secciones_plegables(self):
        qa = (ROOT / 'qa/reading-failure-resilience-browser.mjs').read_text(encoding='utf-8')
        self.assertIn("isDisabled(),'Unavailable search must not pretend to work'", qa)
        self.assertIn("details[data-panel-section]", qa)


if __name__ == '__main__':
    unittest.main()
