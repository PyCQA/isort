import re
from collections.abc import Callable, Iterable

from .settings import Config

_import_line_intro_re = re.compile("^(?:from|import) ")
_import_line_midline_import_re = re.compile(" import ")


def module_key(
    module_name: str,
    config: Config,
    sub_imports: bool = False,
    ignore_case: bool = False,
    section_name: str | None = None,
    straight_import: bool | None = False,
) -> str:
    match = re.match(r"^(\.+)\s*(.*)", module_name)
    if match:
        sep = " " if config.reverse_relative else "_"
        module_name = sep.join(match.groups())

    prefix = ""
    original_name = module_name
    if ignore_case:
        module_name = module_name.lower()
    else:
        module_name = module_name

    if sub_imports and config.order_by_type:
        if module_name in config.constants:
            prefix = "A"
        elif module_name in config.classes:
            prefix = "B"
        elif module_name in config.variables:
            prefix = "C"
        elif module_name.isupper() and len(module_name) > 1:  # see issue #376
            prefix = "A"
        elif module_name in config.classes or module_name[0:1].isupper():
            prefix = "B"
        else:
            prefix = "C"
    if not config.case_sensitive:
        module_name = module_name.lower()

    length_sort = (
        config.length_sort
        or (config.length_sort_straight and straight_import)
        or str(section_name).lower() in config.length_sort_sections
    )
    # Zero-pad the length to a fixed width so keys also order by length under plain
    # lexicographic sorting (sort_order="native"). Six digits cover any realistic import line.
    _length_sort_maybe = (
        str(len(module_name)).zfill(6) + module_name if length_sort else module_name
    )
    forced_name = original_name if original_name in config.force_to_top else module_name
    if forced_name in config.force_to_top:
        top_prefix = f"A{config.force_to_top.index(forced_name):05d}_"
    else:
        top_prefix = "B"
    return f"{top_prefix}{prefix}{_length_sort_maybe}"


def section_key(line: str, config: Config) -> str:
    section = "B"

    if line.startswith("lazy "):
        # PEP 810 lazy import: strip the prefix so the key below matches the
        # equivalent eager import.
        line = line[len("lazy ") :]

    if (
        not config.sort_relative_in_force_sorted_sections
        and config.reverse_relative
        and line.startswith("from .")
    ):
        match = re.match(r"^from (\.+)\s*(.*)", line)
        if match:  # pragma: no cover - regex always matches if line starts with "from ."
            line = f"from {' '.join(match.groups())}"
    if config.group_by_package and line.strip().startswith("from"):
        line = line.split(" import ", 1)[0]

    if config.lexicographical:
        line = _import_line_intro_re.sub("", _import_line_midline_import_re.sub(".", line))
    else:
        line = re.sub("^from ", "", line)
        line = re.sub("^import ", "", line)
    if config.sort_relative_in_force_sorted_sections:
        sep = " " if config.reverse_relative else "_"
        line = re.sub(r"^(\.+)", rf"\1{sep}", line)
    module_name = line.split(" ")[0]
    if module_name in config.force_to_top:
        section = f"A{config.force_to_top.index(module_name):05d}_"
    # * If honor_case_in_force_sorted_sections is true, and case_sensitive and
    #   order_by_type are different, only ignore case in part of the line.
    # * Otherwise, let order_by_type decide the sorting of the whole line. This
    #   is only "correct" if case_sensitive and order_by_type have the same value.
    if config.honor_case_in_force_sorted_sections and config.case_sensitive != config.order_by_type:
        split_module = line.split(" import ", 1)
        if len(split_module) > 1:
            module_name, names = split_module
            if not config.case_sensitive:
                module_name = module_name.lower()
            if not config.order_by_type:
                names = names.lower()
            line = f"{module_name} import {names}"
        elif not config.case_sensitive:
            line = line.lower()
    elif not config.order_by_type:
        line = line.lower()

    # Zero-padded like module_key above so length order survives plain lexicographic sorting.
    length_prefix = str(len(line)).zfill(6) if config.length_sort else ""
    return f"{section}{length_prefix}{line}"


def sort(
    config: Config,
    to_sort: Iterable[str],
    key: Callable[[str], str] | None = None,
    reverse: bool = False,
) -> list[str]:
    return config.sorting_function(to_sort, key=key, reverse=reverse)


def naturally(
    to_sort: Iterable[str], key: Callable[[str], str] | None = None, reverse: bool = False
) -> list[str]:
    """Returns a naturally sorted list"""
    if key is None:
        key_callback = _natural_keys
    else:

        def key_callback(text: str) -> list[int | str]:
            return _natural_keys(key(text))

    return sorted(to_sort, key=key_callback, reverse=reverse)


def _atoi(text: str) -> int | str:
    return int(text) if text.isdigit() else text


def _natural_keys(text: str) -> list[int | str]:
    return [_atoi(c) for c in re.split(r"(\d+)", text)]
