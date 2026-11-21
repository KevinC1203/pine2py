"""Live / paper trading skeleton (v0.1).

Model: the script runs on *confirmed* bars only (like a strategy with
calc_on_every_tick=false).  The broker emulator stays the source of truth
for the strategy's intended position; after each bar the runner sends the
position delta to an ExecutionAdapter (paper, exchange, broker).

Not yet implemented: intrabar (tick) recalculation with rollback of non-varip
state (Series.snapshot/restore exist for this), order-level mirroring of
limit/stop orders, reconciliation of partial fills.
"""
from __future__ import annotations

import json
import time
import urllib.request
from typing import Iterator, Optional

from .engine import Bar, Engine


class ExecutionAdapter:
    """Implement for a real venue.  Quantities are signed (+buy / -sell)."""

    def position(self) -> float:
        raise NotImplementedError

    def submit_market(self, qty: float, tag: str = "") -> None:
        raise NotImplementedError


class PaperAdapter(ExecutionAdapter):
    def __init__(self):
        self.pos = 0.0
        self.log = []

    def position(self):
        return self.pos

    def submit_market(self, qty, tag=""):
        self.pos += qty
        self.log.append((time.time(), qty, tag))
        print(f"[paper] market {'BUY' if qty > 0 else 'SELL'} {abs(qty)} ({tag}) -> position {self.pos}")


class LiveRunner:
    def __init__(self, engine: Engine, adapter: ExecutionAdapter, min_qty: float = 1e-9):
        self.engine = engine
        self.adapter = adapter
        self.min_qty = min_qty
        engine.ctx.mode = "live"

    def warmup(self, bars):
        """Run history without sending orders (state warm-up)."""
        for b in bars:
            self.engine.step(b)

    def on_bar(self, bar: Bar):
        ctx = self.engine.ctx
        ctx.barstate_ishistory = False
        ctx.barstate_isrealtime = True
        self.engine.step(bar, is_last=True)
        target = self.engine.broker.position_size
        delta = target - self.adapter.position()
        if abs(delta) > self.min_qty:
            self.adapter.submit_market(delta, tag=f"bar {bar.time}")

    def run(self, feed: Iterator[Bar]):
        for bar in feed:
            self.on_bar(bar)


class BinanceKlineFeed:
    """Polls Binance public REST klines and yields each newly *closed* bar."""

    URL = "https://api.binance.com/api/v3/klines?symbol={s}&interval={i}&limit={n}"

    def __init__(self, symbol="BTCUSDC", interval="4h", poll_seconds=10.0):
        self.symbol, self.interval, self.poll = symbol, interval, poll_seconds
        self.last_open: Optional[int] = None

    def _fetch(self, n):
        with urllib.request.urlopen(self.URL.format(s=self.symbol, i=self.interval, n=n), timeout=20) as r:
            rows = json.loads(r.read())
        now = int(time.time() * 1000)
        return [Bar(int(k[0]), float(k[1]), float(k[2]), float(k[3]), float(k[4]), float(k[5]), int(k[6]) + 1)
                for k in rows if int(k[6]) < now]          # closed bars only

    def history(self, n=1000):
        bars = self._fetch(n)
        if bars:
            self.last_open = bars[-1].time
        return bars

    def __iter__(self):
        while True:
            for b in self._fetch(3):
                if self.last_open is None or b.time > self.last_open:
                    self.last_open = b.time
                    yield b
            time.sleep(self.poll)
