#!/usr/bin/env python3
"""Ningun workflow decide por github.event.pull_request.draft sin consultar el estado vivo de la PR.

El payload del evento puede estar viejo: en #2412 (17/12) la ejecucion de `synchronize` (draft=true) cancelo la de
`ready_for_review` y «Comprobaciones previas» fallo con la PR ya lista. Un rerun reutiliza el payload.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
errores = []
for f in sorted((ROOT / ".github" / "workflows").glob("*.y*ml")):
    texto = f.read_text(encoding="utf-8")
    for n, linea in enumerate(texto.splitlines(), 1):
        if "pull_request.draft" not in linea or linea.lstrip().startswith("#"):
            continue
        # Unico uso permitido: pasar el payload por env como RESPALDO (DRAFT_PAYLOAD) de la consulta viva.
        if re.match(r"\s*DRAFT_PAYLOAD:\s*\$\{\{\s*github\.event\.pull_request\.draft\s*\}\}\s*$", linea):
            if "gh api" not in texto or "pulls/${PR_NUMBER}" not in texto:
                errores.append(f"{f.name}:{n}: respaldo del payload sin consulta viva (gh api .../pulls/N)")
            continue
        errores.append(f"{f.name}:{n}: decide por github.event.pull_request.draft sin estado vivo")

assert not errores, "\n".join(errores)
print("PASS workflows: el borrador se decide con el estado vivo de la PR")
