"""Precompute the Crew Explorer for the static site in ``docs/`` (GitHub Pages).

Every test day is replayed through the cheapest plan and each soft-robust plan,
with and without day-of repair. ``docs/days/index.json`` lists the days and
weights; ``docs/days/<date>.json`` holds one day and is loaded when picked.
Clock times are Eastern wall-clock minutes from the operating day's midnight,
so the page does no time-zone work.

Reads the committed extract, so it runs from a fresh clone::

    uv run python -m robust_crew.site_export
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from datetime import date, datetime
from pathlib import Path

import duckdb

from robust_crew import config
from robust_crew.explorer import replay_legs
from robust_crew.simulate import load_day_flights, replay

OUT = Path(__file__).resolve().parents[2] / "docs" / "days"
WORKERS = 6


def _connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(config.DEMO_DB_PATH), read_only=True)
    con.execute("SET TimeZone = 'UTC'")
    con.execute("SET threads = 1")
    return con


def _dump(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


def plan_key(planner: str, param: float | None) -> str:
    """Key of a plan in a day file: ``cheapest`` or the soft-robust weight, e.g. ``4``."""
    return "cheapest" if planner == "baseline" else f"{param:g}"


def build_day(day: date) -> dict:
    """All plans of one day, replayed with and without repair.

    ``flights``: [number, route, scheduled dep, scheduled arr, own delay].
    ``plans[key][plan|repair]``: ``m`` (metrics) and ``crews``, one list of legs per crew
    in display order, each leg [flight index, dep, arr, waited for crew, crew-caused].
    """
    con = _connect()
    flights = load_day_flights(con, day)
    rows = con.execute(
        """SELECT planner, param, list(flight_id ORDER BY pos) FROM schedules
           WHERE date = ? GROUP BY planner, param, crew ORDER BY planner, param, crew""", [day]).fetchall()
    con.close()
    pairings: dict[str, list[list[str]]] = {}
    for planner, param, legs in rows:
        pairings.setdefault(plan_key(planner, param), []).append(legs)

    midnight = datetime(day.year, day.month, day.day)

    def minute(t) -> int:
        return round((t.replace(tzinfo=None) - midnight).total_seconds() / 60)

    base = replay(flights, None)
    index: dict[str, int] = {}
    table: list[list] = []
    plans: dict[str, dict] = {}
    for key, crews in pairings.items():
        for mode, repair in (("plan", False), ("repair", True)):
            legs, metrics = replay_legs(flights, crews, repair, base)
            out: list[list] = []
            for _, group in legs.sort_values(["crew_row", "pos"]).groupby("crew_row", sort=True):
                crew = []
                for r in group.itertuples():
                    if r.flight_id not in index:
                        index[r.flight_id] = len(table)
                        table.append([r.flight, r.route, minute(r.sched_dep), minute(r.sched_arr), r.own_delay])
                    crew.append([index[r.flight_id], minute(r.sim_dep), minute(r.sim_arr), r.crew_wait, r.crew_caused])
                out.append(crew)
            plans.setdefault(key, {})[mode] = {"m": metrics, "crews": out}
    return {"date": day.isoformat(), "flights": table, "plans": plans}


def _write_day(day: date) -> dict:
    data = build_day(day)
    _dump(OUT / f"{day.isoformat()}.json", data)
    return {key: modes["plan"]["m"] for key, modes in data["plans"].items()}


def main(limit: int | None = None) -> None:
    """Write docs/days/ and check it against the pipeline's own replay results."""
    config.require_primary_hub("site_export")
    OUT.mkdir(parents=True, exist_ok=True)
    con = _connect()
    days = con.execute("""SELECT date, split, crew_delay_min FROM replay_results
                          WHERE planner = 'baseline' AND split LIKE 'test%' ORDER BY date""").fetchall()[:limit]
    lams = [float(r[0]) for r in con.execute(
        "SELECT DISTINCT param FROM schedules WHERE planner = 'soft' ORDER BY 1").fetchall()]
    expected = con.execute("""SELECT date, planner, param, crew_delay_min, crews, broken_connections,
                                     duty_violations, crew_replacements FROM replay_results
                              WHERE planner IN ('baseline', 'soft') AND split LIKE 'test%'""").fetchall()
    con.close()
    with ProcessPoolExecutor(WORKERS) as pool:
        metrics = dict(zip([d for d, _, _ in days], pool.map(_write_day, [d for d, _, _ in days])))

    checked = 0
    for day, planner, param, delay, *counts in expected:
        if day in metrics:
            m = metrics[day][plan_key(planner, param)]
            got = [m["crews"], m["broken"], m["duty"], m["replaced"]]
            if abs(m["delay"] - delay) > 0.51 or got != counts:
                raise RuntimeError(f"{day} {planner} {param}: exported {m}, pipeline {delay} min, {counts}")
            checked += 1

    selected = json.loads((config.REPORTS_DIR / "phase8_results.json").read_text())["selection"]["best_soft_lambda"]
    _dump(OUT / "index.json", {
        "lambdas": lams, "selected": selected,
        "days": [{"date": d.isoformat(), "season": "winter" if s == "test_winter" else "summer",
                  "delay_h": round(m / 60)} for d, s, m in sorted(days, key=lambda r: (-r[2], r[0]))],  # worst first
    })
    size = sum(p.stat().st_size for p in OUT.glob("*.json")) / 1e6
    print(f"{len(days)} days, {checked} plan-days match the pipeline, {size:.1f} MB")


if __name__ == "__main__":
    main()
