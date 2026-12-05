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


if ACTIVO:
    instalar()
