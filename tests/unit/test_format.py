import os
from datetime import datetime
from io import StringIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import colorama
import pytest
from hypothesis import given, reject
from hypothesis import strategies as st

import isort
import isort.format


def test_ask_whether_to_apply_changes_to_file() -> None:
    with patch("builtins.input", MagicMock(return_value="y")):
        assert isort.format.ask_whether_to_apply_changes_to_file("")
    with patch("builtins.input", MagicMock(return_value="n")):
        assert not isort.format.ask_whether_to_apply_changes_to_file("")
    with patch("builtins.input", MagicMock(return_value="q")):
        with pytest.raises(SystemExit):
            assert isort.format.ask_whether_to_apply_changes_to_file("")


def test_ask_whether_to_apply_changes_to_file_eof_is_treated_as_quit() -> None:
    # Regression test for #1897: a closed/exhausted stdin (input() raising EOFError)
    # must exit cleanly like an explicit "quit" answer, not propagate as an
    # unhandled exception that main.py reports as an "unrecoverable exception".
    with patch("builtins.input", MagicMock(side_effect=EOFError)):
        with pytest.raises(SystemExit):
            isort.format.ask_whether_to_apply_changes_to_file("")


def test_basic_printer(capsys: pytest.CaptureFixture[str]) -> None:
    printer = isort.format.create_terminal_printer(
        color=False, success="{success}: {message}", error="{error}: {message}"
    )
    printer.success("All good!")
    out, _ = capsys.readouterr()
    assert out == "SUCCESS: All good!\n"
    printer.error("Some error")
    _, err = capsys.readouterr()
    assert err == "ERROR: Some error\n"

    printer = isort.format.create_terminal_printer(
        color=False, success="success: {message}: {success}", error="error: {message}: {error}"
    )
    printer.success("All good!")
    out, _ = capsys.readouterr()
    assert out == "success: All good!: SUCCESS\n"
    printer.error("Some error")
    _, err = capsys.readouterr()
    assert err == "error: Some error: ERROR\n"


def test_basic_printer_diff(capsys: pytest.CaptureFixture[str]) -> None:
    printer = isort.format.create_terminal_printer(color=False)
    printer.diff_line("+ added line\n")
    printer.diff_line("- removed line\n")

    out, _ = capsys.readouterr()
    assert out == "+ added line\n- removed line\n"


def test_colored_printer_success(capsys: pytest.CaptureFixture[str]) -> None:
    printer = isort.format.create_terminal_printer(color=True, success="{success}: {message}")
    printer.success("All good!")
    out, _ = capsys.readouterr()
    assert "SUCCESS" in out
    assert "All good!" in out
    assert colorama.Fore.GREEN in out


def test_colored_printer_error(capsys: pytest.CaptureFixture[str]) -> None:
    printer = isort.format.create_terminal_printer(color=True, error="{error}: {message}")
    printer.error("Some error")
    _, err = capsys.readouterr()
    assert "ERROR" in err
    assert "Some error" in err
    assert colorama.Fore.RED in err


def test_colored_printer_diff(capsys: pytest.CaptureFixture[str]) -> None:
    printer = isort.format.create_terminal_printer(color=True)
    printer.diff_line("+++ file1\n")
    printer.diff_line("--- file2\n")
    printer.diff_line("+ added line\n")
    printer.diff_line("normal line\n")
    printer.diff_line("- removed line\n")
    printer.diff_line("normal line\n")

    out, _ = capsys.readouterr()
    # No color added to lines with multiple + and -'s
    assert out.startswith("+++ file1\n--- file2\n")
    # Added lines are green
    assert colorama.Fore.GREEN + "+ added line" in out
    # Removed lines are red
    assert colorama.Fore.RED + "- removed line" in out
    # Normal lines are reset back
    assert colorama.Style.RESET_ALL + "normal line" in out


def test_colored_printer_diff_output(capsys: pytest.CaptureFixture[str]) -> None:
    output = StringIO()
    printer = isort.format.create_terminal_printer(color=True, output=output)
    printer.diff_line("a line\n")

    out, _ = capsys.readouterr()
    assert out == ""

    output.seek(0)
    assert output.read().startswith("a line\n")


def test_show_unified_diff_missing_file_path(tmp_path: Path) -> None:
    missing_path = tmp_path / "does_not_exist.py"
    diff_output = StringIO()

    isort.format.show_unified_diff(
        file_input="import b\nimport a\n",
        file_output="import a\nimport b\n",
        file_path=missing_path,
        output=diff_output,
    )
    rendered = diff_output.getvalue()
    assert f"--- {missing_path}:before\t" in rendered
    assert f"+++ {missing_path}:after\t" in rendered
    assert "+import a\n" in rendered
    assert "-import a\n" in rendered

    code_diff = isort.code(
        "import b\nimport a\n",
        config=isort.Config(),
        file_path=missing_path,
        show_diff=True,
        disregard_skip=True,
    )
    assert f"--- {missing_path}:before\t" in code_diff
    assert f"+++ {missing_path}:after\t" in code_diff

    check_diff = StringIO()
    assert not isort.check_code(
        "import b\nimport a\n",
        config=isort.Config(),
        file_path=missing_path,
        show_diff=check_diff,
        disregard_skip=True,
    )
    assert f"--- {missing_path}:before\t" in check_diff.getvalue()


def test_show_unified_diff_existing_file_uses_mtime(tmp_path: Path) -> None:
    existing_file = tmp_path / "existing.py"
    existing_file.write_text("import b\nimport a\n", encoding="utf-8")
    known_timestamp = 1_700_000_000
    os.utime(existing_file, (known_timestamp, known_timestamp))
    expected_mtime = str(datetime.fromtimestamp(existing_file.stat().st_mtime))

    diff_output = StringIO()
    isort.format.show_unified_diff(
        file_input="import b\nimport a\n",
        file_output="import a\nimport b\n",
        file_path=existing_file,
        output=diff_output,
    )
    rendered = diff_output.getvalue()
    assert f"--- {existing_file}:before\t{expected_mtime}\n" in rendered


def test_show_unified_diff_oserror_path_falls_back(tmp_path: Path) -> None:
    regular_file = tmp_path / "regular.py"
    regular_file.write_text("", encoding="utf-8")
    invalid_nested_path = regular_file / "child.py"

    diff_output = StringIO()
    isort.format.show_unified_diff(
        file_input="import b\nimport a\n",
        file_output="import a\nimport b\n",
        file_path=invalid_nested_path,
        output=diff_output,
    )
    rendered = diff_output.getvalue()
    assert f"--- {invalid_nested_path}:before\t" in rendered
    assert f"+++ {invalid_nested_path}:after\t" in rendered


@patch("isort.format.colorama_unavailable", True)
def test_colorama_not_available_handled_gracefully(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as system_exit:
        _ = isort.format.create_terminal_printer(color=True)
    assert system_exit.value.code
    assert int(system_exit.value.code) > 0
    _, err = capsys.readouterr()
    assert "colorama" in err
    assert "colors extra" in err


# This test code was written by the `hypothesis.extra.ghostwriter` module
# and is provided under the Creative Commons Zero public domain dedication.


@given(
    file_input=st.text(),
    file_output=st.text(),
    file_path=st.one_of(st.none(), st.builds(Path)),
    output=st.one_of(st.none(), st.builds(StringIO, st.text())),
)
def test_fuzz_show_unified_diff(
    file_input: str, file_output: str, file_path: Path | None, output: StringIO | None
) -> None:
    try:
        isort.format.show_unified_diff(
            file_input=file_input,
            file_output=file_output,
            file_path=file_path,
            output=output,
        )
    except UnicodeEncodeError:
        reject()
