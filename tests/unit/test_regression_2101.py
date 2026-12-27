"""Regression test for issue 2101: plain directories are not Python packages."""

from pathlib import Path

from isort import place, sections
from isort.settings import Config


def test_directory_without_init_is_not_treated_as_first_party(tmp_path: Path) -> None:
    source_dir = tmp_path / "a"
    source_dir.mkdir()
    (source_dir / "example.py").write_text("import b\nimport c\n", encoding="utf-8")
    (tmp_path / "b").mkdir()

    config = Config(src_paths=[tmp_path])

    assert place.module("b", config) == sections.THIRDPARTY
