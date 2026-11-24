"""Small bounded TTL cache with shared in-flight work and cancellation ownership."""

import asyncio
import time
from collections import OrderedDict


class CacheBusyError(Exception):
    pass


class AsyncCache:
    def __init__(self, max_entries=2048, max_pending=32):
        self.values = OrderedDict()
        self.pending = {}
        self.max_entries, self.max_pending = max_entries, max_pending

    def put(self, key, value, ttl):
        self.values[key] = (time.monotonic() + ttl, value)
        self.values.move_to_end(key)
        while len(self.values) > self.max_entries:
            self.values.popitem(last=False)

    async def get(self, key, load, ttl=3600, miss_ttl=300):
        found = self.values.get(key)
        if found is not None:
            if found[0] > time.monotonic():
                self.values.move_to_end(key)
                return found[1]
            del self.values[key]
        if key not in self.pending:
            if len(self.pending) >= self.max_pending:
                raise CacheBusyError

            async def run():
                value = await load()
                self.put(key, value, miss_ttl if value is None else ttl)
                return value

            self.pending[key] = [asyncio.create_task(run()), 0]
        item = self.pending[key]
        item[1] += 1
        try:
            return await asyncio.shield(item[0])
        finally:
            item[1] -= 1
            if item[1] == 0:
                self.pending.pop(key, None)
                if not item[0].done():
                    item[0].cancel()
                await asyncio.gather(item[0], return_exceptions=True)

    async def aclose(self):
        tasks = [item[0] for item in self.pending.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
