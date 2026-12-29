"""Contratos sin red: ningún test sale a internet (los carga Python al arrancar por PYTHONPATH).

Lo activa scripts/run-python-contracts.sh con CONTRATOS_SIN_RED=1. Un contrato que depende de un servidor externo
pasa o falla según el día (429, DNS, caídas): eso es la inestabilidad que la puerta reintenta y que la carga nocturna
confunde con código roto. Con esto todo intento de salir de la máquina falla igual, en el acto, con RedBloqueada
(subclase de OSError, como un corte de red real), y queda anotado en CONTRATOS_RED_LOG aunque el test se trague el
error, para que el resumen diga qué contrato lo intentó. Bucle local (127.0.0.0/8, ::1, localhost) y sockets
Unix siguen permitidos: los servidores de prueba de los tests viven ahí.
"""
import ipaddress
import os
import socket
import sys

ACTIVO = os.environ.get('CONTRATOS_SIN_RED') == '1'
NOMBRES_LOCALES = {'localhost', 'localhost.localdomain', 'ip6-localhost', 'ip6-loopback', ''}


class RedBloqueada(OSError):
    """Un contrato intentó salir a la red."""


def es_local(host):
    if host is None:
        return True
    if isinstance(host, bytes):
        host = host.decode('ascii', 'replace')
    host = str(host).strip('[]').lower()
    if host in NOMBRES_LOCALES or host.endswith('.localhost'):
        return True
    try:
        ip = ipaddress.ip_address(host.split('%', 1)[0])
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


def anotar(host, port):
    destino = os.environ.get('CONTRATOS_RED_LOG')
    if not destino:
        return
    contrato = os.environ.get('CONTRATO_ACTUAL', '?')
    try:
        with open(destino, 'a', encoding='utf-8') as fh:
            fh.write(f'{contrato}\t{host}:{port}\n')
    except OSError:
        pass  # anotar es ayuda para el resumen; no debe cambiar el error que ve el test


def bloquear(host, port):
    anotar(host, port)
    raise RedBloqueada(f'contratos sin red: {host}:{port} (usar un servidor en 127.0.0.1 o un doble del cliente)')


def destino_de(familia, direccion):
    if familia == getattr(socket, 'AF_UNIX', None) or not isinstance(direccion, tuple) or not direccion:
        return None
    return direccion[0], direccion[1] if len(direccion) > 1 else None


def instalar():
    original_getaddrinfo = socket.getaddrinfo
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex

    def getaddrinfo(host, port, *args, **kwargs):
        if not es_local(host):
            bloquear(host, port)
        return original_getaddrinfo(host, port, *args, **kwargs)

    def comprobar(sock, direccion):
        destino = destino_de(sock.family, direccion)
        if destino and not es_local(destino[0]):
            bloquear(*destino)

    def connect(self, direccion):
        comprobar(self, direccion)
        return original_connect(self, direccion)

    def connect_ex(self, direccion):
        comprobar(self, direccion)
        return original_connect_ex(self, direccion)

    socket.getaddrinfo = getaddrinfo
    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex


RAIZ = os.path.normcase(os.path.realpath(os.path.join(os.path.dirname(__file__), '..', '..')))
DATOS = os.path.join(RAIZ, 'data') + os.sep


def abre_para_escribir(modo, flags):
    if isinstance(modo, str):
        return any(c in modo for c in 'wax+')
    return isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR))


def vigilar_datos(destino):
    """Apunta qué contrato abre para escribir, mueve o borra algo en la carpeta data/ del repo.

    El guion ya fallaba si data/ cambiaba, pero sin decir quién: con cientos de contratos en paralelo, un rojo de main
    del 28/12 obligó a probarlos uno a uno. Solo apunta: decide el guion, que ve si el fichero acabó distinto."""
    escribiendo = []

    def mirar(evento, args):
        if evento == 'open':
            rutas = args[:1] if abre_para_escribir(args[1], args[2]) else ()
        elif evento == 'os.rename':  # os.replace avisa con el mismo nombre
            rutas = args[:2]
        elif evento == 'os.remove':
            rutas = args[:1]
        else:
            return
        if escribiendo:
            return
        for ruta in rutas:
            if not isinstance(ruta, (str, bytes, os.PathLike)):
                continue  # un descriptor ya abierto
            completa = os.path.normcase(os.path.realpath(os.fsdecode(ruta)))
            if not completa.startswith(DATOS):
                continue
            escribiendo.append(1)
            try:
                with open(destino, 'a', encoding='utf-8') as fh:
                    relativa = os.path.relpath(completa, RAIZ).replace(os.sep, '/')
                    fh.write(f"{relativa}\t{os.environ.get('CONTRATO_ACTUAL', '?')}\n")
            except OSError:
                pass  # como anotar(): no debe cambiar lo que ve el test
            finally:
                escribiendo.clear()

    sys.addaudithook(mirar)


if ACTIVO:
    instalar()
    if os.environ.get('CONTRATOS_DATOS_LOG'):
        vigilar_datos(os.environ['CONTRATOS_DATOS_LOG'])
