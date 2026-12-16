"""Todo workflow disparado por pull_request cancela el run obsoleto de la misma PR."""
from pathlib import Path

import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def _cargar(ruta):
    datos = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    on = datos.get(True, datos.get("on")) or {}  # PyYAML lee `on:` como True
    return datos, on


def _con_pull_request():
    for ruta in sorted(WORKFLOWS.glob("*.yml")):
        datos, on = _cargar(ruta)
        if isinstance(on, dict) and "pull_request" in on:
            yield ruta, datos


def test_todo_workflow_pull_request_cancela_en_progreso():
    fallos = []
    for ruta, datos in _con_pull_request():
        conc = datos.get("concurrency")
        if not isinstance(conc, dict):
            fallos.append(f"{ruta.name}: sin concurrency")
            continue
        cancel = conc.get("cancel-in-progress")
        grupo = str(conc.get("group", ""))
        if cancel is not True and "pull_request" not in str(cancel):
            fallos.append(f"{ruta.name}: cancel-in-progress={cancel!r}")
        if "github.workflow" not in grupo or not (
            "pull_request.number" in grupo or "head_ref" in grupo
        ):
            fallos.append(f"{ruta.name}: group sin workflow + PR ({grupo!r})")
    assert not fallos, "\n".join(fallos)
