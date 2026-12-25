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


def test_grouped_reexports_keep_both_parentheses() -> None:
    code = '__all__ = (("b", "a"))  # exports\n'
    result = isort.code(code, sort_reexports=True)
    assert result == '__all__ = (("a", "b"))  # exports\n'
    assert isort.code(result, sort_reexports=True) == result


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_grouped_reexports_wrap_at_line_length(newline: str) -> None:
    code = '__all__ = (("b","a"))' + newline
    result = isort.code(code, sort_reexports=True, line_length=21)
    assert result == newline.join(["__all__ = ((", '    "a",', '    "b"', "))", ""])
    assert isort.code(result, sort_reexports=True, line_length=21) == result
    assert (
        isort.code(code, sort_reexports=True, line_length=22) == '__all__ = (("a", "b"))' + newline
    )


def test_grouped_reexports_count_only_same_line_delimiters() -> None:
    code = '__all__ = (\n    ("b","a")\n)\n'
    assert (
        isort.code(code, sort_reexports=True, line_length=14) == '__all__ = (\n    ("a", "b")\n)\n'
    )


def test_grouped_list_keeps_comments_around_the_literal() -> None:
    code = '# isort: list\nx = (  # names\n    ["é", "a"]  # inner\n)  # outer\n'
    assert isort.code(code) == code.replace('["é", "a"]', '["a", "é"]')


def test_formatter_gets_a_complete_grouped_literal() -> None:
    def formatter(code: str, extension: str, config: Config) -> str:
        assert code == 'x = (["a", "b"])'
        return code + "\n"

    config = Config(formatting_function=formatter)
    code = 'x = (["b", "a"])\r\n'
    assert isort.literal.assignment(code, "list", "py", config) == 'x = (["a", "b"])\r\n'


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
