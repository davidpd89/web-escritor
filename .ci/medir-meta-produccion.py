"""Muestra pasiva de archivos de Meta que sobreviven en la última hora; sin navegador ni generación."""
from collections import Counter
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CODE = ROOT.parent / 'textos-agrupar-20261213'
OUT = ROOT.parent / 'gemini-verificacion-1213/.local/gemini-meta/out'
SNAPSHOT = ROOT / '.local/muestra-meta'
SNAPSHOT.mkdir(parents=True, exist_ok=False)
sys.path.insert(0, str(CODE / 'scripts'))
spec = importlib.util.spec_from_file_location('rt_meta_passive', CODE / 'scripts/reading-texts.py')
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)
end = time.time()
start = end - 3600
records = []
changed = 0
for path in OUT.glob('*.json'):
    stat = path.stat()
    if not start <= stat.st_mtime <= end:
        continue
    raw = path.read_bytes()
    row = json.loads(raw)
    if not str(row.get('origen', '')).startswith('meta'):
        continue
    if path.stat().st_mtime_ns != stat.st_mtime_ns:
        changed += 1
        continue
    (SNAPSHOT / path.name).write_bytes(raw)
    records.append(row)
data = rt.catalogue_store.load(CODE / 'data/reading-catalogue.json')
rt.catalogue.index_categories(data)
books = {b['id']: b for b in rt.published(data)}
errors = Counter()
valid = 0
for row in records:
    if row['id'] not in books:
        errors['fuera del catálogo del generador'] += 1
        continue
    payload = rt.payload(data, books[row['id']])
    _, why = rt.validate_text(payload, row)
    why = list(dict.fromkeys([*why, *row.get('descartados', [])]))
    if row.get('fuente_hash') != rt.source_hash(payload):
        why.append('hash no vigente')
    if why:
        errors.update(why)
    else:
        valid += 1
result = {'inicio_utc': datetime.fromtimestamp(start, timezone.utc).isoformat(),
          'fin_utc': datetime.fromtimestamp(end, timezone.utc).isoformat(),
          'segundos': 3600, 'archivos_meta': len(records), 'completas_validas': valid,
          'parciales': len(records) - valid, 'validas_supervivientes_min': valid / 60,
          'cambiados_durante_lectura_omitidos': changed, 'rechazos': dict(errors),
          'limites': 'Muestra pasiva del out compartido, origen meta; archivos supervivientes por mtime. '
                     'No cuenta sobrescritos o retirados. No aísla puerto, tiempo de respuesta ni lotes; '
                     'no equivale a benchmark controlado ni demuestra rendimiento sostenido.'}
(ROOT / '.ci/meta-produccion-2026-12-13.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps(result, indent=2))
