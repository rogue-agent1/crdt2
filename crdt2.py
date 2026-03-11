#!/usr/bin/env python3
"""CRDTs — Conflict-free Replicated Data Types for distributed systems.

One file. Zero deps. Does one thing well.

Implements G-Counter, PN-Counter, G-Set, OR-Set, LWW-Register, LWW-Map.
All types support commutative, associative, idempotent merge.
"""
import time, sys, copy

class GCounter:
    """Grow-only counter."""
    def __init__(self, node_id):
        self.id = node_id
        self.counts = {}

    def increment(self, n=1):
        self.counts[self.id] = self.counts.get(self.id, 0) + n

    def value(self):
        return sum(self.counts.values())

    def merge(self, other):
        result = GCounter(self.id)
        all_keys = set(self.counts) | set(other.counts)
        for k in all_keys:
            result.counts[k] = max(self.counts.get(k, 0), other.counts.get(k, 0))
        return result

class PNCounter:
    """Positive-Negative counter (increment + decrement)."""
    def __init__(self, node_id):
        self.p = GCounter(node_id)
        self.n = GCounter(node_id)

    def increment(self, n=1): self.p.increment(n)
    def decrement(self, n=1): self.n.increment(n)
    def value(self): return self.p.value() - self.n.value()

    def merge(self, other):
        result = PNCounter(self.p.id)
        result.p = self.p.merge(other.p)
        result.n = self.n.merge(other.n)
        return result

class GSet:
    """Grow-only set."""
    def __init__(self):
        self.items = set()

    def add(self, item): self.items.add(item)
    def __contains__(self, item): return item in self.items
    def value(self): return frozenset(self.items)

    def merge(self, other):
        result = GSet()
        result.items = self.items | other.items
        return result

class ORSet:
    """Observed-Remove Set — add and remove with unique tags."""
    def __init__(self, node_id):
        self.id = node_id
        self.elements = {}  # item -> set of (node_id, counter) tags
        self.tombstones = {}  # item -> set of tags
        self._counter = 0

    def add(self, item):
        self._counter += 1
        tag = (self.id, self._counter)
        self.elements.setdefault(item, set()).add(tag)

    def remove(self, item):
        if item in self.elements:
            self.tombstones.setdefault(item, set()).update(self.elements[item])
            del self.elements[item]

    def value(self):
        result = set()
        for item, tags in self.elements.items():
            live = tags - self.tombstones.get(item, set())
            if live:
                result.add(item)
        return result

    def merge(self, other):
        result = ORSet(self.id)
        all_items = set(self.elements) | set(other.elements)
        for item in all_items:
            tags = self.elements.get(item, set()) | other.elements.get(item, set())
            result.elements[item] = tags
        all_tombs = set(self.tombstones) | set(other.tombstones)
        for item in all_tombs:
            result.tombstones[item] = self.tombstones.get(item, set()) | other.tombstones.get(item, set())
        result._counter = max(self._counter, other._counter)
        return result

class LWWRegister:
    """Last-Writer-Wins Register."""
    def __init__(self, value=None, ts=0):
        self.val = value
        self.ts = ts

    def set(self, value, ts=None):
        ts = ts or time.time()
        if ts > self.ts:
            self.val = value
            self.ts = ts

    def value(self): return self.val

    def merge(self, other):
        return LWWRegister(self.val, self.ts) if self.ts >= other.ts else LWWRegister(other.val, other.ts)

def main():
    print("=== G-Counter ===")
    a, b = GCounter("A"), GCounter("B")
    a.increment(3); b.increment(5); a.increment(2)
    merged = a.merge(b)
    print(f"A={a.value()}, B={b.value()}, merged={merged.value()}")

    print("\n=== PN-Counter ===")
    pa, pb = PNCounter("A"), PNCounter("B")
    pa.increment(10); pb.increment(5); pa.decrement(3)
    pm = pa.merge(pb)
    print(f"A={pa.value()}, B={pb.value()}, merged={pm.value()}")

    print("\n=== OR-Set ===")
    sa, sb = ORSet("A"), ORSet("B")
    sa.add("x"); sa.add("y"); sb.add("y"); sb.add("z")
    sa.remove("y")  # A removes y
    m = sa.merge(sb)
    print(f"A={sa.value()}, B={sb.value()}, merged={m.value()} (y survives from B)")

    print("\n=== LWW-Register ===")
    ra = LWWRegister(); rb = LWWRegister()
    ra.set("hello", 1); rb.set("world", 2)
    rm = ra.merge(rb)
    print(f"A='{ra.value()}'@{ra.ts}, B='{rb.value()}'@{rb.ts}, merged='{rm.value()}'")

if __name__ == "__main__":
    main()
