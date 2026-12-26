"""Command line entry point: ``gridreport``."""
from __future__ import annotations

import argparse
import html
import os
import sys
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

from .config import Config
from .ingest import CAUSE_CATEGORIES, FEEDER_COLUMNS, OUTAGE_COLUMNS, load_workbook
from .metrics import build_daily_report
from .render import render_daily
from .text import issues_text, telegram_caption, whatsapp_text


def _parse_day(s: str | None) -> date:
    if not s or s == "yesterday":
        return date.today() - timedelta(days=1)
    if s == "today":
        return date.today()
    return datetime.strptime(s, "%Y-%m-%d").date()


def _preview_html(png: Path, tg: str, wa: str) -> str:
    wa_html = html.escape(wa).replace("\n", "<br>")
    import re

    wa_html = re.sub(r"\*(.+?)\*", r"<b>\1</b>", wa_html)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Report preview</title>
<style>body{{margin:0;background:#e5ddd5;font:15px/1.45 system-ui,sans-serif;color:#111}}
main{{max-width:520px;margin:0 auto;padding:16px}}h1{{font-size:14px;color:#555;font-weight:600;text-align:center}}
.msg{{background:#fff;border-radius:10px;padding:6px;box-shadow:0 1px 1px rgba(0,0,0,.15);margin:10px 0}}
.msg img{{width:100%;border-radius:8px;display:block}}.cap{{padding:8px 6px 4px}}
.tag{{font-size:12px;color:#777;text-align:center;margin-top:18px}}</style></head><body><main>
<h1>Preview: how the report looks in the chat (dry run, nothing was sent)</h1>
<div class="msg"><img src="{png.name}" alt="Daily outage report"><div class="cap">{wa_html}</div></div>
<div class="tag">Telegram caption (HTML)</div><div class="msg"><div class="cap">{tg.replace(chr(10), "<br>")}</div></div>
</main></body></html>"""


def cmd_report(a: argparse.Namespace) -> int:
    load_dotenv()
    cfg = Config.load(a.config)
    log = load_workbook(a.input)
    day = _parse_day(a.date)
    r = build_daily_report(log, day, cfg)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    png = render_daily(r, out / f"report-{day}.png", cfg.organisation)
    tg, wa = telegram_caption(r), whatsapp_text(r)
    (out / f"report-{day}.whatsapp.txt").write_text(wa)
    (out / f"report-{day}.telegram.html").write_text(tg)
    (out / f"report-{day}.issues.txt").write_text(issues_text(r))
    (out / "preview.html").write_text(_preview_html(png, tg, wa))
    print(f"Report for {day}: {r.outages} outages, SAIDI {r.saidi_day:.2f} min, ENS {r.ens_mwh:.1f} MWh")
    print(f"  image   {png}")
    print(f"  preview {out / 'preview.html'}")
    if r.data_issues:
        print(f"  {len(r.data_issues)} data issue(s): see {out / f'report-{day}.issues.txt'}")

    channels = [c.strip() for c in (a.send or "").split(",") if c.strip()]
    if not channels:
        return 0
    if a.dry_run:
        print(f"  dry run: would send to {', '.join(channels)}")
        return 0
    failed = False
    for ch in channels:
        try:
            if ch == "telegram":
                from .channels import telegram

                telegram.send_photo(os.getenv("TELEGRAM_BOT_TOKEN", ""), os.getenv("TELEGRAM_CHAT_ID", ""), png, tg)
                print("  sent to Telegram")
            elif ch == "whatsapp":
                from .channels import whatsapp

                token, pnid = os.getenv("WHATSAPP_TOKEN", ""), os.getenv("WHATSAPP_PHONE_NUMBER_ID", "")
                recipients = [x.strip() for x in os.getenv("WHATSAPP_RECIPIENTS", "").split(",") if x.strip()]
                if not (token and pnid and recipients):
                    raise RuntimeError("WHATSAPP_TOKEN, WHATSAPP_PHONE_NUMBER_ID and WHATSAPP_RECIPIENTS must be set")
                media = whatsapp.upload_media(token, pnid, png)
                template = os.getenv("WHATSAPP_TEMPLATE_NAME", "")
                for to in recipients:
                    if template:
                        whatsapp.send_template_image(token, pnid, to, media, template,
                                                     os.getenv("WHATSAPP_TEMPLATE_LANG", "en"),
                                                     [r.area_name, f"{r.day:%d %b %Y}", str(r.outages)])
                    else:
                        whatsapp.send_image(token, pnid, to, media, wa)
                print(f"  sent to WhatsApp ({len(recipients)} recipient(s))")
            else:
                print(f"  unknown channel '{ch}'", file=sys.stderr)
                failed = True
        except Exception as e:  # keep going with the other channels
            print(f"  {ch}: FAILED - {e}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


def cmd_check(a: argparse.Namespace) -> int:
    log = load_workbook(a.input)
    print(f"{len(log.feeders)} feeders, {len(log.outages)} valid outage rows")
    for i in log.issues:
        print(f"  {i}")
    print("OK" if not log.issues else f"{len(log.issues)} issue(s)")
    return 1 if log.issues else 0


def cmd_template(a: argparse.Namespace) -> int:
    from openpyxl import Workbook
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    ws = wb.active
    ws.title = "Outages"
    ws.append(OUTAGE_COLUMNS)
    ws.append([date.today().isoformat(), "NC-01", "14:05", "15:20", "external", "Vegetation contact",
               "OC instantaneous", 2.4, None, "Example row - delete me"])
    dv = DataValidation(type="list", formula1='"' + ",".join(sorted(CAUSE_CATEGORIES)) + '"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("E2:E5000")
    fs = wb.create_sheet("Feeders")
    fs.append(FEEDER_COLUMNS)
    fs.append(["NC-01", "North City", "Substation Alpha", 5200])
    for sh in (ws, fs):
        sh.freeze_panes = "A2"
        for col in sh.columns:
            sh.column_dimensions[col[0].column_letter].width = 20
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(out)
    return 0


def cmd_sample(a: argparse.Namespace) -> int:
    from .sample import make

    print(make(Path(a.out), days=a.days))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="gridreport", description="Daily outage report from an Excel log.")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("report", help="build the daily report (and optionally send it)")
    r.add_argument("--input", "-i", required=True, help="outage log workbook (.xlsx)")
    r.add_argument("--date", "-d", default="yesterday", help="YYYY-MM-DD, 'today' or 'yesterday' (default)")
    r.add_argument("--config", "-c", default=None, help="config YAML (targets, area name)")
    r.add_argument("--out", "-o", default="out", help="output folder")
    r.add_argument("--send", default="", help="comma-separated channels: telegram,whatsapp")
    r.add_argument("--dry-run", action="store_true", help="build everything but do not send")
    r.set_defaults(func=cmd_report)

    c = sub.add_parser("check", help="validate the workbook and list problem rows")
    c.add_argument("--input", "-i", required=True)
    c.set_defaults(func=cmd_check)

    t = sub.add_parser("template", help="write an empty log template with dropdowns")
    t.add_argument("--out", "-o", default="outage_log_template.xlsx")
    t.set_defaults(func=cmd_template)

    s = sub.add_parser("sample", help="generate a synthetic sample workbook")
    s.add_argument("--out", "-o", default="sample/outage_log_sample.xlsx")
    s.add_argument("--days", type=int, default=120)
    s.set_defaults(func=cmd_sample)

    a = p.parse_args(argv)
    try:
        return a.func(a)
    except FileNotFoundError as e:
        print(f"gridreport: error: file not found: {e.filename}", file=sys.stderr)
    except (ValueError, KeyError, zipfile.BadZipFile) as e:
        # unreadable workbook, missing sheet/column, bad --date, ...
        print(f"gridreport: error: {e}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
