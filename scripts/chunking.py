"""Découpage d'un texte en chunks de taille fixe (en tokens), avec chevauchement.

Module sans dépendance lourde : le tokenizer est passé en paramètre, ce qui permet
de le tester avec un faux tokenizer (tests/test_chunking.py) et de l'utiliser avec
celui du modèle d'embedding dans scripts/ingest.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class Tokenizer(Protocol):
    def encode(self, text: str, add_special_tokens: bool = ...) -> list[int]: ...

    def decode(self, ids: list[int], skip_special_tokens: bool = ...) -> str: ...


@dataclass(frozen=True)
class Chunk:
    index: int
    content: str
    token_count: int


# Stratégies comparées en séance 2 : nom -> (taille max en tokens, chevauchement)
STRATEGIES: dict[str, tuple[int, int]] = {
    "tokens_256": (256, 32),
    "tokens_512": (512, 64),
}


def chunk_text(text: str, tokenizer: Tokenizer, max_tokens: int, overlap: int) -> list[Chunk]:
    """Découpe `text` en fenêtres de `max_tokens` tokens qui se chevauchent de `overlap` tokens."""
    if max_tokens <= 0:
        raise ValueError("max_tokens doit être positif")
    if not 0 <= overlap < max_tokens:
        raise ValueError("overlap doit être compris entre 0 et max_tokens - 1")

    ids = tokenizer.encode(text, add_special_tokens=False)
    if not ids:
        return []

    step = max_tokens - overlap
    chunks: list[Chunk] = []
    start = 0
    while True:
        window = ids[start : start + max_tokens]
        content = tokenizer.decode(window, skip_special_tokens=True).strip()
        if content:
            chunks.append(Chunk(index=len(chunks), content=content, token_count=len(window)))
        if start + max_tokens >= len(ids):
            break
        start += step
    return chunks
