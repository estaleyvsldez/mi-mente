"""Base de conocimientos actualizable con referencias a sus fuentes.

Cada entrada guarda ``source`` (nombre + URL), ``verified`` (``False`` hasta contrastarla con la
fuente oficial) y ``updated_at``. Se puede ampliar con :meth:`KnowledgeBase.upsert` o importar CVE
desde el formato JSON 2.0 de la NVD (:meth:`import_nvd_json`), sin red: el archivo lo aporta quien
lo descarga.
"""

from __future__ import annotations

import json
from importlib import resources
from typing import Any

from stanley.cyber.store import CyberStore
from stanley.kernel.ids import utc_now

KB_TYPES = frozenset({"cwe", "owasp", "attack", "cve", "tool", "defense", "procedure", "report"})


def _key(entry_type: str, entry_id: str) -> str:
    return f"{entry_type}:{entry_id}"


class KnowledgeBase:
    def __init__(self, store: CyberStore) -> None:
        self.store = store

    def seed(self) -> int:
        """Carga la semilla incluida si la entrada no existe (no pisa ediciones posteriores)."""
        raw = resources.files("stanley.cyber.knowledge").joinpath("seed.json").read_text("utf-8")
        loaded = 0
        for entry in json.loads(raw)["entries"]:
            if self.store.get_knowledge(_key(entry["type"], entry["id"])) is None:
                self.upsert({**entry, "verified": False})
                loaded += 1
        return loaded

    def upsert(self, entry: dict[str, Any]) -> dict[str, Any]:
        entry_type, entry_id = entry.get("type"), entry.get("id")
        if entry_type not in KB_TYPES or not isinstance(entry_id, str) or not entry_id:
            raise ValueError("Entrada inválida: type y id son obligatorios")
        source = entry.get("source")
        if not isinstance(source, dict) or "name" not in source:
            raise ValueError("Toda entrada necesita una fuente (source.name y source.url)")
        record = {
            "type": entry_type,
            "id": entry_id,
            "title": str(entry.get("title", "")),
            "summary": str(entry.get("summary", "")),
            "source": {"name": str(source["name"]), "url": str(source.get("url", ""))},
            "verified": bool(entry.get("verified", False)),
            "data": entry.get("data", {}),
            "updated_at": utc_now().isoformat(),
        }
        self.store.put_knowledge(_key(entry_type, entry_id), record)
        return record

    def get(self, entry_type: str, entry_id: str) -> dict[str, Any] | None:
        return self.store.get_knowledge(_key(entry_type, entry_id))

    def search(self, *, entry_type: str | None = None, query: str = "") -> list[dict[str, Any]]:
        needle = query.strip().lower()
        results = [d.data for d in self.store.list_knowledge(type=entry_type)]
        if needle:
            results = [
                r
                for r in results
                if needle in r["id"].lower()
                or needle in r["title"].lower()
                or needle in r["summary"].lower()
            ]
        return sorted(results, key=lambda r: (r["type"], r["id"]))

    def import_nvd_json(self, document: dict[str, Any]) -> int:
        """Importa CVE desde un documento NVD JSON 2.0 (``{"vulnerabilities": [{"cve": …}]}``)."""
        imported = 0
        for item in document.get("vulnerabilities", []):
            cve = item.get("cve", {})
            cve_id = cve.get("id")
            if not isinstance(cve_id, str) or not cve_id.startswith("CVE-"):
                continue
            descriptions = cve.get("descriptions", [])
            summary = next((d["value"] for d in descriptions if d.get("lang") == "en"), "")
            weaknesses = [
                d["value"]
                for w in cve.get("weaknesses", [])
                for d in w.get("description", [])
                if str(d.get("value", "")).startswith("CWE-")
            ]
            self.upsert(
                {
                    "type": "cve",
                    "id": cve_id,
                    "title": cve_id,
                    "summary": summary,
                    "source": {
                        "name": "NVD (importación local)",
                        "url": f"https://nvd.nist.gov/vuln/detail/{cve_id}",
                    },
                    "verified": True,  # procede de un documento de la fuente oficial
                    "data": {"published": cve.get("published"), "cwe": weaknesses},
                }
            )
            imported += 1
        return imported
