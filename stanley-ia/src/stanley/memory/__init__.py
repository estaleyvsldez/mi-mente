"""STANLEY MEMORY (Bloque 9): memoria persistente, organizada y selectiva.

Cuatro memorias (personal, episódica, semántica y de proyectos) en la base de datos del backend,
con búsqueda por palabras clave y por similitud, inteligencia por reglas (sin depender de
proveedores), contexto selectivo para CORE y permisos por actor.
"""

from stanley.memory.access import MemoryPermissionError
from stanley.memory.analyzer import SecretInMemory
from stanley.memory.engine import MemoryEngine, MemoryError_, MemoryNotFound

__all__ = [
    "MemoryEngine",
    "MemoryError_",
    "MemoryNotFound",
    "MemoryPermissionError",
    "SecretInMemory",
]
