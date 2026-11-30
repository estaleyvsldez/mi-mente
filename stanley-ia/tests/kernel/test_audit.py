from __future__ import annotations

import json
from pathlib import Path

import pytest

from stanley.kernel import AuditLog
from stanley.kernel.audit import GENESIS_HASH, redact


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def _write(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def test_append_and_verify(audit: AuditLog) -> None:
    first = audit.append("a", "test", {"n": 1})
    second = audit.append("b", "test", {"n": 2, "texto": "ñandú"})
    assert first.prev_hash == GENESIS_HASH
    assert second.prev_hash == first.hash
    result = audit.verify()
    assert result.ok
    assert result.records == 2


def test_chain_continues_after_reopen(audit: AuditLog) -> None:
    audit.append("a", "test")
    reopened = AuditLog(audit.path)
    record = reopened.append("b", "test")
    assert record.seq == 2
    assert reopened.verify().ok


def test_detects_modified_content(audit: AuditLog) -> None:
    for i in range(3):
        audit.append("evento", "test", {"i": i})
    lines = _lines(audit.path)
    raw = json.loads(lines[1])
    raw["data"]["i"] = 999
    lines[1] = json.dumps(raw, sort_keys=True)
    _write(audit.path, lines)
    result = audit.verify()
    assert not result.ok
    assert result.error_line == 2
    assert result.reason == "contenido modificado"


@pytest.mark.parametrize("operation", ["delete", "reorder", "insert_copy"])
def test_detects_structural_tampering(audit: AuditLog, operation: str) -> None:
    for i in range(4):
        audit.append("evento", "test", {"i": i})
    lines = _lines(audit.path)
    if operation == "delete":
        del lines[1]
    elif operation == "reorder":
        lines[1], lines[2] = lines[2], lines[1]
    else:
        lines.insert(2, lines[1])
    _write(audit.path, lines)
    assert not audit.verify().ok


def test_detects_garbage_line(audit: AuditLog) -> None:
    audit.append("a", "test")
    with audit.path.open("a", encoding="utf-8") as handle:
        handle.write("esto no es json\n")
    result = audit.verify()
    assert not result.ok
    assert result.error_line == 2


def test_secrets_are_redacted(audit: AuditLog) -> None:
    fake_key = "sk-123"  # pragma: allowlist secret (clave falsa de prueba)
    data = {"user": "s", "api_key": fake_key, "nested": {"Password": "x"}}
    record = audit.append("login", "test", data)
    assert record.data == {"user": "s", "api_key": "***", "nested": {"Password": "***"}}
    assert "sk-123" not in audit.path.read_text(encoding="utf-8")


def test_redact_lists() -> None:
    assert redact([{"token": "t"}, 1]) == [{"token": "***"}, 1]


def test_rejects_non_serializable_without_writing(audit: AuditLog) -> None:
    with pytest.raises(TypeError):
        audit.append("x", "test", {"obj": object()})
    assert not audit.path.exists() or audit.path.read_text(encoding="utf-8") == ""


def test_has_no_mutation_api() -> None:
    public = {name for name in dir(AuditLog) if not name.startswith("_")}
    assert public == {"append", "path", "records", "verify"}
