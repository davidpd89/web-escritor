import importlib.util
import sys
import unittest
from contratos_html import HTMLParser  # caché de eventos compartida (scripts/html_eventos.py)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pagefind_builder', ROOT / 'scripts/build-pagefind-index.py')
builder = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = builder
spec.loader.exec_module(builder)

class Titles(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.values = []

    def handle_starttag(self, tag, attrs):
        if tag != 'meta':
            return
        data = dict(attrs)
        if data.get('data-pagefind-meta') == 'title[content]':
            self.values.append(data.get('content'))

class RegistryTitleParity(unittest.TestCase):
    def test_real_registered_titles(self):
        registry = builder.load_registry_by_source(ROOT)
        pages = builder.eligible_pages(ROOT)
        checked = 0
        for rel in pages:
            entry = registry.get(rel, {})
            label = str(entry.get('label') or '').strip()
            if not label:
                continue
            original = (ROOT / rel).read_text(encoding='utf-8')
            generated = builder.inject_registry_search_title(original, entry)
            # El original sale de la caché de eventos (misma página que el resto de
            # contratos); solo se tokeniza el trozo insertado. Antes se parseaba el
            # HTML generado entero, sin caché: 448 s por puerta (23/12).
            corte = 0
            while corte < len(original) and generated[corte] == original[corte]:
                corte += 1
            # Si el trozo insertado empieza igual que lo que sigue («<meta »), el
            # prefijo común se mete dentro de la etiqueta: volver a su «<».
            corte = max(0, generated.rfind('<', 0, corte + 1))
            insertado = generated[corte:corte + len(generated) - len(original)]
            self.assertEqual(generated, original[:corte] + insertado + original[corte:], f'{rel}: la inyección no es una inserción única')
            base = Titles()
            base.feed(original)
            trozo = Titles()
            trozo.feed(insertado)
            values = trozo.values + base.values
            self.assertEqual(values, [label], f'{rel}: título Pagefind distinto de {label!r}; obtenido {values!r}')
            checked += 1
        self.assertGreater(checked, 0, 'No se encontraron páginas reales con títulos registrados')

if __name__ == '__main__':
    unittest.main()
