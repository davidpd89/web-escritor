#!/usr/bin/env python3
"""Primera linea de error REAL (ignorando el aviso benigno 'Unable to reserve cache') de los runs fallidos de
'Recommendations browser QA', sobre la cache de logs de samuel60 (%TEMP%/samuel60-logs). Solo lectura, sin API."""
import collections, json, os, re
TMP = os.environ.get("TEMP", ".")
DIR = os.path.join(TMP, "samuel60-logs")
TS = re.compile(r"^.*?\d{4}-\d\d-\d\dT[\d:.]+Z\s*")
ANSI = re.compile(r"\x1b\[[0-9;]*m")
ERR = re.compile(r"(AssertionError|Error:|Timeout \d+ms|FALLO|FAIL|net::ERR|ECONN|ETIMEDOUT|expected|Expected|sin paridad|estrecho|no coincide|distinto)")
RUIDO = re.compile(r"Unable to reserve cache|triggerUncaughtException|^\s*at |::error::|^\[\[|echo |node:internal|^\s*\^|Cache save failed|Post job cleanup")


def lineas(ruta):
    for ln in open(ruta, encoding="utf-8", errors="replace").read().splitlines():
        yield TS.sub("", ANSI.sub("", ln.split("\t", 2)[-1])).strip()


def primera(ruta):
    for ln in lineas(ruta):
        if ln and ERR.search(ln) and not RUIDO.search(ln):
            return ln
    return "(sin linea de error)"


def clave(ln):
    return re.sub(r"[0-9a-f]{12,}", "H", re.sub(r"\d+(\.\d+)?", "N", ln))[:140]


def main():
    runs = {r["id"]: r for r in json.load(open(os.path.join(TMP, "medir-actions-runs.json"), encoding="utf-8"))}
    g = collections.defaultdict(list)
    for f in os.listdir(DIR):
        rid = int(f[:-4]); r = runs.get(rid)
        if not r or r["name"] != "Recommendations browser QA" or r["conclusion"] != "failure":
            continue
        t = open(os.path.join(DIR, f), encoding="utf-8", errors="replace").read()
        g[(clave(primera(os.path.join(DIR, f))), "Unable to reserve cache" in t)].append((r["created_at"], rid, r["head_sha"][:8]))
    for (k, cache), v in sorted(g.items(), key=lambda x: -len(x[1])):
        v.sort()
        print(f"{len(v):3d} | cache={int(cache)} | {k} | {v[0][0][5:16]}..{v[-1][0][5:16]} | ej {v[-1][1]} {v[-1][2]}")


main()
