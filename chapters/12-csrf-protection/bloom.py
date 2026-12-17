import hashlib
import math


class BloomFilter:
    """Simple Bloom filter, koi nayi dependency nahi.

    capacity: kitne usernames rakhne ki umeed hai
    error_rate: false positive ki umeed, jaise 0.01 matlab 1%
    """

    def __init__(self, capacity=10000, error_rate=0.01):
        self.capacity = capacity
        self.error_rate = error_rate
        self.size = int(-(capacity * math.log(error_rate)) / (math.log(2) ** 2))
        self.hash_count = max(1, int((self.size / capacity) * math.log(2)))
        self.bits = [False] * self.size

    def _hashes(self, item):
        # Double hashing: do hash se hash_count jaghein banti hain.
        h1 = int(hashlib.md5(item.encode("utf-8")).hexdigest(), 16)
        h2 = int(hashlib.sha256(item.encode("utf-8")).hexdigest(), 16)
        for i in range(self.hash_count):
            yield (h1 + i * h2) % self.size

    def add(self, item):
        for index in self._hashes(item):
            self.bits[index] = True

    def might_contain(self, item):
        # Aik bhi bit off hai to jawab pakka hai: ye naam filter mein nahi.
        # Saaray bits on hain to jawab sirf "shayad hai" hai.
        return all(self.bits[index] for index in self._hashes(item))

    def __contains__(self, item):
        return self.might_contain(item)
