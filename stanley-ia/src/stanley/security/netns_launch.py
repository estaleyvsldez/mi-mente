"""Lanzador dentro de un espacio de nombres de red vacío (``unshare -rn``).

Un espacio de red nuevo solo tiene la interfaz ``lo`` y **apagada**: los programas no podrían ni
hablar consigo mismos por 127.0.0.1 (p. ej. las pruebas de una aplicación web). Este lanzador la
enciende (``SIOCSIFFLAGS``, permitido al usuario raíz del espacio de nombres) y después sustituye
el proceso por el comando real con ``exec``. La red exterior sigue sin existir.

Se ejecuta como script con ``python -I`` (solo biblioteca estándar, sin importar STANLEY).
"""

from __future__ import annotations

import os
import socket
import struct
import sys

SIOCGIFFLAGS = 0x8913
SIOCSIFFLAGS = 0x8914
IFF_UP = 0x1
_IFREQ = "16sh14x"


def loopback_up() -> None:
    if sys.platform == "win32":  # nunca se usa en Windows (no hay espacios de nombres)
        raise SystemExit("solo Linux")
    import fcntl

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        request = struct.pack(_IFREQ, b"lo", 0)
        flags = struct.unpack(_IFREQ, fcntl.ioctl(sock, SIOCGIFFLAGS, request))[1]
        fcntl.ioctl(sock, SIOCSIFFLAGS, struct.pack(_IFREQ, b"lo", flags | IFF_UP))


def main(argv: list[str]) -> None:
    if not argv:
        raise SystemExit("uso: netns_launch.py programa [argumentos...]")
    loopback_up()
    os.execvp(argv[0], argv)  # noqa: S606 - argv ya validado por la política de comandos


if __name__ == "__main__":
    main(sys.argv[1:])
