"""A growing set of tests designed to ensure isort doesn't have regressions in new versions"""

import ast
from io import BytesIO, StringIO, TextIOWrapper
from pathlib import Path

import pytest

import isort
import isort.sections
from isort.core import STRING_PREFIXES, _float_to_top
from isort.main import main
from isort.wrap_modes import WrapModes


def test_isort_duplicating_comments_issue_1264() -> None:
    """Ensure isort doesn't duplicate comments when force_sort_within_sections is set to `True`
    as was the case in issue #1264: https://github.com/pycqa/isort/issues/1264
    """
    assert (
        isort.code(
            """
from homeassistant.util.logging import catch_log_exception

# Loading the config flow...
from . import config_flow
""",
            force_sort_within_sections=True,
        ).count("# Loading the config flow...")
        == 1
    )


def test_moving_comments_issue_726() -> None:
    test_input = (
        "from Blue import models as BlueModels\n"
        "# comment for PlaidModel\n"
        "from Plaid.models import PlaidModel\n"
    )
    assert isort.code(test_input, force_sort_within_sections=True) == test_input

    test_input = (
        "# comment for BlueModels\n"
        "from Blue import models as BlueModels\n"
        "# comment for PlaidModel\n"
        "# another comment for PlaidModel\n"
        "from Plaid.models import PlaidModel\n"
    )
    assert isort.code(test_input, force_sort_within_sections=True) == test_input


def test_pylint_disable_next_stays_with_first_import_issue_2054() -> None:
    test_input = (
        "# pylint: disable-next=import-error\n"
        "from C import D\n"
        "# pylint: disable-next=no-name-in-module\n"
        "from A import B\n"
    )
    expected_output = (
        "# pylint: disable-next=no-name-in-module\n"
        "from A import B\n"
        "# pylint: disable-next=import-error\n"
        "from C import D\n"
    )

    assert isort.code(test_input) == expected_output


def test_blank_lines_before_comments_issue_2156() -> None:
    test_input = """
def my_function():
    def inner_function():
        return 1

    # A comment
    return inner_function()
"""
    assert isort.code(test_input, lines_before_imports=1) == test_input


def test_force_sort_within_sections_uses_logical_import_lines_issue_1985() -> None:
    source = """from package import aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa88
from package import bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb89
from package import cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc88
"""  # noqa: E501
    expected = """from package import aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa88
from package import (
    bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb89,
)
from package import cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc88
"""  # noqa: E501
    assert (
        isort.code(source, profile="black", force_single_line=True, force_sort_within_sections=True)
        == expected
    )

    source = """from package import aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa88
from package import (  # noqa
    zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz89,
)
"""  # noqa: E501
    assert (
        isort.code(source, profile="black", force_single_line=True, force_sort_within_sections=True)
        == source
    )


def test_blank_lined_removed_issue_1275() -> None:
    """Ensure isort doesn't accidentally remove blank lines after doc strings and before imports.
    See: https://github.com/pycqa/isort/issues/1275
    """
    assert (
        isort.code(
            '''"""
My docstring
"""

from b import thing
from a import other_thing
'''
        )
        == '''"""
My docstring
"""

from a import other_thing
from b import thing
'''
    )

    assert (
        isort.code(
            '''"""
My docstring
"""

from b import thing
from a import other_thing
''',
            add_imports=["from b import thing"],
        )
        == '''"""
My docstring
"""

from a import other_thing
from b import thing
'''
    )


def test_blank_lined_removed_issue_1283() -> None:
    """Ensure isort doesn't accidentally remove blank lines after __version__ identifiers.
    See: https://github.com/pycqa/isort/issues/1283
    """
    test_input = """__version__ = "0.58.1"

from starlette import status
"""
    assert isort.code(test_input) == test_input


def test_extra_blank_line_added_nested_imports_issue_1290() -> None:
    """Ensure isort doesn't add unnecessary blank lines above nested imports.
    See: https://github.com/pycqa/isort/issues/1290
    """
    test_input = '''from typing import TYPE_CHECKING

# Special imports
from special import thing

if TYPE_CHECKING:
    # Special imports
    from special import another_thing


def func():
    """Docstring"""

    # Special imports
    from special import something_else
    return
'''
    assert (
        isort.code(
            test_input,
            import_heading_special="Special imports",
            known_special=["special"],
            sections=["FUTURE", "STDLIB", "THIRDPARTY", "SPECIAL", "FIRSTPARTY", "LOCALFOLDER"],
        )
        == test_input
    )


def test_add_imports_shouldnt_make_isort_unusable_issue_1297() -> None:
    """Test to ensure add imports doesn't cause any unexpected behaviour when combined with check
    See: https://github.com/pycqa/isort/issues/1297
    """
    assert isort.check_code(
        """from __future__ import unicode_literals

from os import path
""",
        add_imports={"from __future__ import unicode_literals"},
    )


def test_no_extra_lines_for_imports_in_functions_issue_1277() -> None:
    """Test to ensure isort doesn't introduce extra blank lines for imports within function.
    See: https://github.com/pycqa/isort/issues/1277
    """
    test_input = """
def main():
    import time

    import sys
"""
    expected_output = """
def main():
    import sys
    import time
"""
    assert isort.code(isort.code(isort.code(test_input))) == expected_output


def test_no_extra_blank_lines_in_methods_issue_1293() -> None:
    """Test to ensure isort isn't introducing extra lines in methods that contain imports
    See: https://github.com/pycqa/isort/issues/1293
    """
    test_input = """

class Something(object):
    def on_email_deleted(self, email):
        from hyperkitty.tasks import rebuild_thread_cache_new_email

        # update or cleanup thread                  # noqa: E303 (isort issue)
        if self.emails.count() == 0:
            ...
"""
    assert isort.code(test_input) == test_input
    assert isort.code(test_input, lines_after_imports=2) == test_input


def test_form_feed_blank_line_not_removed_issue_2562() -> None:
    """Ensure isort preserves form feed as a valid blank line."""
    test_input = 'import sys\n\n\f\nprint("!")\n'
    assert isort.code(test_input) == 'import sys\n\n\fprint("!")\n'
    assert isort.code(test_input, lines_after_imports=2) == test_input

    test_input = 'import sys\n\n\n\fprint("!")\n'
    assert isort.code(test_input) == 'import sys\n\n\fprint("!")\n'
    assert isort.code(test_input, lines_after_imports=2) == test_input


@pytest.mark.parametrize(
    "declaration", ["def f():\n    pass", "class C:\n    pass", "async def f():\n    pass"]
)
def test_form_feed_hidden_declaration_keeps_two_blank_lines_issue_2562(declaration: str) -> None:
    """A form feed hoisted in front of a top level declaration must not hide it.

    ``\\f`` is whitespace and resets the indentation column, so ``\\fdef f():`` is still a
    statement declaration: it keeps ``lines_after_imports`` at 2 and the output stays
    stable.  See: https://github.com/pycqa/isort/issues/2562
    """
    test_input = f"import sys\n\n\n\f\n{declaration}\n"
    expected = f"import sys\n\n\n\f{declaration}\n"
    assert isort.code(test_input) == expected
    assert isort.code(expected) == expected


def test_force_single_line_shouldnt_remove_preceding_comment_lines_issue_1296() -> None:
    """Tests to ensure force_single_line setting doesn't result in lost comments.
    See: https://github.com/pycqa/isort/issues/1296
    """
    test_input = """
# A comment
# A comment

# Oh no, I'm gone
from moo import foo
"""
    # assert isort.code(test_input) == test_input
    assert isort.code(test_input, force_single_line=True) == test_input


def test_ensure_new_line_before_comments_mixed_with_ensure_newline_before_comments_1295() -> None:
    """Tests to ensure that the black profile can be used in conjunction with
    force_sort_within_sections.

    See: https://github.com/pycqa/isort/issues/1295
    """
    test_input = """
from openzwave.group import ZWaveGroup
from openzwave.network import ZWaveNetwork

# pylint: disable=import-error
from openzwave.option import ZWaveOption
"""
    assert isort.code(test_input, profile="black") == test_input
    assert isort.code(test_input, profile="black", force_sort_within_sections=True) == test_input


def test_trailing_comma_doesnt_introduce_broken_code_with_comment_and_wrap_issue_1302() -> None:
    """Tests to assert the combination of include_trailing_comma and a wrapped line doesn't break.
    See: https://github.com/pycqa/isort/issues/1302.
    """
    assert (
        isort.code(
            """
from somewhere import very_very_very_very_very_very_long_symbol # some comment
""",
            line_length=50,
            include_trailing_comma=True,
        )
        == """
from somewhere import \\
    very_very_very_very_very_very_long_symbol  # some comment
"""
    )


def test_ensure_sre_parse_is_identified_as_stdlib_issue_1304() -> None:
    """Ensure sre_parse is identified as STDLIB.
    See: https://github.com/pycqa/isort/issues/1304.
    """
    assert isort.place_module("sre_parse") == isort.place_module("sre") == isort.sections.STDLIB


def test_add_imports_shouldnt_move_lower_comments_issue_1300() -> None:
    """Ensure add_imports doesn't move comments immediately below imports.
    See:: https://github.com/pycqa/isort/issues/1300.
    """
    test_input = """from __future__ import unicode_literals

from os import path

# A comment for a constant
ANSWER = 42
"""
    assert isort.code(test_input, add_imports=["from os import path"]) == test_input


def test_windows_newline_issue_1277() -> None:
    """Test to ensure windows new lines are correctly handled within indented scopes.
    See: https://github.com/pycqa/isort/issues/1277
    """
    assert (
        isort.code("\ndef main():\r\n    import time\r\n\n    import sys\r\n")
        == "\ndef main():\r\n    import sys\r\n    import time\r\n"
    )


def test_windows_newline_issue_1278() -> None:
    """Test to ensure windows new lines are correctly handled within indented scopes.
    See: https://github.com/pycqa/isort/issues/1278
    """
    assert isort.check_code(
        "\ntry:\r\n    import datadog_agent\r\n\r\n    "
        "from ..log import CheckLoggingAdapter, init_logging\r\n\r\n    init_logging()\r\n"
        "except ImportError:\r\n    pass\r\n"
    )


def test_check_never_passes_with_indented_headings_issue_1301() -> None:
    """Test to ensure that test can pass even when there are indented headings.
    See: https://github.com/pycqa/isort/issues/1301
    """
    assert isort.check_code(
        """
try:
    # stdlib
    import logging
    from os import abc, path
except ImportError:
    pass
""",
        import_heading_stdlib="stdlib",
    )


def test_isort_shouldnt_fail_on_long_from_with_dot_issue_1190() -> None:
    """Test to ensure that isort will correctly handle formatting a long from import that contains
    a dot.
    See: https://github.com/pycqa/isort/issues/1190
    """
    assert (
        isort.code(
            """
from this_is_a_very_long_import_statement.that_will_occur_across_two_lines\\
        .when_the_line_length.is_only_seventynine_chars import (
    function1,
    function2,
)
        """,
            line_length=79,
            multi_line_output=3,
        )
        == """
from this_is_a_very_long_import_statement.that_will_occur_across_two_lines"""
        """.when_the_line_length.is_only_seventynine_chars import (
    function1,
    function2
)
"""
    )


def test_isort_shouldnt_add_extra_new_line_when_fass_and_n_issue_1315() -> None:
    """Test to ensure isort doesn't add a second extra new line when combining --fss and -n options.
    See: https://github.com/pycqa/isort/issues/1315
    """
    assert isort.check_code(
        """import sys

# Comment canary
from . import foo
""",
        ensure_newline_before_comments=True,  # -n
        force_sort_within_sections=True,  # -fss
        show_diff=True,  # for better debugging in the case the test case fails.
    )

    assert (
        isort.code(
            """
from . import foo
# Comment canary
from .. import foo
""",
            ensure_newline_before_comments=True,
            force_sort_within_sections=True,
        )
        == """
from . import foo

# Comment canary
from .. import foo
"""
    )


def test_isort_doesnt_rewrite_import_with_dot_to_from_import_issue_1280() -> None:
    """Test to ensure isort doesn't rewrite imports in the from of import y.x into from y import x.
    This is because they are not technically fully equivalent to each other and can introduce broken
    behaviour.
    See: https://github.com/pycqa/isort/issues/1280
    """
    assert isort.check_code(
        """
        import test.module
        import test.module as m
        from test import module
        from test import module as m
    """,
        show_diff=True,
    )


def test_isort_shouldnt_introduce_extra_lines_with_fass_issue_1322() -> None:
    """Tests to ensure isort doesn't introduce extra lines when used with fass option.
    See: https://github.com/pycqa/isort/issues/1322
    """
    assert (
        isort.code(
            """
        import logging

# Comment canary
from foo import bar
import quux
""",
            force_sort_within_sections=True,
            ensure_newline_before_comments=True,
        )
        == """
        import logging

# Comment canary
from foo import bar
import quux
"""
    )


def test_comments_should_cause_wrapping_on_long_lines_black_mode_issue_1219() -> None:
    """Tests to ensure if isort encounters a single import line which is made too long with a
    comment it is wrapped when using black profile.
    See: https://github.com/pycqa/isort/issues/1219
    """
    assert isort.check_code(
        """
from many_stop_words import (
    get_stop_words as get_base_stopwords,  # extended list of stop words, also for en
)
""",
        show_diff=True,
        profile="black",
    )


def test_comment_blocks_should_stay_associated_without_extra_lines_issue_1156() -> None:
    """Tests to ensure isort doesn't add an extra line when there are large import blocks
    or otherwise warp the intent.
    See: https://github.com/pycqa/isort/issues/1156
    """
    assert (
        isort.code(
            """from top_level_ignored import config  # isort:skip
####################################
# COMMENT BLOCK SEPARATING THESE   #
####################################
from ast import excepthandler
import logging
"""
        )
        == """from top_level_ignored import config  # isort:skip
import logging
####################################
# COMMENT BLOCK SEPARATING THESE   #
####################################
from ast import excepthandler
"""
    )


def test_comment_shouldnt_be_duplicated_with_fass_enabled_issue_1329() -> None:
    """Tests to ensure isort doesn't duplicate comments when imports occur with comment on top,
    immediately after large comment blocks.
    See: https://github.com/pycqa/isort/pull/1329/files.
    """
    assert isort.check_code(
        """'''
Multi-line docstring
'''
# Comment for A.
import a
# Comment for B - not A!
import b
""",
        force_sort_within_sections=True,
        show_diff=True,
    )


def test_wrap_mode_equal_to_line_length_with_indendet_imports_issue_1333() -> None:
    assert isort.check_code(
        """
import a
import b


def function():
    import a as b
    import c as d
""",
        line_length=17,
        wrap_length=17,
        show_diff=True,
    )


def test_isort_skipped_nested_imports_issue_1339() -> None:
    """Ensure `isort:skip are honored in nested imports.
    See: https://github.com/pycqa/isort/issues/1339.
    """
    assert isort.check_code(
        """
    def import_test():
        from os ( # isort:skip
            import path
        )
    """,
        show_diff=True,
    )


def test_windows_diff_too_large_misrepresentative_issue_1348(test_path: Path) -> None:
    """Ensure isort handles windows files correctly when it come to producing a diff with --diff.
    See: https://github.com/pycqa/isort/issues/1348
    """
    diff_output = StringIO()
    isort.file(test_path / "example_crlf_file.py", show_diff=diff_output)
    diff_output.seek(0)
    assert diff_output.read().endswith(
        "-1,5 +1,5 @@\n+import a\r\n import b\r\n-import a\r\n \r\n \r\n def func():\r\n"
    )


def test_combine_as_does_not_lose_comments_issue_1321() -> None:
    """Test to ensure isort doesn't lose comments when --combine-as is used.
    See: https://github.com/pycqa/isort/issues/1321
    """
    test_input = """
from foo import *  # noqa
from foo import bar as quux  # other
from foo import x as a  # noqa

import operator as op  # op comment
import datetime as dtime  # dtime comment

from datetime import date as d  # dcomm
from datetime import datetime as dt  # dtcomm
"""

    expected_output = """
import datetime as dtime  # dtime comment
import operator as op  # op comment
from datetime import date as d, datetime as dt  # dcomm; dtcomm

from foo import *  # noqa
from foo import bar as quux, x as a  # other; noqa
"""

    assert isort.code(test_input, combine_as_imports=True) == expected_output


def test_combine_as_does_not_lose_comments_issue_1381() -> None:
    """Test to ensure isort doesn't lose comments when --combine-as is used.
    See: https://github.com/pycqa/isort/issues/1381
    """
    test_input = """
from smtplib import SMTPConnectError, SMTPNotSupportedError  # important comment
"""
    assert "# important comment" in isort.code(test_input, combine_as_imports=True)

    test_input = """
from appsettings import AppSettings, ObjectSetting, StringSetting  # type: ignore
"""
    assert "# type: ignore" in isort.code(test_input, combine_as_imports=True)


def test_combine_as_force_single_line_keeps_aliased_import_comments_issue_2094() -> None:
    """Trailing comments on aliased imports are kept with --combine-as and --force-single-line.

    See: https://github.com/pycqa/isort/issues/2094
    """
    test_input = """
from other_module import other_function  # type: ignore [import]  # pylint: disable=no-name-in-module
from some_module import the_function as some_function  # type: ignore
from some_other_module import another_function as yet_another_function  # type: ignore [import]  # pylint: disable=no-name-in-module
"""  # noqa: E501
    expected_output = """
from other_module import \\
    other_function  # type: ignore [import]  # pylint: disable=no-name-in-module
from some_module import the_function as some_function  # type: ignore
from some_other_module import \\
    another_function as \\
    yet_another_function  # type: ignore [import]  # pylint: disable=no-name-in-module
"""

    output = isort.code(test_input, combine_as_imports=True, force_single_line=True)

    assert output == expected_output
    assert isort.code(output, combine_as_imports=True, force_single_line=True) == output


def test_combine_as_force_single_line_keeps_comment_on_wrapped_alias() -> None:
    test_input = "from m import very_long_attribute_name as m  # important trailing comment"
    expected_output = """from m import \\
    very_long_attribute_name as \\
    m  # important trailing comment
"""

    output = isort.code(test_input, combine_as_imports=True, force_single_line=True, line_length=40)

    assert output == expected_output
    assert (
        isort.code(output, combine_as_imports=True, force_single_line=True, line_length=40)
        == output
    )


def test_combine_as_force_single_line_keeps_comments_for_same_imported_name() -> None:
    test_input = """from m import (
    a as x,  # first
    a as y,  # second
)
"""
    expected_output = """from m import a as x  # first
from m import a as y  # second
"""

    output = isort.code(test_input, combine_as_imports=True, force_single_line=True)

    assert output == expected_output
    assert isort.code(output, combine_as_imports=True, force_single_line=True) == output


def test_incorrect_grouping_when_comments_issue_1396() -> None:
    """Test to ensure isort groups import correct independent of the comments present.
    See: https://github.com/pycqa/isort/issues/1396
    """
    assert (
        isort.code(
            """from django.shortcuts import render
from apps.profiler.models import Project
from django.contrib.auth.decorators import login_required
from django.views.generic import (
    # ListView,
    # DetailView,
    TemplateView,
    # CreateView,
    # View
)
""",
            line_length=88,
            known_first_party=["apps"],
            known_django=["django"],
            sections=["FUTURE", "STDLIB", "DJANGO", "THIRDPARTY", "FIRSTPARTY", "LOCALFOLDER"],
        )
        == """from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.generic import \\
    TemplateView  # ListView,; DetailView,; CreateView,; View

from apps.profiler.models import Project
"""
    )
    assert (
        isort.code(
            """from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from apps.profiler.models import Project

from django.views.generic import ( # ListView,; DetailView,; CreateView,; View
    TemplateView,
)
""",
            line_length=88,
            known_first_party=["apps"],
            known_django=["django"],
            sections=["FUTURE", "STDLIB", "DJANGO", "THIRDPARTY", "FIRSTPARTY", "LOCALFOLDER"],
            include_trailing_comma=True,
            multi_line_output=3,
            force_grid_wrap=0,
            use_parentheses=True,
            ensure_newline_before_comments=True,
        )
        == """from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.generic import (  # ListView,; DetailView,; CreateView,; View
    TemplateView,
)

from apps.profiler.models import Project
"""
    )


def test_reverse_relative_combined_with_force_sort_within_sections_issue_1395() -> None:
    """Test to ensure reverse relative combines well with other common isort settings.
    See: https://github.com/pycqa/isort/issues/1395.
    """
    assert isort.check_code(
        """from .fileA import a_var
from ..fileB import b_var
""",
        show_diff=True,
        reverse_relative=True,
        force_sort_within_sections=True,
        order_by_type=False,
        case_sensitive=False,
        multi_line_output=5,
        sections=["FUTURE", "STDLIB", "THIRDPARTY", "FIRSTPARTY", "APPLICATION", "LOCALFOLDER"],
        lines_after_imports=2,
        no_lines_before="LOCALFOLDER",
    )


def test_isort_should_be_able_to_add_independent_of_doc_string_placement_issue_1420() -> None:
    """isort should be able to know when an import requested to be added is successfully added,
    independent of where the top doc string is located.
    See: https://github.com/PyCQA/isort/issues/1420
    """
    assert isort.check_code(
        '''"""module docstring"""

import os
''',
        show_diff=True,
        add_imports=["os"],
    )


def test_force_single_line_should_not_influence_order_of_star_import() -> None:
    """isort should never move comments to different import statement.

    Originally reported as an issue with moving comments across import statements,
    see: https://github.com/PyCQA/isort/issues/1427
    """
    expected = """from package import *  # noqa
from package import CONSTANT
"""
    assert isort.check_code(
        expected,
        force_single_line=False,
        show_diff=True,
    )
    assert isort.check_code(
        expected,
        force_single_line=True,
        show_diff=True,
    )
    assert (
        isort.code(
            """from package import CONSTANT
from package import *  # noqa
""",
            force_single_line=False,
        )
        == expected
    )
    assert (
        isort.code(
            """from package import CONSTANT
from package import *  # noqa
""",
            force_single_line=True,
        )
        == expected
    )


def test_isort_doesnt_misplace_comments_issue_1431() -> None:
    """Test to ensure isort won't misplace comments.
    See: https://github.com/PyCQA/isort/issues/1431
    """
    input_text = """from com.my_lovely_company.my_lovely_team.my_lovely_project.my_lovely_component import (
    MyLovelyCompanyTeamProjectComponent,  # NOT DRY
)
from com.my_lovely_company.my_lovely_team.my_lovely_project.my_lovely_component import (
    MyLovelyCompanyTeamProjectComponent as component,  # DRY
)
"""  # noqa: E501
    assert isort.code(input_text, profile="black") == input_text


def test_isort_doesnt_misplace_add_import_issue_1445() -> None:
    """Test to ensure isort won't misplace an added import depending on docstring position
    See: https://github.com/PyCQA/isort/issues/1445
    """
    assert (
        isort.code(
            '''#!/usr/bin/env python

"""module docstring"""
''',
            add_imports=["import os"],
        )
        == '''#!/usr/bin/env python

"""module docstring"""

import os
'''
    )

    assert isort.check_code(
        '''#!/usr/bin/env python

"""module docstring"""

import os
    ''',
        add_imports=["import os"],
        show_diff=True,
    )


def test_isort_doesnt_mangle_code_when_adding_imports_issue_1444() -> None:
    """isort should NEVER mangle code. This particularly nasty and easy to reproduce bug,
    caused isort to produce invalid code just by adding a single import statement depending
    on comment placement.
    See: https://github.com/PyCQA/isort/issues/1444
    """
    assert (
        isort.code(
            '''

"""module docstring"""
''',
            add_imports=["import os"],
        )
        == '''

"""module docstring"""

import os
'''
    )


def test_isort_float_to_top_with_sort_on_off_tests() -> None:
    """Characterization test for current behaviour of float-to-top on isort: on/off sections.
    - imports in isort:off sections stay where they are
    - imports in isort:on sections float up, but to the top of the isort:on section (not the
      top of the file)"""
    assert (
        isort.code(
            """
def foo():
    pass

import a

# isort: off
import stays_in_section

x = 1

import stays_in_place

# isort: on

def bar():
    pass

import floats_to_top_of_section

def baz():
    pass
""",
            float_to_top=True,
        )
        == """import a


def foo():
    pass

# isort: off
import stays_in_section

x = 1

import stays_in_place

# isort: on
import floats_to_top_of_section


def bar():
    pass


def baz():
    pass
"""
    )

    to_sort = """# isort: off

def foo():
    pass

import stays_in_place
import no_float_to_to_top
import no_ordering

def bar():
    pass
"""

    # No changes if isort is off
    assert isort.code(to_sort, float_to_top=True) == to_sort


@pytest.mark.parametrize(
    "code",
    [
        pytest.param("\n\n\n\n", id="only_blank_lines"),
        pytest.param("\r\n\r\n\r\n", id="only_blank_lines_crlf"),
        pytest.param(
            "import a\nimport b\n\n# isort: split\n\n\n\n# isort: split\nimport c\nimport d\n",
            id="blank_lines_between_splits",
        ),
        pytest.param(
            "import b\n\n# isort: off\nimport z\nimport y\n# isort: on\n\n\n\n"
            "# isort: split\nimport d\n",
            id="blank_lines_after_isort_on",
        ),
    ],
)
def test_float_to_top_keeps_a_run_of_blank_lines_between_directives_issue_2858(code: str) -> None:
    # Already sorted, so floating imports must not change anything,
    # and in particular must not drop one blank line on every run.
    assert isort.code(code, float_to_top=True) == code
    assert isort.code(code, float_to_top=True) == isort.code(code)


def test_isort_float_to_top_respects_isort_off_with_crlf_issue_2528() -> None:
    to_sort = """
import b
import a

# isort: off
pytest.importorskip('cattrs')

import z
import y
    """

    assert (
        isort.code(to_sort, float_to_top=True)
        == """
import a
import b

# isort: off
pytest.importorskip('cattrs')

import z
import y
    """
    )


@pytest.mark.parametrize("float_to_top", [False, True])
@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
@pytest.mark.parametrize("surrounding_imports", [False, True])
def test_closing_split_preserves_import_issue_2680(
    float_to_top: bool, line_ending: str, surrounding_imports: bool
) -> None:
    source = "from collections import (\n    zeta,\n    Alpha,\n)  # isort: split\n"
    if surrounding_imports:
        source = "import z\n\n" + source + "\nimport a\n"
    source = source.replace("\n", line_ending)

    result = isort.code(source, float_to_top=float_to_top)
    assert result == source
    assert isort.code(result, float_to_top=float_to_top) == result


@pytest.mark.parametrize("float_to_top", [False, True])
def test_closing_split_preserves_nested_import_issue_2680(float_to_top: bool) -> None:
    source = """
def example():
    import z

    from collections import (
        zeta,
        Alpha,
    )  # isort: split

    import a
"""

    result = isort.code(source, float_to_top=float_to_top)
    assert result == source
    assert isort.code(result, float_to_top=float_to_top) == result


def test_closing_split_floats_imports_around_code_issue_2680() -> None:
    source = """before = True
import sys

from collections import (
    zeta,
    Alpha,
)  # isort: split

after = True
import os
"""
    expected = """import sys

before = True

from collections import (
    zeta,
    Alpha,
)  # isort: split
import os

after = True
"""

    result = isort.code(source, float_to_top=True)
    assert result == expected
    assert isort.code(result, float_to_top=True) == result


@pytest.mark.parametrize("float_to_top", [False, True])
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            "import sys\nimport os; \\\n    from pathlib import Path\n",
            "import sys\n\nimport os; \\\n    from pathlib import Path\n",
        ),
        (
            'from os import (  # isort: split\n    path,\n); text = """\n'
            'from collections import (\n"""\n',
            'from os import (  # isort: split\n    path,\n); text = """\n'
            'from collections import (\n"""\n',
        ),
        ('import os; text = "("  # isort: split\n', 'import os; text = "("  # isort: split\n'),
        (
            'from os import (\n    path,\n); text = "("  # isort: split\n',
            'from os import (\n    path,\n); text = "("  # isort: split\n',
        ),
    ],
)
def test_split_review_controls_issue_2680(float_to_top: bool, source: str, expected: str) -> None:
    result = isort.code(source, float_to_top=float_to_top)
    assert result == expected
    assert isort.code(result, float_to_top=float_to_top) == result


def test_isort_doesnt_float_to_top_correctly_when_imports_not_at_top_issue_1382() -> None:
    """isort should float existing imports to the top, if they are currently below the top.
    See: https://github.com/PyCQA/isort/issues/1382
    """
    assert (
        isort.code(
            """
def foo():
    pass

import a

def bar():
    pass
""",
            float_to_top=True,
        )
        == """import a


def foo():
    pass


def bar():
    pass
"""
    )

    assert (
        isort.code(
            """






def foo():
    pass

import a

def bar():
    pass
""",
            float_to_top=True,
        )
        == """import a


def foo():
    pass


def bar():
    pass
"""
    )

    assert (
        isort.code(
            '''"""My comment


"""
def foo():
    pass

import a

def bar():
    pass
''',
            float_to_top=True,
        )
        == '''"""My comment


"""
import a


def foo():
    pass


def bar():
    pass
'''
    )

    assert (
        isort.code(
            '''
"""My comment


"""
def foo():
    pass

import a

def bar():
    pass
''',
            float_to_top=True,
        )
        == '''
"""My comment


"""
import a


def foo():
    pass


def bar():
    pass
'''
    )

    assert (
        isort.code(
            '''#!/usr/bin/env bash
"""My comment


"""
def foo():
    pass

import a

def bar():
    pass
''',
            float_to_top=True,
        )
        == '''#!/usr/bin/env bash
"""My comment


"""
import a


def foo():
    pass


def bar():
    pass
'''
    )

    assert (
        isort.code(
            '''#!/usr/bin/env bash

"""My comment


"""
def foo():
    pass

import a

def bar():
    pass
''',
            float_to_top=True,
        )
        == '''#!/usr/bin/env bash

"""My comment


"""
import a


def foo():
    pass


def bar():
    pass
'''
    )


def test_empty_float_to_top_shouldnt_error_issue_1453() -> None:
    """isort shouldn't error when float to top is set with a mostly empty file"""
    assert isort.check_code(
        """
""",
        show_diff=True,
        float_to_top=True,
    )
    assert isort.check_code(
        """
""",
        show_diff=True,
    )


def test_import_sorting_shouldnt_be_endless_with_headers_issue_1454() -> None:
    """isort should never enter an endless sorting loop.
    See: https://github.com/PyCQA/isort/issues/1454
    """
    assert isort.check_code(
        """

# standard library imports
import sys

try:
    # Comment about local lib
    # related third party imports
    from local_lib import stuff
except ImportError as e:
    pass
""",
        known_third_party=["local_lib"],
        import_heading_thirdparty="related third party imports",
        show_diff=True,
    )


def test_isort_should_leave_non_import_from_lines_alone_issue_1488() -> None:
    """isort should never mangle non-import from statements.
    See: https://github.com/PyCQA/isort/issues/1488
    """
    raise_from_should_be_ignored = """
raise SomeException("Blah") \\
    from exceptionsInfo.popitem()[1]
"""
    assert isort.check_code(raise_from_should_be_ignored, show_diff=True)

    yield_from_should_be_ignored = """
def generator_function():
    yield \\
        from other_function()[1]
"""
    assert isort.check_code(yield_from_should_be_ignored, show_diff=True)

    wont_ignore_comment_contiuation = """
# one

# two


def function():
    # three \\
    import b
    import a
"""
    assert (
        isort.code(wont_ignore_comment_contiuation)
        == """
# one

# two


def function():
    # three \\
    import a
    import b
"""
    )

    will_ignore_if_non_comment_continuation = """
# one

# two


def function():
    raise \\
    import b
    import a
"""
    assert isort.check_code(will_ignore_if_non_comment_continuation, show_diff=True)

    yield_from_parens_should_be_ignored = """
def generator_function():
    (
     yield
     from other_function()[1]
    )
"""
    assert isort.check_code(yield_from_parens_should_be_ignored, show_diff=True)

    yield_from_lots_of_parens_and_space_should_be_ignored = """
def generator_function():
    (
    (
    ((((
    (((((
    ((
    (((
     yield



     from other_function()[1]
    )))))))))))))
    )))
"""
    assert isort.check_code(yield_from_lots_of_parens_and_space_should_be_ignored, show_diff=True)

    yield_from_should_be_ignored_when_following_import_statement = """
def generator_function():
    import os

    yield \\
    from other_function()[1]
"""
    assert isort.check_code(
        yield_from_should_be_ignored_when_following_import_statement, show_diff=True
    )

    yield_at_file_end_ignored = """
def generator_function():
    (
    (
    ((((
    (((((
    ((
    (((
     yield
"""
    assert isort.check_code(yield_at_file_end_ignored, show_diff=True)

    raise_at_file_end_ignored = """
def generator_function():
    (
    (
    ((((
    (((((
    ((
    (((
     raise (
"""
    assert isort.check_code(raise_at_file_end_ignored, show_diff=True)

    raise_from_at_file_end_ignored = """
def generator_function():
    (
    (
    ((((
    (((((
    ((
    (((
     raise \\
     from \\
"""
    assert isort.check_code(raise_from_at_file_end_ignored, show_diff=True)


def test_isort_float_to_top_correctly_identifies_single_line_comments_1499() -> None:
    """Test to ensure isort correctly handles the case where float to top is used
    to push imports to the top and the top comment is a multiline type but only
    one line.
    See: https://github.com/PyCQA/isort/issues/1499
    """
    assert isort.code(
        '''#!/usr/bin/env bash
"""My comment"""
def foo():
    pass

import a

def bar():
    pass
''',
        float_to_top=True,
    ) == (
        '''#!/usr/bin/env bash
"""My comment"""
import a


def foo():
    pass


def bar():
    pass
'''
    )
    assert isort.code(
        """#!/usr/bin/env bash
'''My comment'''
def foo():
    pass

import a

def bar():
    pass
""",
        float_to_top=True,
    ) == (
        """#!/usr/bin/env bash
'''My comment'''
import a


def foo():
    pass


def bar():
    pass
"""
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


def test_isort_shouldnt_mangle_from_multi_line_string_issue_1507() -> None:
    """isort was seen mangling lines that happened to contain the word from after
    a yield happened to be in a file. Clearly this shouldn't happen.
    See: https://github.com/PyCQA/isort/issues/1507.
    """
    assert isort.check_code(
        '''
def a():
    yield f(
        """
        select %s from (values %%s) as t(%s)
        """
    )

def b():
    return (
        """
        select name
        from foo
        """
        % main_table
    )

def c():
    query = (
        """
        select {keys}
        from (values %s) as t(id)
        """
    )

def d():
    query = f"""select t.id
                from {table} t
                {extra}"""
''',
        show_diff=True,
    )


def test_isort_should_keep_all_as_and_non_as_imports_issue_1523() -> None:
    """isort should keep as and non-as imports of the same path that happen to exist within the
    same statement.
    See: https://github.com/PyCQA/isort/issues/1523.
    """
    assert isort.check_code(
        """
from selenium.webdriver import Remote, Remote as Driver
""",
        show_diff=True,
        combine_as_imports=True,
    )


def test_isort_shouldnt_introduce_syntax_error_issue_1539() -> None:
    """isort should NEVER introduce syntax errors.
    In 5.5.4 some strings that contained a line starting with from could lead to no empty paren.
    See: https://github.com/PyCQA/isort/issues/1539.
    """
    assert isort.check_code(
        '''"""Foobar
    from {}""".format(
    "bar",
)
''',
        show_diff=True,
    )
    assert isort.check_code(
        '''"""Foobar
    import {}""".format(
    "bar",
)
''',
        show_diff=True,
    )
    assert (
        isort.code(
            '''"""Foobar
    from {}"""
    from a import b, a
''',
        )
        == '''"""Foobar
    from {}"""
    from a import a, b
'''
    )
    assert (
        isort.code(
            '''"""Foobar
    from {}"""
    import b
    import a
''',
        )
        == '''"""Foobar
    from {}"""
    import a
    import b
'''
    )


def test_isort_shouldnt_split_skip_issue_1548() -> None:
    """Ensure isort doesn't add a spurious new line if isort: skip is combined with float to top.
    See: https://github.com/PyCQA/isort/issues/1548.
    """
    assert isort.check_code(
        """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
    prune_dependencies,
)
""",
        show_diff=True,
        profile="black",
        float_to_top=True,
    )
    assert isort.check_code(
        """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
    prune_dependencies,
)
import a
import b
""",
        show_diff=True,
        profile="black",
        float_to_top=True,
    )
    assert isort.check_code(
        """from tools.dependency_pruning.prune_dependencies import  # isort:skip
import a
import b
""",
        show_diff=True,
        float_to_top=True,
    )
    assert isort.check_code(
        """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
    a
)
import b
""",
        show_diff=True,
        profile="black",
        float_to_top=True,
    )
    assert isort.check_code(
        """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
        )
""",
        show_diff=True,
        profile="black",
        float_to_top=True,
    )
    assert isort.check_code(
        """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
)""",
        show_diff=True,
        profile="black",
        float_to_top=True,
    )
    assert (
        isort.code(
            """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
)
""",
            profile="black",
            float_to_top=True,
            add_imports=["import os"],
        )
        == """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
)
import os
"""
    )
    assert (
        isort.code(
            """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
)""",
            profile="black",
            float_to_top=True,
            add_imports=["import os"],
        )
        == """from tools.dependency_pruning.prune_dependencies import (  # isort:skip
)
import os
"""
    )


def test_isort_shouldnt_split_skip_issue_1556() -> None:
    assert isort.check_code(
        """
from tools.dependency_pruning.prune_dependencies import (  # isort:skip
    prune_dependencies,
)
from tools.developer_pruning.prune_developers import (  # isort:skip
    prune_developers,
)
""",
        show_diff=True,
        profile="black",
        float_to_top=True,
    )
    assert isort.check_code(
        """
from tools.dependency_pruning.prune_dependencies import (  # isort:skip
    prune_dependencies,
)
from tools.developer_pruning.prune_developers import x  # isort:skip
""",
        show_diff=True,
        profile="black",
        float_to_top=True,
    )


def test_isort_losing_imports_vertical_prefix_from_module_import_wrap_mode_issue_1542() -> None:
    """Ensure isort doesn't lose imports when a comment is combined with an import and
    wrap mode VERTICAL_PREFIX_FROM_MODULE_IMPORT is used.
    See: https://github.com/PyCQA/isort/issues/1542.
    """
    assert (
        isort.code(
            """
from xxxxxxxxxxxxxxxx import AAAAAAAAAA, BBBBBBBBBB
from xxxxxxxxxxxxxxxx import CCCCCCCCC, DDDDDDDDD  # xxxxxxxxxxxxxxxxxx

print(CCCCCCCCC)
""",
            multi_line_output=9,
        )
        == """
from xxxxxxxxxxxxxxxx import AAAAAAAAAA, BBBBBBBBBB  # xxxxxxxxxxxxxxxxxx
from xxxxxxxxxxxxxxxx import CCCCCCCCC, DDDDDDDDD

print(CCCCCCCCC)
"""
    )

    assert isort.check_code(
        """
from xxxxxxxxxxxxxxxx import AAAAAAAAAA, BBBBBBBBBB

from xxxxxxxxxxxxxxxx import CCCCCCCCC, DDDDDDDDD  # xxxxxxxxxxxxxxxxxx isort: skip

print(CCCCCCCCC)
""",
        show_diff=True,
        multi_line_output=9,
    )


def test_isort_adding_second_comma_issue_1621() -> None:
    """Ensure isort doesn't add a second comma when very long comment is present
    See: https://github.com/PyCQA/isort/issues/1621.
    """
    assert isort.check_code(
        """from .test import (
    TestTestTestTestTestTest2 as TestTestTestTestTestTest1,  """
        """# Some really long comment bla bla bla bla bla
)
""",
        profile="black",
        show_diff=True,
    )
    assert (
        isort.code(
            """from .test import (
    TestTestTestTestTestTest2 as TestTestTestTestTestTest1  """
            """# Some really long comment bla bla bla bla bla
)
""",
            profile="black",
        )
        == """from .test import (
    TestTestTestTestTestTest2 as TestTestTestTestTestTest1,  """
        """# Some really long comment bla bla bla bla bla
)
"""
    )


def test_isort_shouldnt_duplicate_comments_issue_1631() -> None:
    assert isort.check_code(
        """
import a  # a comment
import a as b  # b comment
""",
        show_diff=True,
    )
    assert (
        isort.code(
            """
import a  # a comment
import a as a  # b comment
""",
            remove_redundant_aliases=True,
        )
        == """
import a  # a comment; b comment
"""
    )


def test_isort_shouldnt_add_extra_new_lines_with_import_heading_issue_1670() -> None:
    snippet = """#!/usr/bin/python3 -ttu
# Standard Library
import argparse
import datetime

import attr
import requests


def foo() -> int:
    print("Hello world")
    return 0


def spam():


    # Standard Library
    import collections
    import logging
"""
    assert (
        isort.code(
            snippet,
            import_heading_stdlib="Standard Library",
        )
        == snippet
    )


def test_isort_shouldnt_add_extra_line_float_to_top_issue_1667() -> None:
    assert isort.check_code(
        """
import sys

sys.path.insert(1, 'path/containing/something_else/..')

import something_else  # isort:skip

# Some constant
SOME_CONSTANT = 4
""",
        show_diff=True,
        float_to_top=True,
    )


def test_isort_shouldnt_move_noqa_comment_issue_1594() -> None:
    assert (
        isort.code(
            """
from .test import TestTestTestTestTestTest1  # noqa: F401
from .test import TestTestTestTestTestTest2, TestTestTestTestTestTest3, """
            """TestTestTestTestTestTest4, TestTestTestTestTestTest5  # noqa: F401
""",
            profile="black",
        )
        == """
from .test import (  # noqa: F401
    TestTestTestTestTestTest1,
    TestTestTestTestTestTest2,
    TestTestTestTestTestTest3,
    TestTestTestTestTestTest4,
    TestTestTestTestTestTest5,
)
"""
    )


def test_isort_correctly_handles_unix_vs_linux_newlines_issue_1566() -> None:
    import_statement = (
        "from impacket.smb3structs import (\n"
        "SMB2_CREATE, SMB2_FLAGS_DFS_OPERATIONS, SMB2_IL_IMPERSONATION, "
        "SMB2_OPLOCK_LEVEL_NONE, SMB2Create,"
        "\nSMB2Create_Response, SMB2Packet)\n"
    )
    assert isort.code(import_statement, line_length=120) == isort.code(
        import_statement.replace("\n", "\r\n"), line_length=120
    ).replace("\r\n", "\n")


def test_isort_treats_src_paths_same_as_from_config_as_cli_issue_1711(tmp_path: Path) -> None:
    assert isort.check_code(
        """
import mymodule
import sqlalchemy
""",
        show_diff=True,
    )

    config_file = tmp_path / ".isort.cfg"
    config_file.write_text(
        """
[settings]
src_paths=
    api
"""
    )
    api_dir = tmp_path / "api"
    api_dir.mkdir()
    (api_dir / "mymodule.py").write_text("# comment")

    config = isort.settings.Config(str(config_file))
    assert isort.check_code(
        """
import sqlalchemy

import mymodule
""",
        show_diff=True,
        config=config,
    )


def test_isort_should_never_quietly_remove_imports_in_hanging_line_mode_issue_1741() -> None:
    assert (
        isort.code(
            """
from src import abcd, qwerty, efg, xyz  # some comment
""",
            line_length=50,
            multi_line_output=2,
        )
        == """
from src import abcd, efg, qwerty, xyz \\
    # some comment
"""
    )
    assert (
        isort.code(
            """
from src import abcd, qwerty, efg, xyz  # some comment
""",
            line_length=54,
            multi_line_output=2,
        )
        == """
from src import abcd, efg, qwerty, xyz  # some comment
"""
    )
    assert (
        isort.code(
            """
from src import abcd, qwerty, efg, xyz  # some comment
""",
            line_length=53,
            multi_line_output=2,
        )
        == """
from src import abcd, efg, qwerty, xyz \\
    # some comment
"""
    )
    assert (
        isort.code(
            """
from src import abcd, qwerty, efg, xyz  # some comment
""",
            line_length=30,
            multi_line_output=2,
        )
        == """
from src import abcd, efg, \\
    qwerty, xyz \\
    # some comment
"""
    )


@pytest.mark.parametrize("multi_line_output", range(12))
def test_isort_should_never_quietly_remove_imports_in_any_hangin_mode_issue_1741(
    multi_line_output: int,
) -> None:
    sorted_code = isort.code(
        """
from src import abcd, qwerty, efg, xyz  # some comment
""",
        line_length=30,
        multi_line_output=multi_line_output,
    )
    assert "abcd" in sorted_code
    assert "qwerty" in sorted_code
    assert "efg" in sorted_code
    assert "xyz" in sorted_code


def test_isort_should_keep_multi_noqa_with_star_issue_1744() -> None:
    assert isort.check_code(
        """
from typing import *  # noqa
from typing import IO, BinaryIO, Union  # noqa
""",
        show_diff=True,
    )
    assert isort.check_code(
        """
from typing import *  # noqa 1
from typing import IO, BinaryIO, Union  # noqa 2
""",
        show_diff=True,
    )
    assert isort.check_code(
        """
from typing import *  # noqa
from typing import IO, BinaryIO, Union
""",
        show_diff=True,
    )
    assert isort.check_code(
        """
from typing import *
from typing import IO, BinaryIO, Union  # noqa
""",
        show_diff=True,
    )
    assert (
        isort.code(
            """
from typing import *  # hi
from typing import IO, BinaryIO, Union  # noqa
""",
            combine_star=True,
        )
        == """
from typing import *  # noqa; hi
"""
    )
    assert (
        isort.code(
            """
from typing import *  # noqa
from typing import IO, BinaryIO, Union  # noqa
""",
            combine_star=True,
        )
        == """
from typing import *  # noqa
"""
    )


def test_isort_should_keep_multiple_noqa_comments_force_single_line_mode_issue_1721() -> None:
    assert isort.check_code(
        """
from some_very_long_filename_to_import_from_that_causes_a_too_long_import_row import (  # noqa: E501
    CONSTANT_1,
)
from some_very_long_filename_to_import_from_that_causes_a_too_long_import_row import (  # noqa: E501
    CONSTANT_2,
)
""",
        show_diff=True,
        profile="black",
        force_single_line=True,
    )


def test_isort_should_only_add_imports_to_valid_location_issue_1769() -> None:
    assert (
        isort.code(
            '''v = """
""".split(
    "\n"
)
''',
            add_imports=["from __future__ import annotations"],
        )
        == '''from __future__ import annotations

v = """
""".split(
    "\n"
)
'''
    )
    assert (
        isort.code(
            '''v=""""""''',
            add_imports=["from __future__ import annotations"],
        )
        == '''from __future__ import annotations

v=""""""
'''
    )


def test_literal_sort_at_top_of_file_issue_1792() -> None:
    assert (
        isort.code(
            '''"""I'm a docstring! Look at me!"""

# isort: unique-list
__all__ = ["Foo", "Foo", "Bar"]

from typing import final  # arbitrary


@final
class Foo:
    ...


@final
class Bar:
    ...
'''
        )
        == '''"""I'm a docstring! Look at me!"""

# isort: unique-list
__all__ = ["Bar", "Foo"]

from typing import final  # arbitrary


@final
class Foo:
    ...


@final
class Bar:
    ...
'''
    )


def test_isort_should_produce_the_same_code_on_subsequent_runs_issue_1799(
    tmp_path: Path,
) -> None:
    code = """import sys

from importlib.metadata import PackageNotFoundError, version
"""
    config_file = tmp_path / ".isort.cfg"
    config_file.write_text(
        """[isort]
profile=black
src_paths=isort,test
line_length=100
skip=.tox,.venv,build,dist,docs,tests
extra_standard_library=pkg_resources,setuptools,typing
known_test=pytest
known_first_party=ibpt
sections=FUTURE,STDLIB,TEST,THIRDPARTY,FIRSTPARTY,LOCALFOLDER
import_heading_firstparty=internal
import_heading_thirdparty=external
"""
    )
    settings = isort.settings.Config(str(config_file))
    assert isort.code(code, config=settings) == isort.code(
        isort.code(code, config=settings), config=settings
    )


def test_check_code_should_not_false_positive_with_float_to_top_and_add_imports() -> None:
    """isort check_code should not report incorrectly sorted imports when
    float_to_top and add_imports are used together and the import is already present.
    See: https://github.com/PyCQA/isort/issues/1971
    """
    assert isort.check_code(
        isort.code("1\n", float_to_top=True, add_imports=["import os"]),
        float_to_top=True,
        add_imports=["import os"],
    )


@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
@pytest.mark.parametrize(
    "boundary",
    [
        "# isort: split\n",
        "import z  # isort: split\n",
        "# isort: off\nimport z\nimport a\n# isort: on\n",
    ],
)
def test_float_to_top_check_accepts_unchanged_sections_issue_2681(
    line_ending: str, boundary: str
) -> None:
    source = ("import os\n\n" + boundary + "\nimport sys\n").replace("\n", line_ending)

    assert isort.code(source, float_to_top=True) == source
    assert isort.check_code(source, float_to_top=True, show_diff=True)


@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
@pytest.mark.parametrize("blank_lines", [0, 1, 3])
def test_float_to_top_preserves_boundary_spacing_issue_2681(
    line_ending: str, blank_lines: int
) -> None:
    source = ("import os\n" + "\n" * blank_lines + "# isort: split\n").replace("\n", line_ending)
    result = _float_to_top(StringIO(source), [], isort.Config(float_to_top=True), "py")

    assert result.input_stream.read() == source
    assert not result.made_changes


@pytest.mark.parametrize("line_ending", ["\n", "\r\n"])
def test_float_to_top_check_detects_unsorted_sections_issue_2681(line_ending: str) -> None:
    source = "import sys\nimport os\n\n# isort: split\n\nimport a\n".replace("\n", line_ending)
    expected = "import os\nimport sys\n\n# isort: split\n\nimport a\n".replace("\n", line_ending)

    assert not isort.check_code(source, float_to_top=True)
    assert isort.code(source, float_to_top=True) == expected
    assert isort.check_code(expected, float_to_top=True)


@pytest.mark.parametrize("configured_ending", ["\n", "\r\n"])
def test_float_to_top_configured_line_ending_issue_2681(configured_ending: str) -> None:
    source = "import os\r\n\r\n# isort: split\r\n\r\nimport sys\r\n"
    expected = source.replace("\r\n", configured_ending)
    result = isort.code(source, float_to_top=True, line_ending=configured_ending)

    assert result == expected
    assert isort.check_code(result, float_to_top=True, line_ending=configured_ending)


def test_float_to_top_cli_check_accepts_crlf_issue_2681(tmp_path: Path) -> None:
    path = tmp_path / "example.py"
    source = b"import os\r\n\r\n# isort: split\r\n\r\nimport sys\r\n"
    path.write_bytes(source)

    main(["--float-to-top", "--check-only", str(path)])
    assert path.read_bytes() == source


def test_unrecoverable_exception_on_valid_input_ending_with_backslash_issue_1893() -> None:
    """Ensure isort doesn't raise an IndexError on valid input ending with a backslash
    without a trailing newline, as was the case in issue #1893:
    https://github.com/PyCQA/isort/issues/1893
    """
    assert isort.code("import os #\\") == "import os  # \\\n"


def test_comment_on_opening_line_of_aliased_import_does_not_move() -> None:
    """Ensure isort doesn't move comments from the opening "from ... import (" line
    to the alias attribute line when using import aliases that wrap across multiple lines.
    See: https://github.com/PyCQA/isort/issues/2392
    """
    # Opening-line comment (e.g. "# type: ignore") must stay on the "import (" line,
    # not drift down to the alias attribute line.
    test_input = """\
from a_long_name_to_enforce.splitting_across.two_lines import (  # type: ignore[attr-defined]
    a_random_attribute as renamed_random_attribute,
)
"""
    assert isort.code(test_input, profile="black") == test_input

    # An inline comment on the *attribute* line must stay on the attribute line, not move up to
    # the opening line.
    attr_comment_input = """\
from com.my_lovely_company.my_lovely_team.my_lovely_project.my_lovely_component import (
    MyLovelyCompanyTeamProjectComponent as component,  # DRY alias
)
"""
    assert isort.code(attr_comment_input, profile="black") == attr_comment_input

    # When both an opening-line comment and an attribute-line comment are present,
    # each must remain on its original line.
    both_comments_input = """\
from a_long_name_to_enforce.splitting_across.two_lines import (  # opening comment
    a_random_attribute as renamed_random_attribute,  # attr comment
)
"""
    assert isort.code(both_comments_input, profile="black") == both_comments_input

    # Non-alias imports with an opening-line comment should also keep the comment in place.
    non_alias_input = """\
from a_long_name_to_enforce.splitting_across.two_lines import (  # type: ignore
    a_random_attribute,
)
"""
    assert isort.code(non_alias_input, profile="black") == non_alias_input

    # When the import is short enough to fit on one line the opening-line comment is
    # preserved at the end of that single line (both alias and non-alias).
    short_alias = "from mod import attr as alias  # type: ignore[attr-defined]\n"
    assert isort.code(short_alias, profile="black") == short_alias

    # The fix must also work when use_parentheses=True with other wrap modes
    # (not just the Black profile's VERTICAL_HANGING_INDENT mode).
    test_input_no_trailing_comma = """\
from a_long_name_to_enforce.splitting_across.two_lines import (  # type: ignore[attr-defined]
    a_random_attribute as renamed_random_attribute
)
"""
    assert (
        isort.code(
            test_input_no_trailing_comma,
            use_parentheses=True,
            multi_line_output=3,
            line_length=88,
        )
        == test_input_no_trailing_comma
    )

    # When the import is short enough to fit on one line both the opening-line comment and the
    # attribute-line comment are preserved at the end of the single line (both alias and non-alias).
    short_line = """\
from mod import ( # My comment
attr as alias  # type: ignore[attr-defined]
)
"""
    assert (
        isort.code(short_line, profile="black")
        == "from mod import attr as alias  # type: ignore[attr-defined]  # My comment\n"
    )


def test_comment_on_opening_line_of_aliased_import_does_not_move_with_combine_as_imports() -> None:
    """The comment of a wrapped aliased import stays on the "from ... import (" line
    with combine_as_imports as well.
    """
    test_input = """\
from a_long_name_to_enforce.splitting_across.two_lines import (  # type: ignore[attr-defined]
    a_random_attribute as renamed_random_attribute,
)
"""
    assert isort.code(test_input, profile="black", combine_as_imports=True) == test_input

    single_line_input = (
        "from a_long_name_to_enforce.splitting_across.two_lines import "
        "a_random_attribute as renamed_random_attribute  # type: ignore[attr-defined]\n"
    )
    assert isort.code(single_line_input, profile="black", combine_as_imports=True) == test_input

    # Without the black profile the import is not exploded.
    test_input_no_trailing_comma = """\
from a_long_name_to_enforce.splitting_across.two_lines import (  # type: ignore[attr-defined]
    a_random_attribute as renamed_random_attribute
)
"""
    assert (
        isort.code(
            test_input_no_trailing_comma,
            use_parentheses=True,
            multi_line_output=3,
            line_length=88,
            combine_as_imports=True,
        )
        == test_input_no_trailing_comma
    )


def test_sort_reexports_with_stdin_raises_error_issue_2393() -> None:
    """Ensure --sort-reexports raises a clear error when used with stdin."""
    fake_stdin = TextIOWrapper(BytesIO(b"from test import B, A\n"))
    with pytest.raises(SystemExit) as exc_info:
        main(argv=["--sort-reexports", "-"], stdin=fake_stdin)
    assert exc_info.value.code != 0


def test_split_on_trailing_comma_idempotent_with_non_default_wrap_mode() -> None:
    """Ensure isort output is idempotent when ``split_on_trailing_comma`` and
    ``include_trailing_comma`` are combined with a non-default ``multi_line_output`` mode.

    With both options enabled, isort always appends a trailing comma when it wraps an
    import across multiple lines.  ``split_on_trailing_comma`` then explodes any import
    that ends with a trailing comma onto individual lines on the *next* run.  Previously
    the explode was only applied when the *input* already carried a trailing comma, so the
    first pass wrapped using the requested ``multi_line_output`` mode (e.g. VERTICAL or
    GRID) and only the second pass collapsed the result to VERTICAL_HANGING_INDENT, making
    the output unstable.
    """
    to_sort = "from a.b.c import (d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s)\n"

    # Every multi-line wrap mode must reach a fixpoint after a single pass.
    for multi_line_output in (0, 1, 2, 3, 4, 5):
        first_pass = isort.code(
            to_sort,
            include_trailing_comma=True,
            split_on_trailing_comma=True,
            multi_line_output=multi_line_output,
            line_length=40,
        )
        second_pass = isort.code(
            first_pass,
            include_trailing_comma=True,
            split_on_trailing_comma=True,
            multi_line_output=multi_line_output,
            line_length=40,
        )
        assert first_pass == second_pass, (
            f"not idempotent for multi_line_output={multi_line_output}"
        )

    # The Black profile sets include_trailing_comma + split_on_trailing_comma; combining it
    # with an explicit wrap-mode override must remain stable too.
    black_override = isort.code(to_sort, profile="black", multi_line_output=1, line_length=40)
    assert black_override == isort.code(
        black_override, profile="black", multi_line_output=1, line_length=40
    )


def test_noqa_wrap_mode_idempotent_with_existing_comment() -> None:
    """Ensure ``multi_line_output=NOQA`` does not keep prepending ``NOQA`` to an import
    that already carries its own comment.

    In NOQA mode isort appends ``# NOQA`` to imports it cannot fit on one line.  When the
    import also has its own comment (e.g. ``# leading``) the first pass correctly produces
    ``# NOQA leading``.  Re-parsing that line gives a single combined comment
    ``"NOQA leading"``, so the old "already has NOQA" guard - which compared against the
    list of comments - no longer matched and isort prepended yet another ``NOQA`` on every
    subsequent run (``# NOQA NOQA leading``, ``# NOQA NOQA NOQA leading`` ...), never
    reaching a fixpoint.
    """
    to_sort = (
        "from a import (  # leading\n"
        "    b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t, u, v, w, x, y, z\n"
        ")\n"
    )

    first_pass = isort.code(to_sort, multi_line_output=7)
    assert first_pass == (
        "from a import b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t, u, "
        "v, w, x, y, z  # NOQA leading\n"
    )

    # A single NOQA must be present, and re-running must not add more of them.
    assert first_pass.count("NOQA") == 1
    second_pass = isort.code(first_pass, multi_line_output=7)
    assert second_pass == first_pass
    assert second_pass.count("NOQA") == 1


def test_noqa_wrap_mode_does_not_accumulate_spaces_with_as_import() -> None:
    """A long ``as`` import in NOQA mode must not grow extra spaces before ``# NOQA``.

    With ``force_single_line`` an aliased import that overflows the line length is emitted
    on its own line and gets a ``# NOQA`` appended.  The auto-added comment is re-parsed on
    the next run and put back through ``add_to_line``, which used to keep the whitespace that
    had preceded the stripped ``#`` and then add the comment prefix on top of it - so every
    pass inserted two more spaces (``import x  # NOQA`` -> ``import x    # NOQA`` -> ...),
    never reaching a fixpoint. See issue #2394.
    """
    to_sort = "from my_package.my_module import super_long_file_name as super_long_alias\n"

    first_pass = isort.code(to_sort, multi_line_output=7, force_single_line=True, line_length=40)
    assert first_pass == (
        "from my_package.my_module import super_long_file_name as super_long_alias  # NOQA\n"
    )

    second_pass = isort.code(
        first_pass, multi_line_output=7, force_single_line=True, line_length=40
    )
    assert second_pass == first_pass


def test_sort_reexports_respects_black_profile_issue_2280() -> None:
    """``--sort-reexports`` must honor the active formatting config, not stdlib ``pprint``.

    ``isort.literal`` used to format the sorted ``__all__`` with stdlib ``pprint``, which
    only reads ``config.line_length`` and ignores ``include_trailing_comma`` and the quote
    style entirely.  So a long ``__all__`` under ``--profile=black`` came back
    single-quoted, wrapped in ``pprint`` style (a bare continuation line prefixed with one
    space) and without a trailing comma - output that black immediately reformats.  See
    issue #2280: https://github.com/pycqa/isort/issues/2280

    The sorted list must instead match what black itself produces: one element per line,
    double quotes, a trailing comma and a hanging-indented closing bracket.
    """
    test_input = """__all__ = [
    "AliasAddress",
    "Address",
    "BankAccountConnection",
    "Certificate",
    "ConcessionFee",
    "ContactDetails",
    "Determination",
]
"""
    expected_output = """__all__ = [
    "Address",
    "AliasAddress",
    "BankAccountConnection",
    "Certificate",
    "ConcessionFee",
    "ContactDetails",
    "Determination",
]
"""
    assert isort.code(test_input, profile="black", sort_reexports=True) == expected_output


def test_same_style_imports_should_be_grouped_with_and_without_section_sort() -> None:
    """Ensure that plain imports are grouped together and sorted consistently.

    See issue #2455.
    """
    code = """
from module import BBB
from module import CCC, ZZZ  # Comment
from module import FFF
from module import DDD as d
import module
import other_module
"""

    assert (
        isort.code(code, profile="black", force_sort_within_sections=False)
        == """
import module
import other_module
from module import BBB, CCC, FFF, ZZZ  # Comment
from module import DDD as d
"""
    )

    assert (
        isort.code(code, profile="black", force_sort_within_sections=True)
        == """
import module
from module import BBB, CCC, FFF, ZZZ  # Comment
from module import DDD as d
import other_module
"""
    )

    code_2 = """
from module import GGG, ZZZ  # Comment
from module import EEE
from module import FFF
from module import DDD as d
import module
import other_module
"""

    assert (
        isort.code(code_2, profile="black", force_sort_within_sections=False)
        == """
import module
import other_module
from module import DDD as d
from module import EEE, FFF, GGG, ZZZ  # Comment
"""
    )

    assert (
        isort.code(code_2, profile="black", force_sort_within_sections=True)
        == """
import module
from module import DDD as d
from module import EEE, FFF, GGG, ZZZ  # Comment
import other_module
"""
    )


def test_from_import_alias_only_sections_issue_2455() -> None:
    """only_sections still emits preferred plain-before-alias grouping."""
    src = "from module import A, B as b, C\n"
    expected = "from module import A, C\nfrom module import B as b\n"
    assert isort.code(src, only_sections=True) == expected


def test_parenthesized_from_imports_grouping_issue_2455() -> None:
    """Ensure that parenthesized from imports are grouped and sorted consistently."""
    code = """
from module import (
    AAAAAAAAAAAAAAAAAAAAAAAAAA,
    BBBBBBBBBBBBBBBBBBBBBBBBBB,
    CCCCCCCCCCCCCCCCCCCCCCCCCC,
)
from module import DDDDDDDDDDDDDDDDDDDDDDDDDD as d
from module import (
    EEEEEEEEEEEEEEEEEEEEEEEEEE,
    FFFFFFFFFFFFFFFFFFFFFFFFFF,
    GGGGGGGGGGGGGGGGGGGGGGGGGG,
)
"""

    assert (
        isort.code(code, force_sort_within_sections=True, profile="black")
        == """
from module import (
    AAAAAAAAAAAAAAAAAAAAAAAAAA,
    BBBBBBBBBBBBBBBBBBBBBBBBBB,
    CCCCCCCCCCCCCCCCCCCCCCCCCC,
    EEEEEEEEEEEEEEEEEEEEEEEEEE,
    FFFFFFFFFFFFFFFFFFFFFFFFFF,
    GGGGGGGGGGGGGGGGGGGGGGGGGG,
)
from module import DDDDDDDDDDDDDDDDDDDDDDDDDD as d
"""
    )


def test_force_single_line_keeps_comment_on_plain_import_with_alias() -> None:
    assert isort.code(
        "from foo import name  # plain comment\nfrom foo import name as alias\n",
        force_single_line=True,
    ) == ("from foo import name  # plain comment\nfrom foo import name as alias\n")


def test_literal_dict_sort_respects_black_profile_issue_2280() -> None:
    """The ``# isort: dict`` literal sort shares the same formatter as ``--sort-reexports``
    and must likewise honor the black profile rather than stdlib ``pprint`` (which produced
    single quotes, pprint-style wrapping and no trailing comma). Same root cause as #2280.
    """
    test_input = (
        "# isort: dict\n"
        + "d = {"
        + ", ".join(f"'key_{i:02d}': 'value_{i:02d}'" for i in (3, 1, 2, 0))
        + "}\n"
    )
    expected_output = (
        "# isort: dict\nd = {\n"
        + "".join(f'    "key_{i:02d}": "value_{i:02d}",\n' for i in range(4))
        + "}\n"
    )
    assert isort.code(test_input, profile="black") == expected_output


def test_sort_reexports_output_is_black_stable_issue_2280() -> None:
    """isort's sorted __all__ under the black profile must be a fixpoint for both isort
    and black (running either again changes nothing). See issue #2280."""
    import black  # noqa: PLC0415
    from black.report import NothingChanged  # noqa: PLC0415

    source = (
        "__all__ = [\n"
        + "".join(f'    "Name{i:02d}",\n' for i in (5, 3, 9, 1, 7, 2, 8, 4, 6, 0))
        + "]\n"
    )

    first = isort.code(source, profile="black", sort_reexports=True)
    # isort is idempotent
    assert isort.code(first, profile="black", sort_reexports=True) == first
    # black leaves isort's output unchanged
    try:
        black_out = black.format_file_contents(first, fast=True, mode=black.FileMode())
    except NothingChanged:
        black_out = first
    assert black_out == first


def test_sort_reexports_check_mode_multiline_all_issue_2280() -> None:
    """``--check`` on a multi-line ``__all__`` with ``--sort-reexports`` must not crash.

    Check mode routes output to a null stream whose ``tell()`` is always 0. The reexport
    handling used ``output_stream.seek(output_stream.tell() - len(first_line))`` to roll
    back over the opening line, which went negative and raised ``ValueError: Negative seek
    position``. Our black-compatible formatter emits multi-line ``__all__``, so ``isort
    --check`` began crashing on isort's own output. See issue #2280.
    """
    # already-sorted, black-formatted multi-line __all__ (what isort itself now produces)
    sorted_all = "__all__ = [\n" + "".join(f'    "Name{i:02d}",\n' for i in range(9)) + "]\n"
    # check must report "no changes" without raising, in both string and stream forms
    assert isort.check_code(sorted_all, show_diff=False, profile="black", sort_reexports=True)

    # and with imports before it (the realistic module case)
    with_imports = "from .core import A\n\n" + sorted_all
    checked = isort.code(with_imports, profile="black", sort_reexports=True)
    assert isort.check_code(checked, show_diff=False, profile="black", sort_reexports=True)


def test_sort_reexports_preserves_short_multiline_trailing_comma_issue_2578() -> None:
    """A short __all__ with a trailing comma should keep its explicit multiline style."""
    test_input = """__all__ = (
    "FirstClass",
    "SecondClass",
)
"""
    assert isort.code(test_input, profile="black", sort_reexports=True) == test_input


def test_sort_reexports_preserves_short_multiline_list_trailing_comma_issue_2578() -> None:
    """The same trailing-comma preservation applies to list-style __all__ exports."""
    test_input = """__all__ = [
    "FirstClass",
    "SecondClass",
]
"""
    assert isort.code(test_input, profile="black", sort_reexports=True) == test_input


def test_sort_reexports_preserves_multiline_trailing_comma_before_comment() -> None:
    """A comment after the closing bracket must not hide the trailing comma."""
    test_input = """__all__ = [
    "FirstClass",
    "SecondClass",
]  # noqa: F405
"""
    assert isort.code(test_input, profile="black", sort_reexports=True) == test_input


def test_sort_reexports_preserves_comment_after_non_ascii_name() -> None:
    source = '__all__ = ["漢字", "a"]  # keep\n'
    assert isort.code(source, sort_reexports=True) == '__all__ = ["a", "漢字"]  # keep\n'


@pytest.mark.parametrize(
    ("source", "expected", "encoding"),
    [
        (
            'import sys\nimport os\n__all__ = ["漢", "a"]',
            'import os\nimport sys\n\n__all__ = ["a", "漢"]',
            "utf-8",
        ),
        (
            '__all__ = ["é", "a"]  # keep\r\n\r\nvalue = 1\r\n',
            '__all__ = ["a", "é"]  # keep\r\n\r\nvalue = 1\r\n',
            "utf-8-sig",
        ),
    ],
)
def test_sort_reexports_keeps_assignment_name_in_file(
    tmp_path: Path, source: str, expected: str, encoding: str
) -> None:
    path = tmp_path / "__init__.py"
    path.write_bytes(source.encode(encoding))

    assert isort.file(path, sort_reexports=True)
    assert path.read_bytes() == expected.encode(encoding)


def test_literal_sort_preserves_layout_with_unicode_line_separator() -> None:
    source = '# isort: list\r\nitems = [\r\n    "z",\r\n    "a\u2028b",\r\n]  # keep\r\n'
    expected = '# isort: list\r\nitems = [\r\n    "a\u2028b",\r\n    "z",\r\n]  # keep\r\n'
    assert isort.code(source, profile="black") == expected


def test_sort_reexports_preserves_crlf_line_endings_issue_2668() -> None:
    """``--sort-reexports`` must keep CRLF endings instead of injecting bare LFs."""
    test_input = (
        "from .somewhere import FirstClass, SecondClass\r\n"
        "\r\n"
        "__all__ = (\r\n"
        '    "SecondClass",\r\n'
        '    "FirstClass",\r\n'
        ")\r\n"
    )
    expected = (
        "from .somewhere import FirstClass, SecondClass\r\n"
        "\r\n"
        "__all__ = (\r\n"
        '    "FirstClass",\r\n'
        '    "SecondClass",\r\n'
        ")\r\n"
    )
    assert isort.code(test_input, profile="black", sort_reexports=True) == expected


def test_sort_reexports_preserves_crlf_list_style_issue_2668() -> None:
    """List-style ``__all__`` reexports should preserve CRLF the same way."""
    test_input = (
        "from .somewhere import FirstClass, SecondClass\r\n"
        "\r\n"
        "__all__ = [\r\n"
        '    "SecondClass",\r\n'
        '    "FirstClass",\r\n'
        "]\r\n"
    )
    expected = (
        "from .somewhere import FirstClass, SecondClass\r\n"
        "\r\n"
        "__all__ = [\r\n"
        '    "FirstClass",\r\n'
        '    "SecondClass",\r\n'
        "]\r\n"
    )
    assert isort.code(test_input, profile="black", sort_reexports=True) == expected


def test_literal_sort_action_comment_preserves_crlf_issue_2668() -> None:
    """``# isort: list`` shares the literal formatter and must keep CRLF too."""
    test_input = '# isort: list\r\n__all__ = [\r\n    "SecondClass",\r\n    "FirstClass",\r\n]\r\n'
    expected = '# isort: list\r\n__all__ = [\r\n    "FirstClass",\r\n    "SecondClass",\r\n]\r\n'
    assert isort.code(test_input, profile="black") == expected


def test_noqa_added_to_long_force_single_line_as_import_with_comment_issue_2093() -> None:
    """A long ``as`` import with inline comment must get ``# NOQA`` in NOQA mode.

    With ``force_single_line`` an aliased import that carries an inline comment
    and overflows the line length must still receive ``# NOQA``. Previously
    ``with_comments()`` wrapped ``wrap.line()``, so the length check ran on the
    import without the comment and ``# NOQA`` was never added.
    """
    to_sort = (
        "from my_package.my_module import super_long_file_name as super_long_alias"
        "  # type: ignore\n"
    )

    first_pass = isort.code(to_sort, multi_line_output=7, force_single_line=True, line_length=40)
    assert first_pass == (
        "from my_package.my_module import super_long_file_name as super_long_alias"
        "  # type: ignore  # NOQA\n"
    )

    second_pass = isort.code(
        first_pass, multi_line_output=7, force_single_line=True, line_length=40
    )
    assert second_pass == first_pass


def test_noqa_added_to_long_as_import_with_opening_comment_issue_2093() -> None:
    """A long ``as`` import with opening-line comment must get ``# NOQA`` in NOQA mode.

    When ``use_parentheses`` is enabled, opening-line comments are kept on the
    ``from X import (`` line. The ``wrap.line()`` call ran before the comment was
    attached, so it saw a short import and never added ``# NOQA``. The fix re-runs
    ``wrap.line()`` in NOQA mode after the comment is attached.
    """
    to_sort = (
        "from my_package.my_module import (\n"
        "    super_long_file_name as super_long_alias  # type: ignore\n"
        ")\n"
    )

    first_pass = isort.code(to_sort, multi_line_output=7, line_length=40)
    assert first_pass == (
        "from my_package.my_module import super_long_file_name as super_long_alias"
        "  # type: ignore  # NOQA\n"
    )

    second_pass = isort.code(first_pass, multi_line_output=7, line_length=40)
    assert second_pass == first_pass


def test_noqa_added_to_long_combined_straight_imports_issue_2093() -> None:
    """Long combined straight imports must get ``# NOQA`` in NOQA mode.

    With ``combine_straight_imports`` enabled, multiple ``import`` statements
    are merged into a single ``import a, b, c, ...`` line. Previously this line
    was appended directly without going through ``wrap.line()``, so ``# NOQA``
    was never added even when it exceeded the line length.
    """
    to_sort = "import a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p\n"

    first_pass = isort.code(
        to_sort, multi_line_output=7, combine_straight_imports=True, line_length=40
    )
    assert first_pass == ("import a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p  # NOQA\n")

    second_pass = isort.code(
        first_pass, multi_line_output=7, combine_straight_imports=True, line_length=40
    )
    assert second_pass == first_pass


def test_noqa_added_to_long_straight_import_issue_2093() -> None:
    """Long straight imports must get ``# NOQA`` in NOQA mode.

    Straight imports (``import x`` or ``import x as y``) that exceed the line
    length were emitted directly without going through ``wrap.line()``, so
    ``# NOQA`` was never added. The fix wraps each import through ``wrap.line()``.
    """
    to_sort = "import aaaa_long_module_name as bbbb_long_alias_name\n"

    first_pass = isort.code(to_sort, multi_line_output=7, line_length=40)
    assert first_pass == "import aaaa_long_module_name as bbbb_long_alias_name  # NOQA\n"

    second_pass = isort.code(first_pass, multi_line_output=7, line_length=40)
    assert second_pass == first_pass


def test_noqa_added_to_long_as_import_with_opening_line_comment_issue_2093() -> None:
    """A long ``as`` import with an opening-line comment and ``use_parentheses``.

    When ``use_parentheses`` is enabled and the import carries an opening-line
    comment, the comment is attached to the first line after wrapping. NOQA mode
    never wraps in parentheses, so the comment is merged into the statement before
    it is wrapped and ``# NOQA`` is added after it when the line is still too long.
    In non-NOQA modes the comment is preserved on the ``from X import (`` line
    without ``# NOQA``.
    """
    to_sort = (
        "from my_package.my_module import super_long_file_name as super_long_alias"
        "  # type: ignore\n"
    )

    # Test NOQA mode: the opening-line comment comes first, the NOQA marker is appended after it.
    first_pass = isort.code(to_sort, multi_line_output=7, use_parentheses=True, line_length=40)
    assert first_pass == (
        "from my_package.my_module import super_long_file_name as super_long_alias"
        "  # type: ignore  # NOQA\n"
    )

    # Non-NOQA mode (grid): the comment stays on the opening parenthesis line.
    grid_pass = isort.code(to_sort, multi_line_output=0, use_parentheses=True, line_length=40)
    assert grid_pass == (
        "from my_package.my_module import (  # type: ignore\n"
        "    super_long_file_name as super_long_alias)\n"
    )

    # With ignore_comments the opening-line comment is stripped, leaving the NOQA marker.
    ignored_pass = isort.code(
        to_sort,
        multi_line_output=7,
        use_parentheses=True,
        ignore_comments=True,
        line_length=40,
    )
    assert ignored_pass == (
        "from my_package.my_module import super_long_file_name as super_long_alias  # NOQA\n"
    )


def test_noqa_mode_reaches_a_fixpoint_with_an_opening_line_comment() -> None:
    """NOQA mode must not add another ``# NOQA`` marker on every pass.

    The line was wrapped once by ``wrap.line()`` and once more after the
    opening-line comment moved onto the first line, so every run added a
    marker and the output never reached a fixpoint.
    """
    to_sort = (
        "from my_package.my_module import super_long_file_name as super_long_alias"
        "  # type: ignore\n"
    )

    first_pass = isort.code(to_sort, multi_line_output=7, use_parentheses=True, line_length=40)
    assert first_pass.count("# NOQA") == 1

    second_pass = isort.code(first_pass, multi_line_output=7, use_parentheses=True, line_length=40)
    assert second_pass == first_pass
    assert second_pass.count("# NOQA") == 1


def test_non_noqa_mode_wraps_with_an_ignored_opening_line_comment_issue_2093() -> None:
    """A non-NOQA wrap mode keeps the parentheses clean of an ignored comment.

    With ``use_parentheses`` and an opening-line comment the statement is wrapped
    first and the comment is added to the ``from X import (`` line afterwards.
    When ``ignore_comments`` strips that comment there is nothing to add, so the
    first line must stay untouched. NOQA mode no longer takes this path, because
    it never parenthesises the statement.
    """
    to_sort = (
        "from my_package.my_module import super_long_file_name as super_long_alias"
        "  # type: ignore\n"
    )

    first_pass = isort.code(
        to_sort,
        multi_line_output=0,
        use_parentheses=True,
        ignore_comments=True,
        line_length=40,
    )
    assert first_pass == (
        "from my_package.my_module import (\n    super_long_file_name as super_long_alias)\n"
    )
    assert first_pass == isort.code(
        first_pass,
        multi_line_output=0,
        use_parentheses=True,
        ignore_comments=True,
        line_length=40,
    )


def test_noqa_added_to_long_combined_straight_imports_with_bare_comment_issue_2093() -> None:
    """A bare ``#`` comment with ``combine_straight_imports`` gets ``# NOQA``.

    A bare ``#`` with no text parses to an empty comment string. When such a
    comment is present on a combined straight import that exceeds the line
    length, the empty comment branch must still pass through ``wrap.line()`` so
    that ``# NOQA`` is added in NOQA mode.
    """
    to_sort = "import a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p  #\n"

    first_pass = isort.code(
        to_sort, multi_line_output=7, combine_straight_imports=True, line_length=40
    )
    assert first_pass == ("import a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p  #  # NOQA\n")


def test_long_combined_straight_imports_keep_their_module_names_issue_2723() -> None:
    """A long combined straight import stays on one line outside NOQA mode."""
    to_sort = (
        "import email.message\n"
        "import email.utils\n"
        "import http.cookies\n"
        "import importlib.util\n"
        "import os.path\n"
        "import urllib.parse\n"
        "import warnings\n"
    )

    assert isort.code(to_sort, combine_straight_imports=True) == (
        "import email.message, email.utils, http.cookies, importlib.util, os.path, urllib.parse, "
        "warnings\n"
    )


def test_isort_skip_is_honored_with_future_import_issue_2092() -> None:
    """A per-line ``isort: skip`` must be honored even when a ``__future__`` import is present.

    ``__future__`` imports are always floated to the very top, which used to make isort splice
    the sorted import block ahead of a following ``# isort: skip`` line and relocate the skipped
    import below the block - silently violating the skip directive.  The skipped import must stay
    exactly where it is, and the result must be stable across re-runs.  See issue #2092.
    """
    to_sort = (
        "from __future__ import annotations\n"
        "\n"
        "from foo import bar  # isort: skip\n"
        "from bar import baz\n"
    )

    first_pass = isort.code(to_sort)
    assert first_pass == to_sort
    assert isort.check_code(to_sort, show_diff=True)

    # An interleaved skip (between two regular imports) must keep its position rather than
    # being sorted to the bottom of the block, and must be idempotent.
    interleaved = "import aaa\nfrom foo import bar  # isort: skip\nimport ccc\n"
    sorted_interleaved = isort.code(interleaved)
    lines = sorted_interleaved.splitlines()
    skip_index = next(i for i, line in enumerate(lines) if "# isort: skip" in line)
    assert lines.index("import ccc") > skip_index  # skip not relocated below the block
    assert isort.code(sorted_interleaved) == sorted_interleaved


def test_isort_does_not_drop_aliased_import_when_plain_name_has_a_comment() -> None:
    """A name imported both plainly (with a trailing comment) and aliased must keep its
    alias when a sibling sorts ahead of it.

    ``from x import m  # c`` and ``from x import m as z`` combine into one group, and the
    alias is only emitted while ``m`` leads that group.  When ``aaa`` sorts before ``m`` the
    comment pass used to consume ``m`` and drop ``m as z``, which only surfaced on a second
    run once the group was re-sorted.
    """
    to_sort = "from x import aaa\nfrom x import m  # c\nfrom x import m as z\n"
    assert isort.code(to_sort) == "from x import aaa, m  # c\nfrom x import m as z\n"

    # The same holds for a relative (local-folder) import.
    relative = "from . import bar, one\nfrom . import one as zzz  # NOQA\n"
    assert relative == isort.code(relative)


def test_add_import_keeps_a_prefixed_module_docstring_first_issue_1893() -> None:
    """``add_imports`` must not move an import above a module docstring that carries a
    string prefix (``r``, ``b``, ``f``, ``u`` or a legal combination of them), as reported
    in issue #1893: https://github.com/pycqa/isort/issues/1893
    """
    # The exact input from the report: the added import was emitted a second time, above
    # the docstring.
    reported = 'r"""module docstring\n"""\nfrom __future__ import annotations\n'
    assert isort.code(reported, add_imports=["from __future__ import annotations"]) == reported

    # The import still has to be added, below the docstring -- where an unprefixed
    # docstring already puts it.
    with_code = 'r"""module docstring\n"""\n\nx = 1\n'
    assert (
        isort.code(with_code, add_imports=["import a"])
        == 'r"""module docstring\n"""\n\nimport a\n\nx = 1\n'
    )

    # Every prefix isort itself recognises, in both quote flavours and in lower,
    # upper and mixed case.
    for prefix in sorted(STRING_PREFIXES):
        for cased in sorted({prefix, prefix.upper(), prefix.capitalize()}):
            for quote in ('"""', "'''"):
                docstring = f"{cased}{quote}module docstring\n{quote}\n"
                source = docstring + "import a\n"
                assert isort.code(source, add_imports=["import a"]) == source, cased + quote


def test_hanging_indent_with_parentheses_keeps_syntax_out_of_trailing_comments() -> None:
    """``multi_line_output=10`` must not append a comma or the closing parenthesis after a
    trailing comment, which silently rewrote valid code into code that no longer parses.

    The mode keeps the comment on the import line (its siblings hoist it to the ``(`` line),
    then appended punctuation to that line unconditionally.  The closing ``)`` landed inside
    the comment, and a wrapping comma was consumed by the comment re-splice in
    ``comments.add_to_line`` -- so the output lost a separator it never got back.
    """
    # Closing parenthesis captured by the comment: "'(' was never closed".
    captured_paren = isort.code(
        "from a import b, c  # trailing\nfrom a import d\n",
        multi_line_output=10,
        line_length=40,
        force_grid_wrap=2,
    )
    assert ast.parse(captured_paren)
    assert captured_paren == "from a import (b, c, d)  # trailing\n"

    # Comma eaten at a wrap point: the names either side of it merged into "eta gamma".
    lost_comma = isort.code(
        "from mypkg.submodule import alpha, beta, gamma, delta, epsilon, zeta, eta  # noqa: F401\n",
        multi_line_output=10,
        line_length=79,
    )
    assert ast.parse(lost_comma)
    assert "eta," in lost_comma

    # No wrap mode may turn parsing code into non-parsing code.
    for mode in WrapModes:
        for line_length in (40, 79, 88):
            for source in (
                "from a import b, c  # trailing\nfrom a import d\n",
                (
                    "from mypkg.submodule import alpha, beta, gamma, delta, epsilon, "
                    "zeta  # noqa: F401\n"
                ),
                "from mypkg.sub import alpha, beta, gamma, delta, epsilon  # type: ignore\n",
            ):
                for trailing_comma in (False, True):
                    output = isort.code(
                        source,
                        multi_line_output=mode.value,
                        line_length=line_length,
                        include_trailing_comma=trailing_comma,
                    )
                    ast.parse(output)  # must never raise


def test_semicolon_from_backslash_continuation_emitted_as_is_issue_1918() -> None:
    """A semicolon introduced by a backslash continuation is not an import.

    The continuation must not be parsed for names; the lines go out unchanged.
    See: https://github.com/PyCQA/isort/issues/1918
    """
    source = """\
from os import \\
    name; print(name)
"""
    assert isort.code(source) == source


def test_semicolon_continuation_keeps_hash_inside_string_issue_1918() -> None:
    """A ``#`` inside a string is code, not a comment boundary.

    Parsing the continuation for names would truncate the string at ``#`` and
    emit broken code, so the raw lines must go out unchanged.
    See: https://github.com/PyCQA/isort/issues/1918
    """
    source = """\
from os import \\
    name; x = "a#b"
"""
    assert isort.code(source) == source


def test_straight_continuation_keeps_leading_comment_above_import_issue_1918() -> None:
    """Moving a leading comment must not leave the import below the code it feeds.

    The continuation advances ``index`` past the import line, so the straight-import
    branch has to compare ``statement_index`` when correcting ``import_index``.
    """
    source = """\
x = 1
y = 2
z = 3
# imports for the example
import a, \\
    b
print(b)
"""
    expected = """\
x = 1
y = 2
z = 3
# imports for the example
import a
import b

print(b)
"""
    output = isort.code(source)
    assert output == expected
    assert isort.code(output) == output


def test_semicolon_continuation_does_not_shift_later_imports_issue_1918() -> None:
    """A skipped construct must not claim the import insertion point.

    Imports after it sort among themselves and stay after it.
    See: https://github.com/PyCQA/isort/issues/1918
    """
    source = """\
from os import \\
    name; print(name)
import b
import a
"""
    expected = """\
from os import \\
    name; print(name)
import a
import b
"""
    output = isort.code(source)
    assert output == expected
    assert isort.code(output) == output


def test_wrap_modes_9_and_10_keep_a_trailing_noqa_comment_on_a_single_import() -> None:
    """``multi_line_output`` 9 and 10 must not drop the comment of a single import.

    Both modes attach the collected trailing comment while wrapping the *next* import,
    so a statement with nothing left to wrap never emitted it: ``# noqa`` (or any other
    comment) silently disappeared, re-activating the lint it was suppressing.  Mode 10
    additionally emitted ``from a import (b)`` for a single import, which the next run
    rewrote to ``from a import b``.
    """
    source = "from a import b  # noqa: F401\n"

    assert (
        isort.code(source, multi_line_output=10, line_length=20)
        == "from a import (  # noqa: F401\n    b)\n"
    )
    assert (
        isort.code(source, multi_line_output=9, line_length=20)
        == "from a import \\\n    b  # noqa: F401\n"
    )

    # Whatever the mode and line length, the comment survives and the output is stable.
    for mode in (9, 10):
        for line_length in range(12, 41):
            for extra in ({}, {"include_trailing_comma": True}, {"force_grid_wrap": 1}):
                output = isort.code(
                    source, multi_line_output=mode, line_length=line_length, **extra
                )
                assert "noqa" in output
                assert (
                    isort.code(output, multi_line_output=mode, line_length=line_length, **extra)
                    == output
                )
                ast.parse(output)


def test_float_to_top_places_lines_before_imports_above_the_imports_issue_1935() -> None:
    """With ``float_to_top``, the blank lines ``lines_before_imports`` asks for must go directly
    above the imports, not above a module docstring or shebang at the start of the file, as
    reported in issue #1935: https://github.com/pycqa/isort/issues/1935
    """
    # The exact input from the report.
    assert (
        isort.code(
            '"""\nTmp module.\n"""\nimport os\nos.getcwd()\n',
            lines_before_imports=1,
            float_to_top=True,
        )
        == '"""\nTmp module.\n"""\n\nimport os\n\nos.getcwd()\n'
    )

    # A shebang only works on the first line of the file.
    assert (
        isort.code(
            '#!/usr/bin/env python\n"""Doc."""\n\nimport sys\nimport os\n\nprint(1)\n',
            lines_before_imports=1,
            float_to_top=True,
        )
        == '#!/usr/bin/env python\n"""Doc."""\n\nimport os\nimport sys\n\nprint(1)\n'
    )
    assert (
        isort.code(
            "#!/usr/bin/env python\nimport os\n\nprint(1)\n",
            lines_before_imports=1,
            float_to_top=True,
        )
        == "#!/usr/bin/env python\n\nimport os\n\nprint(1)\n"
    )

    # The count is exact, sorting the result again changes nothing, and check mode agrees.
    for lines_before_imports in (0, 1, 2):
        expected = '"""Doc."""\n' + "\n" * lines_before_imports + "import os\n\nprint(1)\n"
        for source in ('"""Doc."""\nprint(1)\nimport os\n', expected):
            assert (
                isort.code(source, lines_before_imports=lines_before_imports, float_to_top=True)
                == expected
            )
        assert isort.check_code(
            expected, lines_before_imports=lines_before_imports, float_to_top=True
        )
        # The pass without float_to_top already got this right and still agrees.
        assert isort.code(expected, lines_before_imports=lines_before_imports) == expected

        # A comment directly on top of the first import gets the same spacing as without
        # float_to_top.
        commented = '"""Doc."""\n\n# About os.\nimport os\n\nprint(1)\n'
        assert isort.code(
            commented, lines_before_imports=lines_before_imports, float_to_top=True
        ) == isort.code(commented, lines_before_imports=lines_before_imports)

    # Blank lines above such a comment are replaced by lines_before_imports, with or without
    # float_to_top. Only the pass over the whole file may move them below the docstring, so
    # the normal pass that follows it has to keep the old placement.
    spaced = '"""Doc."""\n\n\n# About os.\nimport os\nimport sys\n\nprint(1)\n'
    for lines_before_imports in (1, 2):
        expected = (
            '"""Doc."""\n'
            + "\n" * lines_before_imports
            + "# About os.\nimport os\nimport sys\n\nprint(1)\n"
        )
        for float_to_top in (False, True):
            assert (
                isort.code(
                    spaced, lines_before_imports=lines_before_imports, float_to_top=float_to_top
                )
                == expected
            )


def test_float_to_top_keeps_indented_semicolon_imports_in_place() -> None:
    """float_to_top must not hoist semicolon separated imports out of an indented block."""
    assert (
        isort.code("import os\n\nif True:\n    import b; import a\n", float_to_top=True)
        == "import os\n\nif True:\n    import a\n    import b\n"
    )
    assert (
        isort.code("def f():\n    import b; import a  # comment\n", float_to_top=True)
        == "def f():\n    import a  # comment\n    import b\n"
    )


def test_add_imports_is_idempotent_with_isort_off_issue_2799() -> None:
    """``add_imports`` must not be injected into a ``# isort: off`` region.

    Lines inside the region are never parsed as imports, so an import written there is not
    recognised as already present, and was added again on every run.
    """
    disabled = "# isort: off\nimport b\nimport a\n# isort: on\n"
    first_pass = isort.code(disabled, add_imports=["import foo"])
    assert first_pass.count("import foo") == 1
    assert disabled in first_pass  # the disabled region is left untouched
    assert isort.code(first_pass, add_imports=["import foo"]) == first_pass
    assert isort.check_code(first_pass, add_imports=["import foo"])

    # The region does not have to open the file.
    with_leading_import = "import os\n\n# isort: off\nimport b\nimport a\n# isort: on\n"
    first_pass = isort.code(with_leading_import, add_imports=["import foo"])
    assert first_pass.count("import foo") == 1
    assert "# isort: off\nimport b\nimport a\n# isort: on\n" in first_pass
    assert isort.code(first_pass, add_imports=["import foo"]) == first_pass


def test_add_imports_after_isort_on_near_top_of_file_issue_2799() -> None:
    """``# isort: on`` within the first lines must still switch isort back on.

    There it is also read as part of the top-of-file comment, which used to skip the check that
    ends the disabled region, so isort stayed off (and dropped ``add_imports``) for the whole file.
    """
    assert isort.code("# isort: off\nimport b\n# isort: on\nimport d\nimport c\n") == (
        "# isort: off\nimport b\n# isort: on\nimport c\nimport d\n"
    )
    assert isort.code("# isort: off\n# isort: on\nimport d\nimport c\n") == (
        "# isort: off\n# isort: on\nimport c\nimport d\n"
    )

    for source in (
        "# isort: off\nimport b\n# isort: on\nimport c\n",
        "# isort: off\nimport b\n# isort: on\nx = 1\n",
        "# isort: off\nimport b\n# isort: on\n\nimport c\n",
        '"""doc"""\n# isort: off\nimport b\n# isort: on\nimport c\n',
    ):
        first_pass = isort.code(source, add_imports=["import foo"])
        assert first_pass.count("import foo") == 1, source
        assert "# isort: off\nimport b\n# isort: on\n" in first_pass, source
        assert isort.code(first_pass, add_imports=["import foo"]) == first_pass, source


def test_add_imports_is_not_added_to_a_file_that_stays_off_issue_2799() -> None:
    """A file whose ``# isort: off`` region is never switched back on is left entirely alone."""
    source = "# isort: off\nimport b\nimport a\n"
    assert isort.code(source, add_imports=["import foo"]) == source


def test_lines_before_imports_keeps_import_after_indented_block() -> None:
    """A top-level import that follows an indented import block must not be dropped
    when ``lines_before_imports`` is set.

    The indentation change empties ``line`` to start the next section, and the
    ``lines_before_imports`` handling took that for a blank line and deferred it. The
    indented section was then only flushed at the end of the file, and the top-level
    one queued behind it was never written. Once written, it is preceded by exactly
    ``lines_before_imports`` blank lines, like any other import section.
    """
    code = "if sys:\n    import a\n\nimport b\n"
    for lines_before_imports in (0, 1, 2):
        expected = "if sys:\n    import a\n" + "\n" * lines_before_imports + "import b\n"
        output = isort.code(code, lines_before_imports=lines_before_imports)
        assert output == expected
        assert isort.code(output, lines_before_imports=lines_before_imports) == output

    code = (
        "import sys\n"
        "\n"
        "if sys.version_info >= (3, 11):\n"
        "    from typing import Never\n"
        "else:\n"
        "    from typing_extensions import Never\n"
        "\n"
        "import third_party_library\n"
    )
    assert isort.code(code, lines_before_imports=1) == (
        "\n"
        "import sys\n"
        "\n"
        "if sys.version_info >= (3, 11):\n"
        "    from typing import Never\n"
        "else:\n"
        "    from typing_extensions import Never\n"
        "\n"
        "import third_party_library\n"
    )


def test_indented_imports_followed_by_less_indented_import_issue_2010() -> None:
    """Imports in an indented block that is directly followed by a less indented import
    must still be sorted as an indented section.
    See: https://github.com/PyCQA/isort/issues/2010
    """
    code = (
        "import sys\n"
        "\n"
        "if sys.version_info >= (3, 11):\n"
        "    from typing import LiteralString, Never\n"
        "else:\n"
        "    from typing_extensions import LiteralString\n"
        "    from typing_extensions import Never\n"
        "\n"
        "import third_party_library\n"
    )
    expected = (
        "import sys\n"
        "\n"
        "if sys.version_info >= (3, 11):\n"
        "    from typing import LiteralString, Never\n"
        "else:\n"
        "    from typing_extensions import LiteralString, Never\n"
        "\n"
        "import third_party_library\n"
    )
    assert isort.code(code) == expected
    assert isort.code(expected) == expected

    # The same block, sorted the same way as when code follows it.
    code = "def f():\n    import os\n    import a\n    import os\nimport b\n"
    expected = "def f():\n    import os\n\n    import a\n\nimport b\n"
    assert isort.code(code) == expected
    assert isort.code(expected) == expected
    assert isort.code(code, lines_before_imports=1) == expected

    code = "class C:\n    def f(self):\n        import a\n\n    import b\n"
    expected = "class C:\n    def f(self):\n        import a\n\n    import b\n"
    assert isort.code(code) == expected
    assert isort.code(expected) == expected

    # A dedent of one level out of two, again sorted as when code follows it.
    code = (
        "class C:\n"
        "    def f(self):\n"
        "        import b\n"
        "        import a\n"
        "    import d\n"
        "    import c\n"
    )
    expected = (
        "class C:\n"
        "    def f(self):\n"
        "        import a\n"
        "        import b\n"
        "    import c\n"
        "    import d\n"
    )
    assert isort.code(code) == expected
    assert isort.code(expected) == expected


def test_isort_assignments_in_an_indented_block_keeps_its_indentation() -> None:
    """The sorted assignments were indented a second time, which broke the code."""
    test_input = "class C:\n    # isort: assignments\n    b = 1\n    a = 2\n"
    assert isort.code(test_input) == "class C:\n    # isort: assignments\n    a = 2\n    b = 1\n"


def test_sorting_an_empty_set_preserves_its_type() -> None:
    code = "# isort: set\nvalues = set()\n"
    assert isort.code(code) == code


@pytest.mark.parametrize("include_trailing_comma", [False, True])
@pytest.mark.parametrize(
    ("sort_type", "literal"),
    [
        ("list", "[]"),
        ("unique-list", "[]"),
        ("tuple", "()"),
        ("unique-tuple", "()"),
        ("dict", "{}"),
        ("set", "set()"),
    ],
)
def test_empty_collections_do_not_wrap(
    sort_type: str, literal: str, include_trailing_comma: bool
) -> None:
    code = f"# isort: {sort_type}\nvalues = {literal}\n"
    assert isort.code(code, line_length=10, include_trailing_comma=include_trailing_comma) == code


def test_empty_reexports_do_not_get_a_lone_comma() -> None:
    code = "__all__ = []\n"
    result = isort.code(code, sort_reexports=True, line_length=10, include_trailing_comma=True)
    assert result == code


def test_a_bare_hash_survives_a_wrapped_import_line() -> None:
    """An empty comment was treated as no comment, so the '#' was dropped."""
    code = "from sys import super_long_name  #\n"
    expected = "from sys import \\\n    super_long_name  #\n"
    assert isort.code(code, force_grid_wrap=3, line_length=30) == expected
    assert isort.code(expected, force_grid_wrap=3, line_length=30) == expected


def test_a_bare_hash_survives_on_a_star_import() -> None:
    """The same empty-comment check dropped the '#' from star imports."""
    assert isort.code("from sys import *  #\n") == "from sys import *  #\n"
    expected = "from some.really.long.module.name import \\\n    *  #\n"
    assert isort.code("from some.really.long.module.name import *  #\n", line_length=30) == expected


@pytest.mark.parametrize("use_parentheses", [False, True])
def test_grid_wrap_with_trailing_comma_keeps_a_dotted_from_import_valid(
    use_parentheses: bool,
) -> None:
    """``force_grid_wrap`` and ``include_trailing_comma`` must not produce invalid Python.

    The grid formatter does not account for the trailing comma it appends, so a statement
    whose grid form is one character over the line length was handed back to the generic
    wrapper, which parenthesised the rest of the statement behind the dot of the module
    path: ``from mymodule.sub import (long_name, y2,)`` became
    ``from mymodule.(\\n    sub import (long_name, y2,),)``, a syntax error.
    """
    to_sort = "from mymodule.sub import y2, long_name\n"
    expected = "from mymodule.sub import (\n    long_name, y2,)\n"

    result = isort.code(
        to_sort,
        force_grid_wrap=2,
        include_trailing_comma=True,
        use_parentheses=use_parentheses,
        line_length=40,
    )

    assert ast.parse(result)
    assert result == expected
    assert (
        isort.code(
            result,
            force_grid_wrap=2,
            include_trailing_comma=True,
            use_parentheses=use_parentheses,
            line_length=40,
        )
        == result
    )


def test_aliased_import_with_an_opening_line_comment_stays_within_line_length_issue_2775() -> None:
    """The opening-line comment was added after wrapping and pushed the import past line_length."""
    expected = (
        "from some.package.with_a_rather_long_module_name import (  # noqa: N813\n"
        "    SomeLongClassName as alias,\n"
        ")\n"
    )
    assert isort.code(expected, profile="black") == expected
    # black's output for the long single line
    black_output = (
        "from some.package.with_a_rather_long_module_name import (\n"
        "    SomeLongClassName as alias,\n"
        ")  # noqa: N813\n"
    )
    assert isort.code(black_output, profile="black") == expected
    # also with a type: ignore comment
    expected = expected.replace("# noqa: N813", "# type: ignore[attr-defined]")
    assert isort.code(expected, profile="black") == expected


def test_trailing_comma_on_aliased_only_import_does_not_explode_plain_imports_issue_2793() -> None:
    """A trailing comma recorded on an alias-only statement exploded the module's plain imports.

    The aliased import is written as its own statement, so its trailing comma (added by isort
    itself when wrapping) must not force ``from requests import Z`` onto multiple lines.
    """
    first_pass = isort.code(
        "from requests import long_name_here as long_name_here2, Z\n",
        profile="black",
        line_length=40,
    )
    assert first_pass == (
        "from requests import Z\n"
        "from requests import (\n"
        "    long_name_here as long_name_here2,\n"
        ")\n"
    )
    assert isort.code(first_pass, profile="black", line_length=40) == first_pass
    # A trailing comma on a statement that does import the plain name still splits it.
    assert isort.code("from requests import (a as b, Z,)\n", profile="black") == (
        "from requests import (\n    Z,\n)\nfrom requests import a as b\n"
    )
    # So does a trailing comma on a redundant alias that is written as a plain import.
    assert isort.code(
        "from requests import (Z as Z,)\n", profile="black", remove_redundant_aliases=True
    ) == ("from requests import (\n    Z,\n)\n")


def test_plain_import_next_to_an_alias_is_kept_when_the_module_is_also_aliased() -> None:
    """A plain import that shares its line with an alias was treated as alias-only."""
    assert isort.code("import x as y, a\nimport a as b\n") == (
        "import a\nimport a as b\nimport x as y\n"
    )
    assert isort.code("import a as b, a\n") == "import a\nimport a as b\n"
    assert isort.code("import a, a as b\n") == "import a\nimport a as b\n"
    assert isort.code("lazy import x as y, a\nlazy import a as b\n") == (
        "lazy import a\nlazy import a as b\nlazy import x as y\n"
    )
    assert (
        isort.code("import a as a\nimport a as b\n", remove_redundant_aliases=True)
        == "import a\nimport a as b\n"
    )


def test_comment_kept_on_wrapped_import_aliased_to_its_own_name() -> None:
    """The comment of an `X as X` import was dropped when the alias was on a line of
    its own. isort itself wraps a long `X as X` import with a comment that way, so a
    second run removed the comment and `--check` failed on isort's own output.
    """
    test_input = (
        "from mypackage.config import ConfigurationManager as ConfigurationManager"
        "  # pylint: disable=useless-import-alias\n"
    )
    expected_output = (
        "from mypackage.config import \\\n"
        "    ConfigurationManager as \\\n"
        "    ConfigurationManager  # pylint: disable=useless-import-alias\n"
    )
    assert isort.code(test_input) == expected_output
    assert isort.code(expected_output) == expected_output

    expected_output = "from a import b as b  # comment\n"
    assert isort.code("from a import b as \\\n    b  # comment\n") == expected_output
    assert isort.code("from a import (b as\n    b)  # comment\n") == expected_output
    assert (
        isort.code("from a import b as \\\n    b  # comment\n", remove_redundant_aliases=True)
        == "from a import b  # comment\n"
    )


def test_comment_kept_on_the_wrapped_alias_it_was_written_on() -> None:
    """With several `X as X` imports in one statement, the comment of a wrapped alias
    must stay on that alias instead of moving to the first one.
    """
    expected_output = (
        "from pkg import a as a\nfrom pkg import b as b  # type: ignore[attr-defined]\n"
    )
    assert (
        isort.code("from pkg import (a as a, b as\n    b)  # type: ignore[attr-defined]\n")
        == expected_output
    )
    assert (
        isort.code("from pkg import a as a, b as \\\n    b  # type: ignore[attr-defined]\n")
        == expected_output
    )
    assert isort.code(expected_output) == expected_output

    expected_output = (
        "from pkg import a as a  # type: ignore[attr-defined]\nfrom pkg import b as b\n"
    )
    assert (
        isort.code("from pkg import (a as\n    a,  # type: ignore[attr-defined]\n    b as b)\n")
        == expected_output
    )
    assert isort.code(expected_output) == expected_output

    expected_output = "from pkg import a as a  # first\nfrom pkg import b as b  # second\n"
    assert (
        isort.code("from pkg import (a as\n    a,  # first\n    b as\n    b)  # second\n")
        == expected_output
    )
    assert isort.code(expected_output) == expected_output

    # A wrapped alias that is not `X as X` keeps its own comment too, even when its
    # alias matches the name of another `X as X` import in the same statement.
    expected_output = (
        "from pkg import a as a  # first\nfrom pkg import b as a  # type: ignore[attr-defined]\n"
    )
    assert (
        isort.code(
            "from pkg import (\n"
            "    a as a,  # first\n"
            "    b as\n"
            "    a)  # type: ignore[attr-defined]\n"
        )
        == expected_output
    )
    assert isort.code(expected_output) == expected_output

    # The same name can be imported plainly in the same statement, before or after the alias.
    expected_output = "from pkg import a\nfrom pkg import a as a  # type: ignore[attr-defined]\n"
    for test_input in (
        "from pkg import (a, a as\n    a)  # type: ignore[attr-defined]\n",
        "from pkg import a, a as \\\n    a  # type: ignore[attr-defined]\n",
        "from pkg import (\n    a\n    as\n    a,  # type: ignore[attr-defined]\n    a)\n",
    ):
        assert isort.code(test_input) == expected_output
    assert isort.code(expected_output) == expected_output

    # A redundant alias that is removed leaves its comment on the plain import.
    assert (
        isort.code("from pkg import (a as\n    a)  # comment\n", remove_redundant_aliases=True)
        == "from pkg import a  # comment\n"
    )


@pytest.mark.parametrize(
    "closing_line",
    [
        "); x = 1",
        ") ; x = 1",
        ");",
        "); import os",
        "); import os  # note",
        '); x = "a#b"',
    ],
)
def test_parenthesized_import_followed_by_semicolon_stops_collection_issue_2679(
    closing_line: str,
) -> None:
    """A closing parenthesis before a semicolon ends the parenthesized import.

    Subsequent imports must still be parsed and sorted instead of being consumed
    through EOF.
    See: https://github.com/PyCQA/isort/issues/2679
    """
    source = f"from pkg.mod import (\n    y,\n{closing_line}\n\nimport z\nimport a\n"
    expected = f"from pkg.mod import (\n    y,\n{closing_line}\n\nimport a\nimport z\n"
    output = isort.code(source)
    assert output == expected
    assert isort.code(output) == output


def test_backslash_then_parenthesized_import_followed_by_semicolon_issue_2679() -> None:
    """Backslash-continued parenthesized imports also stop at a ``);`` closer.

    See: https://github.com/PyCQA/isort/issues/2679
    """
    source = "from pkg.mod import \\\n    (\n    y,\n); x = 1\n\nimport z\nimport a\n"
    expected = "from pkg.mod import \\\n    (\n    y,\n); x = 1\n\nimport a\nimport z\n"
    output = isort.code(source)
    assert output == expected
    assert isort.code(output) == output


def test_float_to_top_skipped_parenthesized_import_with_semicolon_issue_2679() -> None:
    """``float_to_top`` recognizes ``);`` when advancing past a skipped parenthesized import.

    See: https://github.com/PyCQA/isort/issues/2679
    """
    source = "from pkg.mod import (  # isort: skip\n    y,\n); x = 1\n\nimport z\nimport a\n"
    expected = "from pkg.mod import (  # isort: skip\n    y,\n); x = 1\nimport a\nimport z\n"
    output = isort.code(source, float_to_top=True)
    assert output == expected
    assert isort.code(output, float_to_top=True) == output


@pytest.mark.parametrize(
    ("skip_comment", "separator"),
    [
        ("", "\n\n"),
        ("  # isort: skip", "\n"),
    ],
)
def test_float_to_top_parenthesized_import_with_multiline_semicolon_rhs_issue_2679(
    skip_comment: str,
    separator: str,
) -> None:
    """Do not split a multiline parenthesized expression that starts after ``);``.

    See: https://github.com/PyCQA/isort/issues/2679
    """
    source = (
        f"from pkg.mod import ({skip_comment}\n    y,\n); x = (\n    1\n)\n\nimport z\nimport a\n"
    )
    expected = (
        f"from pkg.mod import ({skip_comment}\n    y,\n); x = (\n    1\n){separator}"
        "import a\nimport z\n"
    )
    output = isort.code(source, float_to_top=True)
    assert output == expected
    assert isort.code(output, float_to_top=True) == output


def _from_import_bindings(code: str) -> dict[str, str]:
    """What each name refers to once the `from` imports in ``code`` have run."""
    return {
        alias.asname or alias.name: f"{node.module}.{alias.name}"
        for node in ast.parse(code).body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }


@pytest.mark.parametrize(
    ("source", "config"),
    [
        (
            "from x import a\nfrom x import b  # type: ignore[attr-defined]\n"
            "from x import c  # type: ignore[attr-defined]\nfrom x import d\n",
            isort.Config(),
        ),
        (
            "from x import a  # noqa: F401\nfrom x import b  # explanation\n"
            "from x import c\nfrom x import d  # noqa: F401\n",
            isort.Config(),
        ),
        (
            "from x import (\n    a,  # explanation\n    b,\n    c,  # noqa: F401\n    d,\n)\n",
            isort.Config(profile="black"),
        ),
        (
            "from x import a  # type: ignore\nfrom x import b\n"
            "from x import c  # type: ignore\nfrom x import d\n",
            isort.Config(profile="black", line_length=32),
        ),
        (
            "from x import a  # explanation\nfrom x import a as c\n"
            "from x import b  # type: ignore\nfrom x import c\n",
            isort.Config(),
        ),
        (
            "from x import a  # explanation\nfrom x import b  # type: ignore\n"
            "from x import c as b\n",
            isort.Config(combine_as_imports=True),
        ),
        (
            "from x import (  # explanation\n    a as aa,\n    b as bb,  # noqa: F401\n)\n",
            isort.Config(combine_as_imports=True),
        ),
        (
            "from x import a\nfrom x import b  # type: ignore\nfrom x import c  # noqa: F401\n",
            isort.Config(no_inline_sort=True, force_sort_within_sections=True, length_sort=True),
        ),
        (
            "from x import a  # one\nfrom x import b as bb\n"
            "from x import c  # two\nfrom x import a as aa\n",
            isort.Config(ignore_comments=True, no_inline_sort=True),
        ),
        (
            "from x import (  # pylint: disable=unused-import\n"
            "    a,  # type: ignore[attr-defined]\n"
            "    b,  # type: ignore[attr-defined]\n"
            "    c,  # explanation\n"
            ")\n",
            isort.Config(),
        ),
        (
            "from x import getX as bb\nfrom x import get_x as bb  # pylint: disable=x\n",
            isort.Config(profile="open_stack"),
        ),
    ],
)
def test_commented_from_imports_are_stable_across_runs(source: str, config: isort.Config) -> None:
    """When the comments on the names of a `from` import could not share one statement, later
    statements for the module could group names under a comment on their opening line, which the
    next run attached to the first statement for the module. Sorting must give the same result
    the second time and keep what every name refers to.
    """
    result = isort.code(source, config=config)
    assert isort.code(result, config=config) == result
    assert _from_import_bindings(result) == _from_import_bindings(source)


@pytest.mark.parametrize(
    ("source", "expected", "config"),
    [
        (
            "from os.path import basename  # used below\nfrom os.path import dirname\n"
            "from os.path import exists  # noqa: F401\nfrom os.path import join\n",
            "from os.path import basename, dirname, join  # used below\n"
            "from os.path import exists  # noqa: F401\n",
            isort.Config(),
        ),
        (
            "from x import a  # explanation\nfrom x import an_extremely_long_name  # noqa: F401\n",
            "from x import a  # explanation\nfrom x import an_extremely_long_name  # noqa: F401\n",
            isort.Config(profile="black", line_length=40),
        ),
        (
            "from x import a  # explanation\nfrom x import an_extremely_long_name  # noqa: F401\n",
            "from x import a  # explanation\nfrom x import an_extremely_long_name  # noqa: F401\n",
            isort.Config(use_parentheses=True, line_length=40),
        ),
        (
            "from x import a  # explanation\nfrom x import an_extremely_long_name  # noqa: F401\n",
            "from x import a  # explanation\n"
            "from x import an_extremely_long_name  # NOQA noqa: F401\n",
            isort.Config(
                multi_line_output=WrapModes.NOQA,
                line_length=40,
                include_trailing_comma=True,
                split_on_trailing_comma=True,
            ),
        ),
        (
            "from x import a, b  # explanation\n"
            "from x import an_extremely_long_name  # type: ignore[attr-defined]\n",
            "from x import a, b  # explanation\n"
            "from x import an_extremely_long_name  # type: ignore[attr-defined]  # NOQA\n",
            isort.Config(multi_line_output=WrapModes.NOQA, line_length=40),
        ),
    ],
)
def test_later_commented_from_import_keeps_its_comment(
    source: str, expected: str, config: isort.Config
) -> None:
    """A later statement for a module holds a single commented name and keeps the comment on it."""
    assert isort.code(source, config=config) == expected
    assert isort.code(expected, config=config) == expected


def test_comment_kept_on_wrapped_import_aliased_to_its_own_name() -> None:
    """The comment of an `X as X` import was dropped when the alias was on a line of
    its own. isort itself wraps a long `X as X` import with a comment that way, so a
    second run removed the comment and `--check` failed on isort's own output.
    """
    test_input = (
        "from mypackage.config import ConfigurationManager as ConfigurationManager"
        "  # pylint: disable=useless-import-alias\n"
    )
    expected_output = (
        "from mypackage.config import \\\n"
        "    ConfigurationManager as \\\n"
        "    ConfigurationManager  # pylint: disable=useless-import-alias\n"
    )
    assert isort.code(test_input) == expected_output
    assert isort.code(expected_output) == expected_output

    expected_output = "from a import b as b  # comment\n"
    assert isort.code("from a import b as \\\n    b  # comment\n") == expected_output
    assert isort.code("from a import (b as\n    b)  # comment\n") == expected_output
    assert (
        isort.code("from a import b as \\\n    b  # comment\n", remove_redundant_aliases=True)
        == "from a import b  # comment\n"
    )


def test_comment_kept_on_the_wrapped_alias_it_was_written_on() -> None:
    """With several `X as X` imports in one statement, the comment of a wrapped alias
    must stay on that alias instead of moving to the first one.
    """
    expected_output = (
        "from pkg import a as a\nfrom pkg import b as b  # type: ignore[attr-defined]\n"
    )
    assert (
        isort.code("from pkg import (a as a, b as\n    b)  # type: ignore[attr-defined]\n")
        == expected_output
    )
    assert (
        isort.code("from pkg import a as a, b as \\\n    b  # type: ignore[attr-defined]\n")
        == expected_output
    )
    assert isort.code(expected_output) == expected_output

    expected_output = (
        "from pkg import a as a  # type: ignore[attr-defined]\nfrom pkg import b as b\n"
    )
    assert (
        isort.code("from pkg import (a as\n    a,  # type: ignore[attr-defined]\n    b as b)\n")
        == expected_output
    )
    assert isort.code(expected_output) == expected_output

    expected_output = "from pkg import a as a  # first\nfrom pkg import b as b  # second\n"
    assert (
        isort.code("from pkg import (a as\n    a,  # first\n    b as\n    b)  # second\n")
        == expected_output
    )
    assert isort.code(expected_output) == expected_output
