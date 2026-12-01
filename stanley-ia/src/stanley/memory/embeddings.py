"""Vectores (embeddings) para la búsqueda por similitud.

* :class:`LocalHashEmbedder` — **siempre disponible, sin red ni proveedores**: proyección
  aleatoria con *hashing* de palabras, pares de palabras y n-gramas de caracteres (3–5) sobre
  texto normalizado (minúsculas, sin acentos ni palabras vacías). Encuentra textos parecidos aunque
  no compartan palabras exactas (``configuración``/``configurar``, plurales, erratas).
  **Límite honesto:** no es un modelo neuronal; no relaciona sinónimos sin raíz común
  (``coche``/``automóvil``). Para eso puede añadirse un modelo externo.
* :class:`RouterEmbedder` — vectores de un modelo de embeddings a través de STANLEY MODEL ROUTER
  (p. ej. Ollama local u otro proveedor configurado). Opcional; si falla, se usa el local.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import re
import unicodedata
from array import array
from collections import Counter
from collections.abc import Sequence
from typing import Protocol, runtime_checkable

DIM = 512
LOCAL_MODEL = "local-hash-ngram-v1"
_STOPWORDS_TEXT = """
    a al algo algunas algunos ante antes como con contra cual cuando de del desde donde
    durante e el ella ellas ellos en entre era es esa esas ese eso esos esta estaba estas este
    esto estos fue ha hay la las le les lo los mas me mi mis mucho muy nada ni no nos o os otra
    otro para pero poco por porque que quien se ser si sin sobre su sus tambien te tiene tu tus
    un una uno unos y ya yo the of and to in is it for on with as an be this that are or"""
STOPWORDS = frozenset(_STOPWORDS_TEXT.split())
_WORD = re.compile(r"[a-z0-9_]+")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch))


def words(text: str) -> list[str]:
    return [
        w
        for w in _WORD.findall(normalize(text))
        if (len(w) > 1 or w.isdigit()) and w not in STOPWORDS
    ]


def _bucket(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode(), digest_size=8).digest()
    value = int.from_bytes(digest, "little")
    return value % DIM, 1.0 if (value >> 63) & 1 else -1.0


def pack(vector: Sequence[float]) -> bytes:
    return array("f", vector).tobytes()


def unpack(data: bytes | None) -> list[float] | None:
    if not data:
        return None
    values = array("f")
    values.frombytes(data)
    return values.tolist()


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


@runtime_checkable
class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class LocalHashEmbedder:
    name = LOCAL_MODEL

    def _features(self, text: str) -> Counter[str]:
        tokens = words(text)
        feats: Counter[str] = Counter()
        for token in tokens:
            feats[f"w:{token}"] += 2
            padded = f"#{token}#"
            for n in (3, 4, 5):
                for i in range(len(padded) - n + 1):
                    feats[f"c{n}:{padded[i : i + n]}"] += 1
        for left, right in itertools.pairwise(tokens):
            feats[f"b:{left}_{right}"] += 1
        return feats

    def embed_one(self, text: str) -> list[float]:
        vector = [0.0] * DIM
        for feature, count in self._features(text).items():
            index, sign = _bucket(feature)
            weight = (1 + math.log(count)) * (2.0 if feature.startswith("w:") else 1.0)
            vector[index] += sign * weight
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_one(t) for t in texts]
