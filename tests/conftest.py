from datetime import date
from pathlib import Path

import pandas as pd
import pytest


def write_book(path: Path, outages: list[dict], feeders: list[dict] | None = None) -> Path:
    feeders = feeders or [
        {"feeder": "A-01", "unit": "North", "substation": "S1", "customers": 600},
        {"feeder": "B-01", "unit": "South", "substation": "S1", "customers": 400},
    ]
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame(outages).to_excel(xw, sheet_name="Outages", index=False)
        pd.DataFrame(feeders).to_excel(xw, sheet_name="Feeders", index=False)
    return path


@pytest.fixture
def day() -> date:
    return date(2026, 3, 10)


@pytest.fixture
def simple_book(tmp_path, day):
    rows = [
        # 600 customers x 60 min, sustained
        {"date": day, "feeder": "A-01", "start_time": "10:00", "restore_time": "11:00", "cause_category": "external",
         "cause": "Vegetation contact", "relay": "OC", "load_mw": 3.0, "customers_affected": None},
        # 100 customers x 30 min, sustained, partial
        {"date": day, "feeder": "B-01", "start_time": "23:45", "restore_time": "00:15", "cause_category": "internal",
         "cause": "Insulator failure", "relay": "EF", "load_mw": 1.0, "customers_affected": 100},
        # momentary, excluded from SAIDI/SAIFI
        {"date": day, "feeder": "B-01", "start_time": "08:00", "restore_time": "08:02", "cause_category": "unknown",
         "cause": "", "relay": "EF", "load_mw": 1.0, "customers_affected": None},
        # earlier in the month
        {"date": date(2026, 3, 2), "feeder": "A-01", "start_time": "09:00", "restore_time": "09:30",
         "cause_category": "external", "cause": "Animal contact", "relay": "OC", "load_mw": 2.0,
         "customers_affected": 300},
    ]
    return write_book(tmp_path / "log.xlsx", rows)
