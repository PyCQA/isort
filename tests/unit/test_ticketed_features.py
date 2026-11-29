"""A growing set of tests designed to ensure when isort implements a feature described in a ticket
it fully works as defined in the associated ticket.
"""

import warnings
from functools import partial
from io import StringIO
from pathlib import Path

import pytest

import isort
from isort import Config, exceptions, main


def test_semicolon_ignored_for_dynamic_lines_after_import_issue_1178() -> None:
    """Test to ensure even if a semicolon is in the decorator in the line following an import
    the correct line spacing determination will be made.
    See: https://github.com/pycqa/isort/issues/1178.
    """
    assert isort.check_code(
        """
import pytest


@pytest.mark.skip(';')
def test_thing(): pass
""",
        show_diff=True,
    )


def test_isort_automatically_removes_duplicate_aliases_issue_1193() -> None:
    """Test to ensure isort can automatically remove duplicate aliases.
    See: https://github.com/pycqa/isort/issues/1281
    """
    assert isort.check_code("from urllib import parse as parse\n", show_diff=True)
    assert (
        isort.code("from urllib import parse as parse", remove_redundant_aliases=True)
        == "from urllib import parse\n"
    )
    assert isort.check_code("import os as os\n", show_diff=True)
    assert isort.code("import os as os", remove_redundant_aliases=True) == "import os\n"


def test_isort_enables_floating_imports_to_top_of_module_issue_1228() -> None:
    """Test to ensure isort will allow floating all non-indented imports to the top of a file.
    See: https://github.com/pycqa/isort/issues/1228.
    """
    assert (
        isort.code(
            """
import os


def my_function_1():
    pass

import sys

def my_function_2():
    pass
""",
            float_to_top=True,
        )
        == """
import os
import sys


def my_function_1():
    pass


def my_function_2():
    pass
"""
    )

    assert (
        isort.code(
            """
import os


def my_function_1():
    pass

# isort: split
import sys

def my_function_2():
    pass
""",
            float_to_top=True,
        )
        == """
import os


def my_function_1():
    pass

# isort: split
import sys


def my_function_2():
    pass
"""
    )

    assert (
        isort.code(
            """
import os


def my_function_1():
    pass

# isort: off
import b
import a
def y():
    pass

# isort: on
import b

def my_function_2():
    pass

import a
""",
            float_to_top=True,
        )
        == """
import os


def my_function_1():
    pass

# isort: off
import b
import a
def y():
    pass

# isort: on
import a
import b


def my_function_2():
    pass
"""
    )


def test_isort_provides_official_api_for_diff_output_issue_1335() -> None:
    """Test to ensure isort API for diff capturing allows capturing diff without sys.stdout.
    See: https://github.com/pycqa/isort/issues/1335.
    """
    diff_output = StringIO()
    isort.code("import b\nimport a\n", show_diff=diff_output)
    diff_output.seek(0)
    assert "+import a" in diff_output.read()


def test_isort_warns_when_known_sections_dont_match_issue_1331() -> None:
    """Test to ensure that isort warns if there is a mismatch between sections and known_sections.
    See: https://github.com/pycqa/isort/issues/1331.
    """
    assert (
        isort.place_module(
            "bot_core",
            config=Config(
                known_robotlocomotion_upstream=["bot_core"],
                sections=["ROBOTLOCOMOTION_UPSTREAM", "THIRDPARTY"],
            ),
        )
        == "ROBOTLOCOMOTION_UPSTREAM"
    )
    with pytest.warns(UserWarning):
        assert (
            isort.place_module(
                "bot_core",
                config=Config(
                    known_robotlocomotion_upstream=["bot_core"],
                    sections=["ROBOTLOOMOTION_UPSTREAM", "THIRDPARTY"],
                ),
            )
            == "THIRDPARTY"
        )
    with pytest.warns(UserWarning):
        assert (
            isort.place_module(
                "bot_core", config=Config(known_robotlocomotion_upstream=["bot_core"])
            )
            == "THIRDPARTY"
        )


def test_isort_supports_append_only_imports_issue_727() -> None:
    """Test to ensure isort provides a way to only add imports as an append.
    See: https://github.com/pycqa/isort/issues/727.
    """
    assert isort.code("", add_imports=["from __future__ import absolute_imports"]) == ""
    assert (
        isort.code("import os", add_imports=["from __future__ import absolute_imports"])
        == """from __future__ import absolute_imports

import os
"""
    )

    # issue 1838: don't append in middle of class
    assert isort.check_code(
        '''class C:
    """a

    """
    # comment
''',
        append_only=True,
        add_imports=["from __future__ import annotations"],
        show_diff=True,
    )


def test_isort_supports_shared_profiles_issue_970() -> None:
    """Test to ensure isort provides a way to use shared profiles.
    See: https://github.com/pycqa/isort/issues/970.
    """
    assert isort.code("import a", profile="example") == "import a\n"  # shared profile
    assert isort.code("import a", profile="black") == "import a\n"  # bundled profile
    with pytest.raises(exceptions.ProfileDoesNotExist):
        assert isort.code("import a", profile="madeupfake") == "import a\n"  # non-existent profile


def test_treating_comments_as_code_issue_1357() -> None:
    """Test to ensure isort provides a way to treat comments as code.
    See: https://github.com/pycqa/isort/issues/1357
    """
    assert (
        isort.code(
            """# %%
import numpy as np
np.array([1,2,3])

# %%
import pandas as pd
pd.Series([1,2,3])

# %%
# This is a comment on the second import
import pandas as pd
pd.Series([4,5,6])""",
            treat_comments_as_code=["# comment1", "# %%"],
        )
        == """# %%
import numpy as np

np.array([1,2,3])

# %%
import pandas as pd

pd.Series([1,2,3])

# %%
# This is a comment on the second import
import pandas as pd

pd.Series([4,5,6])
"""
    )
    assert (
        isort.code(
            """# %%
import numpy as np
np.array([1,2,3])

# %%
import pandas as pd
pd.Series([1,2,3])

# %%
# This is a comment on the second import
import pandas as pd
pd.Series([4,5,6])""",
            treat_comments_as_code=["# comment1", "# %%"],
            float_to_top=True,
        )
        == """# %%
import numpy as np
# This is a comment on the second import
import pandas as pd

np.array([1,2,3])

# %%
pd.Series([1,2,3])

# %%
pd.Series([4,5,6])
"""
    )
    assert (
        isort.code(
            """# %%
import numpy as np
np.array([1,2,3])

# %%
import pandas as pd
pd.Series([1,2,3])

# %%
# This is a comment on the second import
import pandas as pd
pd.Series([4,5,6])""",
            treat_all_comments_as_code=True,
        )
        == """# %%
import numpy as np

np.array([1,2,3])

# %%
import pandas as pd

pd.Series([1,2,3])

# %%
# This is a comment on the second import
import pandas as pd

pd.Series([4,5,6])
"""
    )
    assert (
        isort.code(
            """import b

# these are special imports that have to do with installing X plugin
import c
import a
""",
            treat_all_comments_as_code=True,
        )
        == """import b

# these are special imports that have to do with installing X plugin
import a
import c
"""
    )


def test_isort_allows_setting_import_types_issue_1181() -> None:
    """Test to ensure isort provides a way to set the type of imports.
    See: https://github.com/pycqa/isort/issues/1181
    """
    assert isort.code("from x import AA, Big, variable") == "from x import AA, Big, variable\n"
    assert (
        isort.code("from x import AA, Big, variable", constants=["variable"])
        == "from x import AA, variable, Big\n"
    )
    assert (
        isort.code("from x import AA, Big, variable", variables=["AA"])
        == "from x import Big, AA, variable\n"
    )
    assert (
        isort.code(
            "from x import AA, Big, variable",
            constants=["Big"],
            variables=["AA"],
            classes=["variable"],
        )
        == "from x import Big, variable, AA\n"
    )


def test_isort_enables_deduping_section_headers_issue_953() -> None:
    """isort should provide a way to only have identical import headings show up once.
    See: https://github.com/pycqa/isort/issues/953
    """
    isort_code = partial(
        isort.code,
        config=Config(
            import_heading_firstparty="Local imports.",
            import_heading_localfolder="Local imports.",
            dedup_headings=True,
            known_first_party=["isort"],
        ),
    )

    assert (
        isort_code("from . import something")
        == """# Local imports.
from . import something
"""
    )
    assert (
        isort_code(
            """from isort import y

from . import something"""
        )
        == """# Local imports.
from isort import y

from . import something
"""
    )
    assert isort_code("import os") == "import os\n"


def test_isort_doesnt_remove_as_imports_when_combine_star_issue_1380() -> None:
    """Test to ensure isort will not remove as imports along side other imports
    when requested to combine star imports together.
    See: https://github.com/PyCQA/isort/issues/1380
    """
    test_input = """
from a import a
from a import *
from a import b
from a import b as y
from a import c
"""
    assert (
        isort.code(
            test_input,
            combine_star=True,
        )
        == isort.code(test_input, combine_star=True, force_single_line=True)
        == isort.code(
            test_input,
            combine_star=True,
            force_single_line=True,
            combine_as_imports=True,
        )
        == """
from a import *
from a import b as y
"""
    )


def test_isort_support_custom_groups_above_stdlib_that_contain_stdlib_modules_issue_1407() -> None:
    """Test to ensure it is possible to declare custom groups above standard library that include
    modules from the standard library.
    See: https://github.com/PyCQA/isort/issues/1407
    """
    assert isort.check_code(
        """
from __future__ import annotations
from typing import *

from pathlib import Path
""",
        known_typing=["typing"],
        sections=["FUTURE", "TYPING", "STDLIB", "THIRDPARTY", "FIRSTPARTY", "LOCALFOLDER"],
        no_lines_before=["TYPING"],
        show_diff=True,
    )


def test_isort_intelligently_places_noqa_comments_issue_1456() -> None:
    assert isort.check_code(
        """
from my.horribly.long.import.line.that.just.keeps.on.going.and.going.and.going import (  # noqa
    my_symbol,
)
""",
        force_single_line=True,
        show_diff=True,
        multi_line_output=3,
        include_trailing_comma=True,
        force_grid_wrap=0,
        use_parentheses=True,
        line_length=79,
    )

    assert isort.check_code(
        """
from my.horribly.long.import.line.that.just.keeps.on.going.and.going.and.going import (
    my_symbol,
)
""",
        force_single_line=True,
        show_diff=True,
        multi_line_output=3,
        include_trailing_comma=True,
        force_grid_wrap=0,
        use_parentheses=True,
        line_length=79,
    )

    assert isort.check_code(
        """
from my.horribly.long.import.line.that.just.keeps.on.going.and.going.and.going import (  # noqa
    my_symbol
)
""",
        force_single_line=True,
        use_parentheses=True,
        multi_line_output=3,
        line_length=79,
        show_diff=True,
    )

    assert isort.check_code(
        """
from my.horribly.long.import.line.that.just.keeps.on.going.and.going.and.going import (
    my_symbol
)
""",
        force_single_line=True,
        use_parentheses=True,
        multi_line_output=3,
        line_length=79,
        show_diff=True,
    )

    # see: https://github.com/PyCQA/isort/issues/1415
    assert isort.check_code(
        "from dials.test.algorithms.spot_prediction."
        "test_scan_static_reflection_predictor import (  # noqa: F401\n"
        "    data as static_test,\n)\n",
        profile="black",
        show_diff=True,
    )


def test_isort_respects_quiet_from_sort_file_api_see_1461(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Test to ensure isort respects the quiet API parameter when passed in via the API.
    See: https://github.com/PyCQA/isort/issues/1461.
    """
    settings_file = tmp_path / ".isort.cfg"
    custom_settings_file = tmp_path / ".custom.isort.cfg"
    tmp_file = tmp_path / "file.py"
    tmp_file.write_text("import b\nimport a\n")
    isort.file(tmp_file)

    out, error = capsys.readouterr()
    assert not error
    assert "Fixing" in out

    # When passed in directly as a setting override
    tmp_file.write_text("import b\nimport a\n")
    isort.file(tmp_file, quiet=True)
    out, error = capsys.readouterr()
    assert not error
    assert not out

    # Present in an automatically loaded configuration file
    settings_file.write_text(
        """
[isort]
quiet = true
"""
    )
    tmp_file.write_text("import b\nimport a\n")
    isort.file(tmp_file)
    out, error = capsys.readouterr()
    assert not error
    assert not out

    # In a custom configuration file
    settings_file.write_text(
        """
[isort]
quiet = false
"""
    )
    custom_settings_file.write_text(
        """
[isort]
quiet = true
"""
    )
    tmp_file.write_text("import b\nimport a\n")
    isort.file(tmp_file, settings_file=str(custom_settings_file))
    out, error = capsys.readouterr()
    assert not error
    assert not out

    # Reused configuration object
    custom_config = Config(settings_file=str(custom_settings_file))
    isort.file(tmp_file, config=custom_config)
    out, error = capsys.readouterr()
    assert not error
    assert not out


def test_isort_should_warn_on_empty_custom_config_issue_1433(tmp_path: Path) -> None:
    """Feedback should be provided when a user provides a custom settings file that has no
    discoverable configuration.
    See: https://github.com/PyCQA/isort/issues/1433
    """
    settings_file = tmp_path / ".custom.cfg"
    settings_file.write_text(
        """
[settings]
quiet = true
"""
    )
    with pytest.warns(UserWarning):
        assert not Config(settings_file=str(settings_file)).quiet

    settings_file.write_text(
        """
[isort]
quiet = true
"""
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert Config(settings_file=str(settings_file)).quiet


def test_float_to_top_should_respect_existing_newlines_between_imports_issue_1502() -> None:
    """When a file has an existing top of file import block before code but after comments
    isort's float to top feature should respect the existing spacing between the top file comment
    and the import statements.
    See: https://github.com/PyCQA/isort/issues/1502
    """
    assert isort.check_code(
        """#!/usr/bin/env bash
'''My comment'''

import a

x = 1
""",
        float_to_top=True,
        show_diff=True,
    )
    assert isort.check_code(
        """#!/usr/bin/env bash
'''My comment'''


import a

x = 1
""",
        float_to_top=True,
        show_diff=True,
    )
    assert (
        isort.code(
            """#!/usr/bin/env bash
'''My comment'''


import a

x = 1
""",
            float_to_top=True,
            add_imports=["import b"],
        )
        == """#!/usr/bin/env bash
'''My comment'''


import a
import b

x = 1
"""
    )

    assert (
        isort.code(
            """#!/usr/bin/env bash
'''My comment'''


def my_function():
    pass


import a
""",
            float_to_top=True,
        )
        == """#!/usr/bin/env bash
'''My comment'''
import a


def my_function():
    pass
"""
    )

    assert (
        isort.code(
            """#!/usr/bin/env bash
'''My comment'''


def my_function():
    pass
""",
            add_imports=["import os"],
            float_to_top=True,
        )
        == """#!/usr/bin/env bash
'''My comment'''
import os


def my_function():
    pass
"""
    )


def test_api_to_allow_custom_diff_and_output_stream_1583(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """isort should provide a way from the Python API to process an existing
    file and output to a stream the new version of that file, as well as a diff
    to a different stream.
    See: https://github.com/PyCQA/isort/issues/1583
    """
    tmp_file = tmp_path / "file.py"
    tmp_file.write_text("import b\nimport a\n")

    isort_diff = StringIO()
    isort_output = StringIO()

    isort.file(str(tmp_file), show_diff=isort_diff, output=isort_output)

    _, error = capsys.readouterr()
    assert not error

    isort_diff.seek(0)
    isort_diff_content = isort_diff.read()
    assert "+import a" in isort_diff_content
    assert " import b" in isort_diff_content
    assert "-import a" in isort_diff_content

    isort_output.seek(0)
    assert isort_output.read().splitlines() == ["import a", "import b"]

    # should still work with no diff produced
    tmp_file2 = tmp_path / "file2.py"
    tmp_file2.write_text("import a\nimport b\n")

    isort_diff2 = StringIO()
    isort_output2 = StringIO()

    isort.file(str(tmp_file2), show_diff=isort_diff2, output=isort_output2)

    _, error = capsys.readouterr()
    assert not error

    isort_diff2.seek(0)
    assert not isort_diff2.read()


def test_autofix_mixed_indent_imports_1575() -> None:
    """isort should automatically fix import statements that are sent in
    with incorrect mixed indentation.
    See: https://github.com/PyCQA/isort/issues/1575
    """
    assert (
        isort.code(
            """
import os
  import os
  """
        )
        == """
import os
"""
    )
    assert (
        isort.code(
            """
def one():
    import os
import os
    """
        )
        == """
def one():
    import os

import os
"""
    )
    assert (
        isort.code(
            """
import os
    import os
        import os
    import os
import os
"""
        )
        == """
import os
"""
    )


def test_indented_import_headings_issue_1604() -> None:
    """Test to ensure it is possible to toggle import headings on indented import sections
    See: https://github.com/PyCQA/isort/issues/1604
    """
    assert (
        isort.code(
            """
import numpy as np


def function():
    import numpy as np
""",
            import_heading_thirdparty="External imports",
        )
        == """
# External imports
import numpy as np


def function():
    # External imports
    import numpy as np
"""
    )
    assert (
        isort.code(
            """
import numpy as np


def function():
    import numpy as np
""",
            import_heading_thirdparty="External imports",
            indented_import_headings=False,
        )
        == """
# External imports
import numpy as np


def function():
    import numpy as np
"""
    )


def test_isort_auto_detects_and_ignores_invalid_from_imports_issue_1688() -> None:
    """isort should automatically detect and ignore incorrectly written from import statements
    see: https://github.com/PyCQA/isort/issues/1688
    """
    assert (
        isort.code(
            """
from package1 import alright
from package2 imprt and_its_gone
from package3 import also_ok
"""
        )
        == """
from package1 import alright

from package2 imprt and_its_gone
from package3 import also_ok
"""
    )


def test_isort_allows_reversing_sort_order_issue_1645() -> None:
    """isort allows reversing the sort order for those who prefer Z or longer imports first.
    see: https://github.com/PyCQA/isort/issues/1688
    """
    assert (
        isort.code(
            """
from xxx import (
    g,
    hi,
    def,
    abcd,
)
""",
            profile="black",
            reverse_sort=True,
            length_sort=True,
            line_length=20,
        )
        == """
from xxx import (
    abcd,
    def,
    hi,
    g,
)
"""
    )


def test_isort_can_push_star_imports_above_others_issue_1504() -> None:
    """isort should provide a way to push star imports above other imports to avoid explicit
    imports from being overwritten.
    see: https://github.com/PyCQA/isort/issues/1504
    """
    assert (
        (
            isort.code(
                """
from ._bar import Any, All, Not
from ._foo import a, *
""",
                star_first=True,
            )
        )
        == """
from ._foo import *
from ._foo import a
from ._bar import All, Any, Not
"""
    )


def test_isort_can_combine_reverse_sort_with_force_sort_within_sections_issue_1726() -> None:
    """isort should support reversing import order even with force sort within sections turned on.
    See: https://github.com/PyCQA/isort/issues/1726
    """
    assert (
        isort.code(
            """
import blaaa
from bl4aaaaaaaaaaaaaaaa import r
import blaaaaaaaaaaaa
import bla
import blaaaaaaa
from bl1aaaaaaaaaaaaaa import this_is_1
from bl2aaaaaaa import THIIIIIIIIIIIISS_is_2
from bl3aaaaaa import less
""",
            length_sort=True,
            reverse_sort=True,
            force_sort_within_sections=True,
        )
        == """
from bl2aaaaaaa import THIIIIIIIIIIIISS_is_2
from bl1aaaaaaaaaaaaaa import this_is_1
from bl4aaaaaaaaaaaaaaaa import r
from bl3aaaaaa import less
import blaaaaaaaaaaaa
import blaaaaaaa
import blaaa
import bla
"""
    )


def test_isort_can_turn_off_import_adds_with_action_comment_issue_1737() -> None:
    assert (
        isort.code(
            """
import os
""",
            add_imports=[
                "from __future__ import absolute_imports",
                "from __future__ import annotations",
            ],
        )
        == """
from __future__ import absolute_imports, annotations

import os
"""
    )

    assert isort.check_code(
        """
# isort: dont-add-imports
import os
""",
        show_diff=True,
        add_imports=[
            "from __future__ import absolute_imports",
            "from __future__ import annotations",
        ],
    )

    assert (
        isort.code(
            """
# isort: dont-add-import: from __future__ import annotations
import os
""",
            add_imports=[
                "from __future__ import absolute_imports",
                "from __future__ import annotations",
            ],
        )
        == """
# isort: dont-add-import: from __future__ import annotations
from __future__ import absolute_imports

import os
"""
    )


def test_sort_configurable_sort_issue_1732() -> None:
    """Test support for pluggable isort sort functions."""
    test_input = (
        "from bob2.apples2 import aardvark as aardvark2\n"
        "from bob.apples import aardvark \n"
        "import module9\n"
        "import module10\n"
        "import module200\n"
    )
    assert isort.code(test_input, sort_order="native") == (
        "import module10\n"
        "import module200\n"
        "import module9\n"
        "from bob.apples import aardvark\n"
        "from bob2.apples2 import aardvark as aardvark2\n"
    )
    assert (
        isort.code(test_input, sort_order="natural")
        == isort.code(test_input)
        == (
            "import module9\n"
            "import module10\n"
            "import module200\n"
            "from bob2.apples2 import aardvark as aardvark2\n"
            "from bob.apples import aardvark\n"
        )
    )
    assert (
        isort.code(test_input, sort_order="natural_plus")
        == isort.code(test_input)
        == (
            "import module9\n"
            "import module10\n"
            "import module200\n"
            "from bob2.apples2 import aardvark as aardvark2\n"
            "from bob.apples import aardvark\n"
        )
    )
    with pytest.raises(exceptions.SortingFunctionDoesNotExist):
        isort.code(test_input, sort_order="round")


def test_cython_pure_python_imports_2062() -> None:
    """Test to ensure an import form a cython.cimports remains import, not cimport.
    See: https://github.com/pycqa/isort/issues/2062.
    """
    assert isort.check_code(
        """
import cython
from cython.cimports.libc import math


def use_libc_math():
    return math.ceil(5.5)
""",
        show_diff=True,
    )


def test_unindented_comment_in_indented_block_issue_1899() -> None:
    """Test that unindented comments before indented imports are not corrupted.

    See: https://github.com/PyCQA/isort/issues/1899
    """
    test_input = """import sys

if True:
# this will get cut off
    import os
"""
    assert isort.code(test_input) == test_input


def test_sort_separate_packages_issue_2104() -> None:
    """
    Test to ensure that packages within a section can be separated by blank lines.
    See: https://github.com/PyCQA/isort/issues/2104
    """

    # Base case as described in issue
    assert (
        isort.code(
            """
import os
import sys

from django.db.models.signals import m2m_changed
from django.utils import functional
from django_filters import BooleanFilter
from junitparser import JUnitXml
from junitparser import TestSuite
from loguru import logger
""",
            force_single_line=True,
            separate_packages=["THIRDPARTY"],
        )
        == """
import os
import sys

from django.db.models.signals import m2m_changed
from django.utils import functional

from django_filters import BooleanFilter

from junitparser import JUnitXml
from junitparser import TestSuite

from loguru import logger
"""
    )

    # Check that multiline comments aren't broken up
    assert (
        isort.code(
            """
from junitparser import TestSuite
# Some multiline
# comment
from loguru import logger
""",
            force_single_line=True,
            separate_packages=["THIRDPARTY"],
        )
        == """
from junitparser import TestSuite

# Some multiline
# comment
from loguru import logger
"""
    )

    # Check it works for custom sections
    assert (
        isort.code(
            """
import os
from package2 import bar
from package1 import foo
            """,
            force_single_line=True,
            known_MYPACKAGES=["package1", "package2"],
            sections=["STDLIB", "MYPACKAGES"],
            separate_packages=["MYPACKAGES"],
        )
        == """
import os

from package1 import foo

from package2 import bar
"""
    )

    # Check it works for packages with deeper nesting
    assert (
        isort.code(
            """
import os
from package2 import bar
from package1.a.b import foo
from package1.a.c import baz
            """,
            force_single_line=True,
            known_MYPACKAGES=["package1.a", "package2"],
            sections=["STDLIB", "MYPACKAGES"],
            separate_packages=["MYPACKAGES"],
        )
        == """
import os

from package1.a.b import foo
from package1.a.c import baz

from package2 import bar
"""
    )


def test_separate_packages_groups_same_configured_package() -> None:
    """Imports from one explicitly configured package form a single group.

    The package key for a module matching a known pattern is the pattern's own
    segments (e.g. ``pkg`` for ``known_third_party=["pkg"]``), so every import
    under that package is grouped together, exactly like the equivalent
    unconfigured package.
    """
    assert (
        isort.code(
            "from pkg.sub import b\nfrom pkg import a\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["pkg"],
        )
        == "from pkg import a\nfrom pkg.sub import b\n"
    )
    assert (
        isort.code(
            "import pkg.b\nimport pkg.a\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["pkg"],
        )
        == "import pkg.a\nimport pkg.b\n"
    )
    assert (
        isort.code(
            "import other\nfrom pkg.sub.mod import b\nfrom pkg.sub import a\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["pkg.sub", "other"],
        )
        == "import other\n\nfrom pkg.sub import a\nfrom pkg.sub.mod import b\n"
    )


def test_separate_packages_wildcard_groups_by_named_boundary() -> None:
    """A wildcard known pattern groups at the depth it names, not per module.

    ``acme_*`` names every top-level ``acme_`` package, so ``acme_client``'s
    imports stay together with a boundary only between the configured
    packages — exactly like the equivalent explicit list — instead of one
    group per dotted name the wildcard also happens to match. A wildcard with
    dots (``pkg.sub.*``) groups at the sub-package it names.
    """
    expected = (
        "import acme_client.api.v1.groups\nimport acme_client.api.v1.users\n\n"
        "import acme_tools.cli.list\n"
    )
    assert (
        isort.code(
            "import acme_client.api.v1.users\n"
            "import acme_client.api.v1.groups\n"
            "import acme_tools.cli.list\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["acme_*"],
        )
        == expected
    )
    # The equivalent explicit list keeps the same grouping.
    assert (
        isort.code(
            "import acme_client.api.v1.users\n"
            "import acme_client.api.v1.groups\n"
            "import acme_tools.cli.list\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["acme_client", "acme_tools"],
        )
        == expected
    )
    # ``from ... import`` shows the same boundary.
    assert (
        isort.code(
            "from acme_client.api.v1.users import User\n"
            "from acme_client.api.v1.groups import Group\n"
            "from acme_tools.cli.list import main\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["acme_*"],
        )
        == (
            "from acme_client.api.v1.groups import Group\n"
            "from acme_client.api.v1.users import User\n\n"
            "from acme_tools.cli.list import main\n"
        )
    )
    # A wildcard naming a sub-package groups at that sub-package.
    assert (
        isort.code(
            "import pkg.sub.mod.a\nimport pkg.sub.mod.b\nimport pkg.other\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["pkg.sub.*", "pkg"],
        )
        == (
            "import pkg.other\n\n"
            "import pkg.sub.mod.a\nimport pkg.sub.mod.b\n"
        )
    )


    # A more specific literal beats the wildcard's shallower boundary.
    assert (
        isort.code(
            "import acme_client.api\nimport acme_client.api.users\nimport acme_client.cli\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["acme_*", "acme_client.api"],
        )
        == (
            "import acme_client.api\nimport acme_client.api.users\n\n"
            "import acme_client.cli\n"
        )
    )
    # The same output with the settings reversed: the deepest configured
    # boundary wins regardless of list order.
    assert (
        isort.code(
            "import acme_client.api\nimport acme_client.api.users\nimport acme_client.cli\n",
            separate_packages=["THIRDPARTY"],
            known_third_party=["acme_client.api", "acme_*"],
        )
        == (
            "import acme_client.api\nimport acme_client.api.users\n\n"
            "import acme_client.cli\n"
        )
    )


def test_combine_as_with_comments_and_vertical_hang_2316() -> None:
    """Comments should still produce correct parentheses with multi_line_output=3.
    See: https://github.com/PyCQA/isort/issues/2316
    """
    assert (
        isort.code(
            "from pythonosc.udp_client import SimpleUDPClient  # type: ignore[import-untyped]",
            combine_as_imports=True,
            multi_line_output=3,
        )
        == """\
from pythonosc.udp_client import (  # type: ignore[import-untyped]
    SimpleUDPClient
)
"""
    )
    assert (
        isort.code(
            "from pythonosc.udp_client import SimpleUDPClient  # type: ignore[import-untyped]",
            combine_as_imports=True,
            multi_line_output=3,
            include_trailing_comma=True,
        )
        == """\
from pythonosc.udp_client import (  # type: ignore[import-untyped]
    SimpleUDPClient,
)
"""
    )


def test_isort_preserves_empty_inline_comments() -> None:
    """isort should not strip empty inline comments (bare `#`).
    See: https://github.com/PyCQA/isort/issues/1913
    """
    # Straight imports
    assert isort.code("import a  #\n") == "import a  #\n"

    # From imports
    assert isort.code("from foo import bar  #\n") == "from foo import bar  #\n"

    # Should be idempotent
    assert isort.code(isort.code("import a  #\n")) == "import a  #\n"
    assert isort.code(isort.code("from foo import bar  #\n")) == "from foo import bar  #\n"

    # Regular (non-empty) comments should still work
    assert isort.code("import a  # comment\n") == "import a  # comment\n"
    assert isort.code("from foo import bar  # comment\n") == "from foo import bar  # comment\n"


def test_comment_not_duplicated_across_from_imports_2282() -> None:
    """isort should not copy a comment from one 'from X import' line to other lines.

    See: https://github.com/PyCQA/isort/issues/2282
    """
    # Comment should stay only on the line with a, b - e should be copied to it.
    code = """\
from foo import a, b, e  # comment
from foo import c as d
"""
    assert isort.code(code) == code


def test_force_to_top_preserves_user_specified_order_issue_2130() -> None:
    """Ensure force_to_top preserves the user-specified ordering when multiple modules are provided.

    See: https://github.com/PyCQA/isort/issues/2130
    """
    # 1. Original torch then tensorflow example
    assert (
        isort.code("import tensorflow\nimport torch\n", force_to_top=["torch", "tensorflow"])
        == "import torch\nimport tensorflow\n"
    )

    # 2. Three modules in deliberately non-alphabetical order
    assert (
        isort.code(
            "import a_mod\nimport m_mod\nimport z_mod\n",
            force_to_top=["z_mod", "m_mod", "a_mod"],
        )
        == "import z_mod\nimport m_mod\nimport a_mod\n"
    )

    # 3. Forced modules remaining above unforced modules
    assert (
        isort.code(
            "import b_mod\nimport z_mod\nimport a_mod\nimport m_mod\n",
            force_to_top=["z_mod", "a_mod"],
        )
        == "import z_mod\nimport a_mod\nimport b_mod\nimport m_mod\n"
    )

    # 4. force_sort_within_sections=True including both import and from imports
    test_within_sections = (
        "import tensorflow\nfrom torch import Tensor\nfrom tensorflow import keras\nimport torch\n"
    )
    expected_within_sections = (
        "import torch\nfrom torch import Tensor\nimport tensorflow\nfrom tensorflow import keras\n"
    )
    assert (
        isort.code(
            test_within_sections,
            force_to_top=["torch", "tensorflow"],
            force_sort_within_sections=True,
        )
        == expected_within_sections
    )

    # 5. length_sort=True respects user-specified ordering
    assert (
        isort.code(
            "import short\nimport long_module_name\n",
            force_to_top=["long_module_name", "short"],
            length_sort=True,
        )
        == "import long_module_name\nimport short\n"
    )

    # 6. Both natural and native sorting modes
    assert (
        isort.code(
            "import tensorflow\nimport torch\n",
            force_to_top=["torch", "tensorflow"],
            sort_order="native",
        )
        == "import torch\nimport tensorflow\n"
    )
    assert (
        isort.code(
            "import tensorflow\nimport torch\n",
            force_to_top=["torch", "tensorflow"],
            sort_order="natural",
        )
        == "import torch\nimport tensorflow\n"
    )


def test_force_to_top_preserves_order_from_config_file_issue_2130(tmp_path: Path) -> None:
    """Ensure force_to_top ordering survives config file parsing.

    See: https://github.com/PyCQA/isort/issues/2130
    """
    config_file = tmp_path / "pyproject.toml"
    config_file.write_text(
        '[tool.isort]\nforce_to_top = ["torch", "tensorflow"]\n',
        encoding="utf-8",
    )
    config = Config(settings_path=str(tmp_path))
    assert config.force_to_top == ("torch", "tensorflow")
    assert (
        isort.code("import tensorflow\nimport torch\n", config=config)
        == "import torch\nimport tensorflow\n"
    )


def test_force_to_top_preserves_order_from_isort_cfg_issue_2130(tmp_path: Path) -> None:
    """Ensure comma-separated force_to_top ordering survives .isort.cfg parsing.

    See: https://github.com/PyCQA/isort/issues/2130
    """
    config_file = tmp_path / ".isort.cfg"
    config_file.write_text(
        "[settings]\nforce_to_top=torch,tensorflow\n",
        encoding="utf-8",
    )
    config = Config(settings_path=str(tmp_path))
    assert config.force_to_top == ("torch", "tensorflow")
    assert (
        isort.code("import tensorflow\nimport torch\n", config=config)
        == "import torch\nimport tensorflow\n"
    )

    # Also verify with 3 non-alphabetical modules
    config_file.write_text(
        "[settings]\nforce_to_top=z_mod,m_mod,a_mod\n",
        encoding="utf-8",
    )
    config = Config(settings_path=str(tmp_path))
    assert config.force_to_top == ("z_mod", "m_mod", "a_mod")
    assert (
        isort.code("import a_mod\nimport m_mod\nimport z_mod\n", config=config)
        == "import z_mod\nimport m_mod\nimport a_mod\n"
    )


def test_force_to_top_preserves_order_from_cli_issue_2130(tmp_path: Path) -> None:
    """Ensure repeated --top / -t CLI flags preserve user-specified order in formatted output.

    See: https://github.com/PyCQA/isort/issues/2130
    """
    python_file = tmp_path / "test_file.py"
    python_file.write_text("import tensorflow\nimport torch\n", encoding="utf-8")

    # Short flag -t
    main.main([str(python_file), "-t", "torch", "-t", "tensorflow"])
    assert python_file.read_text(encoding="utf-8") == "import torch\nimport tensorflow\n"

    # Long flag --top with non-alphabetical ordering
    python_file.write_text("import a_mod\nimport m_mod\nimport z_mod\n", encoding="utf-8")
    main.main([str(python_file), "--top", "z_mod", "--top", "m_mod", "--top", "a_mod"])
    assert python_file.read_text(encoding="utf-8") == "import z_mod\nimport m_mod\nimport a_mod\n"


def test_force_to_top_normalizes_set_and_frozenset_deterministically_issue_2130() -> None:
    """Ensure set and frozenset inputs to force_to_top are deterministically sorted.

    Existing configurations might pass sets or frozensets. Because sets have
    no guaranteed iteration order across Python processes / hash seeds, they
    must be sorted before tuple coercion to guarantee deterministic import ordering.
    See: https://github.com/PyCQA/isort/issues/2130
    """
    # Find a candidate set whose native iteration order is not already sorted,
    # ensuring the test genuinely verifies normalization rather than accidental sorting.
    candidates = (
        ("torch", "tensorflow", "jax"),
        ("date", "apple", "cherry", "banana"),
        ("alpha", "beta", "gamma", "delta"),
        ("z_mod", "y_mod", "x_mod", "w_mod"),
    )
    raw_set: set[str] = set()
    for candidate in candidates:
        s = set(candidate)
        if list(s) != sorted(s):
            raw_set = s
            break
    assert list(raw_set) != sorted(raw_set), (
        "Test precondition: native iteration must not be sorted"
    )

    expected_sorted = tuple(sorted(raw_set))

    # 1. Config with a set
    config_set = Config(force_to_top=raw_set)
    assert config_set.force_to_top == expected_sorted
    assert config_set.force_to_top != tuple(raw_set)

    # 2. Config with a frozenset
    raw_frozenset = frozenset(raw_set)
    config_frozenset = Config(force_to_top=raw_frozenset)
    assert config_frozenset.force_to_top == expected_sorted
    assert config_frozenset.force_to_top != tuple(raw_frozenset)

    # 3. Formatted imports follow normalized deterministic order
    input_code = "".join(f"import {mod}\n" for mod in reversed(expected_sorted))
    expected_code = "".join(f"import {mod}\n" for mod in expected_sorted)

    assert isort.code(input_code, config=config_set) == expected_code
    assert isort.code(input_code, config=config_frozenset) == expected_code
    assert isort.code(input_code, force_to_top=raw_set) == expected_code
    assert isort.code(input_code, force_to_top=raw_frozenset) == expected_code

    # 4. Empty set and frozenset
    assert Config(force_to_top=set()).force_to_top == ()
    assert Config(force_to_top=frozenset()).force_to_top == ()


def test_force_to_top_preserves_explicit_list_and_tuple_order_issue_2130() -> None:
    """Ensure explicit list and tuple inputs preserve their exact specified order.

    Explicitly ordered collections must NOT be reordered alphabetically.
    See: https://github.com/PyCQA/isort/issues/2130
    """
    explicit_order = ["z_mod", "m_mod", "a_mod"]
    expected_tuple = ("z_mod", "m_mod", "a_mod")

    # 1. Config with a list
    config_list = Config(force_to_top=explicit_order)
    assert config_list.force_to_top == expected_tuple

    # 2. Config with a tuple
    config_tuple = Config(force_to_top=tuple(explicit_order))
    assert config_tuple.force_to_top == expected_tuple

    # 3. Formatted imports preserve non-alphabetical explicit order
    input_code = "import a_mod\nimport m_mod\nimport z_mod\n"
    expected_code = "import z_mod\nimport m_mod\nimport a_mod\n"

    assert isort.code(input_code, config=config_list) == expected_code
    assert isort.code(input_code, config=config_tuple) == expected_code
    assert isort.code(input_code, force_to_top=explicit_order) == expected_code
    assert isort.code(input_code, force_to_top=tuple(explicit_order)) == expected_code

    # 4. Empty list and tuple
    assert Config(force_to_top=[]).force_to_top == ()
    assert Config(force_to_top=()).force_to_top == ()


def test_force_to_top_unordered_sorting_modes_contract_issue_2130() -> None:
    """Document and verify contract for unordered inputs across sorting modes.

    Unordered sets/frozensets are canonicalized alphabetically into a tuple at
    configuration time. That deterministic sequence establishes the priority for
    force_to_top, independent of section sorting modes like natural or length sort.
    In contrast, explicit lists/tuples preserve the user's specified sequence.
    See: https://github.com/PyCQA/isort/issues/2130
    """
    # 1. Natural sorting: mod10 < mod2 alphabetically, but mod2 < mod10 naturally.
    unordered_modules = {"mod10", "mod2"}
    assert Config(force_to_top=unordered_modules).force_to_top == ("mod10", "mod2")
    assert (
        isort.code(
            "import mod2\nimport mod10\n",
            force_to_top=unordered_modules,
            sort_order="natural",
        )
        == "import mod10\nimport mod2\n"
    )
    # Explicit list preserves user order even with natural sorting
    assert (
        isort.code(
            "import mod10\nimport mod2\n",
            force_to_top=["mod2", "mod10"],
            sort_order="natural",
        )
        == "import mod2\nimport mod10\n"
    )

    # 2. Length sorting: a_short < z_long_module alphabetically.
    unordered_len = {"z_long_module", "a_short"}
    assert Config(force_to_top=unordered_len).force_to_top == ("a_short", "z_long_module")
    assert (
        isort.code(
            "import z_long_module\nimport a_short\n",
            force_to_top=unordered_len,
            length_sort=True,
        )
        == "import a_short\nimport z_long_module\n"
    )
    # Explicit list preserves user order even with length_sort
    assert (
        isort.code(
            "import a_short\nimport z_long_module\n",
            force_to_top=["z_long_module", "a_short"],
            length_sort=True,
        )
        == "import z_long_module\nimport a_short\n"
    )

    # 3. force_sort_within_sections:
    unordered_sections = {"z_mod", "a_mod"}
    code_within = "import z_mod\nfrom a_mod import fn\nimport a_mod\nfrom z_mod import fn\n"
    expected_within = "import a_mod\nfrom a_mod import fn\nimport z_mod\nfrom z_mod import fn\n"
    assert (
        isort.code(
            code_within,
            force_to_top=unordered_sections,
            force_sort_within_sections=True,
        )
        == expected_within
    )


def test_force_to_top_copied_config_normalizes_to_tuple_issue_2130() -> None:
    """Ensure Config(config=..., force_to_top=...) normalizes force_to_top to a tuple.

    When copying an existing Config with force_to_top overrides, unordered sets
    or frozensets must be sorted deterministically to an ordered tuple so that
    sorting keys (.index()) do not raise an AttributeError, while lists and tuples
    must preserve user-specified order.
    See: https://github.com/PyCQA/isort/issues/2130
    """
    base_config = Config()

    # 1. Copied config with set override
    config_set = Config(config=base_config, force_to_top={"torch", "tensorflow"})
    assert config_set.force_to_top == ("tensorflow", "torch")
    assert isinstance(config_set.force_to_top, tuple)
    assert (
        isort.code("import tensorflow\nimport torch\n", config=config_set)
        == "import tensorflow\nimport torch\n"
    )

    # 2. Copied config with frozenset override
    config_frozenset = Config(config=base_config, force_to_top=frozenset({"torch", "tensorflow"}))
    assert config_frozenset.force_to_top == ("tensorflow", "torch")
    assert isinstance(config_frozenset.force_to_top, tuple)
    assert (
        isort.code("import tensorflow\nimport torch\n", config=config_frozenset)
        == "import tensorflow\nimport torch\n"
    )

    # 3. Copied config with list override preserves explicit order
    explicit_order = ["z_mod", "m_mod", "a_mod"]
    config_list = Config(config=base_config, force_to_top=explicit_order)
    assert config_list.force_to_top == ("z_mod", "m_mod", "a_mod")
    assert isinstance(config_list.force_to_top, tuple)
    assert (
        isort.code("import a_mod\nimport m_mod\nimport z_mod\n", config=config_list)
        == "import z_mod\nimport m_mod\nimport a_mod\n"
    )

    # 4. Copied config with tuple override
    config_tuple = Config(config=base_config, force_to_top=("z_mod", "m_mod", "a_mod"))
    assert config_tuple.force_to_top == ("z_mod", "m_mod", "a_mod")
    assert isinstance(config_tuple.force_to_top, tuple)

    # 5. Copied config without force_to_top override retains base configuration
    base_with_top = Config(force_to_top=["z_mod", "a_mod"])
    copied_retained = Config(config=base_with_top, line_length=100)
    assert copied_retained.force_to_top == ("z_mod", "a_mod")
    assert isinstance(copied_retained.force_to_top, tuple)

    # 6. Copied config with empty collections
    assert Config(config=base_config, force_to_top=set()).force_to_top == ()
    assert Config(config=base_config, force_to_top=frozenset()).force_to_top == ()
    assert Config(config=base_config, force_to_top=[]).force_to_top == ()
    assert Config(config=base_config, force_to_top=()).force_to_top == ()

    # 7. Copied config with string overrides
    config_single_string = Config(config=base_config, force_to_top="torch")
    assert config_single_string.force_to_top == ("torch",)
    assert (
        isort.code("import tensorflow\nimport torch\n", config=config_single_string)
        == "import torch\nimport tensorflow\n"
    )

    config_comma_separated = Config(config=base_config, force_to_top="torch,tensorflow")
    assert config_comma_separated.force_to_top == ("torch", "tensorflow")
    assert (
        isort.code("import tensorflow\nimport torch\n", config=config_comma_separated)
        == "import torch\nimport tensorflow\n"
    )
