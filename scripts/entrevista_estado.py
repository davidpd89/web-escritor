#!/usr/bin/env python3
"""¿Qué le falta a una entrevista para publicarse? La lista completa, para no fiarse de la memoria.

Uso: python scripts/entrevista_estado.py <slug>
Mira ~/Entrevistas/<slug>/, data/entrevistas/<slug>.json y el catálogo. Sale con 1 si falta algo obligatorio.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import entrevista_cuestionario as cuestionario
import reading_catalogue_store as almacen

ROOT = Path(__file__).resolve().parents[1]
# Lo que contesta y no se publica: quien entrevista lo lee, porque puede traer un encargo, una condición o una noticia.
PARA_TI = {'firma': 'cómo firma', 'web': 'su web', 'redes': 'sus redes', 'extras': 'qué añadir a la página de su libro',
           'requisitos': 'qué NO quiere que salga', 'colaborar': 'qué le gustaría que hiciéramos', 'cable': 'la tarea que le quita tiempo',
           'cajon': 'cajón desastre (publicar a mano lo que sea para lectores)', 'permiso': 'permiso'}
BLOQUES = {'entradilla': 'Entradilla', 'sobre_el_libro': 'De qué hablamos', 'chispa': 'La chispa', 'trozo': 'Mi trozo favorito', 'preguntas': 'La conversación',
           'rapidas': 'En una línea', 'lectores': 'Para quién es', 'propias': 'De cosecha propia', 'estanteria': 'Estantería o menciones'}


def revisa(slug: str, root: Path = ROOT, casa: Path = Path.home() / 'Entrevistas') -> tuple[list[tuple[bool, str]], list[str]]:
    """([(hecho, obligatorio que comprueba)], [avisos y lo que es solo para quien entrevista])."""
    suya, ficha = casa / slug, root / f'data/entrevistas/{slug}.json'
    item = json.loads(ficha.read_text(encoding='utf-8')) if ficha.exists() else {}
    pasos = [((suya / 'respuestas.txt').exists(), 'respuestas guardadas (respuestas.txt)'),
             ((suya / 'duplicados.txt').exists(), 'duplicados mirados (entrevista_duplicados.py)'),
             (bool(item), 'ficha de la entrevista (entrevista_alta.py)')]
    avisos = []
    if (suya / 'respuestas.txt').exists():
        dato = cuestionario.persona(suya / 'persona.json')
        dato['enviado'] = cuestionario.enviado(suya / 'persona.json')
        dichas, _, _ = cuestionario.leer((suya / 'respuestas.txt').read_text(encoding='utf-8-sig'), dato)
        pasos.append(('permiso' in dichas, 'permiso por escrito'))
        avisos += [f'Para ti · {que}: {" ".join(dichas[k].split())}' for k, que in PARA_TI.items() if dichas.get(k)]
    if not item:
        return pasos, avisos
    isbn = item.get('isbn') or []
    libros = almacen.load(root / 'data/reading-catalogue.json')['libros'] if isbn else []
    suyos = [b for b in libros if b.get('isbn13') in isbn]
    autores = json.loads((root / 'data/reading-authors.json').read_text(encoding='utf-8'))['autores']
    existe = lambda x: bool(x) and (root / x.lstrip('/')).is_file()
    pasos += [(existe(item.get('foto')), 'su foto'), (existe(item.get('libro_portada')), 'portada en la entrevista'),
              (bool(item.get('frase')) and len(item.get('frase', '').split()) <= 15, 'frase en grande (15 palabras como máximo)'),
              (bool(item.get('entradilla')), 'entradilla'), (bool(item.get('descripcion_seo')), 'descripción para Google (descripcion_seo)'),
              (bool(item.get('redes')), 'su web o sus redes')]
    if item.get('oficio') == 'Escritura':
        pasos += [(any(a['slug'] == item.get('autor') for a in autores), 'ficha de autor enlazada (`autor`)'),
                  (bool(suyos), 'libro en el catálogo y enlazado (`isbn`)')]
        pasos.append((any(a['slug'] == item.get('autor') and a.get('foto') for a in autores), 'su foto en la ficha de autor (entrevista_libro.py --foto)'))
        for b in suyos:
            pasos.append((any(o.get('precio_centimos') for o in b.get('formatos_compra') or []), f'precio de Amazon en «{b.get("titulo")}»'))
            if not b.get('autopublicado'):
                pasos.append((bool(b.get('editorial_catalogo_slug')), f'ficha de la editorial ({b.get("editorial")})'))
    pasos += [(existe(item.get('compartir')), 'imagen para compartir (tarjeta_entrevista.py)'), (item.get('aprobada') is True, 'aprobada: true (publicar)'),
              ((suya / 'publicada.html').exists(), 'correo de «ya está publicada» preparado')]
    vacios = [nombre for clave, nombre in BLOQUES.items()
              if not (any(item.get(clave, {}).values()) if clave == 'trozo' else item.get(clave))]
    if vacios:
        avisos.insert(0, 'Apartados sin contenido (no se pintan; se le pueden pedir como extra): ' + ', '.join(vacios))
    return pasos, avisos


def main(slug: str) -> None:
    pasos, avisos = revisa(slug)
    for hecho, que in pasos:
        print('  hecho ' if hecho else '  FALTA ', que)
    for aviso in avisos:
        print(aviso)
    sys.exit(0 if all(h for h, _ in pasos) else 1)


if __name__ == '__main__':
    main(sys.argv[1])
