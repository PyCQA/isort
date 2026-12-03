"""Shared low-level parsing utilities."""

import re
from collections.abc import Callable
from enum import StrEnum
from typing import NamedTuple

from .comments import parse as parse_comments
from .settings import Config


def infer_line_separator(contents: str | None, configured: str) -> str:
    """Use the configured newline or infer it from the source, defaulting to LF."""
    if configured:
        return configured
    if contents is None:
        return "\n"
    if "\r\n" in contents:
        return "\r\n"
    if "\r" in contents:
        return "\r"
    return "\n"


class NormalizeLineResult(NamedTuple):
    normalized_line: str
    raw_line: str


def normalize_line(raw_line: str) -> NormalizeLineResult:
    """Normalizes import related statements in the provided line."""
    line = re.sub(r"from(\.+)cimport ", r"from \g<1> cimport ", raw_line)
    line = re.sub(r"from(\.+)import ", r"from \g<1> import ", line)
    line = line.replace("import*", "import *")
    line = re.sub(r" (\.+)import ", r" \g<1> import ", line)
    line = re.sub(r" (\.+)cimport ", r" \g<1> cimport ", line)
    line = line.replace("\t", " ")
    return NormalizeLineResult(normalized_line=line, raw_line=raw_line)


def strip_syntax(import_string: str) -> str:
    import_string = import_string.replace("_import", "[[i]]")
    import_string = import_string.replace("_cimport", "[[ci]]")
    for remove_syntax in ["\\", "(", ")", ","]:
        import_string = import_string.replace(remove_syntax, " ")
    import_list = import_string.split()
    for key in ("from", "import", "cimport"):
        if key in import_list:
            import_list.remove(key)
    import_string = " ".join(import_list)
    import_string = import_string.replace("[[i]]", "_import")
    import_string = import_string.replace("[[ci]]", "_cimport")
    return import_string.replace("{ ", "{|").replace(" }", "|}")


class SkipLineResult(NamedTuple):
    should_skip: bool
    in_quote: str


def _scan_quotes_and_parentheses(line: str, in_quote: str) -> tuple[str, int]:
    """Return the quote state and change in parenthesis depth outside strings and comments."""
    parentheses = 0
    char_index = 0
    while char_index < len(line):
        char = line[char_index]
        if char == "\\":
            char_index += 1
        elif in_quote:
            if line[char_index : char_index + len(in_quote)] == in_quote:
                in_quote = ""
        elif char in ("'", '"'):
            long_quote = line[char_index : char_index + 3]
            if long_quote in ('"""', "'''"):
                in_quote = long_quote
                char_index += 2
            else:
                in_quote = char
        elif char == "#":
            break
        elif char == "(":
            parentheses += 1
        elif char == ")":
            parentheses -= 1
        char_index += 1
    return in_quote, parentheses


# Ignore DeepSource cyclomatic complexity check for this function.
# skipcq: PY-R1000
def skip_line(line: str, in_quote: str, needs_import: bool = True) -> SkipLineResult:
    """Determine if a given line should be skipped."""
    should_skip = bool(in_quote)
    if '"' in line or "'" in line:
        in_quote, _ = _scan_quotes_and_parentheses(line, in_quote)

    code = line.split("#", maxsplit=1)[0]
    if ";" in code and needs_import:
        for part in (part.strip() for part in code.split(";")):
            if (
                part
                and not part.startswith("from ")
                and not part.startswith(("import ", "cimport "))
            ):
                should_skip = True

    return SkipLineResult(should_skip=bool(should_skip or in_quote), in_quote=in_quote)


class ExtraLine(NamedTuple):
    line: str
    comment: str | None


class ImportContinuationResult(NamedTuple):
    """Collected import text and any quote state that the caller must carry forward."""

    final_line: str
    complete_import_string: str
    extra_lines: list[ExtraLine]
    should_skip: bool
    in_quote: str


def _collect_parenthesized_continuation(
    line: str,
    import_string: str,
    get_next_line: Callable[[], str | None],
    line_separator: str,
    parentheses: int | None = None,
    in_quote: str = "",
) -> ImportContinuationResult:
    """Collect through the closing parenthesis of an import or mixed statement."""
    extra_lines: list[ExtraLine] = []
    should_skip = bool(in_quote)

    # Mixed statements track bracket depth, since their strings may contain parentheses.
    while (
        parentheses > 0
        if parentheses is not None
        else not line.split("#", 1)[0].strip().endswith(")")
    ):
        raw_line = get_next_line()
        if raw_line is None:
            break
        if parentheses is not None:
            in_quote, change = _scan_quotes_and_parentheses(raw_line, in_quote)
            parentheses += change
            should_skip |= bool(in_quote)
        line, comment = parse_comments(raw_line)
        extra_lines.append(ExtraLine(line=line, comment=comment))
        import_string += line_separator + line

    return ImportContinuationResult(line, import_string, extra_lines, should_skip, in_quote)


def collect_import_continuation(
    line: str,
    import_string: str,
    get_next_line: Callable[[], str | None],
    line_separator: str = "\n",
) -> ImportContinuationResult:
    r"""Collect continuation lines for a multi-line import statement.

    Handles both parenthesised imports ``from X import (`` + newline + ``    Y, Z)``
    and backslash-continued imports ``import Y, \\`` + newline + ``    Z``.
    The line reader returns None at the end of input.
    """
    if "(" in line.split("#", 1)[0]:
        return _collect_parenthesized_continuation(
            line, import_string, get_next_line, line_separator
        )

    extra_lines: list[ExtraLine] = []
    should_skip = False
    in_quote = ""
    seen_semicolon = False

    while line.strip().endswith("\\"):
        raw_line = get_next_line()
        if raw_line is None:
            break
        line, comment = parse_comments(raw_line)
        seen_semicolon |= ";" in line
        parentheses = 0
        if seen_semicolon:
            in_quote, parentheses = _scan_quotes_and_parentheses(raw_line, in_quote)
            if in_quote and parentheses <= 0:
                return ImportContinuationResult(
                    raw_line, import_string, extra_lines, True, in_quote
                )

        line = line.lstrip()
        extra_lines.append(ExtraLine(line=line, comment=comment))
        if parentheses > 0 or ("(" in line and ")" not in line):
            continuation = _collect_parenthesized_continuation(
                line,
                import_string + line_separator + line,
                get_next_line,
                line_separator,
                parentheses if parentheses > 0 else None,
                in_quote,
            )
            line = continuation.final_line
            import_string = continuation.complete_import_string
            extra_lines.extend(continuation.extra_lines)
            should_skip |= continuation.should_skip
            in_quote = continuation.in_quote
        elif import_string.strip().endswith((" import", " cimport")) or line.strip().startswith(
            ("import ", "cimport ")
        ):
            import_string += line_separator + line
        else:
            import_string = import_string.rstrip().rstrip("\\") + " " + line

    return ImportContinuationResult(
        final_line=line,
        complete_import_string=import_string,
        extra_lines=extra_lines,
        should_skip=should_skip,
        in_quote=in_quote,
    )


def normalize_from_import_string(import_string: str) -> str:
    """Normalize a ``from … import …`` string, handling line-continuation characters.

    Removes ``import(``, backslash continuations and embedded newlines, then
    reconstructs the canonical ``from X import Y, Z`` form.
    """
    import_string = (
        import_string.replace("import(", "import (").replace("\\", " ").replace("\n", " ")
    )
    cimports = " cimport " in import_string
    parts = import_string.split(" cimport " if cimports else " import ")
    from_import = parts[0].split(" ")
    return (" cimport " if cimports else " import ").join(
        [from_import[0] + " " + "".join(from_import[1:]), *parts[1:]]
    )


class _ImportType(StrEnum):
    FROM = "from"
    STRAIGHT = "straight"
    LAZY_FROM = "lazy_from"
    LAZY_STRAIGHT = "lazy_straight"


def import_type(line: str, config: Config) -> _ImportType | None:
    """If the current line is an import line it will return its type."""
    if config.honor_noqa and line.lower().rstrip().endswith("noqa"):
        return None
    if "isort:skip" in line or "isort: skip" in line or "isort: split" in line:
        return None
    if line.startswith(("import ", "cimport ")):
        return _ImportType.STRAIGHT
    if line.startswith("from "):
        return _ImportType.FROM
    if line.startswith("lazy import "):
        return _ImportType.LAZY_STRAIGHT
    if line.startswith("lazy from "):
        return _ImportType.LAZY_FROM
    return None


def split_semicolon_statements(line: str, config: Config) -> list[str]:
    """Split a line on semicolons, keeping a trailing comment attached to its code.

    A trailing directive that makes the whole line unparsable ('isort: skip' and,
    when 'honor_noqa' is set, 'noqa') keeps the line as one statement, so callers
    can preserve it byte-identically instead of reporting its imports.
    """
    code, *end_of_line_comment = line.split("#", 1)
    if ";" not in code or code[0].isspace():
        return [line]

    statements = [part.strip() for part in code.split(";")]
    if not statements[-1] and len(statements) > 1:
        statements.pop()

    if end_of_line_comment and import_type(f"{code}#{end_of_line_comment[0]}", config) is None:
        return [f"{code}#{end_of_line_comment[0]}"]

    separator = code[len(code.rstrip()) :]
    if separator:
        statements[-1] = f"{statements[-1]}{separator}"
    if end_of_line_comment:
        statements[-1] = f"{statements[-1]}#{end_of_line_comment[0]}"
    return statements
