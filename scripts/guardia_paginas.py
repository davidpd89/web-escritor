#!/usr/bin/env python3
"""Detecta en ejecución qué contrato necesita lo que sale del montaje (páginas, índices, sitemap).

28/12 (carga 52194225492): un nombre y una tilde, que solo leían datos, se vieron 75 minutos tarde. La puerta decidía por
el texto del fichero entero: bastaba con que otra prueba del mismo fichero escribiera «.html» para mandarlo todo al final
(44 de 71). Aquí decide lo que cada prueba hace: antes de construir corren todas y la que abre, lista o consulta algo
generado, o lanza un proceso (no se ve qué lee), se corta en ese punto y queda aplazada. No hay lista que mantener.

    python scripts/guardia_paginas.py tests/test-x.py   # corre un contrato en script; sale con APLAZADO si se aplaza
"""
import os
import runpy
import sys
from pathlib import Path

# Carpetas que el montaje escribe o reescribe enteras; en disco pueden estar vacías o ser de otro catálogo.
CARPETAS = ('recomendaciones', 'editoriales', 'mapa-del-sitio', 'pagefind', 'convocatorias-escritores', 'atlas-literario',
            'assets/pinterest/feeds')
FICHEROS = ('data/content-registry.json', 'assets/page-order.generated.js')
PAGINA = ('.html', '.xml')  # build-site-shell reescribe el HTML de todo el sitio, también el escrito a mano
AJENAS = ('tests/', 'scripts/', 'node_modules/', '.local/', '.git/')  # plantillas y ejemplos: no los toca el montaje


APLAZADO = 77  # código de salida «el contrato necesita páginas»: ni pasa ni falla


class NecesitaPaginas(Exception):
    """El contrato lee algo que todavía no está construido: se aplaza, no es un fallo."""


class Guardia:
    def __init__(self, root):
        self.raiz = os.path.normcase(os.path.abspath(root)).replace('\\', '/').rstrip('/') + '/'
        self.tocado = ''

    def relativa(self, ruta):
        """Ruta dentro del repositorio con `/`, o None si está fuera (temporales, biblioteca) o no es una ruta."""
        if isinstance(ruta, int):
            return None
        try:
            ruta = os.fsdecode(ruta)
        except TypeError:
            return None
        completa = os.path.normcase(os.path.abspath(ruta)).replace('\\', '/')
        return completa[len(self.raiz):] if completa.startswith(self.raiz) else None

    def generada(self, ruta):
        rel = self.relativa(ruta)
        if not rel or rel.startswith(AJENAS):
            return False
        return (rel in FICHEROS or rel.endswith(PAGINA)
                or any(rel == c or rel.startswith(c + '/') for c in CARPETAS))

    def cortar(self, motivo):
        # Se apunta además de lanzar: una prueba con `except Exception` se tragaría el corte y daría un «pasa» en falso.
        self.tocado = self.tocado or str(motivo)[:200]
        raise NecesitaPaginas(motivo)

    def mirar(self, ruta):
        if self.generada(ruta):
            self.cortar(self.relativa(ruta))

    def gancho(self, evento, args):
        if evento in ('open', 'os.listdir', 'os.scandir'):
            if args and args[0] is not None:
                self.mirar(args[0])
        elif evento in ('subprocess.Popen', 'os.system', 'os.posix_spawn'):
            self.cortar(f'lanza un proceso: {args[1] if len(args) > 1 else args[0]}')

    def recoger(self):
        """Lo tocado desde la última vez ('' si nada) y empieza de nuevo."""
        tocado, self.tocado = self.tocado, ''
        return tocado


def instalar(root):
    """Activa la guardia en este proceso (no se puede quitar: es para un proceso hijo)."""
    guardia = Guardia(root)

    def envuelta(original):
        def consulta(ruta, *args, **kwargs):
            guardia.mirar(ruta)
            return original(ruta, *args, **kwargs)
        return consulta
    # `exists()` no abre ni lista: sin esto, «si no existe la página, no compruebo nada» pasaría sin comprobar.
    os.stat, os.lstat = envuelta(os.stat), envuelta(os.lstat)
    if os.name == 'nt':  # en Windows, desde 3.12, estas no pasan por os.stat
        for nombre in ('exists', 'isfile', 'isdir'):
            setattr(os.path, nombre, envuelta(getattr(os.path, nombre)))
    sys.addaudithook(guardia.gancho)
    return guardia


def main(argv):
    script, = argv
    raiz = Path(__file__).resolve().parents[1]
    sys.argv = [script]
    sys.path[0] = str(Path(script).resolve().parent)
    guardia = instalar(raiz)
    try:
        runpy.run_path(script, run_name='__main__')
    finally:
        tocado = guardia.recoger()
        if tocado:
            # Pisa lo que devolviera el contrato: un `except Exception` suyo no puede convertir el corte en un «pasa».
            print('aplazado: ' + tocado, file=sys.stderr)
            sys.exit(APLAZADO)
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
