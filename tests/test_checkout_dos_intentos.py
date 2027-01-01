"""La descarga del código en los workflows que retienen la cola lleva límite y segundo intento (26/12/2026).

Con `filter: blob:none`, `git checkout` pide después los ficheros que faltan y se quedó colgado en los runs 51961497412,
51969031717 y 51979858288 (39, 28 y 14 min, dos con la cola de despliegues parada). El reintento de actions/checkout solo
cubre la primera descarga, y el corte por velocidad de git no salta porque no queda conexión abierta.
01/01/2027: la descarga va en un solo paquete (`blob:limit=1g`, ver test-ci-checkout-ligero.py); el límite y el segundo
intento se quedan por si la red falla.
"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / '.github' / 'workflows'
CRITICOS = ('deploy-pages', 'required-merge-gate', 'content-index-check', 'contratos-catalogo', 'main-contratos',
            'reading-catalogue-sync')


def completa(paso: dict) -> bool:
    return 'actions/checkout@' in paso.get('uses', '') and (paso.get('with') or {}).get('filter') == 'blob:limit=1g'


@pytest.mark.parametrize('nombre', CRITICOS)
def test_descarga_con_limite_y_segundo_intento(nombre: str) -> None:
    trabajos = yaml.safe_load((WORKFLOWS / f'{nombre}.yml').read_text(encoding='utf-8'))['jobs']
    vistos = 0
    for trabajo, datos in trabajos.items():
        pasos = [p for p in datos.get('steps', []) if completa(p)]
        assert len(pasos) % 2 == 0, f'{nombre}/{trabajo}: falta el segundo intento de la descarga'
        for primero, segundo in zip(pasos[::2], pasos[1::2]):
            vistos += 1
            assert primero.get('timeout-minutes') and primero.get('continue-on-error') is True, (nombre, trabajo)
            assert segundo.get('timeout-minutes') and not segundo.get('continue-on-error'), (nombre, trabajo)
            assert f"steps.{primero['id']}.outcome != 'success'" in segundo['if'], (nombre, trabajo)
            assert primero['with'] == segundo['with'], f'{nombre}/{trabajo}: los dos intentos descargan cosas distintas'
        historial = [i for i, p in enumerate(datos.get('steps', [])) if p.get('name') == 'Historial de commits']
        if historial:
            ultima = max(i for i, p in enumerate(datos['steps']) if completa(p))
            assert historial == [ultima + 1], f'{nombre}/{trabajo}: el historial va justo tras el segundo intento'
    assert vistos, f'{nombre}: sin descargas del árbol completo; quitarlo de CRITICOS'
