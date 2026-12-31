"""Tests for the isort import placement module"""

from functools import partial
from pathlib import Path

import pytest

import isort
from isort import place, sections
from isort.settings import Config


@pytest.mark.parametrize(
    ("pattern", "name", "matches"),
    [
        ("acme_v?", "acme_v", False),
        ("acme_v?", "acme_v1", True),
        ("acme_v?", "acme_v12", False),
        ("acme_v?", "acme_v.child", False),
        ("acme_v?", "acme_v1.child", True),
        ("acme_??", "acme_", False),
        ("acme_??", "acme_a", False),
        ("acme_??", "acme_ab", True),
        ("acme_*?", "acme_", False),
        ("acme_*?", "acme_a", True),
        ("acme_*?", "acme_abc", True),
        ("acme_v?", "acme_vπ", True),
    ],
)
@pytest.mark.parametrize("section", ["FIRSTPARTY", "CUSTOM"])
def test_known_question_mark_requires_one_character(
    pattern: str, name: str, matches: bool, section: str
) -> None:
    if section == "FIRSTPARTY":
        config = Config(known_first_party=[pattern], src_paths=())
    else:
        config = Config(
            known_custom=[pattern],
            src_paths=(),
            sections=("FUTURE", "STDLIB", "THIRDPARTY", "FIRSTPARTY", "CUSTOM", "LOCALFOLDER"),
        )
    assert place.module(name, config) == (section if matches else "THIRDPARTY")


def test_known_question_mark_import_grouping() -> None:
    assert (
        isort.code("import acme_v1\nimport acme_v\n", known_first_party=["acme_v?"], src_paths=())
        == "import acme_v\n\nimport acme_v1\n"
    )


def test_module(src_path: Path) -> None:
    place_tester = partial(place.module, config=Config(src_paths=[src_path]))
    assert place_tester("isort") == sections.FIRSTPARTY
    assert place_tester("os") == sections.STDLIB
    assert place_tester(".deprecated") == sections.LOCALFOLDER
    assert place_tester("__future__") == sections.FUTURE
    assert place_tester("hug") == sections.THIRDPARTY


def test_extra_standard_library(src_path: Path) -> None:
    place_tester = partial(
        place.module, config=Config(src_paths=[src_path], extra_standard_library=["hug"])
    )
    assert place_tester("os") == sections.STDLIB
    assert place_tester("hug") == sections.STDLIB


def test_no_standard_library_placement() -> None:
    assert place.module_with_reason(
        "pathlib", config=Config(sections=["THIRDPARTY"], default_section="THIRDPARTY")
    ) == ("THIRDPARTY", "Default option in Config or universal default.")
    assert place.module("pathlib") == "STDLIB"


def test_namespace_package_placement(examples_path: Path) -> None:
    namespace_examples = examples_path / "namespaces"

    implicit = namespace_examples / "implicit"
    pkg_resource = namespace_examples / "pkg_resource"
    pkgutil = namespace_examples / "pkgutil"
    for namespace_test in (implicit, pkg_resource, pkgutil):
        print(namespace_test)
        config = Config(settings_path=namespace_test)
        no_namespaces = Config(settings_path=namespace_test, auto_identify_namespace_packages=False)
        namespace_override = Config(settings_path=namespace_test, known_firstparty=["root.name"])
        assert place.module("root.name", config=config) == "THIRDPARTY"
        assert place.module("root.nested", config=config) == "FIRSTPARTY"
        assert place.module("root.name", config=no_namespaces) == "FIRSTPARTY"
        assert place.module("root.name", config=namespace_override) == "FIRSTPARTY"

    no_namespace = namespace_examples / "none"
    almost_implicit = namespace_examples / "almost-implicit"
    weird_encoding = namespace_examples / "weird_encoding"
    for lacks_namespace in (no_namespace, almost_implicit, weird_encoding):
        config = Config(settings_path=lacks_namespace)
        manual_namespace = Config(settings_path=lacks_namespace, namespace_packages=["root"])
        assert place.module("root.name", config=config) == "FIRSTPARTY"
        assert place.module("root.nested", config=config) == "FIRSTPARTY"
        assert place.module("root.name", config=manual_namespace) == "THIRDPARTY"
        assert place.module("root.nested", config=config) == "FIRSTPARTY"


def test_namespace_package_placement_across_source_roots(tmp_path: Path) -> None:
    first = tmp_path / "my_first_library"
    second = tmp_path / "my_second_library"
    for root, portion in ((first, "first"), (second, "second")):
        leaf = root / "my" / portion / "library"
        leaf.mkdir(parents=True)
        (leaf / "__init__.py").touch()

    for paths in ([first, second], [second, first]):
        config = Config(src_paths=paths)
        assert place.module("my.first.library", config) == sections.FIRSTPARTY
        assert place.module("my.second.library", config) == sections.FIRSTPARTY
        assert place.module("my.missing.library", config) == sections.THIRDPARTY

    single_root = Config(src_paths=[first])
    assert place.module("my.first.library", single_root) == sections.FIRSTPARTY
    assert place.module("my.second.library", single_root) == sections.THIRDPARTY
