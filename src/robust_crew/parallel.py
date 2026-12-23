"""Run per-day work in several processes.

Days are independent of each other and solved to proven optimality, so the split
changes how long a stage takes, not what it returns (apart from the rare exact
cost ties described in ``optimize.tiebreak_weights``, which also vary in one process).
Workers open the database read-only; the caller must have closed its own
connection first.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from multiprocessing import get_context
from typing import TypeVar

T = TypeVar("T")
# Few processes, each solve keeping its full thread count: this was the fastest split we measured.
# 4 processes with 2 threads per solve had not finished the same days after 4 minutes.
PROCESSES = max(1, min(3, (os.cpu_count() or 2) // 3))
CHUNK_DAYS = 8


def map_days(fn: Callable[[list[date]], T], days: list[date]) -> list[T]:
    """``fn`` over consecutive chunks of ``days``, results in date order."""
    chunks = [days[k:k + CHUNK_DAYS] for k in range(0, len(days), CHUNK_DAYS)]
    with ProcessPoolExecutor(PROCESSES, mp_context=get_context("spawn")) as pool:
        return list(pool.map(fn, chunks))
