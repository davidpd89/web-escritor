#!/usr/bin/env python3
"""Agrupa por primera linea de error real los runs fallidos de 'Recommendations browser QA' y
'Post-deploy deep audit' (solo lectura). Usa la cache de .ci/medir-actions.py (%TEMP%/medir-actions-runs.json)
y cachea los logs en %TEMP%/samuel60-logs/<id>.txt para no repetir llamadas a la API.
Uso: python .ci/samuel60-agrupar-fallos.py [--bajar] ; sin --bajar solo agrupa lo ya descargado."""
import collections, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

TMP = os.environ.get("TEMP", ".")
DIR = os.path.join(TMP, "samuel60-logs")
REPO = "davidpd89/web-escritor"
WF = ("Recommendations browser QA", "Post-deploy deep audit")
ERR = re.compile(r"^(AssertionError|Error:|\w*Error:|FALLO|.*Timeout \d+ms exceeded|.*Unable to reserve cache|.*HTTP \d{3}|.*ECONN|.*ETIMEDOUT|.*EAI_AGAIN|.*net::ERR)")
SALTAR = re.compile(r"triggerUncaughtException|throw new Error|::error::|^\[\[|echo ")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
TS = re.compile(r"^.*?\d{4}-\d\d-\d\dT[\d:.]+Z\s*")


def bajar(rid):
    ruta = os.path.join(DIR, f"{rid}.txt")
    if os.path.exists(ruta):
        return
    p = subprocess.run(["gh", "run", "view", str(rid), "--repo", REPO, "--log-failed"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    open(ruta, "w", encoding="utf-8").write(p.stdout[-400000:] if p.returncode == 0 else "SIN_LOG\n" + p.stderr[:300])


def primera_linea(ruta):
    txt = open(ruta, encoding="utf-8", errors="replace").read()
    if txt.startswith("SIN_LOG") or not txt.strip():
        return "(sin log)"
    for ln in txt.splitlines():
        ln = TS.sub("", ANSI.sub("", ln.split("\t", 2)[-1])).strip()
        if ERR.search(ln) and not SALTAR.search(ln):
            return re.sub(r"[0-9a-f]{12,}", "H", re.sub(r"\d+(\.\d+)?", "N", ln))[:150]
    return "(sin linea de error)"


def main():
    os.makedirs(DIR, exist_ok=True)
    runs = json.load(open(os.path.join(TMP, "medir-actions-runs.json"), encoding="utf-8"))
    sel = [r for r in runs if r["name"] in WF and r["conclusion"] == "failure"]
    if "--bajar" in sys.argv:
        with ThreadPoolExecutor(6) as ex:
            list(ex.map(bajar, [r["id"] for r in sel]))
    g = collections.defaultdict(list)
    for r in sel:
        ruta = os.path.join(DIR, f"{r['id']}.txt")
        g[(r["name"], primera_linea(ruta) if os.path.exists(ruta) else "(no bajado)")].append(r["id"])
    for (wf, msg), ids in sorted(g.items(), key=lambda x: (x[0][0], -len(x[1]))):
        print(f"{len(ids):4d} | {wf[:12]} | {msg} | ej. {ids[0]}")


if __name__ == "__main__":
    main()
