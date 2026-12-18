#!/usr/bin/env python3
"""config/lecciones/ (una lección por fichero) y docs/decisiones/: el método se comprueba solo (docs/decisiones/0001-metodo-de-trabajo.md).

- Cada lección tiene los campos del registro; una 'automatica' solo vale si todos sus controles existen en el repo
  (si alguien borra o renombra el control, esta prueba lo dice) y una 'revision-manual' explica qué falta.
- Cada ADR numerado tiene las secciones de la plantilla y un estado válido.
- AGENTS.md, CLAUDE.md y las skills no mandan hacer nada de prohibido_en_instrucciones.
"""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / 'scripts' / 'agente'))
from lecciones_loader import cargar  # noqa: E402

datos = cargar(RAIZ)

CAMPOS = {'id', 'clase', 'invariante', 'control', 'estado'}
ESTADOS = {'automatica', 'revision-manual'}
vistos = set()
for l in datos['lecciones']:
    falta = CAMPOS - l.keys()
    assert not falta, f"{l.get('id')}: faltan {sorted(falta)}"
    assert re.fullmatch(r'[a-z0-9-]+', l['id']), l['id']
    assert l['id'] not in vistos, f"id repetido: {l['id']}"
    vistos.add(l['id'])
    assert l['estado'] in ESTADOS, (l['id'], l['estado'])
    assert isinstance(l['control'], list) and l['control'], f"{l['id']}: control vacío"
    if l['estado'] == 'automatica':
        for ruta in l['control']:
            assert (RAIZ / ruta).exists(), f"{l['id']}: el control {ruta} no existe; arréglalo o pasa a revision-manual"
    else:
        assert l.get('nota'), f"{l['id']}: revision-manual sin nota de qué control falta"
    if l.get('adr'):
        assert (RAIZ / l['adr']).exists(), f"{l['id']}: ADR {l['adr']} no existe"

# ADR: secciones de la plantilla y estado
SECCIONES = ['## Contexto', '## Alternativas', '## Decisión', '## Consecuencias', '## Control automático', '## Fuentes']
ESTADOS_ADR = ('Propuesta', 'Aceptada', 'Sustituida', 'Rechazada')
carpeta = RAIZ / 'docs' / 'decisiones'
adrs = sorted(carpeta.glob('[0-9][0-9][0-9][0-9]-*.md'))
assert adrs, 'no hay ADR en docs/decisiones'
numeros = [md.name[:4] for md in adrs]
assert len(numeros) == len(set(numeros)), f'números de ADR repetidos: {numeros}'
for md in adrs + [carpeta / 'plantilla.md']:
    texto = md.read_text(encoding='utf-8')
    for s in SECCIONES:
        assert s in texto, f'{md.name}: falta la sección «{s}»'
    if md.name != 'plantilla.md':
        m = re.search(r'^Estado:\s*(\w+)', texto, re.M)
        assert m and m.group(1) in ESTADOS_ADR, f'{md.name}: «Estado:» debe ser uno de {ESTADOS_ADR}'

# Instrucciones vigentes
instrucciones = [p for p in (RAIZ / 'AGENTS.md', RAIZ / 'CLAUDE.md') if p.exists()]
instrucciones += sorted((RAIZ / '.claude' / 'skills').rglob('*.md'))
# Instrucciones del bot (las reglas con «ambito» solo rigen aquí, p. ej. --draft: #1617)
instrucciones += [p for p in [RAIZ / '.github' / 'copilot-instructions.md', *sorted((RAIZ / '.github' / 'empleados').glob('*.md'))] if p.exists()]
reglas_con_ambito = [r for r in datos['prohibido_en_instrucciones'] if r.get('ambito')]
assert any(r['texto'] == '--draft' for r in reglas_con_ambito), '--draft debe estar acotado al bot, no prohibido en todas las instrucciones'
assert not any(r['texto'] == 'gh pr ready' for r in datos['prohibido_en_instrucciones']), 'gh pr ready es el flujo de ADR 0008 F2'
for p in instrucciones:
    texto = p.read_text(encoding='utf-8')
    rel = p.relative_to(RAIZ).as_posix()
    for regla in datos['prohibido_en_instrucciones']:
        ambito = regla.get('ambito')  # sin ámbito vale para todas las instrucciones; con él, solo para esas rutas
        if ambito and not any(rel == a or rel.startswith(a.rstrip('/') + '/') for a in ambito):
            continue
        assert regla['texto'] not in texto, f"{p.relative_to(RAIZ)} contiene «{regla['texto']}»: {regla['motivo']}"

print(f'ok test_lecciones ({len(vistos)} lecciones, {len(adrs)} ADR, {len(instrucciones)} instrucciones)')
