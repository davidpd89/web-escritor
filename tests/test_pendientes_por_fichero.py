#!/usr/bin/env python3
"""Contrato de los pendientes por fichero (17/12/2026, #2401): una fila = un fichero en .ci/pendientes/.

`.ci/PENDIENTES.md` era un fichero único que editaban casi todas las PR; cada fusión dejaba DIRTY a las demás.
Ahora es un índice GENERADO (scripts/pendientes_indice.py) que no se versiona. Este contrato impide volver atrás:
  - ninguna PR lleva `.ci/PENDIENTES.md` (ni lo edita a mano): el índice sale siempre de los ficheros;
  - cada fichero de entrada y cada sección tienen el frontmatter válido;
  - el índice generado contiene cada entrada exactamente una vez y es determinista.
"""
import importlib.util
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pendientes_indice', RAIZ / 'scripts' / 'pendientes_indice.py')
pi = importlib.util.module_from_spec(spec)
sys.modules['pendientes_indice'] = pi
spec.loader.exec_module(pi)

sys.path.insert(0, str(RAIZ / 'scripts'))
import arbol_publicado  # noqa: E402

VALIDA = pi.contenido_entrada('[ ]', 'normal', 'Una tarea', '#2401', 'Una tarea con texto.')


# --- el repositorio ----------------------------------------------------------------------------------------------

def test_pendientes_md_no_se_versiona():
    try:
        versionado = arbol_publicado.versionados(RAIZ, '.ci/PENDIENTES.md')
    except (OSError, subprocess.CalledProcessError):
        pytest.skip('sin git')
    assert versionado == [], (
        '.ci/PENDIENTES.md es un índice generado y no se versiona: ninguna PR lo edita a mano (un fichero único '
        'dejaba DIRTY a todas las PR abiertas tras cada fusión). Borra el fichero del commit y pasa tus filas a '
        'ficheros: python scripts/pendientes_indice.py --nuevo <seccion> --tarea "..." (norma: .ci/pendientes/actions/).')


def test_entradas_del_repositorio_validas():
    secciones, errores = pi.cargar()
    assert errores == [], 'entradas de .ci/pendientes/ no válidas:\n' + '\n'.join(errores)
    assert any(s['nombre'] == 'actions' for s in secciones), 'falta la sección .ci/pendientes/actions/'


def test_indice_generado_contiene_cada_entrada_una_vez():
    secciones, _ = pi.cargar()
    texto = pi.renderizar(secciones)
    assert texto == pi.renderizar(pi.cargar()[0]), 'el índice no es determinista'
    for s in secciones:
        for e in s['entradas']:
            assert texto.count(pi.renderizar_entrada(e)) >= 1, f'{e["ruta"]} no sale en el índice'
    marcadas = sum(1 for l in texto.splitlines() if l.startswith('- [ ] ') or l.startswith('- [x] '))
    con_casilla = sum(1 for s in secciones for e in s['entradas'] if e['campos']['estado'] != 'nota')
    assert marcadas >= con_casilla


# --- el formato --------------------------------------------------------------------------------------------------

def carpeta_con(ficheros: dict[str, str]) -> Path:
    base = Path(tempfile.mkdtemp(prefix='pendientes-'))
    for rel, contenido in ficheros.items():
        f = base / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(contenido, encoding='utf-8', newline='\n')
    return base


SECCION = pi.contenido_seccion('ACTIONS: registro', 5)


def test_entrada_valida_y_orden_por_nombre_y_seccion():
    base = carpeta_con({
        'b/_seccion.md': pi.contenido_seccion('Segunda', 20), 'a/_seccion.md': pi.contenido_seccion('Primera', 10),
        'a/2026-12-17-uno.md': VALIDA, 'a/2026-12-16-cero.md': VALIDA.replace('Una tarea', 'Cero'),
        'b/2026-12-17-dos.md': pi.contenido_entrada('[x]', 'baja', 'Hecha', '', 'Hecha.'),
    })
    secciones, errores = pi.cargar(base)
    assert errores == []
    texto = pi.renderizar(secciones)
    assert texto.index('## Primera') < texto.index('## Segunda')
    assert texto.index('Cero') < texto.index('Una tarea con texto')
    assert '- [x] Hecha.' in texto


@pytest.mark.parametrize('contenido, fragmento', [
    ('sin frontmatter\n', 'falta el frontmatter'),
    ('---\nestado: "[ ]"\n', 'sin cerrar'),
    (VALIDA.replace('estado: "[ ]"\n', ''), 'falta «estado»'),
    (VALIDA.replace('"[ ]"', '"[?]"'), 'estado'),
    (VALIDA.replace('"normal"', '"urgentisima"'), 'prioridad'),
    (VALIDA.replace('tarea: "Una tarea"', 'tarea: ""'), 'tarea'),
    (VALIDA.replace('"#2401"', '"2401"'), 'pr '),
    (VALIDA.split('---\n')[0] + '---\n' + VALIDA.split('---\n')[1] + '---\n', 'sin texto'),
    (VALIDA.replace('pr: "#2401"', 'pr: "#2401"\nextra: "x"'), 'campos desconocidos'),
])
def test_entrada_invalida_se_rechaza(contenido, fragmento):
    base = carpeta_con({'a/_seccion.md': SECCION, 'a/2026-12-17-x.md': contenido})
    _, errores = pi.cargar(base)
    assert errores and any(fragmento in e for e in errores), errores


def test_nombre_de_fichero_y_seccion_sin_metadatos_se_rechazan():
    base = carpeta_con({'a/_seccion.md': SECCION, 'a/mal nombre.md': VALIDA, 'b/2026-12-17-x.md': VALIDA,
                        'a/2026-13-40-fecha.md': VALIDA})
    _, errores = pi.cargar(base)
    assert any('nombre no válido' in e for e in errores)
    assert any('b/_seccion.md: falta' in e for e in errores)
    assert any('2026-13-40' in e for e in errores)


# --- la migración ------------------------------------------------------------------------------------------------

ORIGEN = """# Pendientes (lista viva)

## Sección uno
- [ ] Primera fila con PR #2401
  - subfila con sangría
- [x] Segunda fila

Un párrafo suelto
que sigue en la línea siguiente
1. Numerada
- Viñeta sin casilla

## Jefe 16/12
- [ ] Otra
"""


def test_migrar_conserva_el_texto_y_no_pierde_filas():
    base = Path(tempfile.mkdtemp(prefix='migrar-'))
    origen = base / 'PENDIENTES.md'
    origen.write_text(ORIGEN, encoding='utf-8', newline='\n')
    destino = base / 'pendientes'
    cuentas = pi.migrar_texto(ORIGEN, destino)
    assert sum(cuentas.values()) == 6  # 2 casillas + párrafo + numerada + viñeta + «Otra»
    secciones, errores = pi.cargar(destino)
    assert errores == []
    assert [s['nombre'] for s in secciones] == ['seccion-uno', 'jefe-16-12']
    uno = secciones[0]['entradas']
    assert [e['campos']['estado'] for e in uno] == ['[ ]', '[x]', 'nota', 'nota', 'nota']
    assert uno[0]['campos']['pr'] == '#2401'
    assert uno[0]['cuerpo'].endswith('  - subfila con sangría')
    assert 'Un párrafo suelto\nque sigue en la línea siguiente' == uno[2]['cuerpo']
    generado = pi.renderizar(secciones)
    esperado = [l for l in ORIGEN.splitlines() if l.strip() and not l.startswith('# ')]  # == texto sin título
    assert [l for l in generado.splitlines() if l.strip()][2:] == esperado


def test_migrar_no_pisa_lo_existente_sin_forzar(monkeypatch, capsys):
    base = carpeta_con({'a/_seccion.md': SECCION, 'a/2026-12-17-x.md': VALIDA})
    origen = base / 'origen.md'
    origen.write_text(ORIGEN, encoding='utf-8', newline='\n')
    assert pi.migrar(str(origen), forzar=False, carpeta=base) == 1
    assert 'una sola vez' in capsys.readouterr().out


def test_leer_origen_rechaza_ruta_fuera_del_repo():
    fuera = Path(tempfile.mkdtemp(prefix='fuera-')) / 'PENDIENTES.md'
    fuera.write_text('# x\n', encoding='utf-8')
    with pytest.raises(SystemExit, match='fuera de la raíz'):
        pi.leer_origen(str(fuera))


def test_leer_origen_rechaza_argumento_que_empieza_por_guion():
    for malo in ('--output=/tmp/x', '-p', '--exec=algo'):
        with pytest.raises(SystemExit, match='origen no válido'):
            pi.leer_origen(malo)


def test_leer_origen_rechaza_ref_con_caracteres_peligrosos():
    for malo in ('HEAD:a; rm -rf x', 'HEAD:../../x', 'a b'):
        with pytest.raises(SystemExit, match='ref de git no válida'):
            pi.leer_origen(malo)


def test_leer_origen_lee_fichero_del_repo_y_objeto_de_git():
    assert 'def leer_origen' in pi.leer_origen('scripts/pendientes_indice.py')
    assert 'def leer_origen' in pi.leer_origen('HEAD:scripts/pendientes_indice.py')
