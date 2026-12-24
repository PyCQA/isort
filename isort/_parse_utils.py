"""Shared low-level parsing utilities."""

import re
from collections.abc import Callable
from enum import StrEnum
from typing import NamedTuple

from .settings import Config


class NormalizeLineResult(NamedTuple):
    normalized_line: str
    raw_line: str


def normalize_line(raw_line: str) -> NormalizeLineResult:
    """Normalizes import related statements in the provided line."""
    line = raw_line.replace("import*", "import *")
    # Each regular expression below needs a dot, so skip them for a line without one.
    if "." in line:
        line = re.sub(r"from(\.+)cimport ", r"from \g<1> cimport ", line)
        line = re.sub(r"from(\.+)import ", r"from \g<1> import ", line)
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


# Ignore DeepSource cyclomatic complexity check for this function.
# skipcq: PY-R1000
def skip_line(line: str, in_quote: str, needs_import: bool = True) -> SkipLineResult:
    """Determine if a given line should be skipped."""
    should_skip = bool(in_quote)
    if '"' in line or "'" in line:
        char_index = 0
        while char_index < len(line):
            if line[char_index] == "\\":
                char_index += 1
            elif in_quote:
                if line[char_index : char_index + len(in_quote)] == in_quote:
                    in_quote = ""
            elif line[char_index] in ("'", '"'):
                long_quote = line[char_index : char_index + 3]
                if long_quote in ('"""', "'''"):
                    in_quote = long_quote
                    char_index += 2
                else:
                    in_quote = line[char_index]
            elif line[char_index] == "#":
                break
            char_index += 1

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
    final_line: str
    complete_import_string: str
    extra_lines: list[ExtraLine]


def closes_parenthesized_import(line: str) -> bool:
    """Return whether a line closes a parenthesised import statement."""
    before_semicolon, _, after_semicolon = line.split("#", maxsplit=1)[0].partition(";")
    return before_semicolon.rstrip().endswith(")") and after_semicolon.count(
        "("
    ) <= after_semicolon.count(")")


def collect_import_continuation(
    line: str,
    import_string: str,
    get_next_line: Callable[[], tuple[str, str | None]],
    line_separator: str = "\n",
) -> ImportContinuationResult:
    r"""Collect continuation lines for a multi-line import statement.

    Handles both parenthesised imports ``from X import (`` + newline + ``    Y, Z)``
    and backslash-continued imports ``import Y, \\`` + newline + ``    Z``.
    """
    extra_lines: list[ExtraLine] = []

    if "(" in line.split("#", 1)[0]:
        while not closes_parenthesized_import(line):
            try:
                line, comment = get_next_line()
            except StopIteration:
                break
            extra_lines.append(ExtraLine(line=line, comment=comment))
            import_string += line_separator + line
    else:
        while line.strip().endswith("\\"):
            try:
                line, comment = get_next_line()
            except StopIteration:
                break
            line = line.lstrip()

            # Still need to check for parentheses after an escaped line
            if "(" in line.split("#")[0] and ")" not in line.split("#")[0]:
                extra_lines.append(ExtraLine(line=line, comment=comment))
                import_string += line_separator + line

                while not closes_parenthesized_import(line):
                    try:
                        line, comment = get_next_line()
                    except StopIteration:
                        break
                    extra_lines.append(ExtraLine(line=line, comment=comment))
                    import_string += line_separator + line
            else:
                if import_string.strip().endswith(
                    (" import", " cimport")
                ) or line.strip().startswith(("import ", "cimport ")):
                    extra_lines.append(ExtraLine(line=line, comment=comment))
                    import_string += line_separator + line
                else:
                    extra_lines.append(ExtraLine(line=line, comment=comment))
                    import_string = import_string.rstrip().rstrip("\\") + " " + line.lstrip()

    return ImportContinuationResult(
        final_line=line,
        complete_import_string=import_string,
        extra_lines=extra_lines,
    )


def has_semicolon_continuation(import_string: str) -> bool:
    """Return whether a continuation introduces a semicolon the first line lacks."""
    code_lines = [line.split("#", 1)[0] for line in import_string.split("\n")]
    return ";" not in code_lines[0] and any(";" in line for line in code_lines[1:])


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
