"""End-to-end check of the installed `gridreport` CLI, the way a user runs it.

Runs the built entry point (not the source) from a scratch folder outside the
repo, with all network traffic pointed at a dead proxy and every messaging
token removed, so nothing can be sent. Exit code 0 = every check passed.

    .venv/bin/python .claude/skills/verify/verify.py            # Linux/macOS
    .venv\\Scripts\\python .claude\\skills\\verify\\verify.py   # Windows
    ... verify.py --keep DIR   # keep the generated report files in DIR
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BIN = Path(sys.executable).parent / ("gridreport.exe" if os.name == "nt" else "gridreport")
RESULTS: list[bool] = []

ENV = {k: v for k, v in os.environ.items()
       if not k.startswith(("TELEGRAM_", "WHATSAPP_")) and k.lower() not in ("http_proxy", "https_proxy", "no_proxy")}
ENV.update(HTTP_PROXY="http://127.0.0.1:9", HTTPS_PROXY="http://127.0.0.1:9", MPLBACKEND="Agg")


def run(*args: str, cwd: Path, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(BIN), *args], cwd=cwd, env=ENV, input=stdin,
                          capture_output=True, text=True, timeout=300)


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{': ' + detail if detail else ''}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", type=Path)
    a = ap.parse_args()
    if not BIN.exists():
        print(f"gridreport is not installed next to {sys.executable}; run: pip install -e .")
        return 2
    work = Path(tempfile.mkdtemp(prefix="gridreport-verify-"))
    cfg = str(ROOT / "config.example.yaml")
    errors_book = str(ROOT / "sample" / "outage_log_with_errors.xlsx")
    try:
        # 1. unit tests
        p = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, env=ENV, capture_output=True, text=True)
        check("unit tests", p.returncode == 0, (p.stdout.strip().splitlines() or ["?"])[-1])

        # 2. the job a user came to do: Excel log -> report, from another folder
        p = run("report", "-i", errors_book, "-c", cfg, "-d", "2026-11-24", "-o", "out",
                "--send", "telegram,whatsapp", "--dry-run", cwd=work)
        out = work / "out"
        wa = (out / "report-2026-11-24.whatsapp.txt")
        check("report dry run (network blocked)", p.returncode == 0 and "dry run: would send" in p.stdout,
              p.stderr.strip()[-120:])
        golden = ["*Outages:* 6", "4 sustained, 2 momentary", "SAIDI today:* 13.50 min", "ENS 7.3 MWh",
                  "SAIDI 60.6 / 48.0 min", "GV-01 ×9, NC-02 ×7, GV-02 ×6, CO-02 ×5", "3 row(s) in the log need attention"]
        text = wa.read_text(encoding="utf-8") if wa.exists() else ""
        missing = [g for g in golden if g not in text]
        check("report numbers match the reviewed demo", not missing, f"missing {missing}" if missing else "")
        check("WhatsApp text fits one message", 0 < len(text) < 1000, f"{len(text)} chars")
        tg = out / "report-2026-11-24.telegram.html"
        check("Telegram caption under 1024 chars", tg.exists() and len(tg.read_text(encoding='utf-8')) <= 1024)
        png = out / "report-2026-11-24.png"
        size = None
        if png.exists():
            from PIL import Image
            size = Image.open(png).size
        check("infographic is 1080x1350", size == (1080, 1350), str(size))

        # 3. same input twice -> same output
        run("report", "-i", errors_book, "-c", cfg, "-d", "2026-11-24", "-o", "out2", cwd=work)
        again = work / "out2" / "report-2026-11-24.whatsapp.txt"
        check("deterministic output", again.exists() and again.read_text(encoding="utf-8") == text)

        # 4. data check points at the bad cells
        p = run("check", "-i", errors_book, cwd=work)
        check("check flags bad rows (exit 1)",
              p.returncode == 1 and all(c in p.stdout for c in ("Outages!B190", "Outages!D193", "Outages!C196")))

        # 5. break it: wrong flag, missing file, not Excel, bad date, empty log
        p = run("report", "--bogus", cwd=work)
        check("wrong flag -> usage, exit 2", p.returncode == 2 and "usage:" in p.stderr)
        p = run("check", "-i", "nope.xlsx", cwd=work)
        check("missing file -> one-line error, exit 2",
              p.returncode == 2 and "Traceback" not in p.stderr and "file not found" in p.stderr, p.stderr.strip()[:100])
        (work / "bad.xlsx").write_text("not a workbook")
        p = run("report", "-i", "bad.xlsx", "-o", "o3", cwd=work)
        check("not an Excel file -> one-line error, exit 2", p.returncode == 2 and "Traceback" not in p.stderr,
              p.stderr.strip()[:100])
        p = run("report", "-i", errors_book, "-d", "24/11/2026", "-o", "o4", cwd=work)
        check("bad --date -> one-line error, exit 2", p.returncode == 2 and "Traceback" not in p.stderr)
        run("template", "-o", "empty.xlsx", cwd=work)
        p = run("report", "-i", "empty.xlsx", "-c", cfg, "-d", "2026-03-01", "-o", "o5", cwd=work)
        check("template log (quiet day) does not crash", p.returncode == 0 and "0 outages" in p.stdout,
              p.stderr.strip()[-100:])

        # 6. a year of data stays fast
        run("sample", "-o", "big.xlsx", "--days", "365", cwd=work)
        t = time.time()
        p = run("report", "-i", "big.xlsx", "-c", cfg, "-o", "o6", cwd=work)
        dt = time.time() - t
        check("365 days of data in < 30 s", p.returncode == 0 and dt < 30, f"{dt:.1f} s")

        # 7. piping into another tool stays clean
        p = subprocess.run(f'"{BIN}" check -i "{errors_book}" | head -1', shell=True, cwd=work, env=ENV,
                           capture_output=True, text=True)
        check("pipe to head is clean", "Traceback" not in p.stderr and "feeders" in p.stdout)

        if a.keep:
            shutil.copytree(out, a.keep, dirs_exist_ok=True)
            print(f"report files kept in {a.keep}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f"\nVERIFY: {sum(RESULTS)}/{len(RESULTS)} passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
