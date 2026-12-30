import pytest

import isort
from isort import Config, parse

from .utils import isort_test


class TestParsing:
    """Verify that ``parse.file_contents`` correctly identifies lazy imports."""

    def test_lazy_straight_import_is_stored_in_lazy_straight_bucket(self) -> None:
        result = parse.file_contents("lazy import ast\n", Config())
        assert "ast" in result.imports["STDLIB"]["lazy_straight"]
        assert "ast" not in result.imports["STDLIB"]["straight"]

    def test_lazy_from_import_is_stored_in_lazy_from_bucket(self) -> None:
        result = parse.file_contents("lazy from dataclasses import dataclass\n", Config())
        assert "dataclasses" in result.imports["STDLIB"]["lazy_from"]
        assert "dataclasses" not in result.imports["STDLIB"]["from"]

    def test_eager_imports_are_stored_in_regular_buckets(self) -> None:
        result = parse.file_contents("import os\nfrom pathlib import Path\n", Config())
        assert "os" in result.imports["STDLIB"]["straight"]
        assert "pathlib" in result.imports["STDLIB"]["from"]

    def test_lazy_imports_are_placed_in_correct_section(self) -> None:
        """Lazy imports must be placed in the same section as their eager counterparts."""
        result = parse.file_contents(
            "lazy import ast\nlazy import requests\n",
            Config(known_third_party=["requests"]),
        )
        assert "ast" in result.imports["STDLIB"]["lazy_straight"]
        assert "requests" in result.imports["THIRDPARTY"]["lazy_straight"]


def test_lazy_straight_imports_come_after_eager() -> None:
    """lazy import lines follow all eager import lines within the section."""
    isort_test("lazy import ast\nimport os\n", "import os\nlazy import ast\n")


def test_lazy_from_imports_come_after_eager() -> None:
    """lazy from ... import lines follow all eager import lines within the section."""
    isort_test(
        "lazy from pathlib import Path\nfrom collections import defaultdict\n",
        "from collections import defaultdict\nlazy from pathlib import Path\n",
    )


def test_lazy_straight_sorted_alphabetically() -> None:
    """Multiple lazy straight imports are sorted alphabetically."""
    isort_test("lazy import shutil\nlazy import ast\n", "lazy import ast\nlazy import shutil\n")


def test_lazy_from_sorted_alphabetically() -> None:
    """Multiple lazy from imports are sorted alphabetically by module name."""
    isort_test(
        "lazy from pathlib import Path\nlazy from dataclasses import dataclass\n",
        "lazy from dataclasses import dataclass\nlazy from pathlib import Path\n",
    )


def test_ruff_reference_example() -> None:
    """Reproduce the canonical example from the ruff issue tracker.

    See https://github.com/astral-sh/ruff/issues/21305.
    """
    unsorted = (
        "lazy from dataclasses import dataclass\n"
        "import json\n"
        "import os\n"
        "import subprocess\n"
        "from collections import defaultdict\n"
        "from pathlib import Path\n"
        "from typing import Final\n"
        "lazy import ast\n"
        "lazy import shutil\n"
    )
    expected = (
        "import json\n"
        "import os\n"
        "import subprocess\n"
        "from collections import defaultdict\n"
        "from pathlib import Path\n"
        "from typing import Final\n"
        "lazy import ast\n"
        "lazy import shutil\n"
        "lazy from dataclasses import dataclass\n"
    )
    isort_test(unsorted, expected)


def test_lazy_imports_appear_after_eager_in_each_section_independently() -> None:
    """Each section gets its own eager-first / lazy-last grouping."""
    unsorted = "lazy import requests\nlazy import ast\nimport os\nimport requests\n"
    expected = "import os\nlazy import ast\n\nimport requests\nlazy import requests\n"
    isort_test(unsorted, expected, known_third_party=["requests"])


def test_lazy_import_with_alias() -> None:
    """``lazy import X as Y`` is supported and sorted correctly."""
    isort_test(
        "import os\nlazy import numpy as np\n",
        "import os\n\nlazy import numpy as np\n",
        known_third_party=["numpy"],
    )


def test_lazy_from_import_multiple_names() -> None:
    """``lazy from X import a, b`` is supported and names are sorted alphabetically."""
    isort_test("lazy from typing import List, Dict\n", "lazy from typing import Dict, List\n")


def test_no_sections_mode_with_lazy_imports() -> None:
    """lazy imports are supported in no_sections mode."""
    isort_test(
        "lazy import ast\nimport os\n",
        "import os\nlazy import ast\n",
        no_sections=True,
    )


def test_from_first_option_respected_for_lazy() -> None:
    """When from_first=True, lazy from imports precede lazy straight but appear after eager."""
    isort_test(
        "import pathlib\nlazy import ast\nlazy from dataclasses import dataclass\n",
        "import pathlib\nlazy from dataclasses import dataclass\nlazy import ast\n",
        from_first=True,
    )


def test_force_sort_within_sections_applies_to_lazy() -> None:
    """force_sort_within_sections toggles lazy import ordering behavior."""
    isort_test(
        "lazy import zlib\nlazy from ast import parse\n",
        "lazy import zlib\nlazy from ast import parse\n",
        force_sort_within_sections=False,
    )
    isort_test(
        "lazy import zlib\nlazy from ast import parse\n",
        "lazy from ast import parse\nlazy import zlib\n",
        force_sort_within_sections=True,
    )


def test_lazy_import_keeps_its_own_comments() -> None:
    """Comments stay on their statement when a module is imported both eagerly and lazily."""
    isort_test("import json  # eager\n# only used in dump()\nlazy import json  # lazy\n")
    isort_test(
        "# needed at import time\n"
        "from os import path  # eager\n"
        "# only used in main()\n"
        "lazy from os import getcwd, sep  # type: ignore[attr-defined]\n"
    )
    isort_test(
        "from os import path as p  # eager\nlazy from os import sep as s  # lazy\n",
        combine_as_imports=True,
    )


def test_lazy_import_keeps_its_own_aliases() -> None:
    """Aliases of a lazy import are not added to an eager import of the same module."""
    isort_test("import numpy\nlazy import numpy as np\n")
    isort_test("from matplotlib import pyplot\nlazy from matplotlib import pyplot as plt\n")


def test_lazy_from_import_keeps_its_own_trailing_comma() -> None:
    """A magic trailing comma only applies to the from import it was written in."""
    isort_test(
        "from os import path\nlazy from os import (\n    getcwd,\n    sep,\n)\n", profile="black"
    )
    isort_test(
        "from os import (\n    getcwd,\n    sep,\n)\nlazy from os import path\n", profile="black"
    )


def test_force_sort_within_sections_sorts_lazy_by_module_name() -> None:
    """force_sort_within_sections orders lazy imports by module name like eager imports.

    The ``ast``/``zlib`` pair in the test above sorts identically both by module
    name and with all ``from`` imports first, so it cannot detect the
    mis-ordering; a straight import that sorts before a ``from`` import can.
    """
    isort_test(
        "lazy import aa\nlazy from zz import x\n",
        "lazy import aa\nlazy from zz import x\n",
        force_sort_within_sections=True,
    )
    isort_test(
        "lazy import z\nlazy from m import a\nlazy import a.b\nlazy from n import q as r\n",
        "lazy import a.b\nlazy from m import a\nlazy from n import q as r\nlazy import z\n",
        force_sort_within_sections=True,
    )


@pytest.mark.parametrize(
    ("statement", "expected"),
    [
        ("lazy import json", "import os\nlazy import json\n"),
        ("lazy from a import x", "import os\n\nlazy from a import x\n"),
        ("lazy import os.path", "import os\nlazy import os.path\n"),
    ],
)
def test_add_imports_keeps_lazy_statement(statement: str, expected: str) -> None:
    assert isort.code("import os\n", add_imports=[statement]) == expected
    assert isort.code(expected, add_imports=[statement]) == expected
