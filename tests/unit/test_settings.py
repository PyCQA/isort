import os
import sys
from pathlib import Path
from typing import Any

import pytest

from isort import code, exceptions, place_module, settings
from isort.settings import Config
from isort.wrap_modes import WrapModes


@pytest.mark.parametrize("option", ["skip", "extend_skip", "skip_glob", "extend_skip_glob"])
@pytest.mark.parametrize("input_type", ["list", "string", "iterator", "frozenset"])
def test_derived_config_collection_skip_overrides(
    tmp_path: Path, option: str, input_type: str
) -> None:
    vendor = tmp_path / "vendor"
    vendor.mkdir()
    ignored = vendor / "module.py"
    ignored.touch()
    retained = tmp_path / "retained.py"
    retained.touch()
    pattern = "vendor/*.py" if option.endswith("glob") else "vendor"
    values: Any = [pattern]
    if input_type == "string":
        values = pattern
    elif input_type == "iterator":
        values = iter(values)
    elif input_type == "frozenset":
        values = frozenset(values)
    overrides: dict[str, Any] = {option: values}
    base = Config(skip=["base_skip"], directory=str(tmp_path), line_length=100)
    derived = Config(config=base, **overrides)

    assert derived.is_skipped(ignored)
    assert not derived.is_skipped(retained)
    assert derived.line_length == 100
    assert base.skip == frozenset({"base_skip"})


@pytest.mark.parametrize("input_type", ["list", "string", "iterator", "frozenset"])
def test_derived_config_known_module_overrides(input_type: str) -> None:
    values: Any = ["my_app", "second_app"]
    if input_type == "string":
        values = "my_app, second_app"
    elif input_type == "iterator":
        values = iter(values)
    elif input_type == "frozenset":
        values = frozenset(values)
    derived = Config(config=Config(), known_first_party=values, src_paths=())
    assert place_module("my_app", config=derived) == "FIRSTPARTY"
    assert place_module("second_app", config=derived) == "FIRSTPARTY"
    assert place_module("unrelated", config=derived) == "THIRDPARTY"


def test_derived_config_does_not_retain_mutable_known_input() -> None:
    names = ["my_app"]
    derived = Config(config=Config(), known_first_party=names, src_paths=())
    names.append("unrelated")
    assert place_module("unrelated", config=derived) == "THIRDPARTY"


def test_derived_config_keeps_force_to_top_set_ordering() -> None:
    derived = Config(config=Config(), force_to_top={"z_module", "a_module"})
    assert derived.force_to_top == ("a_module", "z_module")


class TestConfig:
    instance = Config()

    def test_init(self) -> None:
        assert Config()

    def test_init_unsupported_settings_fails_gracefully(self) -> None:
        with pytest.raises(exceptions.UnsupportedSettings):
            Config(apply=True)
        with pytest.raises(exceptions.UnsupportedSettings) as error:
            Config(apply=True)
        assert error.value.unsupported_settings == {"apply": {"value": True, "source": "runtime"}}

    def test_known_settings(self) -> None:
        assert Config(known_third_party=["one"]).known_third_party == frozenset({"one"})
        assert Config(known_thirdparty=["two"]).known_third_party == frozenset({"two"})
        assert Config(
            known_third_party=["one"], known_thirdparty=["two"]
        ).known_third_party == frozenset({"one"})

    def test_known_patterns_reuse_compiled_entries(self) -> None:
        first = Config(known_first_party=["my_package*"])
        second = Config(known_first_party=["my_package*"])
        first_entry = first.known_patterns[0]
        second_entry = second.known_patterns[0]

        assert first.known_patterns is not second.known_patterns
        assert first_entry is second_entry
        assert first_entry[0].match("my_package_extra")
        assert first_entry[1] == "FIRSTPARTY"

        first.known_patterns.clear()
        assert place_module("my_package_extra", config=second) == "FIRSTPARTY"
        third_party = Config(known_third_party=["my_package*"])
        assert place_module("my_package_extra", config=third_party) == "THIRDPARTY"

    def test_known_patterns_refresh_directory_entries_for_new_config(self, tmp_path: Path) -> None:
        vendor = tmp_path / "vendor"
        vendor.mkdir()
        (vendor / "original_package").mkdir()
        known_packages = [f"vendor{os.sep}"]
        first = Config(directory=str(tmp_path), known_first_party=known_packages)
        assert place_module("original_package", config=first) == "FIRSTPARTY"
        assert place_module("added_package", config=first) == "THIRDPARTY"

        (vendor / "added_package").mkdir()
        second = Config(directory=str(tmp_path), known_first_party=known_packages)
        assert place_module("added_package", config=second) == "FIRSTPARTY"

    def test_multi_value_setting_provided_as_string(self) -> None:
        """A single string holds a separated list of items for list-like settings.

        Previously such a value was iterated over character by character, which silently made
        the documented `no_lines_before` of the `appnexus` profile a no-op.
        """
        assert Config(no_lines_before="LOCALFOLDER").no_lines_before == frozenset({"LOCALFOLDER"})
        assert Config(no_lines_before="future,stdlib").no_lines_before == frozenset(
            {"future", "stdlib"}
        )
        assert Config(profile="appnexus").no_lines_before == frozenset({"LOCALFOLDER"})
        assert Config(sections="STDLIB,FIRSTPARTY").sections == ("STDLIB", "FIRSTPARTY")

        source = "import os\n\nimport app\n\nimport app_mod\n\nfrom . import local\n"
        assert (
            code(
                source,
                profile="appnexus",
                known_first_party=["app"],
                known_application=["app_mod"],
            )
            == "import os\n\nimport app\n\nimport app_mod\nfrom . import local\n"
        )

    def test_invalid_settings_path(self) -> None:
        with pytest.raises(exceptions.InvalidSettingsPath):
            Config(settings_path="this_couldnt_possibly_actually_exists/could_it")

    def test_invalid_pyversion(self) -> None:
        with pytest.raises(ValueError, match=r"The python version 10 is not supported."):
            Config(py_version=10)

    def test_invalid_profile(self) -> None:
        with pytest.raises(exceptions.ProfileDoesNotExist):
            Config(profile="blackandwhitestylemixedwithpep8")

    @pytest.mark.parametrize(
        ("indent", "expected"),
        [
            ("tab", "\t"),
            ("Tab", "\t"),
            ('"tab"', "\t"),
            ("\t", "\t"),
            ("\\t", "\t"),
            ("\\t\\t", "\t\t"),
            ("2", "  "),
            ("'  '", "  "),
        ],
    )
    def test_indent(self, indent: str, expected: str) -> None:
        assert Config(indent=indent).indent == expected

    def test_indent_escaped_tab_in_config_file(self, tmp_path: Path) -> None:
        (tmp_path / ".isort.cfg").write_text("[settings]\nindent=\\t\n", encoding="utf8")
        assert Config(settings_path=str(tmp_path)).indent == "\t"

    def test_is_skipped(self) -> None:
        assert Config().is_skipped(Path("C:\\path\\isort.py"))
        assert Config(skip=["/path/isort.py"]).is_skipped(Path("C:\\path\\isort.py"))

    @pytest.mark.parametrize("skip_path", ["src/resources.py", "src\\resources.py"])
    def test_skip_relative_existing_file_path(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        skip_path: str,
    ) -> None:
        target = tmp_path / "src" / "resources.py"
        target.parent.mkdir()
        target.touch()
        other = tmp_path / "other" / "resources.py"
        other.parent.mkdir()
        other.touch()
        monkeypatch.chdir(tmp_path)

        config = Config(skip=[skip_path])
        extended_config = Config(extend_skip=[skip_path])
        cached_skips = config.posix_skips
        cached_extended_skips = extended_config.posix_skips

        assert config.is_skipped(target)
        assert config.is_skipped(target.relative_to(tmp_path))
        assert not config.is_skipped(other)
        assert config.posix_skips is cached_skips
        assert extended_config.is_skipped(target)
        assert extended_config.is_skipped(target.relative_to(tmp_path))
        assert not extended_config.is_skipped(other)
        assert extended_config.posix_skips is cached_extended_skips

    @pytest.mark.parametrize("separator", ["/", "\\"])
    def test_skip_absolute_existing_file_path(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        separator: str,
    ) -> None:
        target = tmp_path / "src" / "resources.py"
        target.parent.mkdir()
        target.touch()
        other = tmp_path / "other" / "resources.py"
        other.parent.mkdir()
        other.touch()
        monkeypatch.chdir(tmp_path)
        skip_path = target.as_posix().replace("/", separator)
        config = Config(skip=[skip_path])
        extended_config = Config(extend_skip=[skip_path])

        assert config.is_skipped(target)
        assert config.is_skipped(target.relative_to(tmp_path))
        assert not config.is_skipped(other)
        assert extended_config.is_skipped(target)
        assert extended_config.is_skipped(target.relative_to(tmp_path))
        assert not extended_config.is_skipped(other)

    @pytest.mark.parametrize("skip_path", ["src/generated", "src\\generated"])
    def test_skip_relative_existing_directory_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, skip_path: str
    ) -> None:
        target = tmp_path / "src" / "generated"
        target.mkdir(parents=True)
        other = tmp_path / "other" / "generated"
        other.mkdir(parents=True)
        monkeypatch.chdir(tmp_path)
        config = Config(skip=[skip_path])
        extended_config = Config(extend_skip=[skip_path])

        assert config.is_skipped(target)
        assert not config.is_skipped(other)
        assert extended_config.is_skipped(target)
        assert not extended_config.is_skipped(other)

    @pytest.mark.parametrize("separator", ["/", "\\"])
    def test_skip_absolute_existing_directory_path(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, separator: str
    ) -> None:
        target = tmp_path / "src" / "generated"
        target.mkdir(parents=True)
        other = tmp_path / "other" / "generated"
        other.mkdir(parents=True)
        monkeypatch.chdir(tmp_path)
        skip_path = target.as_posix().replace("/", separator)
        config = Config(skip=[skip_path])
        extended_config = Config(extend_skip=[skip_path])

        assert config.is_skipped(target)
        assert not config.is_skipped(other)
        assert extended_config.is_skipped(target)
        assert not extended_config.is_skipped(other)

    @pytest.mark.parametrize("skip_name", ["src", "resources.py"])
    def test_skip_path_components(self, tmp_path: Path, skip_name: str) -> None:
        target = tmp_path / "src" / "resources.py"
        target.parent.mkdir()
        target.touch()
        other = tmp_path / "other.py"
        other.touch()
        config = Config(skip=[skip_name])
        extended_config = Config(extend_skip=[skip_name])

        assert config.is_skipped(target)
        assert not config.is_skipped(other)
        assert extended_config.is_skipped(target)
        assert not extended_config.is_skipped(other)

    def test_skip_path_preserves_drive(self, tmp_path: Path) -> None:
        target = tmp_path / "resources.py"
        target.touch()
        other_drive = "D:" if target.drive.upper() == "C:" else "C:"
        other_path = other_drive + target.as_posix()[2:]

        assert Config(skip=[target.as_posix()]).is_skipped(target)
        assert not Config(skip=[other_path]).is_skipped(target)
        assert Config(extend_skip=[target.as_posix()]).is_skipped(target)
        assert not Config(extend_skip=[other_path]).is_skipped(target)

    @pytest.mark.skipif(os.sep != "/", reason="POSIX paths can contain literal backslashes")
    def test_skip_path_preserves_literal_backslash(self, tmp_path: Path) -> None:
        target = tmp_path / "generated\\legacy" / "resources.py"
        target.parent.mkdir()
        target.touch()

        assert Config(skip=[str(target)]).is_skipped(target)
        assert Config(extend_skip=[str(target)]).is_skipped(target)

    def test_is_supported_filetype(self) -> None:
        assert self.instance.is_supported_filetype("file.py")
        assert self.instance.is_supported_filetype("file.pyi")
        assert self.instance.is_supported_filetype("file.pyx")
        assert self.instance.is_supported_filetype("file.pxd")
        assert not self.instance.is_supported_filetype("file.pyc")
        assert not self.instance.is_supported_filetype("file.txt")
        assert not self.instance.is_supported_filetype("file.pex")

    def test_is_supported_filetype_ioerror(self, tmp_path: Path) -> None:
        does_not_exist = tmp_path / "fake.txt"
        assert not self.instance.is_supported_filetype(str(does_not_exist))

    def test_is_supported_filetype_editor_backup(self, tmp_path: Path) -> None:
        path = tmp_path / "myscript~"
        path.write_text("#!/usr/bin/env python\n")
        assert not self.instance.is_supported_filetype(str(path))

    def test_is_supported_filetype_defaults(self, tmp_path: Path) -> None:
        assert self.instance.is_supported_filetype(str(tmp_path / "stub.pyi"))
        assert self.instance.is_supported_filetype(str(tmp_path / "source.py"))
        assert self.instance.is_supported_filetype(str(tmp_path / "source.pyx"))

    def test_is_supported_filetype_configuration(self, tmp_path: Path) -> None:
        config = Config(supported_extensions=("pyx",), blocked_extensions=("py",))
        assert config.is_supported_filetype(str(tmp_path / "stub.pyx"))
        assert not config.is_supported_filetype(str(tmp_path / "stub.py"))

    @pytest.mark.skipif(
        sys.platform == "win32", reason="cannot create fifo file on Windows platform"
    )
    def test_is_supported_filetype_fifo(self, tmp_path: Path) -> None:
        fifo_file = str(tmp_path / "fifo_file")
        os.mkfifo(fifo_file)
        assert not self.instance.is_supported_filetype(fifo_file)

    def test_src_paths_are_combined_and_deduplicated(self) -> None:
        src_paths = ["src", "tests"]
        src_full_paths = (Path(os.getcwd()) / f for f in src_paths)
        assert sorted(Config(src_paths=src_paths * 2).src_paths) == sorted(src_full_paths)

    def test_src_paths_supports_glob_expansion(self, tmp_path: Path) -> None:
        libs = tmp_path / "libs"
        libs.mkdir()
        requests = libs / "requests"
        requests.mkdir()
        beautifulpasta = libs / "beautifulpasta"
        beautifulpasta.mkdir()
        assert sorted(Config(directory=tmp_path, src_paths=["libs/*"]).src_paths) == sorted(
            (beautifulpasta, requests)
        )

    @pytest.mark.parametrize("absolute", [False, True])
    @pytest.mark.parametrize("as_path", [False, True])
    @pytest.mark.parametrize("pattern", ["libs/*/src", "libs/**/src", "libs/missing*/src"])
    def test_absolute_or_relative_src_globs(
        self, tmp_path: Path, absolute: bool, as_path: bool, pattern: str
    ) -> None:
        first = tmp_path / "libs" / "one" / "src"
        second = tmp_path / "libs" / "group" / "two" / "src"
        for directory, module in ((first, "glob_first_app"), (second, "glob_second_app")):
            (directory / module).mkdir(parents=True)
            (directory / module / "__init__.py").touch()
        value = str(tmp_path / pattern) if absolute else pattern
        config = Config(directory=tmp_path, src_paths=[Path(value) if as_path else value])
        expected = [] if "missing" in pattern else [first]
        if "**" in pattern:
            expected.append(second)
        assert set(config.src_paths) == set(expected)
        assert place_module("glob_first_app", config=config) == (
            "FIRSTPARTY" if first in expected else "THIRDPARTY"
        )
        assert place_module("glob_second_app", config=config) == (
            "FIRSTPARTY" if second in expected else "THIRDPARTY"
        )

    @pytest.mark.parametrize("as_path", [False, True])
    def test_external_src_glob_is_deduplicated(self, tmp_path: Path, as_path: bool) -> None:
        project = tmp_path / "project"
        project.mkdir()
        source = tmp_path / "external libs" / "one" / "src"
        source.mkdir(parents=True)
        pattern = tmp_path / "external libs" / "*" / "src"
        value = pattern if as_path else str(pattern)
        config = Config(directory=project, src_paths=[value, value, str(source)])
        assert config.src_paths == (source,)

    @pytest.mark.parametrize("absolute", [False, True])
    def test_src_glob_retains_directory_only_suffix(self, tmp_path: Path, absolute: bool) -> None:
        directory = tmp_path / "libs" / "one"
        directory.mkdir(parents=True)
        (tmp_path / "libs" / "file.py").touch()
        pattern = str(tmp_path / "libs") + "/*/" if absolute else "libs/*/"
        assert Config(directory=tmp_path, src_paths=[pattern]).src_paths == (directory,)

    def test_deprecated_multi_line_output(self) -> None:
        assert Config(multi_line_output=6).multi_line_output == WrapModes.VERTICAL_GRID_GROUPED  # noqa


def test_as_list() -> None:
    assert settings._as_list([" one "]) == ["one"]
    assert settings._as_list("one,two") == ["one", "two"]


def test_known_pattern_directory_with_forward_slash(tmp_path: Path) -> None:
    """A known_* entry ending in "/" names a directory of packages on every platform,
    including Windows, where os.path.sep is a backslash.
    """
    (tmp_path / "vendor" / "foo").mkdir(parents=True)
    (tmp_path / "vendor" / "bar").mkdir()
    (tmp_path / "plugins" / "baz").mkdir(parents=True)
    (tmp_path / ".isort.cfg").write_text(
        "[isort]\n"
        "known_first_party = vendor/\n"
        "known_plugins = plugins/\n"
        "sections = FUTURE,STDLIB,THIRDPARTY,PLUGINS,FIRSTPARTY,LOCALFOLDER\n",
        "utf8",
    )

    config = Config(settings_path=str(tmp_path))
    assert config.known_other["plugins"] == frozenset({f"{tmp_path.as_posix()}/plugins/"})
    assert place_module("foo", config=config) == "FIRSTPARTY"
    assert place_module("bar", config=config) == "FIRSTPARTY"
    assert place_module("baz", config=config) == "PLUGINS"


def test_known_pattern_with_escaped_dot_is_kept(tmp_path: Path) -> None:
    """Only directory entries get "/" separators: a backslash in a module pattern
    escapes a regex character, also on Windows.
    """
    (tmp_path / ".isort.cfg").write_text("[isort]\nknown_first_party = foo\\.bar\n", "utf8")

    config = Config(settings_path=str(tmp_path))
    assert config.known_first_party == frozenset({"foo\\.bar"})
    assert place_module("foo.bar", config=config) == "FIRSTPARTY"


def _write_simple_settings(tmp_file: Path) -> None:
    tmp_file.write_text(
        """
[isort]
force_grid_wrap=true
""",
        "utf8",
    )


def test_find_config(tmp_path: Path) -> None:
    tmp_config = tmp_path / ".isort.cfg"

    # can't find config if it has no relevant section
    tmp_config.write_text(
        """
[section]
force_grid_wrap=true
""",
        "utf8",
    )
    assert not settings._find_config(str(tmp_path))[1]

    # or if it is malformed
    tmp_config.write_text("""arstoyrsyan arienrsaeinrastyngpuywnlguyn354q^%$)(%_)@$""", "utf8")
    assert not settings._find_config(str(tmp_path))[1]

    # can when it has either a file format, or generic relevant section
    _write_simple_settings(tmp_config)
    assert settings._find_config(str(tmp_path))[1]


def test_find_config_deep(tmp_path: Path) -> None:
    # can't find config if it is further up than MAX_CONFIG_SEARCH_DEPTH
    dirs = [f"dir{i}" for i in range(settings.MAX_CONFIG_SEARCH_DEPTH + 1)]
    tmp_dirs = tmp_path.joinpath(*dirs)
    tmp_dirs.mkdir(parents=True)
    tmp_config = tmp_path / "dir0" / ".isort.cfg"
    _write_simple_settings(tmp_config)
    assert not settings._find_config(str(tmp_dirs))[1]
    # but can find config if it is MAX_CONFIG_SEARCH_DEPTH up
    one_parent_up = os.path.split(str(tmp_dirs))[0]
    assert settings._find_config(one_parent_up)[1]


@pytest.mark.parametrize(
    ("marker", "is_directory", "is_repository"),
    [
        (".git", True, True),
        (".git", False, True),
        (".hg", True, True),
        (".hg", False, False),
        (None, False, False),
    ],
)
def test_find_config_stops_at_repository_boundary(
    tmp_path: Path, marker: str | None, is_directory: bool, is_repository: bool
) -> None:
    outer_config = tmp_path / ".isort.cfg"
    _write_simple_settings(outer_config)
    project = tmp_path / "project"
    nested = project / "nested"
    nested.mkdir(parents=True)
    if is_directory and marker is not None:
        (project / marker).mkdir()
    elif marker:
        (project / marker).write_text("gitdir: ../main/.git/worktrees/project\n", encoding="utf8")

    root, config = settings._find_config(str(nested))
    if is_repository:
        assert root == str(project)
        assert config == {}
    else:
        assert root == str(tmp_path)
        assert config["source"] == str(outer_config)


@pytest.mark.parametrize("config_location", ["outer", "project", "nested"])
def test_find_config_in_git_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, config_location: str
) -> None:
    outer_config = tmp_path / ".isort.cfg"
    outer_config.write_text("[settings]\nline_length = 42\n", encoding="utf8")
    project = tmp_path / "project"
    nested = project / "nested"
    nested.mkdir(parents=True)
    (project / ".git").write_text("gitdir: ../main/.git/worktrees/project\n", encoding="utf8")
    (project / "local_module.py").touch()
    monkeypatch.chdir(project)

    if config_location != "outer":
        config_directory = project if config_location == "project" else nested
        config_file = config_directory / ".isort.cfg"
        config_file.write_text("[settings]\nline_length = 88\n", encoding="utf8")
        assert settings._find_config(str(nested))[1]["source"] == str(config_file)
    else:
        config = Config(settings_path=str(nested))
        assert config.line_length == settings.DEFAULT_CONFIG.line_length
        assert place_module("local_module", config=config) == "FIRSTPARTY"
        source = "import third_party\n\nimport local_module\n"
        assert code(source, config=config) == source


def test_get_config_data(tmp_path: Path) -> None:
    test_config = tmp_path / "test_config.editorconfig"
    test_config.write_text(
        """
root = true

[*.{js,py}]
indent_style=tab
indent_size=tab

[*.py]
force_grid_wrap=false
comment_prefix="text"

[*.{java}]
indent_style = space
""",
        "utf8",
    )
    loaded_settings = settings._get_config_data(
        str(test_config), sections=settings.CONFIG_SECTIONS[".editorconfig"]
    )
    assert loaded_settings
    assert loaded_settings["comment_prefix"] == "text"
    assert loaded_settings["force_grid_wrap"] == 0
    assert loaded_settings["indent"] == "\t"
    assert isinstance(loaded_settings["source"], str)
    assert str(tmp_path) in loaded_settings["source"]


@pytest.mark.parametrize(
    ("indent_lines", "expected"),
    [
        ("", "\t"),
        ("indent_size = 4\n", "\t"),
        ("indent_size = tab\n", "\t"),
        ("indent_size = tab\ntab_width = 4\n", "\t"),
        ("indent_size = 4\ntab_width = 4\n", "\t"),
        ("indent_size = 8\ntab_width = 4\n", "\t\t"),
        ("indent_size = 4\ntab_width = 3\n", "\t "),
        ("indent_size = 4\ntab_width = 8\n", "    "),
    ],
)
def test_editorconfig_tab_indent_follows_tab_width(
    tmp_path: Path, indent_lines: str, expected: str
) -> None:
    test_config = tmp_path / ".editorconfig"
    test_config.write_text(f"[*.py]\nindent_style = tab\n{indent_lines}", "utf8")
    loaded_settings = settings._get_config_data(
        str(test_config), sections=settings.CONFIG_SECTIONS[".editorconfig"]
    )
    assert loaded_settings["indent"] == expected


def test_editorconfig_without_sections(tmp_path: Path) -> None:
    test_config = tmp_path / "test_config.editorconfig"
    test_config.write_text("\nroot = true\n", "utf8")
    loaded_settings = settings._get_config_data(str(test_config), sections=("*.py",))
    assert not loaded_settings


def test_editorconfig_max_line_length_off(tmp_path: Path) -> None:
    """`max_line_length = off` is a supported .editorconfig setting and must map to
    an infinite line length instead of raising OverflowError when coerced to int.
    See: https://github.com/PyCQA/isort/issues/2815
    """
    test_config = tmp_path / ".editorconfig"
    test_config.write_text(
        """
root = true

[*.py]
indent_style = space
max_line_length = off
""",
        "utf8",
    )
    loaded_settings = settings._get_config_data(
        str(test_config), sections=settings.CONFIG_SECTIONS[".editorconfig"]
    )
    assert loaded_settings["line_length"] == float("inf")

    config = Config(settings_path=str(tmp_path))
    assert config.line_length == float("inf")
    # The whole file must not be discarded, so other settings still apply
    assert config.indent == "    "

    # An import that would otherwise wrap stays on a single line
    assert (
        code(
            "from xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx import aaaa, bbbb, cccc\n",
            config=config,
        )
        == "from xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx import aaaa, bbbb, cccc\n"
    )


def test_line_length_accepts_infinity() -> None:
    """The runtime/API path must not crash on a non-integral float line_length."""
    config = Config(line_length=float("inf"))
    assert config.line_length == float("inf")
    assert (
        code("from xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx import aaa, bbb, ccc\n", config=config)
        == "from xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx import aaa, bbb, ccc\n"
    )


def test_other_int_settings_still_coerce() -> None:
    """The float exemption is only for line_length; other int settings stay strict."""
    config = Config(lines_between_types=1.5, force_grid_wrap=2.0)
    assert config.lines_between_types == 1
    assert config.force_grid_wrap == 2


def test_get_config_data_with_toml_and_utf8(tmp_path: Path) -> None:
    test_config = tmp_path / "pyproject.toml"
    # Exception: UnicodeDecodeError: 'gbk' codec can't decode byte 0x84 in position 57
    test_config.write_text(
        """
[project]
description = "基于FastAPI + Mysql的 TodoList"  # Exception: UnicodeDecodeError
name = "TodoList"
version = "0.1.0"

[tool.isort]
multi_line_output = 3

""",
        "utf8",
    )
    loaded_settings = settings._get_config_data(
        str(test_config), sections=settings.CONFIG_SECTIONS["pyproject.toml"]
    )
    assert loaded_settings
    assert isinstance(loaded_settings["source"], str)
    assert str(tmp_path) in loaded_settings["source"]


def test_as_bool() -> None:
    assert settings._as_bool("TrUe") is True
    assert settings._as_bool("true") is True
    assert settings._as_bool("t") is True
    assert settings._as_bool("FALSE") is False
    assert settings._as_bool("faLSE") is False
    assert settings._as_bool("f") is False
    with pytest.raises(ValueError, match="invalid truth value"):
        settings._as_bool("")
    with pytest.raises(ValueError, match="invalid truth value falsey"):
        settings._as_bool("falsey")
    with pytest.raises(ValueError, match="invalid truth value truthy"):
        settings._as_bool("truthy")


def test_find_all_configs_ignores_settings_path_overrides(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    (project / ".isort.cfg").write_text("[settings]\nprofile=black\n", "utf-8")

    config_trie = settings.find_all_configs(
        str(tmp_path),
        {
            "line_length": 100,
            "settings_path": str(tmp_path),
            "settings_file": str(tmp_path / "other.cfg"),
        },
    )

    project_config = config_trie.search(str(project / "test.py"))[1]
    assert project_config["profile"] == "black"
    assert project_config["line_length"] == 100
    assert "settings_path" not in project_config
    assert "settings_file" not in project_config

    assert config_trie.search(str(tmp_path / "test.py")) == ("default", {"line_length": 100})


def test_find_all_configs(tmp_path: Path) -> None:
    setup_cfg = """
[isort]
profile=django
"""

    pyproject_toml = """
[tool.isort]
profile = "hug"
"""

    isort_cfg = """
[settings]
profile=black
"""

    pyproject_toml_broken = """
[tool.isorts]
something = nothing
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

    pyproject_toml_file_broken = dir4 / "pyproject.toml"
    pyproject_toml_file_broken.write_text(pyproject_toml_broken, "utf-8")

    config_trie = settings.find_all_configs(str(tmp_path))

    config_info_1 = config_trie.search(str(dir1 / "test1.py"))
    assert config_info_1[0] == str(setup_cfg_file)
    assert config_info_1[0] == str(setup_cfg_file)
    assert config_info_1[1]["profile"] == "django"

    config_info_2 = config_trie.search(str(dir2 / "test2.py"))
    assert config_info_2[0] == str(pyproject_toml_file)
    assert config_info_2[0] == str(pyproject_toml_file)
    assert config_info_2[1]["profile"] == "hug"

    config_info_3 = config_trie.search(str(dir3 / "test3.py"))
    assert config_info_3[0] == str(isort_cfg_file)
    assert config_info_3[0] == str(isort_cfg_file)
    assert config_info_3[1]["profile"] == "black"

    config_info_4 = config_trie.search(str(tmp_path / "file4.py"))
    assert config_info_4[0] == "default"


@pytest.mark.parametrize(
    ("comment_prefix", "comment", "expected"),
    [
        ("", "#region Standard Library", "#region Standard Library"),
        ("   ", "#region Standard Library", "#region Standard Library"),
        ("  #", "Standard Library", "# Standard Library"),
        (" #", "Standard Library", "# Standard Library"),
        ("# ", "Standard Library", "# Standard Library"),
        ("#\t", "Standard Library", "#\tStandard Library"),
        ("##", "Standard Library", "## Standard Library"),
        ("## ", "Standard Library", "## Standard Library"),
    ],
)
def test_format_section_comment(comment_prefix: str, comment: str, expected: str) -> None:
    assert settings.format_section_comment(comment_prefix, comment) == expected


def test_section_comments_respect_comment_prefix() -> None:
    config = Config(
        comment_prefix="",
        import_heading_stdlib="#region Standard Library",
        import_heading_thirdparty="",
        import_footer_stdlib="#endregion Standard Library",
        import_footer_thirdparty="",
    )
    assert config.section_comments == ("#region Standard Library",)
    assert config.section_comments_end == ("#endregion Standard Library",)

    prefixed = Config(
        comment_prefix="##",
        import_heading_stdlib="Standard Library",
        import_footer_stdlib="Standard Library End",
    )
    assert prefixed.section_comments == ("## Standard Library",)
    assert prefixed.section_comments_end == ("## Standard Library End",)
