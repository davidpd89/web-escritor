"""El recorrido SEO valida el JSON-LD con las reglas comunes (scripts/jsonld_reglas.py), no con unas propias.

#2766: el recorrido tenía su copia de las reglas y exigía `name` a todo nodo Book, también a las ediciones de
`exampleOfWork.workExample`, que según schema.org y Google heredan título y autor de la obra. 12 fichas válidas
salían como `jsonld_tipo`. Clase: dos validadores del mismo JSON-LD con reglas distintas.
"""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("seo_tecnico_recorrido", RAIZ / "qa" / "seo_tecnico_recorrido.py")
seo = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = seo
spec.loader.exec_module(seo)

FICHA = "https://davidportodiaz.com/recomendaciones/libros/neuromante-edicion-especial-9788445023914/"
HERMANA = "https://davidportodiaz.com/recomendaciones/libros/neuromante-ciencia-ficcion-9788445021279/"


def ficha(**book):
    """Grafo mínimo de una ficha con su obra y una edición hermana en workExample (forma publicada en producción)."""
    libro = {
        "@type": "Book", "@id": FICHA + "#book", "url": FICHA, "name": "Neuromante", "isbn": "9788445023914",
        "author": [{"@type": "Person", "name": "William Gibson"}],
        "exampleOfWork": {
            "@type": "Book", "@id": "urn:davidportodiaz:obra:w_000021", "name": "Neuromante",
            "author": [{"@type": "Person", "name": "William Gibson"}],
            "workExample": [{"@type": "Book", "@id": HERMANA + "#book", "url": HERMANA, "isbn": "9788445021279",
                             "bookFormat": "https://schema.org/Paperback", "inLanguage": "es"}],
        },
    }
    libro.update(book)
    migas = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Inicio", "item": "https://davidportodiaz.com/"},
        {"@type": "ListItem", "position": 2, "name": "Neuromante"}]}
    return [json.dumps({"@context": "https://schema.org", "@graph": [libro, migas]})]


class ValidarJsonld(unittest.TestCase):
    def test_edicion_en_workexample_sin_name_es_valida(self):
        self.assertEqual(seo.validar_jsonld(ficha()), [])

    def test_book_principal_sin_name_sigue_fallando(self):
        clases = {c for c, _ in seo.validar_jsonld(ficha(name=""))}
        self.assertEqual(clases, {"jsonld_tipo"})

    def test_json_roto_es_jsonld_invalido(self):
        self.assertEqual([c for c, _ in seo.validar_jsonld(["{roto"])], ["jsonld_invalido"])

    def test_mismas_reglas_que_la_auditoria(self):
        """Cualquier fallo de las reglas comunes sale en el recorrido, y ninguno más."""
        from jsonld_reglas import errores_pagina
        for bloques in (ficha(), ficha(name=""), ficha(author=[]), ["{roto"]):
            self.assertEqual([d for _, d in seo.validar_jsonld(bloques)],
                             [f"{c}: {d}" for c, d in errores_pagina(bloques)])


if __name__ == "__main__":
    unittest.main()
