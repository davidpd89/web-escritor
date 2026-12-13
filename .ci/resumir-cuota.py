from collections import Counter, defaultdict
import json
from pathlib import Path

base = Path(__file__).resolve().parent
data = json.loads((base / 'cuota-medicion-2026-12-13.json').read_text(encoding='utf-8'))
totals = Counter()
groups = defaultdict(Counter)
for session in data['sessions']:
    stats = session['stats']
    assert stats['total'] == sum(stats.get(k, 0) for k in ('fresh_input', 'cache_write', 'cache_read', 'output'))
    totals.update(stats)
    # Una sesión con varios resúmenes no se cuenta una vez por cada resumen.
    key = ' + '.join(session['logs']) if session['logs'] else 'sin log coincidente (' + session['account'] + ')'
    groups[key].update(stats)
    groups[key]['sesiones'] += 1
assert sum(v['total'] for v in groups.values()) == totals['total']
result = {'desde': data['since_utc'], 'hasta': data['until_utc'],
          'logs': len(data['logs_examined']), 'sesiones': len(data['sessions']),
          'totales': dict(totals), 'por_encargo_log': [
              {'logs': label, **dict(stats)} for label, stats in sorted(
                  groups.items(), key=lambda item: item[1]['total'], reverse=True)],
          'limite': 'Sesión/log, no cada subtarea. Tokens observados, no porcentaje de cuota.'}
(base / 'cuota-encargos-2026-12-13.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
print(json.dumps({**result, 'por_encargo_log': result['por_encargo_log'][:10]}, indent=2))
