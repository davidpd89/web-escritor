#!/usr/bin/env python3
"""The ruleset-required merge gate must cover universal engine contracts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
workflow = (ROOT / ".github" / "workflows" / "required-merge-gate.yml").read_text(encoding="utf-8")
# Los contratos Python viven en un script común con main-contratos.yml (main tras cada fusión): la puerta debe
# llamarlo con todos los contratos (guion y subrayado juntos, en trozos), y el script cuenta como parte de la puerta.
assert "bash scripts/run-python-contracts.sh todos" in workflow, "La puerta ya no corre los contratos Python"
workflow += (ROOT / "scripts" / "run-python-contracts.sh").read_text(encoding="utf-8")
assert "bash scripts/run-node-contracts.sh" in workflow, "La puerta ya no corre los contratos Node"
workflow += (ROOT / "scripts" / "run-node-contracts.sh").read_text(encoding="utf-8")

required_fragments = [
    "name: Required merge gate",
    "scripts/requirements.txt",
    # todos recorre ordenados() con guion y subrayado y lo reparte en trozos N/M (05/12); test_gate_espera.py
    # comprueba que los trozos de la puerta los cubren todos.
    "todos) patron='tests/test[-_]*.py' ;;",
    # ADR 0013: la PR filtra por la lista de contratos_relevantes.py antes de repartir; sin lista, todos.
    'mios=$(ordenados "$patron" | seleccion | awk',
    "if (int(i / m) % 2) p = m - 1 - p } p == n - 1",
    'for f in $1; do [[ -e "$f" ]] && echo "$f"; done',
    'python scripts/run-unittest-contract.py "$f"',
    '[[ "$rc" -eq 0 ]] || echo "$f" >> "$logs/failed-unittest"',
    "for f in tests/*.mjs",
    "python tests/test-release-identity.py",
    "python tests/test-public-artifact-contract.py",
    "python tests/test-staging-publication-gate.py",
    "python scripts/build-public-dist.py --check-contents",
]
missing = [fragment for fragment in required_fragments if fragment not in workflow]
assert not missing, (
    "Required merge gate lost universal/release contracts that main's ruleset relies on: "
    + ", ".join(missing)
)

print("PASS required merge gate universal coverage")

# 02/12/2026: tool-tests.yml repetía en serie toda la batería que la puerta ya corre en paralelo (2-3 h por PR,
# un runner ocupado y sin confirmar fallos inestables; con checkout superficial además trataba la deriva de npm audit
# como fallo de la PR). La batería completa vive solo en la puerta (PR) y en main-contratos.yml (main): ningún otro
# workflow de pull_request la vuelve a lanzar entera.
BATERIA = ("unittest discover -s tests -p 'test_*.py'", "for f in tests/test-*.py", "for f in tests/*.mjs",
           "run-python-contracts.sh", "run-node-contracts.sh")
PERMITIDOS = {"required-merge-gate.yml", "main-contratos.yml"}
duplicados = []
for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
    if wf.name in PERMITIDOS:
        continue
    # Sin comentarios: citar la puerta en un comentario no es lanzar la batería.
    texto = "\n".join(l for l in wf.read_text(encoding="utf-8").splitlines() if not l.lstrip().startswith("#"))
    if "pull_request" in texto and any(trozo in texto for trozo in BATERIA):
        duplicados.append(wf.name)
assert not duplicados, (
    "Estos workflows de PR repiten la batería de contratos que ya corre la puerta (cola de Actions saturada): "
    + ", ".join(duplicados)
)
print("PASS ningún workflow de PR duplica la batería de la puerta")

# 03/12: el orden «lentos primero» no puede perder ni repetir ficheros.
import re, shutil, subprocess
script = (ROOT / "scripts" / "run-python-contracts.sh").read_text(encoding="utf-8")
funcion = re.search(r"^ordenados\(\) \{.*?^\}", script, re.S | re.M).group(0)
if shutil.which("bash"):
    for patron in ("tests/test_*.py", "tests/test-*.py", "tests/test[-_]*.py"):
        salida = subprocess.run(["bash", "-c", funcion + f"\nordenados '{patron}'"], cwd=ROOT, capture_output=True,
                                text=True, check=True).stdout.split()
        esperado = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob(patron))
        assert sorted(salida) == esperado, f"ordenados({patron}) no devuelve cada fichero una vez"
    print("PASS orden de contratos completo y sin repetidos")
