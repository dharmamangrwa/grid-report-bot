"""Generate a synthetic outage log workbook for demos and tests.

Everything here is made up: unit names, feeder codes, customer counts and
outages. Run:  gridreport sample --out sample/outage_log_sample.xlsx
"""
from __future__ import annotations

import math
import random
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

UNITS = {
    "North City": ("NC", "Alpha", 4),
    "South City": ("SC", "Alpha", 3),
    "Coastal": ("CO", "Bravo", 3),
    "Green Valley": ("GV", "Charlie", 3),
    "Highlands": ("HL", "Charlie", 2),
}
CAUSES = [
    ("external", "Vegetation contact", 30),
    ("external", "Animal contact", 12),
    ("external", "Kite / foreign object", 7),
    ("external", "Lightning", 6),
    ("external", "Vehicle hit pole", 2),
    ("internal", "Insulator failure", 9),
    ("internal", "Jumper / connector failure", 8),
    ("internal", "Fuse cut-out failure", 5),
    ("internal", "Transformer failure", 3),
    ("unknown", "Not found after patrol", 14),
]
RELAYS = ["OC instantaneous", "OC time-delay", "EF instantaneous", "EF time-delay"]


def make(path: Path, end: date | None = None, days: int = 120, seed: int = 7) -> Path:
    rng = random.Random(seed)
    end = end or date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)

    feeders = []
    for unit, (code, gi, n) in UNITS.items():
        for i in range(1, n + 1):
            feeders.append({"feeder": f"{code}-{i:02d}", "unit": unit, "substation": f"Substation {gi}",
                            "customers": rng.randrange(2500, 9000, 50)})
    fdf = pd.DataFrame(feeders)
    rate = {f["feeder"]: rng.uniform(0.04, 0.12) for f in feeders}
    rate["GV-01"] = 0.22  # a "bad actor" feeder
    rate["CO-02"] = 0.18
    peak = {f["feeder"]: rng.uniform(1.5, 6.0) for f in feeders}

    rows = []
    d = start
    while d <= end:
        wet = 1.0 + 0.7 * max(0.0, math.cos((d.month - 1) / 12 * 2 * math.pi))
        storm = rng.random() < 0.06  # occasional bad-weather day
        for f in feeders:
            p = rate[f["feeder"]] * wet * (3.0 if storm else 1.0)
            if rng.random() >= p:
                continue
            cat, cause, _ = rng.choices(CAUSES, weights=[c[2] for c in CAUSES])[0]
            if storm and cat == "external" and rng.random() < 0.5:
                cause = rng.choice(["Vegetation contact", "Lightning"])
            t0 = datetime.combine(d, datetime.min.time()) + timedelta(minutes=rng.randrange(0, 24 * 60, 5))
            momentary = rng.random() < 0.18
            dur = rng.uniform(1, 4) if momentary else rng.lognormvariate(4.0, 0.6)
            t1 = t0 + timedelta(minutes=dur)
            partial = rng.random() < 0.7
            cust = int(f["customers"] * rng.uniform(0.08, 0.4)) if partial else None
            rows.append({
                "date": d,
                "feeder": f["feeder"],
                "start_time": t0.strftime("%H:%M"),
                "restore_time": t1.strftime("%H:%M"),
                "cause_category": cat,
                "cause": cause,
                "relay": rng.choice(RELAYS),
                "load_mw": round(peak[f["feeder"]] * rng.uniform(0.4, 1.0) * (0.3 if partial else 1.0), 2),
                "customers_affected": cust,
                "remarks": "Momentary trip, auto-reclosed" if momentary else "",
            })
        d += timedelta(days=1)

    odf = pd.DataFrame(rows).sort_values(["date", "start_time"]).reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        odf.to_excel(xw, sheet_name="Outages", index=False)
        fdf.to_excel(xw, sheet_name="Feeders", index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col[:200]) + 2
                ws.column_dimensions[col[0].column_letter].width = min(max(width, 10), 34)
            ws.freeze_panes = "A2"
    return path


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "sample/outage_log_sample.xlsx")
    print(make(out))
