"""Punto de entrada único al núcleo: abre configuración, auditoría, almacenamiento y permisos."""

from __future__ import annotations

from dataclasses import dataclass

from stanley.kernel.audit import AuditLog
from stanley.kernel.config import Settings
from stanley.kernel.permissions import PermissionGuard, PermissionPolicy
from stanley.kernel.storage import DocumentStore, SQLiteStore


@dataclass
class Kernel:
    settings: Settings
    audit: AuditLog
    store: DocumentStore
    policy: PermissionPolicy
    guard: PermissionGuard

    @classmethod
    def open(cls, settings: Settings | None = None) -> Kernel:
        cfg = settings or Settings.load()
        cfg.ensure_dirs()
        audit = AuditLog(cfg.audit_path)
        store = SQLiteStore(cfg.db_path)
        policy = PermissionPolicy.with_defaults()
        return cls(cfg, audit, store, policy, PermissionGuard(policy, audit))

    def close(self) -> None:
        self.store.close()

    def __enter__(self) -> Kernel:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
