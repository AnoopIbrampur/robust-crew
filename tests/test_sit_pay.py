"""Sit pay: the rule itself, pricing a plan's days, and the README staying in step with the stored result."""

import json

import pandas as pd
import pytest

from robust_crew import config, sit_pay


@pytest.mark.parametrize("ground_min, minutes_paid", [(45, 0), (150, 0), (4 * 60 + 59, 74.5), (3 * 60 + 20, 25)])
def test_rule_matches_the_union_booklets_worked_examples(ground_min, minutes_paid):
    assert sit_pay.sit_pay_hours(ground_min) * 60 == pytest.approx(minutes_paid)


def test_price_days_pays_waits_between_a_crews_own_flights_only():
    t = lambda hhmm: pd.Timestamp(f"2023-07-01 {hhmm}", tz="UTC")  # noqa: E731
    rows = [  # crew 0 waits 3:30 (paid 0:30); crew 1 flies once, long after crew 0 lands
        ("baseline", 0, 0, t("08:00"), t("10:00")), ("baseline", 0, 1, t("13:30"), t("17:30")),
        ("baseline", 1, 0, t("22:00"), t("23:00"))]
    legs = pd.DataFrame(rows, columns=["planner", "crew", "pos", "dep", "arr"]).assign(split="test_summer", date="2023-07-01")
    day = sit_pay.price_days(legs.sample(frac=1, random_state=0)).iloc[0]
    assert day.sit_pay == pytest.approx(0.5) and day.long_waits == 1
    assert day.cost == pytest.approx((6 + 4) + (5 + 4))  # flying hours or the 5-hour minimum, plus 4 per crew


def test_readme_block_matches_the_stored_result():
    res = json.loads(sit_pay.REPORT.read_text())
    assert sit_pay.markdown(res) in (config.ROOT / "README.md").read_text()  # rerun `python -m robust_crew.sit_pay` if not
    cmp = json.loads((config.PRIMARY_REPORTS_DIR / "dfw" / "comparison.json").read_text())
    for hub, windows in res["hubs"].items():
        for split, w in windows.items():
            assert w["cost_pct"] == pytest.approx(cmp["hubs"][hub]["windows"][split]["cost_pct"], abs=0.011)
