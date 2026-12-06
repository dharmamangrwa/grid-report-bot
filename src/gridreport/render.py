"""Render the daily report as a phone-friendly infographic (1080 x 1350 PNG)."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

from .metrics import DailyReport  # noqa: E402

NAVY = "#0f2a63"
INK = "#0b1220"
INK2 = "#52586b"
MUTED = "#8891a3"
PAGE = "#eef4fb"
TRACK = "#e6ebf3"
S1, S2, S3, S4, S5 = "#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#7c3aed"
GOOD, WARN, BAD = "#0ca30c", "#fab219", "#d03b3b"
CAT_COLOR = {"external": S2, "internal": S1, "unknown": "#9aa3b5"}

W, H = 1080, 1350
plt.rcParams["font.family"] = "DejaVu Sans"


class Canvas:
    """Tiny helper: draw in pixel coordinates with (0, 0) at the top-left."""

    def __init__(self):
        self.fig = plt.figure(figsize=(W / 100, H / 100), dpi=100)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H, 0)
        self.ax.axis("off")
        self.fig.patch.set_facecolor(PAGE)

    def box(self, x, y, w, h, color="#fff", r=18, ec="none", z=1):
        self.ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={r}",
                                         fc=color, ec=ec, lw=0, zorder=z))

    def rect(self, x, y, w, h, color, z=2):
        self.ax.add_patch(plt.Rectangle((x, y), w, h, fc=color, ec="none", zorder=z))

    def text(self, x, y, s, size=14, color=INK, weight="normal", ha="left", va="center", z=5, **kw):
        self.ax.text(x, y, s, fontsize=size * 0.72, color=color, fontweight=weight, ha=ha, va=va, zorder=z, **kw)

    def panel(self, x, y, w, h, title, color=NAVY, sub=None):
        self.box(x, y, w, h, "#ffffff", r=18)
        self.box(x, y, w, 44, color, r=18, z=2)
        self.rect(x, y + 24, w, 20, color, z=2)
        self.text(x + 18, y + 22, title, 15, "#ffffff", "bold")
        if sub:
            self.text(x + w - 18, y + 22, sub, 12.5, "#ffffff", ha="right", alpha=0.9)
        return y + 44

    def save(self, path):
        self.fig.savefig(path, dpi=100, facecolor=PAGE)
        plt.close(self.fig)


def _fmt_min(m: float | None) -> str:
    if m is None:
        return "-"
    if m >= 90:
        return f"{m / 60:.1f} h"
    return f"{m:.0f} min"


def render_daily(r: DailyReport, path: str | Path, organisation: str = "Grid Ops") -> Path:
    c = Canvas()
    # header band
    c.rect(0, 0, W, 132, NAVY, z=1)
    c.box(40, 30, 72, 72, S1, r=16, z=2)
    c.text(76, 66, "⚡", 34, "#ffd43b", "bold", ha="center")
    c.text(132, 50, "DAILY OUTAGE REPORT", 30, "#ffffff", "bold")
    c.text(132, 90, f"{organisation} · {r.area_name}", 17, "#c7d2f0")
    day = r.day.strftime("%a %d %b %Y")
    c.box(W - 300, 46, 260, 44, "#ffffff", r=22, z=2)
    c.text(W - 170, 68, day, 17, NAVY, "bold", ha="center")

    # KPI tiles
    y = 156
    tiles = [
        ("OUTAGES TODAY", f"{r.outages}", f"7-day avg {r.avg_7d:.1f}", NAVY, True, "⚡"),
        ("SAIDI TODAY", f"{r.saidi_day:.2f}", "min / customer", S1, False, "◷"),
        ("ENERGY NOT SERVED", f"{r.ens_mwh:.1f}", "MWh", S2, False, "▼"),
        ("AVG. RESTORATION", _fmt_min(r.avg_restore_min), f"{r.sustained} sustained · {r.momentary} momentary", S3, False, "↻"),
    ]
    tw, gap = 238, 16
    for i, (lbl, val, sub, col, navy, glyph) in enumerate(tiles):
        x = 40 + i * (tw + gap)
        c.box(x, y, tw, 138, NAVY if navy else "#ffffff")
        c.ax.add_patch(plt.Circle((x + 36, y + 40), 20, color="#ffffff33" if navy else col, zorder=3))
        c.text(x + 36, y + 41, glyph, 17, "#ffd43b" if navy else "#ffffff", "bold", ha="center")
        c.text(x + 66, y + 40, lbl, 12.5, "#c7d2f0" if navy else INK2, "bold")
        c.text(x + 20, y + 88, val, 34, "#ffffff" if navy else INK, "bold")
        c.text(x + 20, y + 120, sub, 12.5, "#c7d2f0" if navy else MUTED)
        if navy and r.delta_vs_7d is not None:
            d = r.delta_vs_7d
            col_d = BAD if d > 0 else GOOD
            c.box(x + tw - 96, y + 72, 80, 32, col_d, r=16, z=3)
            c.text(x + tw - 56, y + 88, f"{'▲' if d > 0 else '▼'} {abs(d):.0f}%", 13, "#ffffff", "bold", ha="center")

    # Month-to-date vs target
    y = 318
    top = c.panel(40, y, W - 80, 176, "MONTH-TO-DATE RELIABILITY", NAVY, sub=f"target pro-rated to day {r.day.day}")
    rows = [
        ("SAIDI", r.saidi_mtd, r.saidi_target_mtd, r.saidi_target_month, "min"),
        ("SAIFI", r.saifi_mtd, r.saifi_target_mtd, r.saifi_target_month, ""),
    ]
    for i, (name, val, tgt, month, unit) in enumerate(rows):
        yy = top + 36 + i * 58
        ok = val <= tgt
        col = GOOD if ok else (WARN if val <= tgt * 1.2 else BAD)
        c.text(64, yy, name, 17, INK, "bold")
        fmt = (lambda v: f"{v:.1f}") if name == "SAIDI" else (lambda v: f"{v:.2f}")
        c.text(170, yy, f"{fmt(val)} {unit}".strip(), 17, INK, "bold")
        bx, bw = 330, 520
        scale = max(month, val) * 1.05
        c.box(bx, yy - 9, bw, 18, TRACK, r=9, z=2)
        c.box(bx, yy - 9, max(18, bw * min(val, scale) / scale), 18, col, r=9, z=3)
        tx = bx + bw * tgt / scale
        c.ax.plot([tx, tx], [yy - 16, yy + 16], color=INK, lw=2, zorder=4)
        c.text(tx, yy + 26, f"target {fmt(tgt)}", 11.5, INK2, ha="center")
        c.text(W - 64, yy, "ON TRACK" if ok else "ABOVE TARGET", 13, col, "bold", ha="right")

    # Outages by unit + cause category
    y = 514
    ph = 250
    pw = (W - 80 - 16) / 2
    top = c.panel(40, y, pw, ph, "OUTAGES BY UNIT", S1, sub="today")
    bu = r.by_unit
    mx = max(1, int(bu["outages"].max()) if not bu.empty else 1)
    for i, row in enumerate(bu.head(6).itertuples()):
        yy = top + 28 + i * 31
        c.text(60, yy, f"{i + 1}", 12.5, MUTED, "bold")
        c.text(84, yy, row.unit, 14, INK, "bold")
        c.text(40 + pw - 22, yy, f"{row.outages}", 14, INK2, "bold", ha="right")
        c.box(84, yy + 9, pw - 130, 7, TRACK, r=3, z=2)
        if row.outages:
            c.box(84, yy + 9, (pw - 130) * row.outages / mx, 7, S1, r=3, z=3)

    x2 = 40 + pw + 16
    top = c.panel(x2, y, pw, ph, "CAUSE CATEGORY", S2, sub="today")
    total = sum(r.by_category.values())
    c.text(x2 + 22, top + 44, f"{total}", 36, INK, "bold")
    c.text(x2 + 22 + 26 * len(str(total)) + 6, top + 50, "outages", 14, INK2)
    bx, bw = x2 + 22, pw - 44
    c.box(bx, top + 84, bw, 20, TRACK, r=10, z=2)
    acc = 0
    for cat in ("external", "internal", "unknown"):
        n = r.by_category[cat]
        if total and n:
            c.rect(bx + bw * acc / total, top + 84, bw * n / total, 20, CAT_COLOR[cat], z=3)
            acc += n
    for i, cat in enumerate(("external", "internal", "unknown")):
        yy = top + 132 + i * 25
        n = r.by_category[cat]
        c.rect(bx, yy - 7, 14, 14, CAT_COLOR[cat], z=3)
        c.text(bx + 24, yy, cat.capitalize(), 14, INK)
        pct = f"{n / total * 100:.0f}%" if total else "-"
        c.text(bx + bw - 60, yy, f"{n}", 14, INK, "bold", ha="right")
        c.text(bx + bw, yy, pct, 13, MUTED, ha="right")

    # Events table
    y = 782
    top = c.panel(40, y, W - 80, 330, "TODAY'S OUTAGES", NAVY, sub=f"{r.outages} events")
    cols = [(60, "TIME"), (160, "FEEDER"), (270, "UNIT"), (430, "DURATION"), (560, "CUSTOMERS"), (700, "CAUSE")]
    for x, h in cols:
        c.text(x, top + 24, h, 11.5, INK2, "bold")
    c.ax.plot([56, W - 56], [top + 40, top + 40], color=TRACK, lw=1.5, zorder=3)
    ev = r.events
    shown = ev.head(8)
    for i, e in enumerate(shown.itertuples()):
        yy = top + 62 + i * 30
        restore = "still out" if e.restore is None or str(e.restore) == "NaT" else None
        dur = "still out" if restore else (_fmt_min(e.duration_min) if e.duration_min >= 5 else f"{e.duration_min:.0f} min ⟲")
        c.text(60, yy, e.start.strftime("%H:%M"), 13.5, INK)
        c.text(160, yy, e.feeder, 13.5, INK, "bold")
        c.text(270, yy, e.unit, 13.5, INK2)
        c.text(430, yy, dur, 13.5, BAD if restore else INK)
        c.text(560, yy, f"{e.customers_affected:,}", 13.5, INK)
        c.rect(700, yy - 6, 12, 12, CAT_COLOR.get(e.cause_category, MUTED), z=3)
        cause = e.cause if len(e.cause) <= 26 else e.cause[:25] + "…"
        c.text(720, yy, cause, 13.5, INK)
    if ev.empty:
        c.text(W / 2, top + 140, "No outages recorded today ✓", 18, MUTED, ha="center")
    elif len(ev) > len(shown):
        c.text(60, top + 62 + len(shown) * 30, f"+ {len(ev) - len(shown)} more in the attached log", 12.5, MUTED)
    c.text(W - 60, y + 330 - 20, "⟲ momentary (< 5 min), excluded from SAIDI/SAIFI", 11.5, MUTED, ha="right")

    # Repeat feeders
    y = 1132
    top = c.panel(40, y, W - 80, 136, "REPEAT FEEDERS · LAST 30 DAYS", S5, sub="patrol & vegetation priority")
    x = 60
    rep = r.repeat_feeders.head(6)
    if rep.empty:
        c.text(60, top + 46, "No feeder above the repeat threshold.", 14, MUTED)
    for row in rep.itertuples():
        label = f"{row.feeder}  ×{row.outages}"
        w = 18 + len(label) * 11.5
        if x + w > W - 60:
            break
        c.box(x, top + 26, w, 40, "#f1ecfe", r=20, z=2)
        c.text(x + w / 2, top + 46, label, 14, S5, "bold", ha="center")
        x += w + 12

    # footer
    c.rect(0, H - 62, W, 62, NAVY, z=1)
    issues = len(r.data_issues)
    qa = "data check: OK" if issues == 0 else f"data check: {issues} row(s) need attention"
    c.text(40, H - 31, f"Generated automatically by grid-report-bot · {qa}", 13, "#c7d2f0")
    c.text(W - 40, H - 31, f"{r.total_customers:,} customers served", 13, "#ffffff", "bold", ha="right")

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    c.save(path)
    return path
