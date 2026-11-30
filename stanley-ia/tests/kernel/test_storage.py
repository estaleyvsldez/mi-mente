from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from stanley.kernel import DocumentStore, SQLiteStore, StorageError


@pytest.fixture
def store() -> Iterator[SQLiteStore]:
    db = SQLiteStore(":memory:")
    yield db
    db.close()


def test_implements_protocol(store: SQLiteStore) -> None:
    assert isinstance(store, DocumentStore)


def test_put_get_update_delete(store: SQLiteStore) -> None:
    created = store.put("tests.runs", "r1", {"passed": 3, "nombre": "ñ"})
    assert created.data == {"passed": 3, "nombre": "ñ"}
    updated = store.put("tests.runs", "r1", {"passed": 4})
    assert updated.data == {"passed": 4}
    assert updated.created_at == created.created_at
    assert store.delete("tests.runs", "r1")
    assert store.get("tests.runs", "r1") is None
    assert not store.delete("tests.runs", "r1")


def test_find_with_filters_and_order(store: SQLiteStore) -> None:
    for i in range(5):
        store.put("runs", f"r{i}", {"ok": i % 2 == 0, "lang": "python", "i": i})
    store.put("runs", "js", {"ok": True, "lang": "javascript", "i": 9})
    found = store.find("runs", {"ok": True, "lang": "python"})
    assert [d.id for d in found] == ["r4", "r2", "r0"]
    oldest = store.find("runs", newest_first=False, limit=2)
    assert [d.id for d in oldest] == ["r0", "r1"]
    assert store.find("runs", {"missing": None}, limit=10)  # campo ausente = NULL


def test_persists_across_reopen(tmp_path: Path) -> None:
    path = tmp_path / "db" / "stanley.db"
    first = SQLiteStore(path)
    first.put("c", "1", {"v": 1})
    first.close()
    second = SQLiteStore(path)
    doc = second.get("c", "1")
    assert doc is not None
    assert doc.data == {"v": 1}
    assert second.schema_version == 1
    second.close()


@pytest.mark.parametrize("bad", ["", "Mayus", "x;DROP TABLE documents", "1abc"])
def test_rejects_invalid_collection_names(store: SQLiteStore, bad: str) -> None:
    with pytest.raises(StorageError):
        store.put(bad, "1", {})


def test_rejects_injection_in_field_names(store: SQLiteStore) -> None:
    with pytest.raises(StorageError):
        store.find("c", {"a') OR 1=1 --": 1})


def test_rejects_non_serializable(store: SQLiteStore) -> None:
    with pytest.raises(StorageError):
        store.put("c", "1", {"x": object()})


def test_limit_bounds(store: SQLiteStore) -> None:
    with pytest.raises(StorageError):
        store.find("c", limit=0)
