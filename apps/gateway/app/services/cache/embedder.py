"""Deterministic local text embedder with cosine similarity helpers."""

import hashlib
import math
import re
from typing import Protocol


class TextEmbedder(Protocol):
    """Protocol for text embedding providers."""

    def embed(self, text: str) -> list[float]:
        """Convert normalized text into an L2-normalized embedding vector."""
        ...


_STOPWORDS = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "was",
    "were",
    "do",
    "does",
    "did",
    "to",
    "of",
    "in",
    "on",
    "at",
    "for",
    "with",
    "using",
    "by",
    "from",
    "i",
    "you",
    "we",
    "my",
    "your",
    "can",
    "could",
    "please",
    "it",
    "this",
    "that",
}


class LocalHashNgramEmbedder:
    """Fast CPU-only 384-d embedding using word + character n-gram feature hashing."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        cleaned = re.sub(r"[^\w\s]", " ", text.lower())
        raw_words = [w for w in cleaned.split() if w]
        words = [w for w in raw_words if w not in _STOPWORDS] or raw_words
        tokens: list[str] = []
        for word in words:
            tokens.append(f"w:{word}")
            if len(word) >= 4:
                for i in range(len(word) - 2):
                    tokens.append(f"c:{word[i:i+3]}")
        for i in range(len(words) - 1):
            tokens.append(f"b:{words[i]}_{words[i+1]}")
        return tokens

    def embed(self, text: str) -> list[float]:
        """Compute deterministic L2-normalized 384-d vector for input text."""
        vec = [0.0] * self.dim
        tokens = self._tokenize(text)
        if not tokens:
            return vec

        for token in tokens:
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            raw_int = int.from_bytes(digest, "little")
            idx = raw_int % self.dim
            sign = 1.0 if ((raw_int >> 16) & 1) == 0 else -1.0
            weight = 3.0 if token.startswith("w:") else (1.0 if token.startswith("b:") else 0.4)
            vec[idx] += sign * weight

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return vec
        return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)
