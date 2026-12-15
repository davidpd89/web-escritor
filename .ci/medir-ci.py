import json, subprocess, collections, datetime as dt, sys
def gh(*a):
    return json.loads(subprocess.run(['gh', *a], capture_output=True, text=True, encoding='utf-8').stdout or 'null')
def t(s): return dt.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None
runs = gh('run', 'list', '-L', '300', '--json', 'databaseId,name,event,status,conclusion,createdAt,startedAt,updatedAt,headBranch,headSha')
runs = [r for r in runs if r['status'] == 'completed' and t(r['createdAt']) > dt.datetime(2026, 12, 13, 18, tzinfo=dt.timezone.utc)]
print('runs completadas desde 13/12 18:00 UTC:', len(runs))
min_ev = collections.Counter(); min_wf = collections.Counter(); n_wf = collections.Counter()
espera = []; fails = collections.Counter(); total = collections.Counter()
for r in runs:
    d = (t(r['updatedAt']) - t(r['startedAt'])).total_seconds() / 60
    min_wf[r['name']] += d; n_wf[r['name']] += 1; min_ev[r['event']] += d
    espera.append((t(r['startedAt']) - t(r['createdAt'])).total_seconds() / 60)
    total[r['name']] += 1
    if r['conclusion'] == 'failure': fails[r['name']] += 1
print('minutos de ejecucion por evento:', {k: round(v) for k, v in min_ev.items()})
print('espera media antes de arrancar (run) min:', round(sum(espera) / len(espera), 1), 'max', round(max(espera)))
print('--- top workflows por minutos (ejecuciones, min totales, fallos)')
for k, v in min_wf.most_common(12):
    print(f'{k[:40]:40} n={n_wf[k]:3} min={v:6.0f} med={v/n_wf[k]:5.1f} fallos={fails[k]}')
# reinicios: shas distintos por rama de PR
shas = collections.defaultdict(set)
for r in runs:
    if r['event'] == 'pull_request': shas[r['headBranch']].add(r['headSha'])
print('--- pushes distintos (CI completa) por rama de PR')
for b, s in sorted(shas.items(), key=lambda x: -len(x[1]))[:10]: print(len(s), b)
