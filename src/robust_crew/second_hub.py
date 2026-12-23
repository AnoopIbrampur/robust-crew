"""Does the method hold at a hub it was not designed on?

Runs the pipeline for another American Airlines hub with the parameters chosen
at the primary hub, in a separate database, and compares the two. The rules
were fixed beforehand in ``reports/dfw/PROTOCOL.md``.

Usage::

    uv run python -m robust_crew.second_hub             # everything (downloads ~700 MB from BTS)
    uv run python -m robust_crew.second_hub plan        # from the planners on
    uv run python -m robust_crew.second_hub compare     # comparison and README block only
"""

from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import time

from robust_crew import config

HUB = "DFW"
STEPS = ["data", "model", "plan", "compare"]
log = logging.getLogger(__name__)


def check_same_carrier_rows() -> int:
    """The carrier's own flights must be the same rows in both hubs' databases; returns how many."""
    from robust_crew.ingest import connect

    con = connect(read_only=True)
    con.execute(f"ATTACH '{config.PRIMARY_DB_PATH}' AS main_db (READ_ONLY)")
    ours, theirs = (f"SELECT * FROM {db}bts_raw WHERE Reporting_Airline = '{config.CARRIER}'" for db in ("", "main_db."))
    n = con.execute(f"SELECT count(*) FROM ({ours})").fetchone()[0]
    diff = con.execute(f"SELECT count(*) FROM (({ours} EXCEPT ALL {theirs}) UNION ALL ({theirs} EXCEPT ALL {ours}))").fetchone()[0]
    con.close()
    if diff:
        raise RuntimeError(f"{diff} {config.CARRIER} rows differ between the {config.HUB} and {config.PRIMARY_HUB} databases")
    return n


def check_solves() -> dict[str, int]:
    """Cheapest and soft-robust plans must all be proven optimal, or a comparison could be a solver artefact."""
    from robust_crew.ingest import connect

    con = connect(read_only=True)
    n, optimal = con.execute("""SELECT count(*), count(*) FILTER (WHERE status = 'OPTIMAL') FROM plan_log
                                WHERE planner IN ('baseline', 'soft')""").fetchone()
    con.close()
    if n != optimal:
        raise RuntimeError(f"only {optimal} of {n} solves proven optimal")
    return {"solves": n, "optimal": optimal}


def run_step(step: str) -> None:
    """One stage, inside a process whose ``config.HUB`` is the second hub."""
    from robust_crew import delay_model, experiments, ingest, network, optimize, repair, tiebreak

    if step == "data":
        ingest.prefetch_bts()
        ingest.ingest_bts()
        log.info("%d %s rows match the %s database", check_same_carrier_rows(), config.CARRIER, config.PRIMARY_HUB)
        log.info("flights: %d", ingest.build_flights())
        ingest.ingest_weather()
        con = ingest.connect()
        network.build_rotations_table(con)
        con.close()
    elif step == "model":
        log.info("connections: %d", delay_model.build_connections())
        delay_model.train_and_evaluate()
        log.info("scored: %d", delay_model.predict_risk())
    elif step == "plan":
        optimize.main()
        log.info("solves: %s", check_solves())
        repair.main()
        tiebreak.main()
        experiments.main()


# --- Comparison -----------------------------------------------------------------------

def _window(res: dict, split: str) -> dict:
    """The headline numbers of one hub and test window."""
    rows = res["all_days"][split]
    base, soft, both = rows["baseline"], rows["soft"], rows["soft_repair_vs_baseline_repair"]
    delay, brep = soft["crew_delay_min"], rows["baseline_repair"]["crew_delay_min"]["mean"]
    ties = res["tiebreak"]["windows"][split]
    return {
        "days": base["days"], "baseline_delay": base["crew_delay_min"]["mean"], "soft_delay": delay["mean"],
        "delay_diff": delay["diff_vs_baseline"], "delay_diff_ci": delay["diff_ci"],
        "delay_pct": round(100 * delay["diff_vs_baseline"] / base["crew_delay_min"]["mean"], 1),
        "cost_pct": round(100 * soft["cost"]["diff_vs_baseline"] / base["cost"]["mean"], 2),
        "crews_baseline": base["crews_used"]["mean"],
        "crews_diff": soft["crews_used"]["diff_vs_baseline"], "crews_diff_ci": soft["crews_used"]["diff_ci"],
        "broken_baseline": base["broken_connections"]["mean"],
        "broken_diff": soft["broken_connections"]["diff_vs_baseline"], "broken_diff_ci": soft["broken_connections"]["diff_ci"],
        "replaced_diff": soft["crew_replacements"]["diff_vs_baseline"], "replaced_diff_ci": soft["crew_replacements"]["diff_ci"],
        "repair_baseline_delay": brep, "repair_diff": both["crew_delay_min"]["diff_vs_baseline"],
        "repair_pct": round(100 * both["crew_delay_min"]["diff_vs_baseline"] / brep, 1),
        "repair_diff_ci": both["crew_delay_min"]["diff_ci"],
        "tie_min": ties["min"], "beats_every_tie": delay["mean"] < ties["min"],
    }


def verdict(windows: dict[str, dict]) -> str:
    """The protocol's rule: is the paired delay interval entirely below zero in both, one or neither window?"""
    passed = sum(w["delay_diff_ci"][1] < 0 for w in windows.values())
    return "holds" if passed == len(windows) else "partly holds" if passed else "does not hold"


def compare() -> dict:
    """Both hubs side by side, from their phase 8 results and break-model reports."""
    hubs = {config.PRIMARY_HUB: config.PRIMARY_REPORTS_DIR, HUB: config.PRIMARY_REPORTS_DIR / HUB.lower()}
    out: dict = {"hubs": {}}
    for hub, folder in hubs.items():
        res = json.loads((folder / "phase8_results.json").read_text())
        model = json.loads((folder / "phase4_delay_model.json").read_text())["metrics"]
        out["hubs"][hub] = {
            "lambda": res["selection"]["best_soft_lambda"],
            "own_calib_lambda": res["selection"].get("own_calib_choice", res["selection"])["best_soft_lambda"],
            "model_auc": {s: model[s]["planning_model"]["auc"] for s in config.TEST_WINDOWS},
            "break_rate": {s: model[s]["planning_model"]["base_rate"] for s in config.TEST_WINDOWS},
            "windows": {s: _window(res, s) for s in config.TEST_WINDOWS},
        }
    out["verdict"] = verdict(out["hubs"][HUB]["windows"])
    return out


def _ci(value: float, ci: list[float], digits: int = 1) -> str:
    return f"{value:+.{digits}f} [{ci[0]:+.{digits}f}, {ci[1]:+.{digits}f}]"


def _crews_pct(hub: dict, split: str) -> float:
    w = hub["windows"][split]
    return 100 * w["crews_diff"] / w["crews_baseline"]


def markdown(cmp: dict) -> str:
    """The README block."""
    a, b = cmp["hubs"][config.PRIMARY_HUB], cmp["hubs"][HUB]
    cells = [(h, s) for s in config.TEST_WINDOWS for h in (config.PRIMARY_HUB, HUB)]
    col = {(h, s): cmp["hubs"][h]["windows"][s] for h, s in cells}
    cost = [b["windows"][s]["cost_pct"] for s in config.TEST_WINDOWS]
    cap = "within" if max(cost) <= 2 else "above"
    lines = [
        f"**Result at {HUB}: the method {cmp['verdict']}** under the rule fixed in advance. "
        + " ".join(
            f"In {s.replace('test_', '')} the robust plan's crew-caused delay is {w['delay_pct']:+.0f}% against the "
            f"cheapest plan ({_ci(w['delay_diff'], w['delay_diff_ci'], 0)} min/day) for {w['cost_pct']:+.1f}% cost."
            for s, w in b["windows"].items())
        + f" The extra cost is {cap} the +2% cap λ was chosen under.", "",
        "Two things to weigh against that, by window: "
        + "; ".join(
            f"in {s.replace('test_', '')} the robust plan needs {_crews_pct(b, s):+.1f}% crews at {HUB} "
            f"and {_crews_pct(a, s):+.1f}% at {config.PRIMARY_HUB}, and with day-of repair on both plans it "
            f"changes the remaining delay by {b['windows'][s]['repair_pct']:+.0f}% at {HUB} "
            f"and {a['windows'][s]['repair_pct']:+.0f}% at {config.PRIMARY_HUB}"
            for s in config.TEST_WINDOWS) + ".", "",
        "| Per day, no repair unless stated | " + " | ".join(f"{h}, {s.replace('test_', '')}" for h, s in cells) + " |",
        "|---|" + "---|" * len(cells),
    ]
    rows = [
        ("Test days", lambda w: f"{w['days']}"),
        ("Crew-caused delay, cheapest plan (min)", lambda w: f"{w['baseline_delay']:.0f}"),
        ("Crew-caused delay, robust plan (min)", lambda w: f"{w['soft_delay']:.0f}"),
        ("**Change in delay**", lambda w: f"**{w['delay_pct']:+.0f}%**"),
        ("Paired Δ (min)", lambda w: _ci(w["delay_diff"], w["delay_diff_ci"], 0)),
        ("Δ cost", lambda w: f"{w['cost_pct']:+.1f}%"),
        ("Δ crews", lambda w: f"{_ci(w['crews_diff'], w['crews_diff_ci'])} of {w['crews_baseline']:.0f}"),
        ("Δ broken connections", lambda w: f"{_ci(w['broken_diff'], w['broken_diff_ci'])} of {w['broken_baseline']:.0f}"),
        ("Δ crews replaced at duty limit", lambda w: _ci(w["replaced_diff"], w["replaced_diff_ci"])),
        ("With repair on both plans: Δ delay (min)", lambda w: f"{_ci(w['repair_diff'], w['repair_diff_ci'], 0)} of {w['repair_baseline_delay']:.0f} ({w['repair_pct']:+.0f}%)"),
        ("Beats all 5 tie-breaks of the cheapest plan", lambda w: "yes" if w["beats_every_tie"] else "no"),
    ]
    lines += [f"| {name} | " + " | ".join(f(col[c]) for c in cells) + " |" for name, f in rows]
    lines.append("| Break-model AUC | " + " | ".join(f"{cmp['hubs'][h]['model_auc'][s]:.3f}" for h, s in cells) + " |")
    own = b["own_calib_lambda"]
    lines += ["", f"λ = {a['lambda']:g} at both hubs. {HUB}'s own calibration days would have picked "
              + (f"λ = {own:g}" if own is not None else "no λ (none stayed within +2% cost)")
              + f"; that was recorded, not used. Full tables: [reports/{HUB.lower()}/results.md](reports/{HUB.lower()}/results.md)."]
    return "\n".join(lines)


def write_comparison() -> None:
    """reports/dfw/comparison.json and the README's second-hub block."""
    cmp = compare()
    (config.PRIMARY_REPORTS_DIR / HUB.lower() / "comparison.json").write_text(json.dumps(cmp, indent=2) + "\n")
    block = markdown(cmp)
    readme = config.ROOT / "README.md"
    text = readme.read_text()
    start, end = "<!-- SECONDHUB:START -->", "<!-- SECONDHUB:END -->"
    if start not in text or end not in text:
        raise RuntimeError("README.md has no SECONDHUB markers")
    readme.write_text(re.sub(f"{start}.*{end}", lambda _: f"{start}\n{block}\n{end}", text, flags=re.S))
    print(block)


def main() -> None:
    """Run the requested step, or that step and everything after it, for the second hub."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    args = sys.argv[1:]
    if args[:1] == ["_only"]:
        if config.HUB != HUB:
            raise RuntimeError(f"expected ROBUST_CREW_HUB={HUB}")
        run_step(args[1])
        return
    first = args[0] if args else STEPS[0]
    for step in STEPS[STEPS.index(first):]:
        t0 = time.perf_counter()
        if step == "compare":
            write_comparison()
        else:  # a fresh process, because config.HUB is bound at import
            subprocess.run([sys.executable, "-m", "robust_crew.second_hub", "_only", step], check=True,
                           env={**os.environ, "ROBUST_CREW_HUB": HUB})
        log.info("%s: %.0f s", step, time.perf_counter() - t0)


if __name__ == "__main__":
    main()
