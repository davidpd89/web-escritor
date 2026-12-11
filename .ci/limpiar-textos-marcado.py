"""Inventario y reparación reproducible de textos; sin tocar evidencias, ids ni huellas.

Por defecto solo informa. --aplicar guarda los cambios y conserva lo apartado en el informe JSON.
"""
import argparse
import importlib.util
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('marcado', ROOT / 'scripts/check-copy-tildes.py')
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def repair(node, path, changes):
    if isinstance(node, str):
        clean = mod.clean_generated(node)
        if clean != node:
            changes.append({'campo': path, 'antes': node, 'despues': clean})
        return clean
    if isinstance(node, list):
        out = [repair(v, f'{path}[{i}]', changes) for i, v in enumerate(node)]
        return None if any(v is None and old is not None for v, old in zip(out, node)) else out
    if isinstance(node, dict):
        out = {k: repair(v, f'{path}.{k}', changes) for k, v in node.items()}
        return None if any(out[k] is None and node[k] is not None for k in out) else out
    return node


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--aplicar', action='store_true')
    ap.add_argument('--informe', type=Path)
    args = ap.parse_args()
    findings, counts = [], Counter()
    for folder in ('reading-texts', 'reading-author-texts', 'reading-publisher-texts'):
        for path in sorted((ROOT / 'data' / folder).glob('*.json')):
            record = json.loads(path.read_text(encoding='utf-8'))
            changes = []
            if folder == 'reading-texts':
                blocks = []
                for block in record.get('bloques', []):
                    cleaned = mod.clean_generated(block['texto'])
                    if cleaned != block['texto']:
                        changes.append({'campo': block['modulo'], 'antes': block['texto'], 'despues': cleaned})
                    if cleaned is not None:
                        blocks.append({**block, 'texto': cleaned})
                new = {**record, 'bloques': blocks}
                # La segunda opinión es texto generado, pero no se tocan las etiquetas ni las evidencias.
                if isinstance(record.get('clasificacion'), dict) and 'motivo' in record['clasificacion']:
                    reason = repair(record['clasificacion']['motivo'], 'clasificacion.motivo', changes)
                    new['clasificacion'] = {**record['clasificacion'], 'motivo': reason or ''}
            else:
                new = repair(record, '', changes)
            if not changes:
                continue
            counts[folder + ':ficheros'] += 1
            for change in changes:
                counts[folder + (':apartados' if change['despues'] is None else ':limpiados')] += 1
            findings.append({'fichero': path.relative_to(ROOT).as_posix(), 'cambios': changes})
            if args.aplicar:
                if new is None:
                    findings[-1]['registro_apartado'] = record
                    path.unlink()
                else:
                    path.write_bytes((json.dumps(new, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    result = {'resumen': dict(counts), 'hallazgos': findings}
    if args.informe:
        args.informe.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(counts), ensure_ascii=False))


if __name__ == '__main__':
    main()
