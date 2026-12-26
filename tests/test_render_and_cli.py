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


def test_missing_file_is_a_clean_error(tmp_path, capsys):
    rc = main(["check", "-i", str(tmp_path / "nope.xlsx")])
    err = capsys.readouterr().err
    assert rc == 2
    assert "file not found" in err and "nope.xlsx" in err


def test_not_an_excel_file_is_a_clean_error(tmp_path, capsys):
    bad = tmp_path / "bad.xlsx"
    bad.write_text("garbage")
    rc = main(["report", "-i", str(bad), "-o", str(tmp_path / "out")])
    assert rc == 2
    assert capsys.readouterr().err.startswith("gridreport: error:")


def test_bad_date_is_a_clean_error(simple_book, tmp_path, capsys):
    rc = main(["report", "-i", str(simple_book), "-d", "10/03/2026", "-o", str(tmp_path / "out")])
    assert rc == 2
    assert "does not match format" in capsys.readouterr().err
