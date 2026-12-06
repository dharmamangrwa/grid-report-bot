"""Short text summaries that go with the infographic."""
from __future__ import annotations

import html

from .metrics import DailyReport


def _arrow(d: float | None) -> str:
    if d is None:
        return ""
    return f" ({'▲' if d > 0 else '▼'} {abs(d):.0f}% vs 7-day avg)"


def _lines(r: DailyReport) -> list[tuple[str, str]]:
    status_saidi = "on track" if r.saidi_mtd <= r.saidi_target_mtd else "above target"
    status_saifi = "on track" if r.saifi_mtd <= r.saifi_target_mtd else "above target"
    top_unit = r.by_unit.iloc[0] if not r.by_unit.empty and r.by_unit.iloc[0]["outages"] > 0 else None
    out = [
        ("Outages", f"{r.outages}{_arrow(r.delta_vs_7d)} · {r.sustained} sustained, {r.momentary} momentary"),
        ("SAIDI today", f"{r.saidi_day:.2f} min · ENS {r.ens_mwh:.1f} MWh"),
        ("Month to date", f"SAIDI {r.saidi_mtd:.1f} / {r.saidi_target_mtd:.1f} min ({status_saidi}), "
                          f"SAIFI {r.saifi_mtd:.2f} / {r.saifi_target_mtd:.2f} ({status_saifi})"),
    ]
    if top_unit is not None:
        out.append(("Most affected", f"{top_unit['unit']} ({int(top_unit['outages'])})"))
    if r.still_out:
        out.append(("Still out", f"{r.still_out} feeder(s) not yet restored"))
    if not r.repeat_feeders.empty:
        rf = ", ".join(f"{f} ×{n}" for f, n in r.repeat_feeders[["feeder", "outages"]].head(4).itertuples(index=False))
        out.append(("Repeat feeders (30 d)", rf))
    if r.data_issues:
        out.append(("Data check", f"{len(r.data_issues)} row(s) in the log need attention"))
    return out


def telegram_caption(r: DailyReport) -> str:
    """HTML caption for Telegram sendPhoto (max 1024 chars)."""
    head = f"<b>⚡ Daily outage report · {html.escape(r.area_name)}</b>\n{r.day:%A, %d %B %Y}\n"
    body = "\n".join(f"• <b>{html.escape(k)}:</b> {html.escape(v)}" for k, v in _lines(r))
    text = f"{head}\n{body}"
    return text if len(text) <= 1024 else text[:1020] + "…"


def whatsapp_text(r: DailyReport) -> str:
    """Plain text with WhatsApp formatting (*bold*)."""
    head = f"*⚡ Daily outage report · {r.area_name}*\n{r.day:%A, %d %B %Y}\n"
    body = "\n".join(f"• *{k}:* {v}" for k, v in _lines(r))
    return f"{head}\n{body}"


def issues_text(r: DailyReport, limit: int = 15) -> str:
    if not r.data_issues:
        return "Data check: no problems found."
    rows = [f"- {i}" for i in r.data_issues[:limit]]
    more = len(r.data_issues) - limit
    if more > 0:
        rows.append(f"- … and {more} more")
    return "Data check: please fix these rows in the log\n" + "\n".join(rows)
