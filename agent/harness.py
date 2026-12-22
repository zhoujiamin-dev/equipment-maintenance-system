import asyncio
from collections import Counter
import json
import logging
import os
from time import monotonic
from agent.telemetry import USAGE,tool_span


class BudgetExceeded(RuntimeError):
    pass


class Harness:
    def __init__(self, *, confirmed=False):
        self.confirmed = confirmed
        self.start = monotonic()
        self.used = Counter()
        self.seen = Counter()
        self.limits = {k: int(os.getenv("MAX_"+k.upper(), default)) for k,default in
                       dict(steps=24, models=2, tools=8, tokens=6000, repeats=2, seconds=55).items()}

    def charge(self, key, amount=1):
        self.used[key] += amount
        if key=="tokens":
            USAGE.inc(amount)
        if self.used[key] > self.limits[key] or monotonic()-self.start >= self.limits["seconds"]:
            raise BudgetExceeded(key)

    def step(self, node):
        self.charge("steps")
        self.seen[node] += 1
        if self.seen[node] > 6:
            raise BudgetExceeded("loop")

    async def invoke(self, call, name, args):
        write = name == "create_repair_order"
        if write and not self.confirmed:
            raise PermissionError()
        signature = name + json.dumps(args, sort_keys=True)
        for attempt in range(1 if write else 2):
            self.charge("tools")
            self.seen[signature] += 1
            if self.seen[signature] > self.limits["repeats"]:
                raise BudgetExceeded("repeats")
            logging.info("tool=%s attempt=%d", name, attempt+1)
            try:
                with tool_span(name):
                    async with asyncio.timeout(8):
                        return await call(name, args)
            except (TimeoutError, ConnectionError):
                if write or attempt:
                    raise
                await asyncio.sleep(.1)
