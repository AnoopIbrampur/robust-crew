"""The second-hub study: separate outputs, carried-over parameters, and the pre-set verdict rule."""

import json
import os
import subprocess
import sys

import pytest

from robust_crew import config, experiments, second_hub


def in_hub(hub: str, code: str) -> str:
    """Run ``code`` in a fresh process for ``hub`` (config.HUB is bound at import)."""
    return subprocess.run([sys.executable, "-c", code], env={**os.environ, "ROBUST_CREW_HUB": hub},
                          capture_output=True, text=True, check=True).stdout.strip()


def test_other_hub_never_shares_an_output_path_with_the_primary_hub():
    out = json.loads(in_hub("DFW", """
import json
from robust_crew import config, delay_model
from robust_crew.rules import DEFAULT_RULES as r
print(json.dumps([str(config.DB_PATH), str(config.REPORTS_DIR), str(config.FIGURES_DIR), str(delay_model.MODEL_DIR), r.base, r.base_tz]))"""))
    ours = [str(config.DB_PATH), str(config.REPORTS_DIR), str(config.FIGURES_DIR), str(config.MODEL_DIR)]
    assert not set(out[:4]) & set(ours)
    assert out[4:] == ["DFW", "America/Chicago"]
    assert config.HUB == "CLT" and config.DB_PATH == config.PRIMARY_DB_PATH


def test_primary_hub_only_steps_refuse_another_hub():
    out = in_hub("DFW", """
from robust_crew import demo_extract, multiday, pipeline, site_export
for m in (demo_extract, multiday, pipeline, site_export):
    try: m.main()
    except RuntimeError as e: print('CLT only' in str(e))""")
    assert out.split() == ["True"] * 4


def test_other_hub_uses_the_primary_hubs_parameters(monkeypatch):
    own = {"best_soft_lambda": 99.0, "best_hard_theta": 0.1}
    monkeypatch.setattr(experiments, "choose_params", lambda rep, plan: own)
    assert experiments.selection_for_hub(None, None) == own  # primary hub: its own choice
    monkeypatch.setattr(config, "HUB", "DFW")
    frozen = json.loads((config.PRIMARY_REPORTS_DIR / "phase8_results.json").read_text())["selection"]
    sel = experiments.selection_for_hub(None, None)
    assert sel["best_soft_lambda"] == frozen["best_soft_lambda"] == 4.0
    assert sel["best_hard_theta"] == frozen["best_hard_theta"]
    assert sel["own_calib_choice"] == own


@pytest.mark.parametrize("summer,winter,expected", [
    ([-50, -10], [-40, -1], "holds"),
    ([-50, -10], [-40, 5], "partly holds"),
    ([-50, 0], [-40, 5], "does not hold"),
    ([10, 50], [5, 40], "does not hold"),
])
def test_verdict_follows_the_protocol(summer, winter, expected):
    windows = {"test_summer": {"delay_diff_ci": summer}, "test_winter": {"delay_diff_ci": winter}}
    assert second_hub.verdict(windows) == expected


def test_readme_headline_and_table_match_the_stored_results():
    cmp = second_hub.compare()
    assert cmp == json.loads((config.PRIMARY_REPORTS_DIR / "dfw" / "comparison.json").read_text())
    readme = (config.ROOT / "README.md").read_text()
    assert second_hub.headline_text(cmp) in readme  # rerun `python -m robust_crew.second_hub compare` if this fails
    assert second_hub.markdown(cmp) in readme
    assert (config.PRIMARY_REPORTS_DIR / "figures" / "headline.png").exists()


def test_headline_refuses_to_claim_a_cut_that_is_not_clear():
    cmp = second_hub.compare()
    cmp["hubs"]["DFW"]["windows"]["test_winter"]["delay_diff_ci"] = [-200, 5]
    with pytest.raises(RuntimeError, match="rewritten by hand"):
        second_hub.headline_text(cmp)
