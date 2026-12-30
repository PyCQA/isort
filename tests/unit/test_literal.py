import pytest

import isort
import isort.literal
from isort import exceptions
from isort.settings import Config


def test_value_mismatch() -> None:
    with pytest.raises(exceptions.LiteralSortTypeMismatch):
        isort.literal.assignment("x = [1, 2, 3]", "set", "py")


def test_invalid_syntax() -> None:
    with pytest.raises(exceptions.LiteralParsingFailure):
        isort.literal.assignment("x = [1, 2, 3", "list", "py")


def test_invalid_sort_type() -> None:
    with pytest.raises(ValueError, match=r"Trying to sort using an undefined sort_type. Defined"):
        isort.literal.assignment("x = [1, 2, 3", "tuple-list-not-exist", "py")


def test_value_assignment_assignments() -> None:
    assert isort.literal.assignment("b = 1\na = 2\n", "assignments", "py") == "a = 2\nb = 1\n"


def test_assignments_invalid_section() -> None:
    with pytest.raises(exceptions.AssignmentsFormatMismatch):
        isort.literal.assignment("\n\nx = 1\nx++", "assignments", "py")


def test_list_uses_double_quotes() -> None:
    assert isort.literal.assignment("x = ['b', 'a']", "list", "py") == 'x = ["a", "b"]'


def test_augmented_assignment_keeps_its_operator() -> None:
    assert isort.literal.assignment("x += ['b', 'a']", "list", "py") == 'x += ["a", "b"]'
    assert isort.literal.assignment("x |= {'b', 'a'}", "set", "py") == 'x |= {"a", "b"}'


def test_list_preserves_bracket_type_tuple() -> None:
    assert isort.literal.assignment("x = ('b', 'a')", "tuple", "py") == 'x = ("a", "b")'


def test_single_element_tuple_keeps_trailing_comma() -> None:
    assert isort.literal.assignment("x = ('a',)", "tuple", "py") == 'x = ("a",)'


def test_set_bracket_and_quotes() -> None:
    assert isort.literal.assignment("x = {'b', 'a'}", "set", "py") == 'x = {"a", "b"}'


def test_long_list_wraps_vertical_hanging_indent() -> None:
    code = "__all__ = ['" + "', '".join(f"name_{i:02d}" for i in range(12)) + "']"
    result = isort.literal.assignment(code, "list", "py", config=Config(profile="black"))
    expected = "__all__ = [\n" + "".join(f'    "name_{i:02d}",\n' for i in range(12)) + "]"
    assert result == expected


def test_wrap_without_trailing_comma() -> None:
    code = "__all__ = ['" + "', '".join(f"name_{i:02d}" for i in range(12)) + "']"
    result = isort.literal.assignment(
        code, "list", "py", config=Config(line_length=20, include_trailing_comma=False)
    )
    assert result.endswith('"name_11"\n]')  # no trailing comma before the closing bracket


def test_assignment_applies_formatting_function() -> None:
    def formatting_function(code: str, extension: str, config: Config) -> str:
        assert extension == "py"
        assert config.formatting_function is formatting_function
        return code.replace('"a"', '"A"')

    result = isort.literal.assignment(
        "x = ['b', 'a']", "list", "py", config=Config(formatting_function=formatting_function)
    )
    assert result == 'x = ["A", "b"]'


def test_trailing_comma_detection_requires_matching_brackets() -> None:
    assert not isort.literal._has_trailing_comma("(\n    'a',\n]")


def test_quote_fallback_for_embedded_quote() -> None:
    # value containing a double quote but no single quote -> single quotes (black rule)
    assert isort.literal.assignment("x = ['a\"b']", "list", "py") == "x = ['a\"b']"


def test_black_quote_prefers_double_quotes() -> None:
    assert isort.literal._black_quote("foo") == '"foo"'


def test_black_quote_uses_single_when_value_has_double_quote_only() -> None:
    assert isort.literal._black_quote('a"b') == "'a\"b'"


def test_black_quote_escapes_double_when_value_has_both_quotes() -> None:
    assert isort.literal._black_quote("a'b\"c") == '"a\'b\\"c"'


def test_black_quote_falls_back_to_repr_for_control_chars() -> None:
    assert isort.literal._black_quote("a\tb") == repr("a\tb")


def test_list_of_non_strings_uses_repr() -> None:
    assert isort.literal.assignment("x = [3, 1, 2]", "list", "py") == "x = [1, 2, 3]"


def test_unique_tuple_dedupes_and_sorts() -> None:
    assert isort.literal.assignment("x = ('b', 'a', 'a')", "unique-tuple", "py") == 'x = ("a", "b")'


def test_single_element_tuple_wraps_and_keeps_comma() -> None:
    long_name = "z" * 100
    result = isort.literal.assignment(f"x = ('{long_name}',)", "tuple", "py")
    assert result == f'x = (\n    "{long_name}",\n)'


def test_dict_sorts_by_value_with_double_quotes() -> None:
    # dict is now formatted config-aware too (no more pprint); sorted by value
    assert (
        isort.literal.assignment("x = {'a': 'z', 'b': 'y'}", "dict", "py")
        == 'x = {"b": "y", "a": "z"}'
    )


def test_dict_non_string_values_use_repr() -> None:
    assert isort.literal.assignment("x = {'b': 2, 'a': 1}", "dict", "py") == 'x = {"a": 1, "b": 2}'


def test_long_dict_wraps_vertical_hanging_indent() -> None:
    pairs = {f"key_{i:02d}": f"value_{i:02d}" for i in range(10)}
    code = "d = {" + ", ".join(f"'{k}': '{v}'" for k, v in pairs.items()) + "}"
    result = isort.literal.assignment(code, "dict", "py", config=Config(profile="black"))
    expected = (
        "d = {\n" + "".join(f'    "key_{i:02d}": "value_{i:02d}",\n' for i in range(10)) + "}"
    )
    assert result == expected


def test_value_assignment_dict() -> None:
    assert (
        isort.literal.assignment("x = {3: 'c', 1: 'a', 2: 'b'}", "dict", "py")
        == 'x = {1: "a", 2: "b", 3: "c"}'
    )


def test_value_assignment_unique_tuple() -> None:
    assert (
        isort.literal.assignment("x = ('a', 'b', '1', '1')", "unique-tuple", "py")
        == 'x = ("1", "a", "b")'
    )


def test_trailing_comment_is_preserved() -> None:
    assert (
        isort.literal.assignment("x = ['b', 'a']  # exports", "list", "py")
        == 'x = ["a", "b"]  # exports'
    )


def test_trailing_comment_with_equals_is_preserved() -> None:
    assert (
        isort.literal.assignment("x = ['b', 'a']  # note = value", "list", "py")
        == 'x = ["a", "b"]  # note = value'
    )


def test_literal_with_equals_in_string_sorts() -> None:
    assert isort.literal.assignment("x = ['c', 'a=b']", "list", "py") == 'x = ["a=b", "c"]'


def test_trailing_comment_on_multiline_literal_is_preserved() -> None:
    assert (
        isort.literal.assignment("x = (\n    'b',\n    'a',\n)  # exports", "tuple", "py")
        == 'x = ("a", "b")  # exports'
    )


def test_wrapped_literal_honors_config_line_ending() -> None:
    code = "__all__ = ['" + "', '".join(f"name_{i:02d}" for i in range(12)) + "']"
    result = isort.literal.assignment(
        code, "list", "py", config=Config(profile="black", line_ending="\r\n")
    )
    expected = "__all__ = [\r\n" + "".join(f'    "name_{i:02d}",\r\n' for i in range(12)) + "]"
    assert result == expected


def test_wrapped_literal_infers_crlf_from_source() -> None:
    code = '__all__ = (\r\n    "name_01",\r\n    "name_00",\r\n)'
    result = isort.literal.assignment(code, "tuple", "py", config=Config(profile="black"))
    expected = '__all__ = (\r\n    "name_00",\r\n    "name_01",\r\n)'
    assert result == expected


def test_list_with_fstrings_issue_2712() -> None:
    sorted_code = (
        "# isort: list\n"
        "__lazy_modules__ = [\n"
        '    "contextlib",\n'
        '    "difflib",\n'
        '    "os",\n'
        '    f"{__spec__.parent}._compat",\n'
        '    f"{__spec__.parent}._util",\n'
        "]\n"
    )
    unsorted_code = (
        "# isort: list\n"
        "__lazy_modules__ = [\n"
        '    "os",\n'
        '    f"{__spec__.parent}._util",\n'
        '    "difflib",\n'
        '    f"{__spec__.parent}._compat",\n'
        '    "contextlib",\n'
        "]\n"
    )
    assert isort.code(unsorted_code, profile="black") == sorted_code
    assert isort.code(sorted_code, profile="black") == sorted_code


def test_fstring_preserves_source_and_sorts_with_strings() -> None:
    code = "x = ['beta', f'alpha.{name}', rf'{raw}\\n', F'{val!r:>5}', f'{dbg=}']"
    result = isort.literal.assignment(code, "list", "py", config=Config(line_length=200))
    assert result == "x = [f'alpha.{name}', \"beta\", f'{dbg=}', rf'{raw}\\n', F'{val!r:>5}']"


def test_fstring_unique_containers_and_distinct_from_plain_strings() -> None:
    assert (
        isort.literal.assignment("x = [f'{a}', '{a}', f'{a}']", "unique-list", "py")
        == "x = [\"{a}\", f'{a}']"
    )
    assert (
        isort.literal.assignment('x = (f"a{{b}}", f"a{b}", f"a{b}")', "unique-tuple", "py")
        == 'x = (f"a{b}", f"a{{b}}")'
    )
    assert (
        isort.literal.assignment("x = {f'{b}', f'{a}', 'c'}", "set", "py")
        == "x = {\"c\", f'{a}', f'{b}'}"
    )


def test_fstring_in_dict_keys_and_values() -> None:
    code = "x = {f'{k2}': f'{v2}', f'{k1}': 'alpha'}"
    assert (
        isort.literal.assignment(code, "dict", "py") == "x = {f'{k1}': \"alpha\", f'{k2}': f'{v2}'}"
    )


def test_multiline_fstring_stays_multiline() -> None:
    code = 'x = [\n    f"""line1\n    {name}""",\n]'
    assert isort.literal.assignment(code, "list", "py", config=Config(profile="black")) == code


def test_fstring_with_invalid_sibling_still_fails() -> None:
    with pytest.raises(exceptions.LiteralParsingFailure):
        isort.literal.assignment("x = [f'{a}', invalid_name]", "list", "py")
    with pytest.raises(exceptions.LiteralParsingFailure):
        isort.literal.assignment("x = {**other, 'a': f'{a}'}", "dict", "py")


def test_fstring_compared_with_non_string_raises_type_error() -> None:
    with pytest.raises(TypeError):
        isort.literal.assignment("x = [1, f'{a}']", "list", "py")
    with pytest.raises(TypeError):
        isort.literal.assignment("x = [f'{a}', 1]", "list", "py")
