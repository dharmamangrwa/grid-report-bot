"""Daily reliability metrics from the outage log.

Definitions follow IEEE 1366 at area level:

* SAIDI = sum(customers interrupted x minutes) / total customers served
* SAIFI = sum(customers interrupted) / total customers served
* Momentary events (shorter than the configured threshold, default 5 min) are
  counted and listed but excluded from SAIDI/SAIFI.
* ENS (energy not served) = sum(load lost MW x outage hours), in MWh.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta

import pandas as pd

from .config import Config
from .ingest import OutageLog


@dataclass
class DailyReport:
    day: date
    area_name: str
    total_customers: int
    outages: int
    sustained: int
    momentary: int
    still_out: int
    avg_7d: float
    saidi_day: float
    saifi_day: float
    ens_mwh: float
    avg_restore_min: float | None
    saidi_mtd: float
    saifi_mtd: float
    saidi_target_mtd: float
    saifi_target_mtd: float
    saidi_target_month: float
    saifi_target_month: float
    by_unit: pd.DataFrame
    by_category: dict[str, int]
    top_causes_30d: pd.DataFrame
    repeat_feeders: pd.DataFrame
    events: pd.DataFrame
    data_issues: list = field(default_factory=list)

    @property
    def delta_vs_7d(self) -> float | None:
        if self.avg_7d <= 0:
            return None
        return (self.outages - self.avg_7d) / self.avg_7d * 100


def _sustained(df: pd.DataFrame, threshold: float) -> pd.DataFrame:
    return df[df["duration_min"].notna() & (df["duration_min"] >= threshold)]


def _saidi_saifi(df: pd.DataFrame, total_customers: int) -> tuple[float, float]:
    if total_customers <= 0 or df.empty:
        return 0.0, 0.0
    cmi = (df["customers_affected"] * df["duration_min"]).sum()
    ci = df["customers_affected"].sum()
    return float(cmi / total_customers), float(ci / total_customers)


def build_daily_report(log: OutageLog, day: date, cfg: Config) -> DailyReport:
    o = log.outages
    th = cfg.momentary_threshold_minutes
    total = log.total_customers

    today = o[o["date"] == day]
    sustained_today = _sustained(today, th)
    momentary = today[today["duration_min"].notna() & (today["duration_min"] < th)]
    still_out = today[today["restore"].isna()]

    prev7 = o[(o["date"] >= day - timedelta(days=7)) & (o["date"] < day)]
    avg_7d = len(prev7) / 7

    saidi_day, saifi_day = _saidi_saifi(sustained_today, total)
    ens = float((sustained_today["load_mw"] * sustained_today["duration_min"] / 60).sum())
    avg_restore = float(sustained_today["duration_min"].mean()) if not sustained_today.empty else None

    month_start = day.replace(day=1)
    mtd = _sustained(o[(o["date"] >= month_start) & (o["date"] <= day)], th)
    saidi_mtd, saifi_mtd = _saidi_saifi(mtd, total)
    frac = day.day / calendar.monthrange(day.year, day.month)[1]

    units = sorted(log.feeders["unit"].unique())
    by_unit = (
        today.groupby("unit").size().reindex(units, fill_value=0).rename("outages").reset_index()
        .sort_values(["outages", "unit"], ascending=[False, True])
    )

    by_cat = {c: int((today["cause_category"] == c).sum()) for c in ("external", "internal", "unknown")}

    w30 = o[(o["date"] > day - timedelta(days=30)) & (o["date"] <= day)]
    top_causes = (
        w30[w30["cause"] != ""].groupby("cause").size().sort_values(ascending=False).head(5)
        .rename("outages").reset_index()
    )

    win = o[(o["date"] > day - timedelta(days=cfg.repeat_window_days)) & (o["date"] <= day)]
    rep = win.groupby(["feeder", "unit"]).agg(outages=("feeder", "size"), last=("date", "max")).reset_index()
    rep = rep[rep["outages"] >= cfg.repeat_min_outages].sort_values(["outages", "last"], ascending=[False, False])

    events = today.sort_values("start")[
        ["start", "restore", "duration_min", "feeder", "unit", "cause_category", "cause", "relay", "customers_affected"]
    ].reset_index(drop=True)

    issues_for_day = [i for i in log.issues]
    return DailyReport(
        day=day,
        area_name=cfg.area_name,
        total_customers=total,
        outages=len(today),
        sustained=len(sustained_today),
        momentary=len(momentary),
        still_out=len(still_out),
        avg_7d=avg_7d,
        saidi_day=saidi_day,
        saifi_day=saifi_day,
        ens_mwh=ens,
        avg_restore_min=avg_restore,
        saidi_mtd=saidi_mtd,
        saifi_mtd=saifi_mtd,
        saidi_target_mtd=cfg.saidi_target_month * frac,
        saifi_target_mtd=cfg.saifi_target_month * frac,
        saidi_target_month=cfg.saidi_target_month,
        saifi_target_month=cfg.saifi_target_month,
        by_unit=by_unit,
        by_category=by_cat,
        top_causes_30d=top_causes,
        repeat_feeders=rep.reset_index(drop=True),
        events=events,
        data_issues=issues_for_day,
    )
