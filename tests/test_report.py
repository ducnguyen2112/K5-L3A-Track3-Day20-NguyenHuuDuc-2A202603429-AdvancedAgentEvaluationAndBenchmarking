"""Reporting regressions for Windows encoding and preservation of authored notes."""
from pathlib import Path

from lab20 import pipeline, report


def test_report_reads_utf8_on_windows_default_encoding(monkeypatch):
    original_read = Path.read_text

    def windows_read(path, *args, **kwargs):
        if not args and "encoding" not in kwargs:
            kwargs["encoding"] = "cp1252"
        return original_read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", windows_read)
    text = report.render_report()
    assert "Δ_Harness = +24.00 pp" in text
    assert "Î”" not in text


def test_report_regeneration_keeps_vietnamese_team_notes(tmp_path, monkeypatch):
    skeleton = "# Report\n\n> TEAM NOTE: explain\n\n## Next\n"
    authored = skeleton.replace("\n\n## Next", "\n\nĐã đối chiếu trajectory: hoàn tiền sai phương thức.\n\n## Next")
    output = tmp_path / "report_individual.md"
    output.write_text(authored, encoding="utf-8")
    before = output.read_bytes()
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    monkeypatch.setattr(pipeline, "check_integrity", lambda: [])
    monkeypatch.setattr(report, "render_report", lambda: skeleton)
    generated = pipeline.step_report()
    assert output.read_bytes() == before
    assert generated.name == "report_individual.generated.md"
    assert generated.read_text(encoding="utf-8") == skeleton
