"""Would paying crews for long waits change what the robust plan costs?

The plans are priced on flying hours, a daily minimum and a fixed charge per
crew. American's crews also earn "sit" pay: one minute for every two minutes on
the ground beyond 2:30 between flights, on top of all other pay. The robust plan
works by adding slack, so leaving that rule out could flatter it. This prices the
rule onto the stored plans of both hubs; no plan is rebuilt.

Usage::

    uv run python -m robust_crew.sit_pay    # needs both hubs' databases
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from robust_crew import config
from robust_crew.pairings import pairing_cost
from robust_crew.second_hub import HUB, HUB_NAMES, _splice

SIT_FREE_MIN = 150  # ground time between flights that earns nothing extra
SIT_PAY_RATE = 0.5  # minutes paid per minute beyond that
SOURCE = "https://apfa.org/wp-content/uploads/2024/07/APFA_TA-Book_Aug05Updated_Single_Pages.pdf"
REPORT = config.PRIMARY_REPORTS_DIR / "sit_pay.json"


def sit_pay_hours(ground_min: float) -> float:
    """Extra pay hours for one wait of ``ground_min`` scheduled minutes between two flights."""
    return max(ground_min - SIT_FREE_MIN, 0) * SIT_PAY_RATE / 60


def price_days(legs: pd.DataFrame) -> pd.DataFrame:
    """Cost, sit pay and long waits per (split, date, planner), from one row per flown leg."""
    legs = legs.sort_values(["date", "planner", "crew", "pos"])
    crew = ["split", "date", "planner", "crew"]
    ground = (legs.dep - legs.groupby(crew).arr.shift()).dt.total_seconds() / 60  # NaN on a crew's first leg
    legs = legs.assign(block=(legs.arr - legs.dep).dt.total_seconds() / 60,
                       sit_pay=ground.fillna(0).map(sit_pay_hours), long_waits=ground > SIT_FREE_MIN)
    crews = legs.groupby(crew).agg(block=("block", "sum"), sit_pay=("sit_pay", "sum"), long_waits=("long_waits", "sum"))
    crews["cost"] = crews.block.map(pairing_cost)
    return crews.groupby(["split", "date", "planner"])[["cost", "sit_pay", "long_waits"]].sum()


def _hub_windows(db: Path, lam: float) -> dict[str, dict]:
    """Both plans of every test day in one hub's database, priced with and without sit pay."""
    from robust_crew.ingest import connect

    con = connect(db, read_only=True)
    chosen = "(planner = 'baseline' OR (planner = 'soft' AND param = ?))"
    legs = con.execute(f"""SELECT f.split, s.date::DATE AS date, s.planner, s.crew, s.pos, s.flight_id,
                                  f.sched_dep_utc AS dep, f.sched_arr_utc AS arr
                           FROM schedules s JOIN flights f USING (flight_id)
                           WHERE {chosen} AND f.split IN {tuple(config.TEST_WINDOWS)!r}""", [lam]).df()
    stored = con.execute(f"""SELECT split, date::DATE AS date, planner, cost FROM repair_results
                             WHERE repair = 'none' AND {chosen} AND split IN {tuple(config.TEST_WINDOWS)!r}""", [lam]).df()
    unproven = con.execute(f"SELECT count(*) FROM plan_log WHERE status <> 'OPTIMAL' AND {chosen}", [lam]).fetchone()[0]
    con.close()
    days = price_days(legs)
    gap = (days.cost - stored.set_index(["split", "date", "planner"]).cost).abs()
    if gap.isna().any() or gap.max() > 0.01:
        raise RuntimeError("recomputed plan costs do not match the stored ones")
    flown = legs.groupby(["date", "planner"]).flight_id.agg(frozenset).unstack()
    if unproven or (flown.baseline != flown.soft).any():
        raise RuntimeError("the cheapest plan is not a proven lower bound on the cost of the same flights")
    out = {}
    for split in config.TEST_WINDOWS:
        base, soft = (days.xs((split, p), level=("split", "planner")) for p in ("baseline", "soft"))
        b, s = base.mean(), soft.mean()
        out[split] = {
            "days": len(base),
            "baseline_cost": round(b.cost, 2), "soft_cost": round(s.cost, 2),
            "baseline_sit_pay": round(b.sit_pay, 2), "soft_sit_pay": round(s.sit_pay, 2),
            "baseline_long_waits": round(b.long_waits, 1), "soft_long_waits": round(s.long_waits, 1),
            "cost_pct": round(100 * (s.cost / b.cost - 1), 2),
            "cost_pct_with_sit_pay": round(100 * ((s.cost + s.sit_pay) / (b.cost + b.sit_pay) - 1), 2),
            # No plan for these flights costs less than the cheapest one does before sit pay.
            "cost_pct_upper_bound": round(100 * ((s.cost + s.sit_pay) / b.cost - 1), 2),
        }
    return out


def compute() -> dict:
    """Both hubs, at the λ each comparison uses."""
    lam = json.loads((config.PRIMARY_REPORTS_DIR / "phase8_results.json").read_text())["selection"]["best_soft_lambda"]
    dbs = {config.PRIMARY_HUB: config.PRIMARY_DB_PATH,
           HUB: config.PRIMARY_DB_PATH.with_name(f"robust_crew_{HUB.lower()}.duckdb")}
    return {"rule": {"free_minutes": SIT_FREE_MIN, "paid_per_minute": SIT_PAY_RATE, "source": SOURCE}, "lambda": lam,
            "hubs": {hub: _hub_windows(db, lam) for hub, db in dbs.items()}}


def markdown(res: dict) -> str:
    """The README block."""
    rows = [(f"{HUB_NAMES[h]}, {s.replace('test_', '')}", w) for h, v in res["hubs"].items() for s, w in v.items()]
    shift = max(abs(w["cost_pct_with_sit_pay"] - w["cost_pct"]) for _, w in rows)
    worst_name, worst = max(rows, key=lambda r: r[1]["cost_pct_upper_bound"])
    over = [name for name, w in rows if w["cost_pct_upper_bound"] > 2]
    cap = "which stays within the +2% cap" if not over else f"just over the +2% cap (the others stay within it)" \
        if len(over) == 1 else f"and {len(over)} of {len(rows)} pass the +2% cap"
    return "\n".join([
        f"**It moves the robust plan's extra cost by at most {shift:.2f} percentage points.**", "",
        "| Per day | Waits over 2:30, cheapest → robust | Sit pay in hours, cheapest → robust | Extra cost, no sit pay "
        "| Extra cost, with sit pay | Upper bound |",
        "|---|---|---|---|---|---|",
        *(f"| {name} | {w['baseline_long_waits']:.1f} → {w['soft_long_waits']:.1f} "
          f"| {w['baseline_sit_pay']:.1f} → {w['soft_sit_pay']:.1f} | {w['cost_pct']:+.2f}% "
          f"| {w['cost_pct_with_sit_pay']:+.2f}% | {w['cost_pct_upper_bound']:+.2f}% |" for name, w in rows), "",
        "The upper bound covers the case where the cheapest plan is rebuilt around the rule: it charges sit pay to the robust "
        f"plan only, as if the cheapest plan could avoid all of it at no cost. The largest is {worst['cost_pct_upper_bound']:+.2f}% "
        f"({worst_name}), {cap}.",
    ])


def main() -> None:
    """Write reports/sit_pay.json and the README block."""
    res = compute()
    REPORT.write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    readme = config.ROOT / "README.md"
    readme.write_text(_splice(readme.read_text(), "SITPAY", markdown(res)))
    print(markdown(res))


if __name__ == "__main__":
    main()
