"""Replay one day for the Crew Explorer.

Shared by the Streamlit app (``app/streamlit_app.py``) and the static site
export (``site_export.py``) so both show the same numbers.
"""

from __future__ import annotations

from zoneinfo import ZoneInfo

import pandas as pd

from robust_crew.repair import replay_with_repair
from robust_crew.simulate import crew_caused_delay, replay

ET = ZoneInfo("America/New_York")


def replay_legs(flights: list, pairings: list[list[str]], repair: bool, base=None) -> tuple[pd.DataFrame, dict]:
    """Replay one schedule; return per-leg rows and summary metrics.

    ``base`` is the crew-free replay of the same flights; pass it to avoid recomputing it.
    """
    by_id = {f.flight_id: f for f in flights}
    base = base or replay(flights, None)
    if repair:
        res = replay_with_repair(flights, pairings)
        crews = res.crews_flown
        swaps, reserves = res.swaps, res.reserves_used
    else:
        res = replay(flights, pairings)
        crews = [[x for x in p if by_id[x].completed] for p in pairings]
        swaps = reserves = 0
    rows = []
    for c, legs in enumerate(crews):
        for pos, fid in enumerate(legs):
            f = by_id[fid]
            arr = res.sim_arr[fid]
            dep = arr - pd.Timedelta(minutes=f.actual_block)
            rows.append({
                "crew": c, "pos": pos, "flight_id": fid, "flight": "AA " + fid.split("_")[2],
                "route": f"{f.origin} → {f.dest}", "tail": f.tail or "—",
                "sched_dep": f.sched_dep.astimezone(ET), "sched_arr": f.sched_arr.astimezone(ET),
                "sim_dep": dep.astimezone(ET), "sim_arr": arr.astimezone(ET),
                "own_delay": round(f.own_dep_delay),
                "crew_wait": round(res.crew_delay_at.get(fid, 0.0)),
                "crew_caused": round((arr - base.sim_arr[fid]).total_seconds() / 60),
            })
    legs = pd.DataFrame(rows)
    if len(legs):
        first = legs.groupby("crew").sched_dep.min().sort_values(kind="stable")
        legs["crew_row"] = legs.crew.map({c: i + 1 for i, c in enumerate(first.index)})
    return legs, {
        "crews": len(pairings) + reserves, "delay": round(crew_caused_delay(res, base)),
        "broken": res.broken_connections, "duty": res.duty_violations, "replaced": res.crew_replacements,
        "swaps": swaps, "reserves": reserves,
    }
