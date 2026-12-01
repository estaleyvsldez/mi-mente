"""Permisos restrictivos para los datos locales de STANLEY (solo POSIX).

``STANLEY_HOME`` contiene la auditoría y las bases de datos: nadie salvo el propietario debe poder
leerlos. En POSIX las carpetas quedan en 0700 y los archivos sensibles en 0600 (como ``~/.ssh``).
En Windows los datos viven en el perfil del usuario, protegido por sus ACL: no se cambia nada.

Hallazgo que motivó este módulo: STANLEY CYBER, auditando al propio STANLEY, detectó que con la
``umask`` habitual (022) esos archivos quedaban legibles por otros usuarios del equipo (0644).
"""

from __future__ import annotations

import os
from pathlib import Path

DIR_MODE = 0o700
FILE_MODE = 0o600


def secure_dir(path: Path) -> None:
    if os.name != "nt" and path.is_dir():
        path.chmod(DIR_MODE)


def secure_file(path: Path) -> None:
    if os.name != "nt" and path.is_file():
        path.chmod(FILE_MODE)


def create_private_file(path: Path) -> None:
    """Crea ``path`` vacío con 0600 desde el primer instante (sin ventana con 0644)."""
    if path.exists():
        secure_file(path)
        return
    fd = os.open(path, os.O_CREAT | os.O_WRONLY | os.O_APPEND, FILE_MODE)
    os.close(fd)
