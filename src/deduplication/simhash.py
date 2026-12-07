"""64-bit SimHash over word 3-grams. Articles within a small Hamming distance are near-duplicates.
Splitting the hash into 4 blocks of 16 bits lets us find every pair within distance 3
(two hashes that differ in at most 3 bits must share at least one identical block)."""
import hashlib
import re
from collections import Counter

MASK = (1 << 64) - 1


def _h(token: str) -> int:
    return int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big")


def simhash64(text: str) -> int:
    words = re.findall(r"\w+", text.lower())
    tokens = [" ".join(words[i:i + 3]) for i in range(len(words) - 2)] if len(words) >= 3 else words
    v = [0] * 64
    for tok, weight in Counter(tokens).items():
        h = _h(tok)
        for i in range(64):
            v[i] += weight if (h >> i) & 1 else -weight
    out = 0
    for i in range(64):
        if v[i] > 0:
            out |= 1 << i
    return out


def hamming(a: int, b: int) -> int:
    return bin((a ^ b) & MASK).count("1")


def to_signed(x: int) -> int:        # PostgreSQL BIGINT is signed
    return x - (1 << 64) if x >= (1 << 63) else x


def from_signed(x: int) -> int:
    return x & MASK


def blocks(x: int):
    return tuple((x >> (16 * i)) & 0xFFFF for i in range(4))