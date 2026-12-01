"""Registro de auditoría de solo añadir, encadenado con hashes.

Cada registro incluye el hash SHA-256 del anterior. Modificar, borrar, insertar o reordenar
cualquier registro rompe la cadena y :meth:`AuditLog.verify` lo detecta.

Límites conocidos (documentados en ``docs/dev/arquitectura.md``):

* Protege contra alteraciones *accidentales o no sofisticadas*. Quien controle el archivo puede
  reescribir la cadena entera; la protección fuerte (anclar el último hash fuera del equipo) llegará
  con el backend.
* Un solo proceso escritor (hay bloqueo entre hilos, no entre procesos).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from stanley.kernel.errors import AuditIntegrityError
from stanley.kernel.fs import create_private_file
from stanley.kernel.ids import utc_now

GENESIS_HASH = "0" * 64
REDACTED = "***"
_SECRET_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|authorization|cookie|private[_-]?key|credential)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AuditRecord:
    seq: int
    ts: str
    event: str
    actor: str
    data: dict[str, Any]
    prev_hash: str
    hash: str

    def body(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "ts": self.ts,
            "event": self.event,
            "actor": self.actor,
            "data": self.data,
            "prev_hash": self.prev_hash,
        }


@dataclass(frozen=True)
class VerificationResult:
    ok: bool
    records: int
    error_line: int | None = None
    reason: str = ""


def redact(value: Any) -> Any:
    """Sustituye por ``***`` los valores cuyas claves parecen secretos (recursivo)."""
    if isinstance(value, Mapping):
        return {
            str(k): (REDACTED if _SECRET_KEY.search(str(k)) else redact(v))
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(v) for v in value]
    return value


def _digest(body: Mapping[str, Any]) -> str:
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AuditLog:
    """Registro JSONL de solo añadir. No ofrece ninguna operación de modificación ni borrado."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        create_private_file(path)  # 0600 en POSIX desde su creación
        self._seq, self._last_hash = self._load_tail()

    @property
    def path(self) -> Path:
        return self._path

    def append(self, event: str, actor: str, data: Mapping[str, Any] | None = None) -> AuditRecord:
        if not event or not actor:
            raise ValueError("event y actor son obligatorios")
        safe_data = redact(dict(data or {}))
        # Validar que es serializable antes de escribir nada.
        json.dumps(safe_data, ensure_ascii=False)
        with self._lock:
            body = {
                "seq": self._seq + 1,
                "ts": utc_now().isoformat(),
                "event": event,
                "actor": actor,
                "data": safe_data,
                "prev_hash": self._last_hash,
            }
            record_hash = _digest(body)
            line = json.dumps({**body, "hash": record_hash}, ensure_ascii=False, sort_keys=True)
            with self._path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
                handle.flush()
            self._seq += 1
            self._last_hash = record_hash
        return AuditRecord(hash=record_hash, **body)

    def records(self) -> Iterator[AuditRecord]:
        """Itera los registros. Lanza :class:`AuditIntegrityError` si una línea es ilegible."""
        if not self._path.exists():
            return
        with self._path.open("r", encoding="utf-8") as handle:
            for number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                yield _parse_line(line, number)

    def verify(self) -> VerificationResult:
        expected_prev = GENESIS_HASH
        expected_seq = 1
        count = 0
        try:
            for count, record in enumerate(self.records(), start=1):
                if record.seq != expected_seq:
                    return VerificationResult(False, count - 1, count, "secuencia alterada")
                if record.prev_hash != expected_prev:
                    return VerificationResult(False, count - 1, count, "cadena de hashes rota")
                if _digest(record.body()) != record.hash:
                    return VerificationResult(False, count - 1, count, "contenido modificado")
                expected_prev = record.hash
                expected_seq += 1
        except AuditIntegrityError as exc:
            return VerificationResult(False, count, count + 1, str(exc))
        return VerificationResult(True, count)

    def _load_tail(self) -> tuple[int, str]:
        last: AuditRecord | None = None
        for last in self.records():  # noqa: B007
            pass
        if last is None:
            return 0, GENESIS_HASH
        return last.seq, last.hash


def _parse_line(line: str, number: int) -> AuditRecord:
    try:
        raw = json.loads(line)
        return AuditRecord(
            seq=int(raw["seq"]),
            ts=str(raw["ts"]),
            event=str(raw["event"]),
            actor=str(raw["actor"]),
            data=dict(raw["data"]),
            prev_hash=str(raw["prev_hash"]),
            hash=str(raw["hash"]),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise AuditIntegrityError(f"línea {number} ilegible: {exc}") from exc
