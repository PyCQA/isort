"""Shared low-level parsing utilities."""

import ast
import codeop
import re
import warnings
from collections.abc import Callable
from enum import StrEnum
from typing import NamedTuple

from .settings import Config

_MODULE_DUNDER_ASSIGNMENT = re.compile(r"^__\w+__\s*(?::[^=\n]+)?=(?!=)")
_MODULE_DUNDER_NAME = re.compile(r"^__\w+__$")
_SKIP_COMMENTS = ("isort:skip", "isort: skip")
_NAMESPACE_READERS = frozenset(("dir", "globals", "locals", "vars"))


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
        while not line.split("#", maxsplit=1)[0].strip().endswith(")"):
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

                while not line.split("#")[0].strip().endswith(")"):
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


class ModuleDunder(NamedTuple):
    """A module-level dunder assignment found in the source."""

    first_line: int
    last_line: int
    lines: tuple[str, ...]


def is_module_dunder(line: str) -> bool:
    """Return whether a line starts a module-level dunder assignment."""
    return bool(_MODULE_DUNDER_ASSIGNMENT.match(line))


def collect_dunder_statement(line: str, read_line: Callable[[], str]) -> str:
    """Read continuation lines until a dunder assignment is complete."""
    statement = line
    while True:
        if statement.rstrip().endswith("\\"):
            complete = False
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    complete = codeop.compile_command(statement, symbol="exec") is not None
                except (SyntaxError, ValueError, OverflowError):
                    return statement
        if complete:
            return statement
        following = read_line()
        if not following:
            return statement
        statement += following


def _imported_names(tree: ast.AST) -> set[str] | None:
    """Return names bound by imports, or ``None`` when a star import hides them."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name == "*":
                    return None
                names.add(alias.asname or alias.name)
    return names


def _dunder_targets(node: ast.stmt) -> list[str]:
    """Return dunder names assigned by ``node``, even through unsupported target shapes."""
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    else:
        return []
    return [
        child.id
        for target in targets
        for child in ast.walk(target)
        if isinstance(child, ast.Name) and _MODULE_DUNDER_NAME.match(child.id)
    ]


def _parse_module(lines: list[str]) -> ast.Module | None:
    """Parse the section, ignoring trailing lines isort appended for the next block."""
    first_dunder = next(
        (index for index, line in enumerate(lines) if _MODULE_DUNDER_ASSIGNMENT.match(line)),
        -1,
    )
    if first_dunder == -1:
        return None
    for end in range(len(lines), first_dunder, -1):
        try:
            return ast.parse("\n".join(lines[:end]))
        except (SyntaxError, ValueError, RecursionError):
            continue
    return None


def _has_trailing_statement(line: str, end_col: int | None) -> bool:
    """Return whether ``line`` contains code after the parsed statement.

    ``ast`` reports column offsets in UTF-8 bytes while slicing uses characters.
    """
    if end_col is None:  # pragma: no cover
        return True
    char_col = len(line.encode("utf-8")[:end_col].decode("utf-8", errors="ignore"))
    tail = line[char_col:].lstrip()
    return bool(tail and not tail.startswith("#"))


def _reads_module_namespace(expressions: list[ast.expr]) -> bool:
    """Return whether any expression calls a namespace reader such as ``globals()``."""
    return any(
        isinstance(child, ast.Call)
        and isinstance(child.func, ast.Name)
        and child.func.id in _NAMESPACE_READERS
        for expression in expressions
        for child in ast.walk(expression)
    )


def _module_bindings(tree: ast.Module) -> set[str]:
    """Collect names bound in module scope by non-import statements."""
    names: set[str] = set()
    pending: list[ast.AST] = list(tree.body)
    while pending:
        node = pending.pop()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
            continue
        if isinstance(
            node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
        ):
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names.add(node.id)
        pending.extend(ast.iter_child_nodes(node))
    return names


# Ignore DeepSource cyclomatic complexity check for this function.
# skipcq: PY-R1000
def find_module_dunders(lines: list[str], *, sort_reexports: bool = False) -> list[ModuleDunder]:
    """Find module-level dunder assignments that are safe to move above imports.

    Dunders are only returned when none of them reference a name bound by an import
    or another module-level statement, or read the module namespace, so moving them
    cannot break module initialization. With ``sort_reexports``, ``__all__`` belongs
    to isort's reexport sorter instead.
    """
    tree = _parse_module(lines)
    if tree is None:
        return []

    imported_names = _imported_names(tree)
    if imported_names is None:
        return []

    bindings = _module_bindings(tree)
    unsafe_names = imported_names | bindings

    dunders: list[ModuleDunder] = []
    for node in tree.body:
        targets = _dunder_targets(node)
        if not targets or (sort_reexports and "__all__" in targets):
            continue

        if isinstance(node, ast.Assign):
            if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                return []
            value, annotation = node.value, None
        elif (
            isinstance(node, ast.AnnAssign)
            and node.value is not None
            and isinstance(node.target, ast.Name)
        ):
            value, annotation = node.value, node.annotation
        else:
            return []

        expressions = [value, annotation] if annotation is not None else [value]
        if _reads_module_namespace(expressions) or any(
            isinstance(child, ast.Name) and child.id in unsafe_names
            for expression in expressions
            for child in ast.walk(expression)
        ):
            return []

        first_line = node.lineno
        last_line = node.end_lineno or first_line
        if node.col_offset or _has_trailing_statement(lines[last_line - 1], node.end_col_offset):
            return []
        statement_lines = lines[first_line - 1 : last_line]
        if any(comment in line for line in statement_lines for comment in _SKIP_COMMENTS):
            return []
        if first_line > 1 and lines[first_line - 2].lstrip().startswith("#"):
            return []
        dunders.append(ModuleDunder(first_line, last_line, tuple(statement_lines)))
    return dunders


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
