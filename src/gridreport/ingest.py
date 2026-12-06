"""Read and validate the outage log workbook.

The workbook has two sheets:

* ``Feeders``  - master list: feeder, unit, substation, customers
* ``Outages``  - one row per sustained or momentary outage

Field crews fill these in by hand, so the loader is forgiving about formatting
(Excel dates or text dates, "14:05" or Excel time cells) but strict about
content, and it returns every problem it finds instead of stopping at the first.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd

FEEDER_COLUMNS = ["feeder", "unit", "substation", "customers"]
OUTAGE_COLUMNS = [
    "date",
    "feeder",
    "start_time",
    "restore_time",
    "cause_category",
    "cause",
    "relay",
    "load_mw",
    "customers_affected",
    "remarks",
]
CAUSE_CATEGORIES = {"external", "internal", "unknown"}


@dataclass
class Issue:
    sheet: str
    row: int  # 1-based Excel row number (header is row 1)
    column: str
    message: str

    def __str__(self) -> str:
        return f"{self.sheet}!{self.column}{self.row}: {self.message}"


@dataclass
class OutageLog:
    feeders: pd.DataFrame
    outages: pd.DataFrame
    issues: list[Issue] = field(default_factory=list)

    @property
    def total_customers(self) -> int:
        return int(self.feeders["customers"].sum())


def _norm_cols(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df


def _parse_date(v) -> date | None:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return pd.to_datetime(str(v), dayfirst=False).date()
    except (ValueError, TypeError):
        return None


def _parse_time(v) -> time | None:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return None
    if isinstance(v, time):
        return v
    if isinstance(v, datetime):
        return v.time()
    if isinstance(v, (int, float)) and 0 <= v < 1:  # Excel fraction of a day
        secs = round(v * 86400)
        return time(secs // 3600, (secs % 3600) // 60)
    s = str(v).strip().replace(".", ":")
    if s.isdigit() and len(s) in (3, 4):  # "930" or "1430"
        s = f"{s[:-2]}:{s[-2:]}"
    for fmt in ("%H:%M", "%H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).time()
        except ValueError:
            pass
    return None


def load_workbook(path: str | Path) -> OutageLog:
    path = Path(path)
    issues: list[Issue] = []
    sheets = pd.read_excel(path, sheet_name=None)
    lower = {k.strip().lower(): v for k, v in sheets.items()}
    for required in ("feeders", "outages"):
        if required not in lower:
            raise ValueError(f"{path.name}: missing sheet '{required.title()}' (found: {', '.join(sheets)})")

    feeders = _norm_cols(lower["feeders"])
    missing = [c for c in FEEDER_COLUMNS if c not in feeders.columns]
    if missing:
        raise ValueError(f"Feeders sheet is missing columns: {', '.join(missing)}")
    feeders = feeders[FEEDER_COLUMNS].dropna(subset=["feeder"])
    feeders["feeder"] = feeders["feeder"].astype(str).str.strip().str.upper()
    feeders["unit"] = feeders["unit"].astype(str).str.strip()
    feeders["customers"] = pd.to_numeric(feeders["customers"], errors="coerce").fillna(0).astype(int)
    dup = feeders[feeders["feeder"].duplicated()]
    for i in dup.index:
        issues.append(Issue("Feeders", i + 2, "A", f"duplicate feeder code {feeders.at[i, 'feeder']}"))
    feeders = feeders.drop_duplicates("feeder").reset_index(drop=True)
    known = set(feeders["feeder"])
    customers_of = dict(zip(feeders["feeder"], feeders["customers"]))

    raw = _norm_cols(lower["outages"])
    missing = [c for c in OUTAGE_COLUMNS[:5] if c not in raw.columns]
    if missing:
        raise ValueError(f"Outages sheet is missing columns: {', '.join(missing)}")
    for c in OUTAGE_COLUMNS:
        if c not in raw.columns:
            raw[c] = None

    rows = []
    for i, r in raw.iterrows():
        excel_row = i + 2
        if all(pd.isna(r.get(c)) for c in ("date", "feeder", "start_time")):
            continue  # blank line
        d = _parse_date(r["date"])
        feeder = str(r["feeder"]).strip().upper() if not pd.isna(r["feeder"]) else ""
        t0, t1 = _parse_time(r["start_time"]), _parse_time(r["restore_time"])
        cat = str(r["cause_category"]).strip().lower() if not pd.isna(r["cause_category"]) else "unknown"
        ok = True
        if d is None:
            issues.append(Issue("Outages", excel_row, "A", "date is missing or not a date")); ok = False
        if not feeder:
            issues.append(Issue("Outages", excel_row, "B", "feeder is empty")); ok = False
        elif feeder not in known:
            issues.append(Issue("Outages", excel_row, "B", f"unknown feeder '{feeder}' (not in Feeders sheet)")); ok = False
        if t0 is None:
            issues.append(Issue("Outages", excel_row, "C", "start_time is missing or not HH:MM")); ok = False
        if t1 is None:
            issues.append(Issue("Outages", excel_row, "D", "restore_time is missing (still out?)"))
        if cat not in CAUSE_CATEGORIES:
            issues.append(Issue("Outages", excel_row, "E", f"cause_category '{cat}' should be external / internal / unknown"))
            cat = "unknown"
        if not ok:
            continue
        start = datetime.combine(d, t0)
        restore = datetime.combine(d, t1) if t1 else None
        if restore is not None and restore < start:
            restore += timedelta(days=1)  # restored after midnight
        duration = (restore - start).total_seconds() / 60 if restore else None
        if duration is not None and duration > 24 * 60:
            issues.append(Issue("Outages", excel_row, "D", f"duration {duration:.0f} min looks wrong"))
        cust = pd.to_numeric(r["customers_affected"], errors="coerce")
        if pd.isna(cust):
            cust = customers_of.get(feeder, 0)  # whole feeder out
        load = pd.to_numeric(r["load_mw"], errors="coerce")
        rows.append(
            {
                "date": d,
                "feeder": feeder,
                "start": start,
                "restore": restore,
                "duration_min": duration,
                "cause_category": cat,
                "cause": "" if pd.isna(r["cause"]) else str(r["cause"]).strip(),
                "relay": "" if pd.isna(r["relay"]) else str(r["relay"]).strip(),
                "load_mw": 0.0 if pd.isna(load) else float(load),
                "customers_affected": int(cust),
                "remarks": "" if pd.isna(r["remarks"]) else str(r["remarks"]).strip(),
                "excel_row": excel_row,
            }
        )

    outages = pd.DataFrame(rows)
    if outages.empty:
        outages = pd.DataFrame(columns=["date", "feeder", "start", "restore", "duration_min", "cause_category", "cause",
                                        "relay", "load_mw", "customers_affected", "remarks", "excel_row"])
    outages = outages.merge(feeders[["feeder", "unit", "substation"]], on="feeder", how="left")
    return OutageLog(feeders=feeders, outages=outages, issues=issues)
