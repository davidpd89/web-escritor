"""Inventario y reparación reproducible de textos; sin tocar evidencias, ids ni huellas.

Por defecto solo informa. --aplicar guarda los cambios y conserva lo apartado en el informe JSON.
La lógica vive en scripts/limpiar_textos_marcado.py (la publicación de textos la usa también).
"""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('limpiar_textos_marcado', ROOT / 'scripts/limpiar_textos_marcado.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--informe', type=Path)
    args = ap.parse_args()
    resumen, hallazgos = mod.limpiar_arbol(ROOT, args.aplicar)
    if args.informe:
        args.informe.write_text(json.dumps({'resumen': resumen, 'hallazgos': hallazgos}, ensure_ascii=False, indent=2) + '\n',
                                encoding='utf-8')
    print(json.dumps(resumen, ensure_ascii=False))


if __name__ == '__main__':
    main()
