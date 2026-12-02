#!/usr/bin/env python3
"""Todo workflow_run se limita a ejecuciones de main.

02/12/2026: CodeQL (actions/cache-poisoning) en postdeploy-deep-audit. Deploy Pages admite workflow_dispatch sobre
cualquier rama; sin filtro, el workflow disparado corre con privilegios y cachés de main sobre el commit de esa rama.
El filtro `branches` cierra la clase entera: ningún workflow_run nuevo puede nacer sin él.
"""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sin_filtro = []
for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
    datos = yaml.safe_load(wf.read_text(encoding="utf-8")) or {}
    on = datos.get(True, datos.get("on")) or {}
    if isinstance(on, dict) and "workflow_run" in on:
        wr = on["workflow_run"] or {}
        if wr.get("branches") != ["main"]:
            sin_filtro.append(wf.name)
assert not sin_filtro, "workflow_run sin `branches: [main]`: " + ", ".join(sin_filtro)
print("PASS todo workflow_run se limita a main")
