"""Registro de obras: varias ediciones de un mismo libro comparten un `work_id` estable (SEO P1, plan con GPT 08/12).

`data/reading-works.json` es estado persistente, no un derivado: un id, una vez dado, no se reutiliza ni se
renumera aunque cambie el título o el orden del catálogo. Por eso la carga lo actualiza antes del builder y lo
publica con los datos, y el builder solo lo lee.

- `ediciones`: id de libro → id de obra. Acumulativo: una edición retirada conserva su entrada.
- `obras`: id de obra → {estado, titulo, autores}. `titulo` y `autores` son los de la primera vez.
- `estado`: `verificada` si todas las ediciones están en el mismo idioma y ninguna es una adaptación o un resumen;
  si no, `probable`. Solo una obra verificada se publica en el JSON-LD (`exampleOfWork` / `workExample`); una
  probable queda para revisión y sus ediciones siguen siendo libros independientes.

Agrupar es conservador: mismos autores, la misma clave de edición del builder (`group_editions`) y los mismos
números en el título («Saga (Libro 1)» y «Saga (Libro 2)» son obras distintas). Separar de más solo pierde un
agrupamiento; juntar de más diría a los buscadores que dos libros distintos son el mismo.

Uso: python scripts/reading-works.py [--comprobar]
"""
import argparse
import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from author_names import author_key  # noqa: E402
WORKS = 'data/reading-works.json'
# Una de estas en el título y la «edición» ya no es el mismo texto: adaptación, resumen, versión ilustrada para
# niños… Se agrupa (para revisarla) pero no se publica como la misma obra.
ADAPTATION = re.compile(r'adaptad[ao]|adaptacion|abreviad[ao]|resumen|comic|novela grafica|manga|infantil|'
                        r'para ninos|para jovenes|seleccion|antologia|version (?:libre|juvenil)|graphic novel')


def load_builder():
    spec = importlib.util.spec_from_file_location('reading_catalogue_works', ROOT / 'scripts/build-reading-catalogue.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return builder


def read(root=ROOT):
    """El registro, o uno vacío si aún no existe (un builder en una rama vieja no debe romperse por ello)."""
    path = Path(root) / WORKS
    if not path.exists():
        return {'ediciones': {}, 'obras': {}}
    data = json.loads(path.read_text(encoding='utf-8'))
    return {'ediciones': dict(data.get('ediciones') or {}), 'obras': dict(data.get('obras') or {})}


def groups(books, builder):
    """Listas de ediciones (≥2) de la misma obra, en el orden del catálogo."""
    by_authors = defaultdict(list)
    for b in books:
        if b.get('autores'):
            by_authors[frozenset(author_key(n) for n in b['autores'])].append(b)
    out = []
    for same in by_authors.values():
        for main, others in builder.group_editions(same):
            by_numbers = defaultdict(list)
            for b in (main, *others):
                by_numbers[tuple(re.findall(r'\d+', b['titulo']))].append(b)
            out.extend(g for g in by_numbers.values() if len(g) >= 2)
    return out


# Contenido que cambia de una edición a otra: ampliada, cuaderno de actividades, pegatinas…
VARIABLE = re.compile(r'ampliad[ao]|aumentad[ao]|actividades|cuaderno|colorear|pegatinas|recortables|libro juego|'
                      r'pasatiempos|solucionario')
# Autoría que no identifica a una persona: una editorial, un equipo, «varios autores», anónimo.
CORPORATE = re.compile(r'\b(?:ediciones|editorial|editores|editions|publishing|equipo|redaccion|varios|vv ?aa|'
                       r'autores|anonimo|colectivo)\b|\bs ?[al]\b$')


def plain_title(builder):
    """Título sin acentos y sin la colección que lleva «selección» en el nombre: «(CLÁSICOS - Tus Libros-Selección)» de
    Anaya es el texto íntegro, y tomarla por un resumen dejaba sin comparador «El retrato de Dorian Gray»."""
    def plain(title):
        return builder.BRACKETS.sub(lambda m: ' ' if 'seleccion' in m.group(0) and builder._bracket_key(m.group(0)) in builder.COLLECTIONS
                                    else m.group(0), builder._plain(title))
    return plain


def state(group, plain):
    """`verificada` solo si nada hace dudar; si no, `probable` (ronda GPT 08/12: agrupar ≠ verificar; ante la
    duda, no publicar). Se parte del grupo ya hecho por `groups()` (mismos autores y misma clave de título).

    Un homónimo (dos libros distintos con el mismo título y los mismos autores) casi solo se da con una autoría
    corporativa («La granja» de Susaeta) o un contenido que varía (cuadernos, actividades). No se usa el largo del
    título ni una lista de colecciones: «Ficciones (Hispánica)» o «Siddhartha (Spanish Edition)» son la misma obra,
    y una lista habría que mantenerla a mano (probado sobre las 123 obras del 08/12)."""
    titles = [plain(b['titulo']) for b in group]
    if len({b.get('idioma') for b in group}) > 1 or not all(b.get('idioma') for b in group):
        return 'probable'
    if any(ADAPTATION.search(t) or VARIABLE.search(t) for t in titles):
        return 'probable'
    if any(CORPORATE.search(re.sub(r'[^a-z0-9 ]+', ' ', plain(a)).strip()) for a in group[0]['autores']):
        return 'probable'
    return 'verificada'


def next_id(obras):
    return 'w_%06d' % (max((int(k[2:]) for k in obras if re.fullmatch(r'w_\d{6}', k)), default=0) + 1)


def update(registry, found, plain, display=lambda t: t, published=()):
    """Añade o actualiza las obras de `found` en `registry` (en sitio). Devuelve {nuevas, cambiadas}.

    `published`: ids de las ediciones publicadas hoy. Una publicada que ya no cae en ningún grupo (el título se
    corrigió y el grupo se partió) pierde su obra: si no, seguiría en el JSON-LD como edición de un libro que ya
    no es. Una retirada (no está en `published`) conserva su entrada."""
    ediciones, obras = registry['ediciones'], registry['obras']
    claimed = set()
    stats = {'nuevas': 0, 'cambiadas': 0}
    grouped = {b['id'] for group in found for b in group}
    for book_id in sorted(set(published) - grouped):
        if ediciones.pop(book_id, None) is not None:
            stats['cambiadas'] += 1
    for group in found:
        # La obra que ya tenía alguna de estas ediciones, la más antigua si había varias; nunca una que ya ha
        # reclamado otro grupo en esta pasada (si un grupo se parte, la segunda mitad estrena id).
        previous = sorted({ediciones[b['id']] for b in group if b['id'] in ediciones} - claimed)
        wid = previous[0] if previous else next_id(obras)
        claimed.add(wid)
        if wid not in obras:
            obras[wid] = {'titulo': display(group[0]['titulo']), 'autores': list(group[0]['autores'])}
            stats['nuevas'] += 1
        new_state = state(group, plain)
        if obras[wid].get('estado') != new_state:
            obras[wid]['estado'] = new_state
            stats['cambiadas'] += 1
        for b in group:
            if ediciones.get(b['id']) != wid:
                ediciones[b['id']] = wid
                stats['cambiadas'] += 1
    return stats


def dumps(registry):
    ordered = {'ediciones': dict(sorted(registry['ediciones'].items())), 'obras': dict(sorted(registry['obras'].items()))}
    return json.dumps(ordered, ensure_ascii=False, indent=1) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--comprobar', action='store_true', help='no escribir; salir con 1 si el registro cambiaría')
    args = ap.parse_args(argv)
    if args.comprobar:
        return refresh(check=True)
    try:
        return refresh(check=False)
    except Exception as exc:  # noqa: BLE001 - mejora SEO: nunca tumba la carga de la noche
        # Conservar, no bloquear: el registro anterior sigue siendo válido y el builder lo lee tal cual; las
        # ediciones nuevas se agrupan en la siguiente carga que funcione.
        print(f'AVISO: registro de obras sin actualizar ({type(exc).__name__}: {exc}); se conserva el anterior.')
        return 0


def refresh(check):
    builder = load_builder()
    sys.path.insert(0, str(ROOT / 'scripts'))
    import reading_catalogue_store as store
    data = store.load(ROOT / 'data/reading-catalogue.json')
    registry = read()
    before = dumps(registry)
    books = builder.published_books(data)
    builder.learn_collections(books)
    stats = update(registry, groups(books, builder), plain_title(builder), builder.display_title, [b['id'] for b in books])
    after = dumps(registry)
    estados = defaultdict(int)
    for o in registry['obras'].values():
        estados[o.get('estado')] += 1
    print(f"Obras: {len(registry['obras'])} ({dict(estados)}); ediciones: {len(registry['ediciones'])}; "
          f"nuevas {stats['nuevas']}, cambios {stats['cambiadas']}")
    if check:
        return int(before != after)
    if before != after:
        (ROOT / WORKS).write_text(after, encoding='utf-8', newline='\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
