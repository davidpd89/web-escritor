"""24/12/2026: web-escritor-resenas salía con código 1 sin ejecutar nada. `cmd /c "a.cmd" >> "b.log"` lleva cuatro comillas:
cmd quita la primera y la última y busca un programa que no existe. Ninguna tarea se registra con esa forma."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACCION = re.compile(r"-Execute\s+'cmd(?:\.exe)?'\s+-Argument\s+(.+)")


def rota(argumento):
    """Más de dos comillas literales (`") tras /c sin el par exterior que cmd se come."""
    return '/c `"' in argumento and argumento.count('`"') > 2 and '/c `"`"' not in argumento


def test_detecta_la_forma_rota():
    assert rota('"/c `"$lanzador`" >> `"$log`" 2>&1"')
    assert not rota('"/c `"$lanzador`""')
    assert not rota('"/c `"`"$lanzador`" >> `"$log`" 2>&1`""')


def test_ningun_instalador_la_usa():
    malos = [f'{p.name}: {m[1].strip()}' for p in sorted((ROOT / 'scripts').glob('*.ps1'))
             for m in ACCION.finditer(p.read_text(encoding='utf-8-sig')) if rota(m[1])]
    assert not malos, malos
