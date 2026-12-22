"""Tests the isort API module"""

import os
import sys
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from isort import ImportKey, api, main
from isort.settings import Config

imperfect_content = "import b\nimport a\n"
fixed_content = "import a\nimport b\n"
fixed_diff = "+import a\n import b\n-import a\n"


@pytest.fixture
def imperfect(tmp_path: Path) -> Path:
    imperfect_file = tmp_path / "test_needs_changes.py"
    imperfect_file.write_text(imperfect_content, "utf8")
    return imperfect_file


def test_sort_file_with_bad_syntax(tmp_path: Path) -> None:
    tmp_file = tmp_path / "test_bad_syntax.py"
    tmp_file.write_text("""print('mismatching quotes")""", "utf8")
    with pytest.warns(UserWarning):
        api.sort_file(tmp_file, atomic=True)
    with pytest.warns(UserWarning):
        api.sort_file(tmp_file, atomic=True, write_to_stdout=True)


def test_sort_file(imperfect: Path) -> None:
    assert api.sort_file(imperfect)
    assert imperfect.read_text() == fixed_content


def test_sort_file_in_place(imperfect: Path) -> None:
    assert api.sort_file(imperfect, overwrite_in_place=True)
    assert imperfect.read_text() == fixed_content


@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
def test_sort_file_in_place_keeps_line_endings(tmp_path: Path, line_ending: str) -> None:
    tmp_file = tmp_path / "test_needs_changes.py"
    tmp_file.write_bytes(imperfect_content.replace("\n", line_ending).encode())
    assert api.sort_file(tmp_file, overwrite_in_place=True)
    assert tmp_file.read_bytes() == fixed_content.replace("\n", line_ending).encode()


@pytest.mark.parametrize(
    ("header", "encoding"), [("# coding: latin-1\n", "latin-1"), ("\ufeff", "utf-8")]
)
def test_sort_file_in_place_keeps_encoding(tmp_path: Path, header: str, encoding: str) -> None:
    tmp_file = tmp_path / "test_needs_changes.py"
    tmp_file.write_bytes(f'{header}{imperfect_content}\ns = "ã"\n'.encode(encoding))
    assert api.sort_file(tmp_file, overwrite_in_place=True)
    assert tmp_file.read_bytes() == f'{header}{fixed_content}\ns = "ã"\n'.encode(encoding)


def test_sort_file_in_place_keeps_file_on_encoding_error(tmp_path: Path) -> None:
    tmp_file = tmp_path / "test_needs_changes.py"
    content = b"# coding: ascii\n" + imperfect_content.encode()
    tmp_file.write_bytes(content)
    with pytest.raises(UnicodeEncodeError):
        api.sort_file(
            tmp_file, overwrite_in_place=True, import_heading_thirdparty="Bibliothèques tierces"
        )
    assert tmp_file.read_bytes() == content


def test_sort_file_to_stdout(capsys: pytest.CaptureFixture[str], imperfect: Path) -> None:
    assert api.sort_file(imperfect, write_to_stdout=True)
    out, _ = capsys.readouterr()
    assert out == fixed_content.replace("\n", os.linesep)


def test_other_ask_to_apply(imperfect: Path) -> None:
    # First show diff, but ensure change won't get written by asking to apply
    # and ensuring answer is no.
    with patch("builtins.input", MagicMock(return_value="n")):
        assert not api.sort_file(imperfect, ask_to_apply=True)
        assert imperfect.read_text() == imperfect_content

    # Then run again, but apply the change (answer is yes)
    with patch("builtins.input", MagicMock(return_value="y")):
        assert api.sort_file(imperfect, ask_to_apply=True)
        assert imperfect.read_text() == fixed_content


def test_check_file_no_changes(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    perfect = tmp_path / "test_no_changes.py"
    perfect.write_text("import a\nimport b\n", "utf8")
    assert api.check_file(perfect, show_diff=True)
    out, _ = capsys.readouterr()
    assert not out


def test_check_file_with_changes(capsys: pytest.CaptureFixture[str], imperfect: Path) -> None:
    assert not api.check_file(imperfect, show_diff=True)
    out, _ = capsys.readouterr()
    assert fixed_diff.replace("\n", os.linesep) in out


def test_check_file_with_non_ascii_characters(tmp_path: Path) -> None:
    unsorted = tmp_path / "test_non_ascii.py"
    unsorted.write_text("import b\nimport a\n\nprint('✓')\n", "utf8")
    assert not api.check_file(unsorted)

    unsorted.write_text("import a\nimport b\n\nprint('✓')\n", "utf8")
    assert api.check_file(unsorted)


def _redirect_stdout(monkeypatch: pytest.MonkeyPatch) -> BytesIO:
    """Replaces stdout with what Windows uses when it is redirected to a file or pipe."""
    buffer = BytesIO()
    stdout = TextIOWrapper(buffer, encoding="cp1252", newline="\r\n")
    monkeypatch.setattr(sys, "stdout", stdout)
    return buffer


@pytest.mark.parametrize("check", [False, True])
@pytest.mark.parametrize(
    ("header", "encoding"), [("", "utf-8"), ("\ufeff", "utf-8"), ("# coding: koi8-r\n", "koi8-r")]
)
@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
def test_redirected_diff_keeps_file_encoding_and_line_endings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    check: bool,
    header: str,
    encoding: str,
    line_ending: str,
) -> None:
    unsorted = tmp_path / "test_non_ascii.py"
    content = f"{header}{imperfect_content}\nprint('жук')\n".replace("\n", line_ending)
    unsorted.write_bytes(content.encode(encoding))

    stdout = _redirect_stdout(monkeypatch)
    if check:
        with pytest.raises(SystemExit, match="1"):
            main.main([str(unsorted), "--check", "--diff"])
    else:
        main.main([str(unsorted), "--diff"])

    output = stdout.getvalue()
    expected = f"{fixed_diff} \n print('жук')\n".replace("\n", line_ending)
    assert output.startswith(b"--- ")
    assert output.endswith(expected.encode(encoding))
    assert "\ufeff".encode() not in output


def test_redirected_diff_with_path_the_file_encoding_cannot_represent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unsorted = tmp_path / "жук.py"
    unsorted.write_bytes(b"# coding: latin-1\nimport b\nimport a\n")
    stdout = _redirect_stdout(monkeypatch)
    assert not api.check_file(unsorted, show_diff=True)
    assert b"\\u0436\\u0443\\u043a.py:before" in stdout.getvalue()


def test_diff_to_terminal_uses_terminal_encoding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unsorted = tmp_path / "test_latin_1.py"
    unsorted.write_bytes("# coding: latin-1\nimport b\nimport a\ns = 'ã'\n".encode("latin-1"))
    buffer = BytesIO()
    terminal = TextIOWrapper(buffer, encoding="utf-8")
    monkeypatch.setattr(terminal, "isatty", lambda: True)
    monkeypatch.setattr(sys, "stdout", terminal)
    assert not api.check_file(unsorted, show_diff=True)
    terminal.flush()
    assert "s = 'ã'" in buffer.getvalue().decode()


@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
def test_sort_file_to_redirected_stdout_keeps_file_encoding_and_line_endings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, line_ending: str
) -> None:
    unsorted = tmp_path / "test_non_ascii.py"
    body = "\nprint('жук')\n"
    unsorted.write_bytes(f"{imperfect_content}{body}".replace("\n", line_ending).encode())
    stdout = _redirect_stdout(monkeypatch)
    assert api.sort_file(unsorted, write_to_stdout=True)
    expected = f"{fixed_content}{body}".replace("\n", line_ending)
    assert stdout.getvalue() == expected.encode()


def test_sort_file_to_redirected_stdout_keeps_utf_8_bom(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unsorted = tmp_path / "test_bom.py"
    unsorted.write_bytes(imperfect_content.encode("utf-8-sig"))
    stdout = _redirect_stdout(monkeypatch)
    assert api.sort_file(unsorted, write_to_stdout=True)
    assert stdout.getvalue() == fixed_content.encode("utf-8-sig")


@pytest.mark.parametrize("trailing_newline", ["", "\n"])
def test_sort_file_to_redirected_stdout_sorts_reexports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, trailing_newline: str
) -> None:
    unsorted = tmp_path / "test_reexports.py"
    unsorted.write_bytes(f'import os\n\n__all__ = ["b", "a"]{trailing_newline}'.encode())
    stdout = _redirect_stdout(monkeypatch)
    assert api.sort_file(unsorted, write_to_stdout=True, sort_reexports=True)
    assert stdout.getvalue() == f'import os\n\n__all__ = ["a", "b"]{trailing_newline}'.encode()


def test_sorted_imports_multiple_configs() -> None:
    with pytest.raises(ValueError, match="You can either specify custom configuration options"):
        api.sort_code_string("import os", config=Config(line_length=80), line_length=80)


def test_diff_stream() -> None:
    output = StringIO()
    assert api.sort_stream(StringIO("import b\nimport a\n"), output, show_diff=True)
    output.seek(0)
    assert fixed_diff in output.read()


def test_sort_code_string_mixed_newlines() -> None:
    assert api.sort_code_string("import A\n\r\nimportA\n\n") == "import A\r\n\r\nimportA\r\n\n"


def test_find_imports_in_file(imperfect: Path) -> None:
    found_imports = list(api.find_imports_in_file(imperfect))
    assert "b" in [found_import.module for found_import in found_imports]


def test_find_imports_in_file_error(tmp_path: Path) -> None:
    test_path = tmp_path / "test_path.py"
    test_path.mkdir()
    with pytest.warns(UserWarning):
        assert not list(api.find_imports_in_file(test_path))


@pytest.mark.parametrize("file_path", [None, Path("virtual.py")])
def test_find_imports_in_paths_file_path(imperfect: Path, file_path: Path | None) -> None:
    imports = list(api.find_imports_in_paths(iter([imperfect]), file_path=file_path))

    assert [found_import.file_path for found_import in imports] == [file_path or imperfect] * 2


def test_find_imports_in_code() -> None:
    code = """
from x.y import z as a
from x.y import z as a
from x.y import z
import x.y
import x
"""
    assert len(list(api.find_imports_in_code(code))) == 5
    assert len(list(api.find_imports_in_code(code, unique=True))) == 4
    assert len(list(api.find_imports_in_code(code, unique=ImportKey.ATTRIBUTE))) == 3
    assert len(list(api.find_imports_in_code(code, unique=ImportKey.MODULE))) == 2
    assert len(list(api.find_imports_in_code(code, unique=ImportKey.PACKAGE))) == 1


@pytest.mark.parametrize("extension", ["pyx", "pxd"])
@pytest.mark.parametrize("atomic", [False, True])
def test_atomic_cython_write_only_output(tmp_path: Path, extension: str, atomic: bool) -> None:
    source = "cimport zlib\ncimport cython\n\ncdef int value\n"
    target = tmp_path / f"sorted.{extension}"

    with target.open("w", encoding="utf-8") as output:
        assert api.sort_stream(StringIO(source), output, extension=extension, atomic=atomic)

    assert (
        target.read_text(encoding="utf-8") == "cimport zlib\n\ncimport cython\n\n\ncdef int value\n"
    )
