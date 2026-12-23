"""How much does the baseline's arbitrary choice among cost-tied schedules matter?

Many schedules share the minimum cost; CP-SAT returns one of them. We re-solve
the baseline on every test day with ``N_SEEDS`` tiny cost perturbations (each
picks a different cost-tied optimum), replay each without repair, and report
the spread of crew-caused delay next to the soft-robust gain.

Usage::

    uv run python -m robust_crew.tiebreak     # after optimize + delay_model predict
"""

from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np

from robust_crew import config
from robust_crew.ingest import connect
from robust_crew.optimize import build_day_problem, solve
from robust_crew.parallel import map_days
from robust_crew.simulate import crew_caused_delay, load_day_flights, replay

N_SEEDS = 5


def replay_ties(days: list[date]) -> list[tuple[list[float], float]]:
    """Per day: crew-caused delay under each tie-break seed, and the largest cost difference."""
    con = connect(read_only=True)
    out = []
    for d in days:
        prob = build_day_problem(con, d)
        flights = load_day_flights(con, d)
        base = replay(flights, None)
        ref = solve(prob, "baseline")
        delays, cost_diff = [], 0.0
        for s in range(N_SEEDS):
            sol = solve(prob, "baseline", jitter_seed=s + 1)  # seed 0 is the default plan
            cost_diff = max(cost_diff, abs(sol.cost - ref.cost))
            ps = [[prob.legs[i].flight_id for i in prob.pairings[k].legs] for k in sol.chosen]
            delays.append(crew_caused_delay(replay(flights, ps), base))
        out.append((delays, cost_diff))
    con.close()
    return out


def main() -> dict:
    """Replay baseline tie-break variants on every test day; write reports/tiebreak_sensitivity.json."""
    out: dict = {"n_seeds": N_SEEDS, "windows": {}}
    for name, (a, b) in config.TEST_WINDOWS.items():
        days = [a + timedelta(days=k) for k in range((b - a).days + 1)]
        results = [r for part in map_days(replay_ties, days) for r in part]
        n, means = len(days), np.mean([r[0] for r in results], axis=0)
        max_cost_diff = max(r[1] for r in results)
        out["windows"][name] = {
            "days": n, "mean_crew_delay_by_seed": [round(float(x), 1) for x in means],
            "min": round(float(means.min()), 1), "max": round(float(means.max()), 1),
            "max_cost_diff_pay_hours": round(max_cost_diff, 4),  # costs are rounded to 0.01 h in the objective
        }
    (config.REPORTS_DIR / "tiebreak_sensitivity.json").write_text(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
