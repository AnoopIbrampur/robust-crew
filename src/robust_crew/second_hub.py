"""Does the method hold at a hub it was not designed on?

Runs the pipeline for another American Airlines hub with the parameters chosen
at the primary hub, in a separate database, and compares the two. The rules
were fixed beforehand in ``reports/dfw/PROTOCOL.md``.

Usage::

    uv run python -m robust_crew.second_hub             # everything (downloads ~700 MB from BTS)
    uv run python -m robust_crew.second_hub plan        # from the planners on
    uv run python -m robust_crew.second_hub compare     # comparison, README blocks and the sit-pay check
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
HUB_NAMES = {"CLT": "Charlotte", "DFW": "Dallas/Fort Worth"}
STEPS = ["data", "model", "plan", "compare", "sit_pay"]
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


def _span(values: list[float], digits: int = 0) -> str:
    """'39-49%' from the smallest and largest absolute value."""
    lo, hi = min(map(abs, values)), max(map(abs, values))
    return f"{lo:.{digits}f}-{hi:.{digits}f}%"


def headline_text(cmp: dict) -> str:
    """The two sentences and chart at the top of the README."""
    windows = [w for hub in cmp["hubs"].values() for w in hub["windows"].values()]
    if any(w["delay_diff_ci"][1] >= 0 or w["repair_diff_ci"][1] >= 0 for w in windows):
        raise RuntimeError("a hub or season no longer shows a clear cut; the README headline must be rewritten by hand")
    days = {h: sum(w["days"] for w in v["windows"].values()) for h, v in cmp["hubs"].items()}
    a, b = HUB_NAMES[config.PRIMARY_HUB], HUB_NAMES[HUB]
    cut, cost = _span([w["delay_pct"] for w in windows]), _span([w["cost_pct"] for w in windows], 1)
    crews = _span([_crews_pct(v, s) for v in cmp["hubs"].values() for s in v["windows"]], 1)
    alt = "Crew-caused delay in minutes per day, simulated cheapest plan against robust plan. " + "; ".join(
        f"{HUB_NAMES[h]} {s.replace('test_', '')} {w['baseline_delay']:.0f} to {w['soft_delay']:.0f}"
        for h, v in cmp["hubs"].items() for s, w in v["windows"].items()) + "."
    return "\n".join([
        f"**Against the cheapest crew plan, the robust plan cuts crew-caused delay by {cut}, for {cost} more "
        f"crew cost and {crews} more crews.** Both plans are simulated; the flights and delays are real: "
        f"{days[config.PRIMARY_HUB]} days the model never saw at each of two American Airlines hubs. The method was designed "
        f"on {a}, then tested at {b} with the same settings, only the delay-risk model refitted on {b}'s earlier data, and "
        "the [pass rule published first](reports/dfw/PROTOCOL.md).", "",
        f"![{alt}](reports/figures/headline.png)", "",
        "That is before any day-of repair. Swapping crews and calling reserves on the day is the bigger lever: on its own it "
        f"removes {_span([100 * (1 - w['repair_baseline_delay'] / w['baseline_delay']) for w in windows])} of the delay, "
        f"and the robust plan then cuts what is left by another {_span([w['repair_pct'] for w in windows])}.",
    ])


def plot_headline(cmp: dict, path) -> None:
    """Crew-caused delay per day, cheapest against robust plan, for each hub and season."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Rectangle

    ink, muted, line, gray, accent = "#191919", "#666666", "#d9d9d9", "#b4b4b4", "#257de0"
    months = {"test_summer": "Jul-Aug", "test_winter": "Nov-Dec"}
    rows = [(HUB_NAMES[h], s, w) for h, v in cmp["hubs"].items() for s, w in v["windows"].items()]
    with plt.rc_context({"font.family": ["Helvetica Neue", "Arial", "DejaVu Sans"]}):
        fig = plt.figure(figsize=(9, 4.5), facecolor="white")
        ax = fig.add_axes([0.255, 0.04, 0.70, 0.72])
        top = max(w["baseline_delay"] for _, _, w in rows)
        ax.set_xlim(0, top * 1.1)
        ax.set_ylim(len(rows) - 0.45, -0.55)
        per_px = [abs(d) / px for d, px in zip((top * 1.1, len(rows) + 0.1), ax.get_window_extent().size)]
        height, gap, radius = 0.30, 2 * per_px[1], 4
        for i, (hub, split, w) in enumerate(rows):
            for value, y, color in [(w["baseline_delay"], i - height - gap / 2, gray), (w["soft_delay"], i + gap / 2, accent)]:
                # Rounded at the data end only: a rounded box with its left part squared off at the baseline.
                rx = radius * per_px[0]
                ax.add_patch(FancyBboxPatch((0, y), value, height, linewidth=0, facecolor=color, mutation_aspect=per_px[1] / per_px[0],
                                            boxstyle=f"round,pad=0,rounding_size={rx}"))
                ax.add_patch(Rectangle((0, y), 2 * rx, height, linewidth=0, facecolor=color))
                ax.text(value + 8 * per_px[0], y + height / 2, f"{value:.0f}", va="center", fontsize=11,
                        color=ink if color == accent else muted, fontweight="bold" if color == accent else "normal")
            ax.text(-14 * per_px[0], i - height / 2, f"{hub}, {months[split]}", ha="right", va="center", fontsize=11, color=muted)
            ax.text(-14 * per_px[0], i + height / 2, f"{abs(w['delay_pct']):.0f}% less delay", ha="right", va="center",
                    fontsize=12, color=ink, fontweight="bold")
        ax.axvline(0, color=line, lw=1, zorder=0)
        ax.axis("off")
        fig.text(0.03, 0.935, "Crew-caused delay, minutes per day", fontsize=15, fontweight="bold", color=ink, va="center")
        fig.text(0.03, 0.872, "Simulated crew plans replayed against real 2023 delays, before any day-of repair", fontsize=11, color=muted, va="center")
        for x, color, name in [(0.03, gray, "Cheapest plan"), (0.19, accent, "Robust plan")]:
            fig.patches.append(Rectangle((x, 0.795), 0.014, 0.028, transform=fig.transFigure, facecolor=color, linewidth=0))
            fig.text(x + 0.021, 0.808, name, fontsize=11, color=ink, va="center")
        fig.savefig(path, dpi=200, facecolor="white")
        plt.close(fig)


def _splice(text: str, name: str, block: str) -> str:
    """Replace the README text between ``name``'s markers."""
    start, end = f"<!-- {name}:START -->", f"<!-- {name}:END -->"
    if start not in text or end not in text:
        raise RuntimeError(f"README.md has no {name} markers")
    return re.sub(f"{start}.*{end}", lambda _: f"{start}\n{block}\n{end}", text, flags=re.S)


def write_comparison() -> None:
    """reports/dfw/comparison.json, the headline chart, and the README's headline and second-hub blocks."""
    cmp = compare()
    (config.PRIMARY_REPORTS_DIR / HUB.lower() / "comparison.json").write_text(json.dumps(cmp, indent=2) + "\n")
    block = markdown(cmp)
    readme = config.ROOT / "README.md"
    text = readme.read_text()
    plot_headline(cmp, config.PRIMARY_REPORTS_DIR / "figures" / "headline.png")
    readme.write_text(_splice(_splice(text, "SECONDHUB", block), "HEADLINE", headline_text(cmp)))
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
        elif step == "sit_pay":
            from robust_crew import sit_pay  # imports this module

            sit_pay.main()
        else:  # a fresh process, because config.HUB is bound at import
            subprocess.run([sys.executable, "-m", "robust_crew.second_hub", "_only", step], check=True,
                           env={**os.environ, "ROBUST_CREW_HUB": HUB})
        log.info("%s: %.0f s", step, time.perf_counter() - t0)


if __name__ == "__main__":
    main()
