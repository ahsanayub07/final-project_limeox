import random

from src.deduplication.hashing import content_hash
from src.deduplication.simhash import blocks, from_signed, hamming, simhash64, to_signed


def _words(seed, n=600):
    rnd = random.Random(seed)
    return [f"w{rnd.randint(0, 5000)}" for _ in range(n)]


def test_exact_hash_ignores_case_and_spacing():
    assert content_hash("Hello   World\n") == content_hash("hello world")


def test_near_duplicate_is_close_and_unrelated_is_far():
    base = _words(1)
    edited = list(base)
    edited[300] = "changed"
    near = hamming(simhash64(" ".join(base)), simhash64(" ".join(edited)))
    far = hamming(simhash64(" ".join(base)), simhash64(" ".join(_words(2))))
    assert near <= 8
    assert far >= 15


def test_blocks_guarantee_for_distance_three():
    rnd = random.Random(5)
    for _ in range(200):
        x = rnd.getrandbits(64)
        y = x
        for bit in rnd.sample(range(64), 3):
            y ^= 1 << bit
        assert any(a == b for a, b in zip(blocks(x), blocks(y)))


def test_signed_roundtrip():
    x = (1 << 63) + 12345
    assert from_signed(to_signed(x)) == x