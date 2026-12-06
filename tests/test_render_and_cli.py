from gridreport.cli import main


def test_cli_dry_run_creates_outputs(simple_book, tmp_path, capsys):
    out = tmp_path / "out"
    rc = main(["report", "-i", str(simple_book), "-d", "2026-03-10", "-o", str(out), "--send", "telegram", "--dry-run"])
    assert rc == 0
    assert (out / "report-2026-03-10.png").stat().st_size > 50_000
    assert "dry run" in capsys.readouterr().out
    wa = (out / "report-2026-03-10.whatsapp.txt").read_text()
    assert "*Outages:* 3" in wa
    tg = (out / "report-2026-03-10.telegram.html").read_text()
    assert len(tg) <= 1024 and "<b>" in tg


def test_check_exit_code(simple_book):
    assert main(["check", "-i", str(simple_book)]) == 0
