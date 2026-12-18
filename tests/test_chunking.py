"""Tests unitaires du découpage en chunks (aucun modèle ni base de données requis)."""

import pytest

from scripts.chunking import STRATEGIES, chunk_text


class WordTokenizer:
    """Faux tokenizer : un mot = un token. Suffit pour tester la logique de découpage."""

    def __init__(self) -> None:
        self.vocab: list[str] = []

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        ids = []
        for word in text.split():
            if word not in self.vocab:
                self.vocab.append(word)
            ids.append(self.vocab.index(word))
        return ids

    def decode(self, ids: list[int], skip_special_tokens: bool = True) -> str:
        return " ".join(self.vocab[i] for i in ids)


def words(n: int) -> str:
    return " ".join(f"w{i}" for i in range(n))


def test_empty_text_gives_no_chunk():
    assert chunk_text("", WordTokenizer(), 10, 2) == []


def test_short_text_gives_one_chunk():
    chunks = chunk_text(words(5), WordTokenizer(), 10, 2)
    assert len(chunks) == 1
    assert chunks[0].token_count == 5


def test_chunks_never_exceed_max_tokens():
    chunks = chunk_text(words(103), WordTokenizer(), 20, 5)
    assert all(c.token_count <= 20 for c in chunks)


def test_consecutive_chunks_overlap():
    chunks = chunk_text(words(50), WordTokenizer(), 20, 5)
    first, second = chunks[0].content.split(), chunks[1].content.split()
    assert first[-5:] == second[:5]


def test_all_tokens_are_covered():
    text = words(103)
    chunks = chunk_text(text, WordTokenizer(), 20, 5)
    covered = set()
    for c in chunks:
        covered.update(c.content.split())
    assert covered == set(text.split())
    assert chunks[-1].content.split()[-1] == "w102"


def test_chunk_indexes_are_sequential():
    chunks = chunk_text(words(80), WordTokenizer(), 20, 5)
    assert [c.index for c in chunks] == list(range(len(chunks)))


@pytest.mark.parametrize("overlap", [-1, 20, 25])
def test_invalid_overlap_is_rejected(overlap):
    with pytest.raises(ValueError):
        chunk_text(words(10), WordTokenizer(), 20, overlap)


def test_strategies_compared_in_session_2():
    assert set(STRATEGIES) == {"tokens_256", "tokens_512"}
    for max_tokens, overlap in STRATEGIES.values():
        assert 0 <= overlap < max_tokens
