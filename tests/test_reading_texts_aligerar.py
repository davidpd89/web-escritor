"""El catálogo aligerado de los bucles de textos suelta solo campos que la generación no usa (RAM, 18/12/2026)."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reading_texts_aligerar', ROOT / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)


def test_aligerar_quita_solo_los_campos_sobrantes():
    libro = {'id': 'isbn-1', 'estado': 'publicado', 'titulo': 'T', 'sinopsis': 'S'}
    libro.update({k: 'x' for k in rt.CAMPOS_SOBRANTES})
    data = rt.aligerar({'libros': [libro]})
    assert data['libros'] == [{'id': 'isbn-1', 'estado': 'publicado', 'titulo': 'T', 'sinopsis': 'S'}]


def test_ningun_modulo_de_textos_lee_un_campo_sobrante():
    """Si un módulo de la generación empieza a leer uno de estos campos, hay que sacarlo de la lista."""
    fuentes = [ROOT / 'scripts/reading-texts.py', *sorted((ROOT / 'scripts').glob('reading_texts*.py'))]
    for path in fuentes:
        code = path.read_text(encoding='utf-8')
        code = code.split('CAMPOS_SOBRANTES = (', 1)[0] + code.split('CAMPOS_SOBRANTES = (', 1)[-1].split(')', 1)[-1] \
            if 'CAMPOS_SOBRANTES = (' in code else code
        for campo in rt.CAMPOS_SOBRANTES:
            assert not re.search(rf"[\[(]\s*['\"]{campo}['\"]", code), f'{path.name} lee {campo}'


def test_ni_las_funciones_ajenas_que_usa_la_generacion_leen_un_campo_sobrante():
    """Funciones de otros módulos que reading-texts llama sobre los libros, con sus llamadas internas."""
    import ast
    usadas = {'scripts/build-reading-catalogue.py': ['amazon_destination', 'categories', 'index_categories', 'purchase_formats'],
              'scripts/reading_taxonomy.py': ['apply_second_opinion', 'asked_genres'],
              'scripts/check-copy-tildes.py': ['_cased', 'clean_generated', 'technical_occurrence']}
    for rel, nombres in usadas.items():
        src = (ROOT / rel).read_text(encoding='utf-8')
        # Solo las del módulo: una anidada ya va en el texto de la que la contiene, y por nombre se confundirían (hay
        # varias «compute», una por cada dato que se guarda en caché; 24/12/2026).
        funcs = {n.name: n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef)}
        pendientes, vistas = list(nombres), set()
        while pendientes:
            nombre = pendientes.pop()
            if nombre in vistas or nombre not in funcs:
                continue
            vistas.add(nombre)
            cuerpo = ast.get_source_segment(src, funcs[nombre])
            for campo in rt.CAMPOS_SOBRANTES:
                assert not re.search(rf"[\[(]\s*['\"]{campo}['\"]", cuerpo), f'{rel}:{nombre} lee {campo}'
            pendientes += [n.func.id for n in ast.walk(funcs[nombre]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
        assert set(nombres) <= vistas, f'{rel}: ya no existe alguna de {nombres}'
