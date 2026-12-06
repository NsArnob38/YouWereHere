"""Lease-scoped immutable reduction values; access under the Database writer lock."""

from collections import OrderedDict
from contextlib import contextmanager

from mediamark.projection.incremental import ReductionState


class ReductionCache:
    def __init__(self, capacity=128):
        if type(capacity) is not int or not 0 <= capacity <= 128:
            raise ValueError("invalid_reduction_cache_capacity")
        self.capacity = capacity
        self.values: OrderedDict[str, ReductionState] = OrderedDict()

    def get(self, key):
        value = self.values.get(key)
        if value is not None:
            self.values.move_to_end(key)
        return value

    def put(self, key, value):
        if not self.capacity:
            return
        self.values[key] = value
        self.values.move_to_end(key)
        while len(self.values) > self.capacity:
            self.values.popitem(last=False)

    def clear(self):
        self.values.clear()


class ReductionView:
    def __init__(self, cache):
        self.base = cache
        self.pending: OrderedDict[str, ReductionState] = OrderedDict()
        self.mutated = False
        self.managed_depth = 0
        self.generation = 0

    def get(self, key):
        return self.pending.get(key) or self.base.get(key)

    def put(self, key, value):
        if not self.base.capacity:
            return
        self.pending[key] = value
        self.pending.move_to_end(key)
        while len(self.pending) > self.base.capacity:
            self.pending.popitem(last=False)

    def invalidate(self, key):
        self.base.values.pop(key, None)
        self.pending.pop(key, None)

    def clear(self):
        self.base.clear()
        self.pending.clear()
        self.generation += 1

    def mutation(self):
        self.mutated = True
        if not self.managed_depth:
            self.clear()  # Unknown/Core writes cannot leave a stale checkpoint.

    @contextmanager
    def managed(self):
        self.mutated = True  # Explicit write intent, even when a flush is a SQL no-op.
        self.managed_depth += 1
        try:
            yield
        finally:
            self.managed_depth -= 1

    def publish(self):
        for key, value in self.pending.items():
            self.base.put(key, value)
        self.pending.clear()

    def discard(self):
        self.pending.clear()
        self.generation += 1
