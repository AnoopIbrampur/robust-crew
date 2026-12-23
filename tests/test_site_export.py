"""The static explorer's day files must agree with the pipeline's own replay results."""

import json
from datetime import date

import duckdb
import pytest

from robust_crew import config, site_export

pytestmark = pytest.mark.skipif(not config.DEMO_DB_PATH.exists(), reason="no demo extract")
DAY = date(2023, 7, 9)  # the worst summer day


def test_day_matches_pipeline_and_committed_file():
    data = site_export.build_day(DAY)
    con = duckdb.connect(str(config.DEMO_DB_PATH), read_only=True)
    rows = con.execute("""SELECT planner, param, crew_delay_min, broken_connections FROM replay_results
                          WHERE date = ? AND planner IN ('baseline', 'soft')""", [DAY]).fetchall()
    con.close()
    assert len(rows) == len(data["plans"]) == 9
    for planner, param, delay, broken in rows:
        m = data["plans"][site_export.plan_key(planner, param)]["plan"]["m"]
        assert m["delay"] == pytest.approx(delay, abs=0.51)
        assert m["broken"] == broken
    assert data == json.loads((site_export.OUT / f"{DAY}.json").read_text(encoding="utf-8"))


def test_index_lists_every_day_file_worst_first():
    index = json.loads((site_export.OUT / "index.json").read_text())
    assert {d["date"] for d in index["days"]} == {p.stem for p in site_export.OUT.glob("2*.json")}
    hours = [d["delay_h"] for d in index["days"]]
    assert hours == sorted(hours, reverse=True)
    assert index["selected"] in index["lambdas"]
