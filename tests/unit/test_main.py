import json
import os
import pathlib
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
import unittest.mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from isort import main
from isort._version import _VERSION_STRING, _IS_COMPILED
from isort.settings import DEFAULT_CONFIG, Config
from isort.wrap_modes import WrapModes
from .utils import as_stream
from io import BytesIO, TextIOWrapper


@given(
    file_name=st.text(),
    config=st.builds(Config),
    check=st.booleans(),
    ask_to_apply=st.booleans(),
    write_to_stdout=st.booleans(),
)
def test_fuzz_sort_imports(
    file_name: str, config: Config, check: bool, ask_to_apply: bool, write_to_stdout: bool
) -> None:
    main.sort_imports(
        file_name=file_name,
        config=config,
        check=check,
        ask_to_apply=ask_to_apply,
        write_to_stdout=write_to_stdout,
    )


@pytest.mark.parametrize("check", [False, True])
@pytest.mark.parametrize(
    ("file_name", "extension_args", "supported"),
    [
        ("file.txt", [], False),
        ("file.py", ["--ext", "txt"], False),
        ("file.py", [], True),
        ("file.txt", ["--ext", "txt"], True),
    ],
)
def test_filter_files_respects_extensions_issue_1984(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    file_name: str,
    extension_args: list[str],
    supported: bool,
    check: bool,
) -> None:
    source = "import sys\nimport os\n"
    source_file = tmp_path / file_name
    source_file.write_text(source)
    args = [str(source_file), "--filter-files", *extension_args]
    if check:
        args.append("--check-only")

    if check and supported:
        with pytest.raises(SystemExit) as error:
            main.main(args)
        assert error.value.code == 1
    else:
        main.main(args)

    out, err = capsys.readouterr()
    if supported:
        assert source_file.read_text() == (source if check else "import os\nimport sys\n")
    else:
        assert source_file.read_text() == source
        assert "Skipped 1 files" in out
        assert not err


def test_explicit_unsupported_extension_without_filter_files(tmp_path: Path) -> None:
    source_file = tmp_path / "file.txt"
    source_file.write_text("import sys\nimport os\n")
    main.main([str(source_file)])
    assert source_file.read_text() == "import os\nimport sys\n"


@pytest.mark.parametrize("extension", ["py", "txt"])
def test_filter_files_keeps_directory_arguments(tmp_path: Path, extension: str) -> None:
    directory = tmp_path / "directory.unsupported"
    directory.mkdir()
    source_file = directory / f"file.{extension}"
    source_file.write_text("import sys\nimport os\n")
    main.main([str(directory), "--filter-files", "--ext", extension])
    assert source_file.read_text() == "import os\nimport sys\n"


def test_sort_imports(tmp_path: Path) -> None:
    tmp_file = tmp_path / "file.py"
    tmp_file.write_text("import os, sys\n")
    assert main.sort_imports(  # type: ignore[union-attr]
        str(tmp_file),
        DEFAULT_CONFIG,
        check=True,
    ).incorrectly_sorted
    main.sort_imports(str(tmp_file), DEFAULT_CONFIG)
    assert not main.sort_imports(  # type: ignore[union-attr]
        str(tmp_file),
        DEFAULT_CONFIG,
        check=True,
    ).incorrectly_sorted

    skip_config = Config(skip=["file.py"])
    assert main.sort_imports(  # type: ignore[union-attr]
        str(tmp_file), config=skip_config, check=True, disregard_skip=False
    ).skipped
    assert main.sort_imports(  # type: ignore[union-attr]
        str(tmp_file),
        config=skip_config,
        disregard_skip=False,
    ).skipped


@pytest.mark.skipif(reason="Can't use these mocks in mypyc-compiled code.", condition=_IS_COMPILED)
def test_sort_imports_error_handling(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tmp_file = tmp_path / "file.py"
    tmp_file.write_text("import os, sys\n")
    with (
        unittest.mock.patch(
            "isort.core.process", side_effect=IndexError("Example unhandled exception")
        ),
        pytest.raises(IndexError),
    ):
        main.sort_imports(str(tmp_file), DEFAULT_CONFIG, check=True).incorrectly_sorted  # type: ignore # noqa

    _, error = capsys.readouterr()
    assert "Unrecoverable exception thrown when parsing" in error


def test_parse_args() -> None:
    assert main.parse_args([]) == {}
    assert main.parse_args(["--multi-line", "1"]) == {"multi_line_output": WrapModes.VERTICAL}
    assert main.parse_args(["--multi-line", "GRID"]) == {"multi_line_output": WrapModes.GRID}
    assert main.parse_args(["--dont-order-by-type"]) == {"order_by_type": False}
    assert main.parse_args(["--dt"]) == {"order_by_type": False}
    assert main.parse_args(["--only-sections"]) == {"only_sections": True}
    assert main.parse_args(["--os"]) == {"only_sections": True}
    assert main.parse_args(["--om"]) == {"only_modified": True}
    assert main.parse_args(["--only-modified"]) == {"only_modified": True}
    assert main.parse_args(["--csi"]) == {"combine_straight_imports": True}
    assert main.parse_args(["--combine-straight-imports"]) == {"combine_straight_imports": True}
    assert main.parse_args(["--dont-follow-links"]) == {"follow_links": False}
    assert main.parse_args(["--overwrite-in-place"]) == {"overwrite_in_place": True}
    assert main.parse_args(["--from-first"]) == {"from_first": True}
    assert main.parse_args(["--resolve-all-configs"]) == {"resolve_all_configs": True}
    assert main.parse_args(["--lines-between-types", "0"]) == {"lines_between_types": 0}
    assert main.parse_args(["--lbt", "0"]) == {"lines_between_types": 0}


def test_ascii_art(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        main.main(["--version"])
    out, error = capsys.readouterr()
    assert out == f"{_VERSION_STRING}\n"
    assert error == ""


def test_preconvert() -> None:
    assert main._preconvert(frozenset([1, 1, 2])) == [1, 2]
    assert main._preconvert(WrapModes.GRID) == "GRID"
    assert main._preconvert(main._preconvert) == "_preconvert"
    with pytest.raises(TypeError):
        main._preconvert(datetime.now())


def test_show_files(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text("import a")
    (tmp_path / "b.py").write_text("import b")

    # show files should list the files isort would sort
    main.main([str(tmp_path), "--show-files"])
    out, error = capsys.readouterr()
    assert "a.py" in out
    assert "b.py" in out
    assert not error

    # can not be used for stream
    with pytest.raises(SystemExit):
        main.main(["-", "--show-files"])

    # can not be used with show-config
    with pytest.raises(SystemExit):
        main.main([str(tmp_path), "--show-files", "--show-config"])


def test_missing_default_section(tmp_path: Path) -> None:
    config_file = tmp_path / ".isort.cfg"
    config_file.write_text(
        """
[settings]
sections=MADEUP
"""
    )

    python_file = tmp_path / "file.py"
    python_file.write_text("import os")

    with pytest.raises(SystemExit):
        main.main([str(python_file)])


def test_invalid_settings_path(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """A missing settings path is a user error, not a traceback."""
    python_file = tmp_path / "file.py"
    python_file.write_text("import os\n")

    with pytest.raises(SystemExit) as error:
        main.main([str(python_file), f"--settings-path={tmp_path / 'missing'}"])

    # sys.exit() with a message: the interpreter prints it to stderr and exits 1
    assert str(error.value.code).startswith("Error: isort was told to use the settings_path")
    out, err = capsys.readouterr()
    assert not out
    assert not err


def test_unknown_profile(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """An unknown profile is a user error, not a traceback."""
    python_file = tmp_path / "file.py"
    python_file.write_text("import os\n")

    with pytest.raises(SystemExit) as error:
        main.main([str(python_file), "--profile=does_not_exist"])

    assert str(error.value.code).startswith(
        "Error: Specified profile of does_not_exist does not exist."
    )
    out, err = capsys.readouterr()
    assert not out
    assert not err


def test_ran_against_root() -> None:
    with pytest.raises(SystemExit):
        main.main(["/"])


def test_config_root_interaction_with_resolve_all_configs(tmp_path: Path) -> None:
    python_file = tmp_path / "file.py"
    python_file.write_text("import os\n")

    with pytest.raises(SystemExit) as exc_info:
        main.main([str(python_file), "--config-root", str(tmp_path)])
    assert "--resolve-all-configs" in str(exc_info.value)

    main.main([str(python_file), "--config-root", str(tmp_path), "--resolve-all-configs"])


def test_resolve_all_configs_applies_command_line_options(tmp_path: Path) -> None:
    project_a = tmp_path / "project_a"
    project_b = tmp_path / "project_b"
    project_a.mkdir()
    project_b.mkdir()
    (project_a / ".isort.cfg").write_text("[settings]\nforce_sort_within_sections = true\n")
    (project_b / ".isort.cfg").write_text("[settings]\nline_length = 100\n")
    file_a = project_a / "a.py"
    file_b = project_b / "b.py"
    file_c = tmp_path / "c.py"
    for python_file in (file_a, file_b, file_c):
        python_file.write_text("from os import path, sep\nimport sys\n")

    main.main(
        [
            str(file_a),
            str(file_b),
            str(file_c),
            "--force-single-line-imports",
            "--resolve-all-configs",
            "--config-root",
            str(tmp_path),
        ]
    )

    assert file_a.read_text() == "from os import path\nfrom os import sep\nimport sys\n"
    assert file_b.read_text() == "import sys\nfrom os import path\nfrom os import sep\n"
    assert file_c.read_text() == "import sys\nfrom os import path\nfrom os import sep\n"


def test_resolve_all_configs_uses_config_directory_for_src_paths(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nearest-config resolution must root src_paths at the config file directory.

    Without that, packages next to a nested pyproject.toml are treated as third-party
    even when --resolve-all-configs selects that config (#1907, #2200).
    """
    other = tmp_path / "apps" / "a"
    project = tmp_path / "apps" / "b"
    other.mkdir(parents=True)
    (project / "sdk").mkdir(parents=True)
    (project / "src").mkdir(parents=True)
    (project / "sdk" / "__init__.py").write_text("", encoding="utf-8")
    (project / "src" / "__init__.py").write_text("", encoding="utf-8")
    (project / "src" / "config.py").write_text("VALUE = 1\n", encoding="utf-8")
    (other / "other.py").write_text("import os\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        '[tool.isort]\nprofile = "black"\nknown_first_party = ["sdk"]\n',
        encoding="utf-8",
    )
    main_py = project / "main.py"
    # Already black-profile sorted so --check-only only exercises placement.
    main_py.write_text(
        "import os\n\nimport starlette\n\nfrom sdk import x\nfrom src.config import y\n",
        encoding="utf-8",
    )

    main.main(
        [
            str(other / "other.py"),
            str(main_py),
            "--resolve-all-configs",
            "--config-root",
            str(tmp_path),
            "--verbose",
            "--check-only",
        ]
    )
    out, _ = capsys.readouterr()
    assert "from-type place_module for sdk returned FIRSTPARTY" in out
    assert "from-type place_module for src.config returned FIRSTPARTY" in out
    assert "from-type place_module for sdk returned THIRDPARTY" not in out
    assert "from-type place_module for src.config returned THIRDPARTY" not in out


def test_resolve_all_configs_absolutizes_relative_config_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Relative --config-root must not double directory-style known_* paths.

    find_all_configs used to store relative dirpaths. Config loading already
    prefixes known_* directories with the config folder, so _parse_known_pattern
    then joined directory again and raised FileNotFoundError. Relative directory
    also broke skip_glob matching against absolute file paths.
    """
    from isort.settings import Config, find_all_configs

    project = tmp_path / "project"
    (project / "plugins" / "pkg").mkdir(parents=True)
    (project / "plugins" / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (project / "generated").mkdir()
    generated = project / "generated" / "x.py"
    generated.write_text("import os\n", encoding="utf-8")
    (project / "pyproject.toml").write_text(
        "\n".join(
            [
                "[tool.isort]",
                'sections = ["FUTURE", "STDLIB", "THIRDPARTY", "PLUGINS", "FIRSTPARTY", "LOCALFOLDER"]',
                'known_plugins = ["plugins/"]',
                'skip_glob = ["generated*"]',
                "",
            ]
        ),
        encoding="utf-8",
    )
    main_py = project / "main.py"
    main_py.write_text("import os\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    _conf_path, conf_data = find_all_configs(".").search(str(main_py))
    assert os.path.isabs(conf_data["directory"])
    config = Config(**conf_data)
    # Directory-style known_plugins expands without FileNotFoundError.
    assert any("pkg" in pattern.pattern for pattern, _section in config.known_patterns)
    assert config.is_skipped(generated)


def test_main(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    base_args = [
        "--sp",
        str(tmp_path),
        "--virtual-env",
        str(tmp_path),
        "--src-path",
        str(tmp_path),
    ]
    (tmp_path / ".git").mkdir()

    # If nothing is passed in the quick guide is returned without erroring
    main.main([])
    out, error = capsys.readouterr()
    assert main.QUICK_GUIDE in out
    assert not error

    # If no files are passed in but arguments are the quick guide is returned, alongside an error.
    with pytest.raises(SystemExit):
        main.main(base_args)
    out, error = capsys.readouterr()
    assert main.QUICK_GUIDE in out

    # Unless the config is requested, in which case it will be returned alone as JSON
    main.main([*base_args, "--show-config"])
    out, error = capsys.readouterr()
    returned_config = json.loads(out)
    assert returned_config
    assert returned_config["virtual_env"] == str(tmp_path)

    # This should work even if settings path is not provided
    main.main([*base_args[2:], "--show-config"])
    out, error = capsys.readouterr()
    assert json.loads(out)["virtual_env"] == str(tmp_path)

    # This should raise an error if an invalid settings path is provided
    with pytest.raises(SystemExit) as exc_info:
        main.main(
            [
                *base_args[2:],
                "--show-config",
                "--settings-path",
                "/random-root-folder-that-cant-exist-right?",
            ]
        )
    assert str(exc_info.value.code).startswith("Error: isort was told to use the settings_path")

    # Should be able to set settings path to a file
    config_file = tmp_path / ".isort.cfg"
    config_file.write_text(
        """
[settings]
profile=hug
verbose=true
"""
    )
    config_args = ["--settings-path", str(config_file)]
    main.main(
        [
            *config_args,
            "--virtual-env",
            "/random-root-folder-that-cant-exist-right?",
            "--show-config",
        ]
    )
    out, error = capsys.readouterr()
    assert json.loads(out)["profile"] == "hug"

    # Should be able to stream in content to sort
    input_content = TextIOWrapper(
        BytesIO(
            b"""
import b
import a
"""
        )
    )
    main.main([*config_args, "-"], stdin=input_content)
    out, error = capsys.readouterr()
    assert (
        out
        == f"""
else-type place_module for b returned {DEFAULT_CONFIG.default_section}
else-type place_module for a returned {DEFAULT_CONFIG.default_section}
import a
import b
"""
    )

    # Should be able to stream diff
    input_content = TextIOWrapper(
        BytesIO(
            b"""
import b
import a
"""
        )
    )
    main.main([*config_args, "-", "--diff"], stdin=input_content)
    out, error = capsys.readouterr()
    assert not error
    assert "+" in out
    assert "-" in out
    assert "import a" in out
    assert "import b" in out

    # check should work with stdin

    input_content_check = TextIOWrapper(
        BytesIO(
            b"""
import b
import a
"""
        )
    )

    with pytest.raises(SystemExit):
        main.main([*config_args, "-", "--check-only"], stdin=input_content_check)
    out, error = capsys.readouterr()
    assert error == "ERROR:  Imports are incorrectly sorted and/or formatted.\n"

    # Should be able to run with just a file
    python_file = tmp_path / "has_imports.py"
    python_file.write_text(
        """
import b
import a
"""
    )
    main.main([str(python_file), "--filter-files", "--verbose"])
    assert python_file.read_text().lstrip() == "import a\nimport b\n"

    # Add a file to skip
    should_skip = tmp_path / "should_skip.py"
    should_skip.write_text("import nothing")
    main.main(
        [
            str(python_file),
            str(should_skip),
            "--filter-files",
            "--verbose",
            "--skip",
            str(should_skip),
        ]
    )

    # Should raise a system exit if check only, with broken file
    python_file.write_text(
        """
import b
import a
"""
    )
    with pytest.raises(SystemExit):
        main.main(
            [
                str(python_file),
                str(should_skip),
                "--filter-files",
                "--verbose",
                "--check-only",
                "--skip",
                str(should_skip),
            ]
        )

    # Should have same behavior if full directory is skipped
    with pytest.raises(SystemExit):
        main.main(
            [
                str(tmp_path),
                "--filter-files",
                "--verbose",
                "--check-only",
                "--skip",
                str(should_skip),
            ]
        )

    # Nested files should be skipped without needing --filter-files
    nested_dir = tmp_path / "nested_dir"
    nested_dir.mkdir()
    nested_file = nested_dir / "skip.py"
    nested_file.write_text("import b;import a")
    python_file.write_text(
        """
import a
import b
"""
    )
    main.main([str(tmp_path), "--extend-skip", "skip.py", "--check"])

    # without filter options passed in should successfully sort files
    main.main([str(python_file), str(should_skip), "--verbose", "--atomic"])

    # Should raise a system exit if all passed path is broken
    with pytest.raises(SystemExit):
        main.main(["not-exist", "--check-only"])

    # Should not raise system exit if any of passed path is not broken
    main.main([str(python_file), "not-exist", "--verbose", "--check-only"])
    out, error = capsys.readouterr()
    assert "Broken" in out


def test_isort_filename_overrides(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Tests isorts available approaches for overriding filename and extension based behavior"""
    input_text = """
import b
import a

def function():
    pass
"""

    def build_input_content() -> TextIOWrapper:
        return as_stream(input_text)

    main.main(["-"], stdin=build_input_content())
    out, error = capsys.readouterr()
    assert not error
    assert out == (
        """
import a
import b


def function():
    pass
"""
    )

    # if file is skipped it should output unchanged.
    main.main(
        ["-", "--filename", "x.py", "--skip", "x.py", "--filter-files"],
        stdin=build_input_content(),
    )
    out, error = capsys.readouterr()
    assert not error
    assert out == (
        """
import b
import a

def function():
    pass
"""
    )

    main.main(["-", "--ext-format", "pyi"], stdin=build_input_content())
    out, error = capsys.readouterr()
    assert not error
    assert out == (
        """
import a
import b

def function():
    pass
"""
    )

    tmp_file = tmp_path / "tmp.pyi"
    tmp_file.write_text(input_text, encoding="utf8")
    main.main(["-", "--filename", str(tmp_file)], stdin=build_input_content())
    out, error = capsys.readouterr()
    assert not error
    assert out == (
        """
import a
import b

def function():
    pass
"""
    )

    # setting a filename override when file is passed in as non-stream is not supported.
    with pytest.raises(SystemExit):
        main.main([str(tmp_file), "--filename", str(tmp_file)], stdin=build_input_content())


def test_isort_float_to_top_overrides(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Tests isorts supports overriding float to top from CLI"""
    test_input = """
import b


def function():
    pass


import a
"""
    config_file = tmp_path / ".isort.cfg"
    config_file.write_text(
        """
[settings]
float_to_top=True
"""
    )
    python_file = tmp_path / "file.py"
    python_file.write_text(test_input)

    main.main([str(python_file)])
    out, error = capsys.readouterr()
    assert not error
    assert "Fixing" in out
    assert python_file.read_text(encoding="utf8") == (
        """
import a
import b


def function():
    pass
"""
    )

    python_file.write_text(test_input)
    main.main([str(python_file), "--dont-float-to-top"])
    _, error = capsys.readouterr()
    assert not error
    assert python_file.read_text(encoding="utf8") == test_input

    with pytest.raises(SystemExit):
        main.main([str(python_file), "--float-to-top", "--dont-float-to-top"])


def test_isort_with_stdin(capsys: pytest.CaptureFixture[str]) -> None:
    # ensures that isort sorts stdin without any flags

    input_content = as_stream(
        """
import b
import a
"""
    )

    main.main(["-"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
import a
import b
"""
    )

    input_content_from = as_stream(
        """
import c
import b
from a import z, y, x
"""
    )

    main.main(["-"], stdin=input_content_from)
    out, error = capsys.readouterr()

    assert out == (
        """
import b
import c
from a import x, y, z
"""
    )

    # ensures that isort correctly sorts stdin with --fas flag

    input_content = as_stream(
        """
import sys
import pandas
from z import abc
from a import xyz
"""
    )

    main.main(["-", "--fas"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from a import xyz
from z import abc
import pandas
import sys
"""
    )

    # ensures that isort correctly sorts stdin with --fass flag

    input_content = as_stream(
        """
from a import Path, abc
"""
    )

    main.main(["-", "--fass"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from a import abc, Path
"""
    )

    # ensures that isort correctly sorts stdin with --ff flag

    input_content = as_stream(
        """
import b
from c import x
from a import y
"""
    )

    main.main(["-", "--ff"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from a import y
from c import x
import b
"""
    )

    # ensures that isort correctly sorts stdin with -fss flag

    input_content = as_stream(
        """
import b
from a import a
"""
    )

    main.main(["-", "--fss"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from a import a
import b
"""
    )

    input_content = as_stream(
        """
import a
from b import c
"""
    )

    main.main(["-", "--fss"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
import a
from b import c
"""
    )

    # ensures that isort correctly sorts stdin with --ds flag

    input_content = as_stream(
        """
import sys
import pandas
import a
"""
    )

    main.main(["-", "--ds"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
import a
import pandas
import sys
"""
    )

    # ensures that isort correctly sorts stdin with --cs flag

    input_content = as_stream(
        """
from a import b
from a import *
"""
    )

    main.main(["-", "--cs"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from a import *
"""
    )

    # ensures that isort correctly sorts stdin with --ca flag

    input_content = as_stream(
        """
from a import x as X
from a import y as Y
"""
    )

    main.main(["-", "--ca"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from a import x as X, y as Y
"""
    )

    # ensures that isort works consistently with check and ws flags

    input_content = as_stream(
        """
import os
import a
import b
"""
    )

    main.main(["-", "--check-only", "--ws"], stdin=input_content)
    out, error = capsys.readouterr()

    assert not error

    # ensures that isort works consistently with check and diff flags

    input_content = as_stream(
        """
import b
import a
"""
    )

    with pytest.raises(SystemExit):
        main.main(["-", "--check", "--diff"], stdin=input_content)
    out, error = capsys.readouterr()

    assert error
    assert "underlying stream is not seekable" not in error
    assert "underlying stream is not seekable" not in error

    # ensures that isort correctly sorts stdin with --ls flag

    input_content = as_stream(
        """
import abcdef
import x
"""
    )

    main.main(["-", "--ls"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
import x
import abcdef
"""
    )

    # ensures that isort correctly sorts stdin with --nis flag

    input_content = as_stream(
        """
from z import b, c, a
"""
    )

    main.main(["-", "--nis"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from z import b, c, a
"""
    )

    # ensures that isort correctly sorts stdin with --sl flag

    input_content = as_stream(
        """
from z import b, c, a
"""
    )

    main.main(["-", "--sl"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
from z import a
from z import b
from z import c
"""
    )

    # ensures that isort correctly sorts stdin with --top flag

    input_content = as_stream(
        """
import os
import sys
"""
    )
    main.main(["-", "--top", "sys"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
import sys
import os
"""
    )

    # ensure that isort correctly sorts stdin with --os flag

    input_content = as_stream(
        """
import sys
import os
import z
from a import b, e, c
"""
    )
    main.main(["-", "--os"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
import sys
import os

import z
from a import b, e, c
"""
    )

    # ensures that only-modified flag works with stdin
    input_content = as_stream(
        """
import a
import b
"""
    )

    main.main(["-", "--verbose", "--only-modified"], stdin=input_content)
    out, error = capsys.readouterr()

    assert "else-type place_module for a returned THIRDPARTY" not in out
    assert "else-type place_module for b returned THIRDPARTY" not in out

    # ensures that combine-straight-imports flag works with stdin
    input_content = as_stream(
        """
import a
import b
"""
    )

    main.main(["-", "--combine-straight-imports"], stdin=input_content)
    out, error = capsys.readouterr()

    assert out == (
        """
import a, b
"""
    )


def test_unsupported_encodings(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    tmp_file = tmp_path / "file.py"
    # fmt: off
    tmp_file.write_text(
        '''
# [syntax-error]\
# -*- coding: IBO-8859-1 -*-
""" check correct unknown encoding declaration
"""
__revision__ = 'יייי'
''',
        encoding="utf8"
    )
    # fmt: on

    # should throw an error if only unsupported encoding provided
    with pytest.raises(SystemExit):
        main.main([str(tmp_file)])
    _, error = capsys.readouterr()

    assert "No valid encodings." in error

    # should not throw an error if at least one valid encoding found
    normal_file = tmp_path / "file1.py"
    normal_file.write_text("import os\nimport sys")

    main.main([str(tmp_file), str(normal_file), "--verbose"])
    _, error = capsys.readouterr()


def test_stream_skip_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    input_with_skip = """
# isort: skip_file
import b
import a
"""
    stream_with_skip = as_stream(input_with_skip)
    main.main(["-"], stdin=stream_with_skip)
    out, _ = capsys.readouterr()
    assert out == input_with_skip

    input_without_skip = input_with_skip.replace("isort: skip_file", "generic comment")
    stream_without_skip = as_stream(input_without_skip)
    main.main(["-"], stdin=stream_without_skip)
    out, _ = capsys.readouterr()
    assert (
        out
        == """
# generic comment
import a
import b
"""
    )

    atomic_input_without_skip = input_with_skip.replace("isort: skip_file", "generic comment")
    stream_without_skip = as_stream(atomic_input_without_skip)
    main.main(["-", "--atomic"], stdin=stream_without_skip)
    out, _ = capsys.readouterr()
    assert (
        out
        == """
# generic comment
import a
import b
"""
    )


def test_stream_skip_file_check(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Checking a skipped stream passes quietly, just like sorting a skipped stream does."""
    stream_with_skip_comment = as_stream("# isort: skip_file\nimport b\nimport a\n")
    main.main(["-", "--check-only", "--diff"], stdin=stream_with_skip_comment)
    out, error = capsys.readouterr()
    assert not out
    assert not error

    skipped_file = tmp_path / "generated.py"
    stream_skipped_by_setting = as_stream("import b\nimport a\n")
    main.main(
        ["-", "--check-only", "--skip", str(skipped_file), "--filename", str(skipped_file)],
        stdin=stream_skipped_by_setting,
    )
    out, error = capsys.readouterr()
    assert not out
    assert not error


def test_only_modified_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # ensures there is no verbose output for correct files with only-modified flag

    file1 = tmp_path / "file1.py"
    file1.write_text(
        """
import a
import b
"""
    )

    file2 = tmp_path / "file2.py"
    file2.write_text(
        """
import math

import pandas as pd
"""
    )

    main.main([str(file1), str(file2), "--verbose", "--only-modified"])
    out, error = capsys.readouterr()

    assert out == ""

    assert not error

    # ensures that verbose output is only for modified file(s) with only-modified flag

    file3 = tmp_path / "file3.py"
    file3.write_text(
        """
import sys
import os
"""
    )

    main.main([str(file1), str(file2), str(file3), "--verbose", "--only-modified"])
    out, error = capsys.readouterr()

    assert "else-type place_module for sys returned STDLIB" in out
    assert "else-type place_module for os returned STDLIB" in out
    assert "else-type place_module for math returned STDLIB" not in out
    assert "else-type place_module for pandas returned THIRDPARTY" not in out

    assert not error

    # ensures that the behaviour is consistent for check flag with only-modified flag

    main.main([str(file1), str(file2), "--check-only", "--verbose", "--only-modified"])
    out, error = capsys.readouterr()

    assert out == ""

    assert not error

    file4 = tmp_path / "file4.py"
    file4.write_text(
        """
import sys
import os
"""
    )

    with pytest.raises(SystemExit):
        main.main([str(file2), str(file4), "--check-only", "--verbose", "--only-modified"])
    out, error = capsys.readouterr()

    assert "else-type place_module for sys returned STDLIB" in out
    assert "else-type place_module for os returned STDLIB" in out
    assert "else-type place_module for math returned STDLIB" not in out
    assert "else-type place_module for pandas returned THIRDPARTY" not in out


def test_identify_imports_main(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    file_content = "import mod2\nimport mod2\na = 1\nimport mod1\n"
    some_file = tmp_path / "some_file.py"
    some_file.write_text(file_content)
    file_imports = f"{some_file}:1 import mod2\n{some_file}:4 import mod1\n"
    file_imports_with_dupes = (
        f"{some_file}:1 import mod2\n{some_file}:2 import mod2\n{some_file}:4 import mod1\n"
    )

    main.identify_imports_main([str(some_file), "--unique"])
    out, error = capsys.readouterr()
    assert out.replace("\r\n", "\n") == file_imports
    assert not error

    main.identify_imports_main([str(some_file)])
    out, error = capsys.readouterr()
    assert out.replace("\r\n", "\n") == file_imports_with_dupes
    assert not error

    main.identify_imports_main(["-", "--unique"], stdin=as_stream(file_content))
    out, error = capsys.readouterr()
    assert out.replace("\r\n", "\n") == file_imports.replace(str(some_file), "")

    main.identify_imports_main(["-"], stdin=as_stream(file_content))
    out, error = capsys.readouterr()
    assert out.replace("\r\n", "\n") == file_imports_with_dupes.replace(str(some_file), "")

    main.identify_imports_main([str(tmp_path)])

    main.identify_imports_main(["-", "--packages"], stdin=as_stream(file_content))
    out, error = capsys.readouterr()
    assert len(out.split("\n")) == 6

    main.identify_imports_main(["-", "--modules"], stdin=as_stream(file_content))
    out, error = capsys.readouterr()
    assert len(out.split("\n")) == 3

    main.identify_imports_main(["-", "--attributes"], stdin=as_stream(file_content))
    out, error = capsys.readouterr()
    assert len(out.split("\n")) == 3


def test_gitignore(capsys: pytest.CaptureFixture[str], tmp_path: pathlib.Path) -> None:
    import_content = """
import b
import a
"""

    def main_check(args: list[str]) -> tuple[str, str]:
        try:
            main.main(args)
        except SystemExit:
            pass
        return capsys.readouterr()

    subprocess.run(["git", "init", str(tmp_path)])
    python_file = tmp_path / "has_imports.py"
    python_file.write_text(import_content)
    (tmp_path / "no_imports.py").write_text("...")

    out, error = main_check([str(python_file), "--skip-gitignore", "--filter-files", "--check"])
    assert "has_imports.py" in error
    assert "no_imports.py" not in error

    (tmp_path / ".gitignore").write_text("has_imports.py")

    out, error = main_check([str(python_file), "--check"])
    assert "has_imports.py" in error
    assert "no_imports.py" not in error

    out, error = main_check([str(python_file), "--skip-gitignore", "--filter-files", "--check"])
    assert "Skipped" in out

    # Should work with nested directories
    (tmp_path / "nested_dir").mkdir()
    (tmp_path / ".gitignore").write_text("nested_dir/has_imports.py")
    subfolder_file = tmp_path / "nested_dir/has_imports.py"
    subfolder_file.write_text(import_content)

    out, error = main_check([str(tmp_path), "--skip-gitignore", "--filter-files", "--check"])
    assert "has_imports.py" in error
    assert "nested_dir/has_imports.py" not in error

    # Should work with relative path
    currentdir = os.getcwd()
    os.chdir(tmp_path)

    out, error = main_check([".", "--skip-gitignore", "--filter-files", "--check"])
    assert "has_imports.py" in error
    assert "nested_dir/has_imports.py" not in error

    (tmp_path / ".gitignore").write_text(
        """
nested_dir/has_imports.py
has_imports.py
"""
    )
    out, error = main_check([".", "--skip-gitignore", "--filter-files", "--check"])
    assert "Skipped" in out

    os.chdir(currentdir)

    # Should work with multiple git projects

    shutil.rmtree(tmp_path / ".git")
    (tmp_path / ".gitignore").unlink()

    # git_project0
    # | has_imports_ignored.py ignored
    # | has_imports.py should check
    git_project0 = tmp_path / "git_project0"
    git_project0.mkdir()
    subprocess.run(["git", "init", str(git_project0)])
    (git_project0 / ".gitignore").write_text("has_imports_ignored.py")
    (git_project0 / "has_imports_ignored.py").write_text(import_content)
    (git_project0 / "has_imports.py").write_text(import_content)

    # git_project1
    # | has_imports.py should check
    # | nested_dir
    #   | has_imports_ignored.py ignored
    #   | has_imports.py should check
    # | nested_dir_ignored ignored
    #   | has_imports.py ignored from folder
    git_project1 = tmp_path / "git_project1"
    git_project1.mkdir()
    subprocess.run(["git", "init", str(git_project1)])
    (git_project1 / ".gitignore").write_text(
        """
nested_dir/has_imports_ignored.py
nested_dir_ignored
"""
    )
    (git_project1 / "has_imports.py").write_text(import_content)
    nested_dir = git_project1 / "nested_dir"
    nested_dir.mkdir()
    (nested_dir / "has_imports.py").write_text(import_content)
    (nested_dir / "has_imports_ignored.py").write_text(import_content)
    nested_ignored_dir = git_project1 / "nested_dir_ignored"
    nested_ignored_dir.mkdir()
    (nested_ignored_dir / "has_imports.py").write_text(import_content)

    should_check = [
        "/has_imports.py",
        "/nested_dir/has_imports.py",
        "/git_project0/has_imports.py",
        "/git_project1/has_imports.py",
        "/git_project1/nested_dir/has_imports.py",
    ]

    out, error = main_check([str(tmp_path), "--skip-gitignore", "--filter-files", "--check"])

    if os.name == "nt":
        should_check = [sc.replace("/", "\\") for sc in should_check]

    assert all(f"{tmp_path}{file}" in error for file in should_check)

    out, error = main_check([str(tmp_path), "--skip-gitignore", "--filter-files"])

    assert all(f"{tmp_path}{file}" in out for file in should_check)

    # Should work when git project contains symlinks

    if os.name != "nt":
        (git_project0 / "has_imports_ignored.py").write_text(import_content)
        (git_project0 / "has_imports.py").write_text(import_content)
        (tmp_path / "has_imports.py").write_text(import_content)
        (tmp_path / "nested_dir" / "has_imports.py").write_text(import_content)
        (git_project0 / "ignore_link.py").symlink_to(tmp_path / "has_imports.py")
        (git_project0 / "ignore_link").symlink_to(tmp_path / "nested_dir")
        gitignore = git_project0 / ".gitignore"
        gitignore.write_text(gitignore.read_text() + "ignore_link.py\nignore_link")

        out, error = main_check(
            [str(git_project0), "--skip-gitignore", "--filter-files", "--check"]
        )

        should_check = ["/git_project0/has_imports.py"]

        assert all(f"{tmp_path}{file}" in error for file in should_check)

        out, error = main_check([str(git_project0), "--skip-gitignore", "--filter-files"])

        assert all(f"{tmp_path}{file}" in out for file in should_check)


def test_gitignore_skips_ignored_folder(tmp_path: Path) -> None:
    """Ignored folders are skipped as a whole instead of being walked file by file.
    See: https://github.com/PyCQA/isort/issues/1912
    """
    subprocess.run(["git", "init", str(tmp_path)])
    (tmp_path / ".gitignore").write_text("ignored_dir/\n")
    for folder in ("ignored_dir", "ignored_dir/nested", "kept_dir/nested"):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "has_imports.py").write_text("import b\nimport a\n")

    config = Config(skip_gitignore=True)
    assert config.is_skipped(tmp_path / "ignored_dir")
    assert config.is_skipped(tmp_path / "ignored_dir" / "nested")
    assert not config.is_skipped(tmp_path / "kept_dir")
    assert not config.is_skipped(tmp_path / "kept_dir" / "nested")


def test_multiple_configs(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    # Ensure that --resolve-all-configs flag resolves multiple configs correctly
    # and sorts files corresponding to their nearest config

    setup_cfg = """
[isort]
from_first=True
"""

    pyproject_toml = """
[tool.isort]
no_inline_sort = \"True\"
"""

    isort_cfg = """
[settings]
force_single_line=True
"""

    broken_isort_cfg = """
[iaort_confg]
force_single_line=True
"""

    dir1 = tmp_path / "subdir1"
    dir2 = tmp_path / "subdir2"
    dir3 = tmp_path / "subdir3"
    dir4 = tmp_path / "subdir4"

    dir1.mkdir()
    dir2.mkdir()
    dir3.mkdir()
    dir4.mkdir()

    setup_cfg_file = dir1 / "setup.cfg"
    setup_cfg_file.write_text(setup_cfg, "utf-8")

    pyproject_toml_file = dir2 / "pyproject.toml"
    pyproject_toml_file.write_text(pyproject_toml, "utf-8")

    isort_cfg_file = dir3 / ".isort.cfg"
    isort_cfg_file.write_text(isort_cfg, "utf-8")

    broken_isort_cfg_file = dir4 / ".isort.cfg"
    broken_isort_cfg_file.write_text(broken_isort_cfg, "utf-8")

    import_section = """
from a import y, z, x
import b
"""

    file1 = dir1 / "file1.py"
    file1.write_text(import_section, "utf-8")

    file2 = dir2 / "file2.py"
    file2.write_text(import_section, "utf-8")

    file3 = dir3 / "file3.py"
    file3.write_text(import_section, "utf-8")

    file4 = dir4 / "file4.py"
    file4.write_text(import_section, "utf-8")

    file5 = tmp_path / "file5.py"
    file5.write_text(import_section, "utf-8")

    main.main([str(tmp_path), "--resolve-all-configs", "--cr", str(tmp_path), "--verbose"])
    out, _ = capsys.readouterr()

    assert f"{setup_cfg_file} used for file {file1}" in out
    assert f"{pyproject_toml_file} used for file {file2}" in out
    assert f"{isort_cfg_file} used for file {file3}" in out
    assert f"default used for file {file4}" in out
    assert f"default used for file {file5}" in out

    assert (
        file1.read_text()
        == """
from a import x, y, z
import b
"""
    )

    assert (
        file2.read_text()
        == """
import b
from a import y, z, x
"""
    )
    assert (
        file3.read_text()
        == """
import b
from a import x
from a import y
from a import z
"""
    )
    assert (
        file4.read_text()
        == """
import b
from a import x, y, z
"""
    )

    assert (
        file5.read_text()
        == """
import b
from a import x, y, z
"""
    )

    # Ensure that --resolve-all-config flags works with --check

    file6 = dir1 / "file6.py"
    file6.write_text(
        """
import b
from a import x, y, z
    """
    )

    with pytest.raises(SystemExit):
        main.main([str(tmp_path), "--resolve-all-configs", "--cr", str(tmp_path), "--check"])

    _, err = capsys.readouterr()

    assert f"{file6} Imports are incorrectly sorted and/or formatted" in err


def test_multiple_src_paths(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """
    Ensure that isort has consistent behavior with multiple source paths
    """

    tests_module = tmp_path / "tests"
    app_module = tmp_path / "app"

    tests_module.mkdir()
    app_module.mkdir()

    pyproject_toml = tmp_path / "pyproject.toml"
    pyproject_toml.write_text(
        """
[tool.isort]
profile = "black"
src_paths = ["app", "tests"]
auto_identify_namespace_packages = false
""",
        "utf-8",
    )
    file = tmp_path / "file.py"
    file.write_text(
        """
from app.something import something
from tests.something import something_else
""",
        "utf-8",
    )

    for _ in range(10):  # To ensure isort has consistent results in multiple runs
        main.main([str(tmp_path), "--verbose"])
        out, _ = capsys.readouterr()

        assert (
            file.read_text()
            == """
from app.something import something
from tests.something import something_else
"""
        )
        assert "from-type place_module for tests.something returned FIRSTPARTY" in out


def test_cli_src_path_glob_pattern(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    service_a_src = tmp_path / "service_a" / "src"
    service_a_src.mkdir(parents=True)
    service_b_src = tmp_path / "service_b" / "src"
    service_b_src.mkdir(parents=True)
    (tmp_path / "file.py").write_text("import os\n", "utf-8")

    monkeypatch.chdir(tmp_path)

    main.main([".", "--src", "*/src/", "--show-config"])
    out, _ = capsys.readouterr()
    config = json.loads(out)
    src_paths = set(config["src_paths"])

    assert str(service_a_src) in src_paths
    assert str(service_b_src) in src_paths


@pytest.mark.parametrize("pattern", ["*/src/", "**/src/"])
def test_cli_absolute_src_path_glob(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], pattern: str
) -> None:
    source = tmp_path / "service a" / "src"
    source.mkdir(parents=True)
    file = tmp_path / "file.py"
    file.write_text("import os\n", "utf-8")
    main.main([str(file), "--src", str(tmp_path / pattern), "--show-config"])
    config = json.loads(capsys.readouterr().out)
    assert config["src_paths"] == [str(source)]
