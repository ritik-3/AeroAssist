# Keyword (BM25-style) vectors for the sparse half of hybrid search. Words are
# hashed into fixed buckets so there's no vocabulary to build or store.
import hashlib
import math
import re
from collections import Counter



VOCAB_SIZE = 2**16

_STOP_WORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "shall",
    "should", "may", "might", "can", "could", "must", "ought",
    "i", "me", "my", "we", "our", "you", "your", "he", "him", "his",
    "she", "her", "it", "its", "they", "them", "their",
    "this", "that", "these", "those", "what", "which", "who", "whom",
    "and", "but", "or", "nor", "not", "no", "so", "if", "then",
    "than", "too", "very", "just", "about", "above", "after", "again",
    "all", "also", "am", "any", "as", "at", "because", "before",
    "between", "both", "by", "each", "for", "from", "further",
    "get", "got", "here", "how", "in", "into", "more", "most",
    "of", "on", "once", "only", "other", "out", "over", "own",
    "same", "some", "still", "such", "to", "under", "until", "up",
    "when", "where", "while", "with",
})

_TOKEN_RE = re.compile(r"\w+")


def _hash_token(token: str) -> int:
    # md5 not hash(): python's hash() changes every run, which would break stored vectors
    return int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % VOCAB_SIZE


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall(text.lower())
            if t not in _STOP_WORDS and len(t) > 1]


def build_sparse_vector(text: str) -> tuple[list[int], list[float]]:
    tokens = tokenize(text)
    if not tokens:
        return [], []

    tf = Counter(tokens)
    sparse: dict[int, float] = {}
    # log1p so a word repeated 50 times doesn't drown out everything else.
    # if two words land in the same bucket their weights just add up.
    for token, count in tf.items():
        idx = _hash_token(token)
        sparse[idx] = sparse.get(idx, 0.0) + math.log1p(count)

    indices = sorted(sparse.keys())
    values = [sparse[i] for i in indices]
    return indices, values
