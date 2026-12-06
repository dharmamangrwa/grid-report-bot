from datetime import date

import pytest

from gridreport.config import Config
from gridreport.ingest import load_workbook
from gridreport.metrics import build_daily_report


def test_daily_saidi_saifi_ens(simple_book, day):
    log = load_workbook(simple_book)
    r = build_daily_report(log, day, Config(saidi_target_month=31.0, saifi_target_month=3.1))
    assert log.total_customers == 1000
    assert r.outages == 3
    assert r.sustained == 2
    assert r.momentary == 1
    # SAIDI = (600*60 + 100*30) / 1000 = 39.0 min ; SAIFI = (600 + 100) / 1000
    assert r.saidi_day == pytest.approx(39.0)
    assert r.saifi_day == pytest.approx(0.7)
    # ENS = 3 MW * 1 h + 1 MW * 0.5 h
    assert r.ens_mwh == pytest.approx(3.5)
    assert r.avg_restore_min == pytest.approx(45.0)


def test_month_to_date_and_prorated_target(simple_book, day):
    log = load_workbook(simple_book)
    r = build_daily_report(log, day, Config(saidi_target_month=31.0, saifi_target_month=3.1))
    # MTD adds 300 customers x 30 min on Mar 2
    assert r.saidi_mtd == pytest.approx(39.0 + 9.0)
    assert r.saifi_mtd == pytest.approx(1.0)
    # March has 31 days, day 10 -> 10/31 of the monthly target
    assert r.saidi_target_mtd == pytest.approx(10.0)
    assert r.saifi_target_mtd == pytest.approx(1.0)


def test_restore_after_midnight_counts_30_minutes(simple_book, day):
    log = load_workbook(simple_book)
    row = log.outages[(log.outages["feeder"] == "B-01") & (log.outages["cause"] == "Insulator failure")].iloc[0]
    assert row["duration_min"] == pytest.approx(30)


def test_repeat_feeders(simple_book, day):
    log = load_workbook(simple_book)
    r = build_daily_report(log, day, Config(repeat_min_outages=2, repeat_window_days=30))
    flagged = dict(zip(r.repeat_feeders["feeder"], r.repeat_feeders["outages"]))
    assert flagged == {"A-01": 2, "B-01": 2}


def test_quiet_day(simple_book):
    log = load_workbook(simple_book)
    r = build_daily_report(log, date(2026, 3, 20), Config())
    assert r.outages == 0
    assert r.saidi_day == 0
    assert r.avg_restore_min is None
