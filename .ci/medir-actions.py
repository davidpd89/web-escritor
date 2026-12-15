#!/usr/bin/env python3
"""Mide GitHub Actions de los ultimos N dias (solo lectura). Uso:
  python .ci/medir-actions.py [--dias 7] [--repo owner/repo] [--salida .ci/medir-actions-datos.json] [--md informe-tablas.md]
Usa `gh api` (sin jq). Cachea jobs y ficheros de PR en %TEMP%/medir-actions-cache.json para no repetir llamadas.
Imprime tablas en Markdown: workflows, gate por PR, paths, cola, fallos de infraestructura."""
import argparse, collections, datetime as dt, json, os, re, statistics, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

UTC = dt.timezone.utc
INFRA = re.compile(r"unable to fetch environment|runner.*(lost|shutdown)|lost communication|The operation was canceled|"
                   r"timed out|timeout|ECONNRESET|ETIMEDOUT|503|502|rate limit|No space left|self-hosted|"
                   r"internal server error|Failed to download|network", re.I)


def gh(path, *extra):
    p = subprocess.run(["gh", "api", path, *extra], capture_output=True, text=True, encoding="utf-8")
    if p.returncode:
        return None
    return json.loads(p.stdout or "null")


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def mins(a, b):
    return (t(b) - t(a)).total_seconds() / 60 if a and b else None


def pct(xs, q):
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def med(xs):
    return statistics.median(xs) if xs else 0.0


def listar_runs(repo, desde, hasta):
    out, dia = [], desde
    while dia < hasta:  # ventanas de 1 dia: la busqueda de la API corta en 1000 resultados
        sig = dia + dt.timedelta(days=1)
        rango = f"{dia:%Y-%m-%dT%H:%M:%SZ}..{sig:%Y-%m-%dT%H:%M:%SZ}"
        page = 1
        while True:
            d = gh(f"repos/{repo}/actions/runs?per_page=100&page={page}&created={rango}")
            if d is None:
                sys.exit("gh api fallo (limite de tasa?): reintenta mas tarde")
            rs = d.get("workflow_runs", [])
            out += rs
            if len(rs) < 100 or page >= 10:
                break
            page += 1
        dia = sig
    return {r["id"]: r for r in out}.values()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=7)
    ap.add_argument("--repo", default="davidpd89/web-escritor")
    ap.add_argument("--salida")
    ap.add_argument("--reusar-runs", action="store_true", help="reutiliza la lista de runs de la ultima ejecucion")
    ap.add_argument("--workflows-dir", default=".github/workflows")
    a = ap.parse_args()
    hasta = dt.datetime.now(UTC)
    desde = (hasta - dt.timedelta(days=a.dias)).replace(minute=0, second=0, microsecond=0)
    cache_f = os.path.join(tempfile.gettempdir(), "medir-actions-cache.json")
    cache = json.load(open(cache_f, encoding="utf-8")) if os.path.exists(cache_f) else {"jobs": {}, "pr": {}}
    rc = os.path.join(tempfile.gettempdir(), "medir-actions-runs.json")
    if os.path.exists(rc) and "--reusar-runs" in sys.argv:
        lista = json.load(open(rc, encoding="utf-8"))
    else:
        lista = list(listar_runs(a.repo, desde, hasta))
        json.dump(lista, open(rc, "w", encoding="utf-8"))
    runs = [r for r in lista if r["status"] == "completed"]
    print(f"# Medicion Actions {desde:%Y-%m-%d %H:%M}Z - {hasta:%Y-%m-%d %H:%M}Z ({len(runs)} runs completados)\n")

    # jobs de cada run (con cache; solo runs que arrancaron)
    falta = [r["id"] for r in runs if str(r["id"]) not in cache["jobs"] and r["conclusion"] != "skipped"]
    def bajar(i):
        d = gh(f"repos/{a.repo}/actions/runs/{i}/jobs?per_page=100&filter=all")
        js = [] if d is None else [{k: j.get(k) for k in ("name", "conclusion", "created_at", "started_at", "completed_at", "steps")}
                                  | {"steps": [(s["name"], s["conclusion"]) for s in j.get("steps", []) if s["conclusion"] == "failure"]}
                                  for j in d.get("jobs", [])]
        return i, js
    with ThreadPoolExecutor(12) as ex:
        for i, js in ex.map(bajar, falta):
            cache["jobs"][str(i)] = js
    jobs = {r["id"]: cache["jobs"].get(str(r["id"]), []) for r in runs}

    def min_jobs(r):
        return sum(mins(j["started_at"], j["completed_at"]) or 0 for j in jobs[r["id"]])

    # 1. por workflow
    por = collections.defaultdict(list)
    for r in runs:
        por[r["name"]].append(r)
    filas = []
    for n, rs in por.items():
        durs = [mins(r["run_started_at"], r["updated_at"]) for r in rs if r["conclusion"] != "skipped"]
        durs = [d for d in durs if d is not None]
        mj = sum(min_jobs(r) for r in rs)
        filas.append((n, len(rs), mj, med(durs), pct(durs, .9),
                      100 * sum(r["conclusion"] == "failure" for r in rs) / len(rs),
                      100 * sum(r["conclusion"] == "cancelled" for r in rs) / len(rs)))
    filas.sort(key=lambda f: -f[2])
    tot = sum(f[2] for f in filas)
    print(f"## 1. Workflows (minutos de job facturables, total {tot:.0f} min, {sum(f[1] for f in filas)} runs)\n")
    print("| Workflow | Runs | Min jobs | Mediana min | p90 min | % fallo | % cancel. |\n|---|---:|---:|---:|---:|---:|---:|")
    for f in filas[:15]:
        print(f"| {f[0]} | {f[1]} | {f[2]:.0f} | {f[3]:.1f} | {f[4]:.1f} | {f[5]:.0f} | {f[6]:.0f} |")
    ev = collections.Counter()
    for r in runs:
        ev[r["event"]] += min_jobs(r)
    print("\nMinutos por evento:", {k: round(v) for k, v in ev.most_common()})

    # 2. PR: workflows por push y tiempo hasta gate
    GATE = "Required merge gate"
    prs = collections.defaultdict(lambda: collections.defaultdict(list))  # pr -> sha -> runs
    # run.pull_requests suele venir vacio: se resuelve la PR por nombre de rama
    lp = subprocess.run(["gh", "pr", "list", "--repo", a.repo, "--state", "all", "-L", "1000", "--json", "number,headRefName"],
                        capture_output=True, text=True, encoding="utf-8")
    rama_pr = {x["headRefName"]: x["number"] for x in json.loads(lp.stdout or "[]")}
    for r in runs:
        if r["event"] == "pull_request":
            n = (r.get("pull_requests") or [{}])[0].get("number") or rama_pr.get(r["head_branch"])
            if n:
                prs[n][r["head_sha"]].append(r)
    n_wf, t_gate, camino = [], [], collections.Counter()
    camino_dur = collections.defaultdict(list)
    for pr, shas in prs.items():
        for sha, rs in shas.items():
            n_wf.append(len({r["name"] for r in rs}))
            g = [r for r in rs if r["name"] == GATE and r["conclusion"] == "success"]
            if g:
                g = g[0]
                t_gate.append(mins(g["created_at"], g["updated_at"]))
                js = [j for j in jobs[g["id"]] if j["conclusion"] == "success" and j["completed_at"]]
                if js:
                    c = max(js, key=lambda j: t(j["completed_at"]))
                    camino[c["name"]] += 1
                    # duracion del job mas largo del gate
                    l = max(js, key=lambda j: mins(j["started_at"], j["completed_at"]) or 0)
                    camino_dur[l["name"]].append(mins(l["started_at"], l["completed_at"]))
    print(f"\n## 2. PR (todas las del periodo): {len(prs)} PR, {len(n_wf)} pushes\n")
    print(f"- Workflows distintos por push: mediana {med(n_wf):.0f}, p90 {pct(n_wf, .9):.0f}, max {max(n_wf or [0])}")
    print(f"- Push -> gate verde (run creado -> terminado, {len(t_gate)} pushes con gate verde): mediana {med(t_gate):.1f} min, p90 {pct(t_gate, .9):.1f} min")
    print("\n| Job que termina el gate (camino critico) | Veces |\n|---|---:|")
    for k, v in camino.most_common(6):
        print(f"| {k} | {v} |")
    print("\n| Job mas largo del gate | n | Mediana min | p90 min |\n|---|---:|---:|---:|")
    for k, v in sorted(camino_dur.items(), key=lambda kv: -med(kv[1]))[:6]:
        print(f"| {k} | {len(v)} | {med(v):.1f} | {pct(v, .9):.1f} |")

    # 3. workflows sin filtro de paths en PR de solo docs/.ci/datos
    wf_paths = {}
    wd = a.workflows_dir
    if os.path.isdir(wd):
        for f in os.listdir(wd):
            if f.endswith((".yml", ".yaml")):
                txt = open(os.path.join(wd, f), encoding="utf-8").read()
                m = re.search(r"^name:\s*(.+)$", txt, re.M)
                nombre = m.group(1).strip().strip("'\"") if m else f
                bloque = re.search(r"^\s{2}pull_request:\s*\n((?:\s{4,}.*\n|\s*\n|\s*#.*\n)*)", txt, re.M)
                wf_paths[nombre] = bool(bloque and re.search(r"^\s+paths(-ignore)?:", bloque.group(1), re.M))
    pr_nums = [n for n in prs if str(n) not in cache["pr"]]
    def ficheros(n):
        out, p = [], 1
        while p <= 3:
            d = gh(f"repos/{a.repo}/pulls/{n}/files?per_page=100&page={p}")
            if not d:
                break
            out += [x["filename"] for x in d]
            if len(d) < 100:
                break
            p += 1
        return n, out
    with ThreadPoolExecutor(8) as ex:
        for n, fs in ex.map(ficheros, pr_nums):
            cache["pr"][str(n)] = fs
    def clase(fs):
        if not fs:
            return "?"
        if all(f.startswith(".ci/") or f.startswith("docs/") or f.endswith(".md") for f in fs):
            return "docs/.ci"
        if all(f.startswith("data/") for f in fs):
            return "data"
        return "codigo"
    cls = {n: clase(cache["pr"].get(str(n), [])) for n in prs}
    print("\n## 3. Minutos de PR por tipo de cambio y workflow sin filtro de paths\n")
    print("Tipos de PR:", dict(collections.Counter(cls.values())))
    gasto = collections.defaultdict(lambda: collections.defaultdict(float))
    cuenta = collections.defaultdict(lambda: collections.defaultdict(int))
    for pr, shas in prs.items():
        for rs in shas.values():
            for r in rs:
                gasto[r["name"]][cls[pr]] += min_jobs(r)
                cuenta[r["name"]][cls[pr]] += 1
    print("\n| Workflow (corre en PR) | filtro paths | min en PR docs/.ci | runs | min en PR data | runs | min en PR codigo |\n|---|---|---:|---:|---:|---:|---:|")
    tot_doc = tot_data = 0
    for n, g in sorted(gasto.items(), key=lambda kv: -(kv[1]["docs/.ci"] + kv[1]["data"])):
        if g["docs/.ci"] + g["data"] < 5:
            continue
        print(f"| {n} | {'si' if wf_paths.get(n) else 'no'} | {g['docs/.ci']:.0f} | {cuenta[n]['docs/.ci']} | {g['data']:.0f} | {cuenta[n]['data']} | {g['codigo']:.0f} |")
        tot_doc += g["docs/.ci"]; tot_data += g["data"]
    print(f"\nTotal en PR solo docs/.ci: {tot_doc:.0f} min; solo data/: {tot_data:.0f} min")

    # 4. cola
    cola_run = []
    for r in runs:
        ini = [t(j["started_at"]) for j in jobs[r["id"]] if j["started_at"]]
        if ini:
            cola_run.append((min(ini) - t(r["created_at"])).total_seconds() / 60)
    cola_job, ej_job = [], []
    for r in runs:
        for j in jobs[r["id"]]:
            q, e = mins(j["created_at"], j["started_at"]), mins(j["started_at"], j["completed_at"])
            if q is not None and e is not None:
                cola_job.append(q); ej_job.append(e)
    print("\n## 4. Cola vs ejecucion\n")
    print("| Medida | Mediana | p90 | p99 | Max |\n|---|---:|---:|---:|---:|")
    for n, xs in (("Cola del run (created -> primer job arrancado)", cola_run), ("Cola de job (created->started)", cola_job), ("Ejecucion de job", ej_job)):
        print(f"| {n} | {med(xs):.2f} | {pct(xs, .9):.2f} | {pct(xs, .99):.2f} | {max(xs or [0]):.1f} |")
    print(f"\nJobs medidos: {len(cola_job)}; minutos totales en cola {sum(cola_job):.0f} vs ejecucion {sum(ej_job):.0f}")
    por_hora = collections.Counter()
    for r in runs:
        for j in jobs[r["id"]]:
            if j["started_at"] and (mins(j["created_at"], j["started_at"]) or 0) > 5:
                por_hora[t(j["created_at"]).strftime("%m-%d %Hh")] += 1
    print("Horas con mas jobs que esperaron >5 min:", por_hora.most_common(5))

    # 5. fallos no de codigo (por paso fallido o conclusion de run)
    infra = collections.Counter(); ejemplos = {}
    fallos = [r for r in runs if r["conclusion"] in ("failure", "timed_out", "startup_failure")]
    for r in fallos:
        js = jobs[r["id"]]
        if r["conclusion"] in ("timed_out", "startup_failure"):
            infra[f"{r['conclusion']} :: {r['name']}"] += 1
        for j in js:
            for s, _ in j["steps"]:
                if INFRA.search(s) or s in ("Set up job", "Complete job", "Post Run actions/checkout@v7"):
                    infra[f"paso '{s}' :: {r['name']}"] += 1
                    ejemplos.setdefault(f"paso '{s}' :: {r['name']}", r["html_url"])
    print(f"\n## 5. Fallos ({len(fallos)} runs failure/timed_out) y candidatos a no ser del codigo\n")
    pasos = collections.Counter()
    for r in fallos:
        for j in jobs[r["id"]]:
            for s, _ in j["steps"]:
                pasos[s] += 1
    print("| Paso que falla | Veces |\n|---|---:|")
    for k, v in pasos.most_common(12):
        print(f"| {k} | {v} |")
    print("\nCandidatos a infraestructura (paso de preparacion o timeout):", sum(infra.values()))
    for k, v in infra.most_common(8):
        print(f"- {k}: {v}  {ejemplos.get(k, '')}")
    sin = collections.Counter((r["name"], r["event"]) for r in fallos if not jobs[r["id"]])
    print(f"- runs fallidos sin jobs (fallo de arranque/YAML): {sum(sin.values())}", dict(sin.most_common(6)))

    json.dump(cache, open(cache_f, "w", encoding="utf-8"))
    if a.salida:
        json.dump({"filas": filas}, open(a.salida, "w", encoding="utf-8"))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
