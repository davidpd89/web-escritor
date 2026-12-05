"""Puente de los contratos de tests/: el HTMLParser con caché de eventos de scripts/html_eventos.py en una línea.

Los guiones (python tests/test-x.py) y unittest discover -s tests ya tienen tests/ en sys.path; este módulo añade
scripts/ una sola vez, así cada contrato no repite la misma cabecera de sys.path (DeepSource/Sonar, #1824).
"""
import sys
from pathlib import Path

_SCRIPTS = str(Path(__file__).resolve().parents[1] / 'scripts')
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)

from html_eventos import HTMLParser  # noqa: E402  (scripts/ ya está en sys.path)

__all__ = ['HTMLParser']
