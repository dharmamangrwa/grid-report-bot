from datetime import date

from conftest import write_book

from gridreport.ingest import load_workbook


def test_bad_rows_are_reported_not_fatal(tmp_path):
    d = date(2026, 3, 10)
    rows = [
        {"date": d, "feeder": "A-01", "start_time": "10:00", "restore_time": "10:40", "cause_category": "external"},
        {"date": d, "feeder": "Z-99", "start_time": "11:00", "restore_time": "11:30", "cause_category": "external"},
        {"date": d, "feeder": "A-01", "start_time": "25:99", "restore_time": "11:30", "cause_category": "internal"},
        {"date": "not a date", "feeder": "B-01", "start_time": "12:00", "restore_time": "12:30", "cause_category": "x"},
        {"date": d, "feeder": "B-01", "start_time": "13:00", "restore_time": None, "cause_category": "Internal"},
    ]
    log = load_workbook(write_book(tmp_path / "bad.xlsx", rows))
    msgs = [str(i) for i in log.issues]
    assert any("unknown feeder 'Z-99'" in m for m in msgs)
    assert any("Outages!C4" in m for m in msgs)  # bad start time, Excel row 4
    assert any("Outages!A5" in m for m in msgs)  # bad date
    assert any("still out" in m for m in msgs)  # missing restore time
    # valid rows survive: row 2, and row 6 (still out, kept as open outage)
    assert len(log.outages) == 2
    open_row = log.outages[log.outages["restore"].isna()]
    assert len(open_row) == 1 and open_row.iloc[0]["cause_category"] == "internal"


def test_whole_feeder_customers_used_when_blank(simple_book):
    log = load_workbook(simple_book)
    first = log.outages.sort_values("start").iloc[0]
    assert first["customers_affected"] in (300, 600, 400)
    a01 = log.outages[(log.outages["feeder"] == "A-01") & (log.outages["cause"] == "Vegetation contact")].iloc[0]
    assert a01["customers_affected"] == 600


def test_time_without_colon_is_accepted(tmp_path):
    d = date(2026, 3, 10)
    rows = [{"date": d, "feeder": "A-01", "start_time": "930", "restore_time": "1015", "cause_category": "external"}]
    log = load_workbook(write_book(tmp_path / "t.xlsx", rows))
    assert not log.issues
    assert log.outages.iloc[0]["duration_min"] == 45
