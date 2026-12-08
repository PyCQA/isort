import copy
import itertools
from collections.abc import Iterable, Mapping
from typing import Literal

from isort.format import format_simplified

from . import _parse_utils, parse, sorting, wrap, wrap_modes
from .comments import add_to_line as with_comments
from .comments import parse as parse_comments
from .identify import STATEMENT_DECLARATIONS
from .place import module_with_reason
from .settings import DEFAULT_CONFIG, Config, format_section_comment

_WRAP_CHARS_TRANSLATION = str.maketrans("", "", "(),\\")


def _unwrap_for_sort(line: str) -> str:
    """Strip wrapping syntax so sorting keys use the logical import text."""
    code = " ".join(part.split("#", 1)[0] for part in line.splitlines())
    return " ".join(code.translate(_WRAP_CHARS_TRANSLATION).split())


# Ignore DeepSource cyclomatic complexity check for this function.
# skipcq: PY-R1000
def sorted_imports(
    parsed: parse.ParsedContent,
    config: Config = DEFAULT_CONFIG,
    extension: str = "py",
    import_type: str = "import",
) -> str:
    """Adds the imports back to the file.

    (at the index of the first import) sorted alphabetically and split between groups

    """
    if parsed.import_index == -1:
        return _output_as_string(parsed.lines_without_imports, parsed.line_separator)

    formatted_output: list[str] = parsed.lines_without_imports.copy()
    remove_imports = [format_simplified(removal) for removal in config.remove_imports]

    sections: Iterable[str] = itertools.chain(parsed.sections, config.forced_separate)

    if config.no_sections:
        parsed.imports["no_sections"] = {
            "straight": {},
            "from": {},
            "lazy_straight": {},
            "lazy_from": {},
        }
        base_sections: tuple[str, ...] = ()
        for section in sections:
            if section == "FUTURE":
                base_sections = ("FUTURE",)
                continue
            parsed.imports["no_sections"]["straight"].update(parsed.imports[section]["straight"])
            parsed.imports["no_sections"]["from"].update(parsed.imports[section]["from"])
            parsed.imports["no_sections"]["lazy_straight"].update(
                parsed.imports[section]["lazy_straight"]
            )
            parsed.imports["no_sections"]["lazy_from"].update(parsed.imports[section]["lazy_from"])
        sections = (*base_sections, "no_sections")

    output: list[str] = []
    seen_headings: set[str] = set()
    pending_lines_before = False
    for section in sections:
        section_output = _build_import_group(
            parsed, config, section, remove_imports, import_type, is_lazy=False
        )

        # PEP 810 lazy imports always follow all eager imports within the section.
        lazy_section_output = _build_import_group(
            parsed, config, section, remove_imports, import_type, is_lazy=True
        )

        if lazy_section_output:
            if section_output:
                section_output += [""] * config.lines_between_types + lazy_section_output
            else:
                section_output = lazy_section_output

        section_name = section
        no_lines_before = section_name in config.no_lines_before

        if section_output:
            if section_name in parsed.place_imports:
                parsed.place_imports[section_name] = section_output
                continue

            section_title = config.import_headings.get(section_name.lower(), "")
            if section_title and section_title not in seen_headings:
                if config.dedup_headings:
                    seen_headings.add(section_title)
                section_comment = format_section_comment(config.comment_prefix, section_title)
                if section_comment not in parsed.lines_without_imports[0:1]:  # pragma: no branch
                    section_output.insert(0, section_comment)

            section_footer = config.import_footers.get(section_name.lower(), "")
            if section_footer and section_footer not in seen_headings:
                if config.dedup_headings:
                    seen_headings.add(section_footer)
                section_comment_end = format_section_comment(config.comment_prefix, section_footer)
                if (
                    section_comment_end not in parsed.lines_without_imports[-1:]
                ):  # pragma: no branch
                    section_output.append("")  # Empty line for black compatibility
                    section_output.append(section_comment_end)

            if section in config.separate_packages:
                section_output = _separate_packages(section_output, config)

            if pending_lines_before or not no_lines_before:
                output += [""] * config.lines_between_sections

            output += section_output

            pending_lines_before = False
        else:
            pending_lines_before = pending_lines_before or not no_lines_before

    if config.ensure_newline_before_comments:
        output = _ensure_newline_before_comment(output)

    while output and output[-1].strip() == "":
        output.pop()  # pragma: no cover
    while output and output[0].strip() == "":
        output.pop(0)

    if config.formatting_function:
        output = config.formatting_function(
            parsed.line_separator.join(output), extension, config
        ).splitlines()

    output_at = 0
    if parsed.import_index < parsed.original_line_count:
        output_at = parsed.import_index
    formatted_output[output_at:0] = output

    if output:
        imports_tail = output_at + len(output)
        trailing_blank_lines: list[str] = []
        while [
            character.strip() for character in formatted_output[imports_tail : imports_tail + 1]
        ] == [""]:
            trailing_blank_lines.append(formatted_output.pop(imports_tail))

        if config.lines_before_imports != -1:
            lines_before_imports = config.lines_before_imports
            if config.profile == "black" and extension == "pyi":  # special case for black
                lines_before_imports = 1
            formatted_output[:0] = ["" for line in range(lines_before_imports)]
            imports_tail += lines_before_imports

        if len(formatted_output) > imports_tail:
            next_construct = ""
            tail = formatted_output[imports_tail:]

            for index, line in enumerate(tail):  # pragma: no branch
                should_skip, in_quote = _parse_utils.skip_line(
                    line, in_quote="", needs_import=False
                )
                if not should_skip and line.strip():
                    if (
                        line.strip().startswith("#")
                        and len(tail) > (index + 1)
                        and tail[index + 1].strip()
                    ):
                        continue
                    next_construct = line
                    break
                if in_quote:  # pragma: no branch
                    next_construct = line
                    break

            # A form feed may have been hoisted in front of this line from the blank
            # lines above it (see ``overflow_form_feeds`` below). Form feeds are
            # whitespace that resets the indentation column, so they do not stop the
            # line from being a statement declaration.
            if config.lines_after_imports != -1:
                lines_after_imports = config.lines_after_imports
                if config.profile == "black" and extension == "pyi":  # special case for black
                    lines_after_imports = 1
            elif extension != "pyi" and next_construct.lstrip("\f").startswith(
                STATEMENT_DECLARATIONS
            ):
                lines_after_imports = 2
            else:
                lines_after_imports = 1

            blank_lines = [""] * lines_after_imports
            overflow_form_feeds = ""
            for index, line in enumerate(trailing_blank_lines):
                form_feeds = "".join(character for character in line if character == "\f")
                if index < lines_after_imports:
                    blank_lines[index] += form_feeds
                else:
                    overflow_form_feeds += form_feeds
            if overflow_form_feeds:
                formatted_output[imports_tail] = (
                    overflow_form_feeds + formatted_output[imports_tail]
                )
            formatted_output[imports_tail:0] = blank_lines

    if parsed.place_imports:
        new_out_lines = []
        for index, line in enumerate(formatted_output):
            new_out_lines.append(line)
            if line in parsed.import_placements:
                new_out_lines.extend(parsed.place_imports[parsed.import_placements[line]])
                if (
                    len(formatted_output) <= (index + 1)
                    or formatted_output[index + 1].strip() != ""
                ):
                    new_out_lines.append("")
        formatted_output = new_out_lines

    return _output_as_string(formatted_output, parsed.line_separator)


# Ignore DeepSource cyclomatic complexity check for this function.
# skipcq: PY-R1000
def _build_import_group(
    parsed: parse.ParsedContent,
    config: Config,
    section: str,
    remove_imports: list[str],
    import_type: str,
    *,
    is_lazy: bool,
) -> list[str]:
    """Build the sorted import lines for one group (eager or lazy) within a section."""
    straight_key: Literal["lazy_straight", "straight"] = "lazy_straight" if is_lazy else "straight"
    from_key: Literal["lazy_from", "from"] = "lazy_from" if is_lazy else "from"
    if is_lazy:
        # Lazy imports are written with their own aliases, comments and trailing commas.
        parsed = parsed._replace(
            as_map=parsed.lazy_as_map,
            categorized_comments=parsed.lazy_categorized_comments,
            trailing_commas=parsed.lazy_trailing_commas,
        )

    straight_modules: Iterable[str] = parsed.imports[section][straight_key]
    if not config.only_sections:
        straight_modules = sorting.sort(
            config,
            straight_modules,
            key=lambda key: sorting.module_key(
                key, config, section_name=section, straight_import=True
            ),
            reverse=config.reverse_sort,
        )

    from_modules: Iterable[str] = parsed.imports[section][from_key]
    if not config.only_sections:
        from_modules = sorting.sort(
            config,
            from_modules,
            key=lambda key: sorting.module_key(key, config, section_name=section),
            reverse=config.reverse_sort,
        )

        if not is_lazy and config.star_first:
            star_modules = []
            other_modules = []
            for module in from_modules:
                if "*" in parsed.imports[section]["from"][module]:
                    star_modules.append(module)
                else:
                    other_modules.append(module)
            from_modules = star_modules + other_modules

    straight_imports = _with_straight_imports(
        parsed, config, straight_modules, section, remove_imports, import_type, is_lazy=is_lazy
    )
    from_imports = _with_from_imports(
        parsed, config, from_modules, section, remove_imports, import_type, is_lazy=is_lazy
    )

    lines_between = [""] * (config.lines_between_types if from_modules and straight_modules else 0)
    if config.from_first or section == "FUTURE":
        group_output = from_imports + lines_between + straight_imports
    else:
        group_output = straight_imports + lines_between + from_imports

    if config.force_sort_within_sections:
        # collapse comments
        comments_above: list[str] = []
        new_group_output: list[str] = []
        lines_with_comments: dict[str, list[str]] = {}
        for line in group_output:
            if not line:
                continue
            if line.startswith("#"):
                comments_above.append(line)
            elif comments_above:
                lines_with_comments[line] = comments_above
                new_group_output.append(line)
                comments_above = []
            else:
                new_group_output.append(line)
        # only_sections option is not imposed if force_sort_within_sections is True
        new_group_output = sorting.sort(
            config,
            new_group_output,
            key=lambda line: sorting.section_key(_unwrap_for_sort(line), config=config),
            reverse=config.reverse_sort,
        )
        # uncollapse comments
        group_output = []
        for line in new_group_output:
            line_comments = lines_with_comments.get(line)
            if line_comments:
                group_output.extend(line_comments)
            group_output.append(line)

    return group_output


def _build_as_imports(
    *,
    from_import: str,  # Y in `from X import Y as Z`
    as_imports: list[str],  # `Y as Z` in `from X import Y as Z`
    import_start: str,  # `from X import ` in `from X import Y as Z`
    line_separator: str,
    config: Config,
    straight_comments: list[str],
    nested_comments: dict[str, str],
    # Whether to include the straight import line (e.g. `from X import Y`) in the output. Can be
    # determined by combining star imports.
    include_straight_import: bool,
) -> list[str]:
    """
    Build the import statements for a given list (`as_imports`) of aliased imports.
    """
    if not config.only_sections:
        as_imports = sorting.sort(config, as_imports)

    output: list[str] = []

    if include_straight_import:
        specific_comment = nested_comments.pop(from_import, None)
        if specific_comment is not None:
            straight_comments.append(specific_comment)
        output.append(
            wrap.line(
                with_comments(
                    straight_comments,
                    import_start + from_import,
                    removed=config.ignore_comments,
                    comment_prefix=config.comment_prefix,
                ),
                line_separator,
                config,
            )
        )
        straight_comments = []

    for as_import in as_imports:
        # `We snapshot `straight_comments` here so that we can later distinguish
        # the two types: opening-line comments must stay on the "import (" line
        # when parentheses are used, while attribute-line comments stay on the
        # import attribute line.
        opening_line_comments = list(straight_comments)
        specific_comment = nested_comments.pop(as_import, None)
        # Collect the attribute-line comment (if any) separately so it can be
        # embedded in the attribute line regardless of wrapping mode.
        if specific_comment is not None:
            straight_comments.append(specific_comment)

        import_line = import_start + as_import

        if (
            opening_line_comments
            and config.use_parentheses
            # NOQA mode appends a marker to lines that are too long, in front of other comments.
            # Without skipping here this creates an infinite loop of adding markers before existing
            # comments, which can include the marker from a previous run.
            and config.multi_line_output is not wrap_modes.WrapModes.NOQA
        ):
            # When parentheses are used, opening-line comments (e.g. "# noqa") must
            # remain on the "from X import (" line. If we naively embedded them in
            # the attribute string and then called wrap.line(), the comment would
            # end up inside the parentheses on the alias attribute line.
            # Wrap the import with only the attribute-line comment. Afterwards, add
            # the opening-line comment back to the first line of the wrapped import
            # statement.
            lines = wrap.line(
                with_comments(
                    [specific_comment] if specific_comment else [],
                    import_line,
                    removed=config.ignore_comments,
                    comment_prefix=config.comment_prefix,
                ),
                line_separator,
                config,
            ).split(line_separator)

            opening_comment = with_comments(
                opening_line_comments,
                "",
                removed=config.ignore_comments,
                comment_prefix=config.comment_prefix,
            )
            if len(lines) == 1 and len(lines[0] + opening_comment) > config.line_length:
                # The import only fits without its comment: wrap it with room for the comment.
                lines = wrap.line(
                    lines[0],
                    line_separator,
                    Config(
                        config=config,
                        line_length=max(config.line_length - len(opening_comment), 0),
                        wrap_length=max(config.wrap_length - len(opening_comment), 0),
                    ),
                ).split(line_separator)
            if opening_comment:
                lines[0] += opening_comment
            output.append(line_separator.join(lines))
        else:
            output.append(
                wrap.line(
                    with_comments(
                        straight_comments,
                        import_line,
                        removed=config.ignore_comments,
                        comment_prefix=config.comment_prefix,
                    ),
                    line_separator,
                    config,
                )
            )

        straight_comments = []
    return output


def _build_grouped_from_imports(
    *,
    imports: list[str],
    comments: list[str],
    module: str,
    import_start: str,
    processed_as_imports_this_iteration: bool,
    parsed: parse.ParsedContent,
    config: Config,
    preserve_comments_on_statement_line: bool,
) -> str:
    """
    Build a string of imports, wrapping them across multiple lines if necessary.
    """
    # If there are no imports to output, return an empty string. Make sure to do this after popping
    # any comments, so that they don't remain.
    if not imports:
        return ""

    import_statement = with_comments(
        comments,
        import_start + (", ").join(imports),
        removed=config.ignore_comments,
        comment_prefix=config.comment_prefix,
    )

    do_multiline_reformat = False

    if (
        (config.force_grid_wrap and len(imports) >= config.force_grid_wrap)
        or (len(import_statement) > config.line_length and len(imports) > 1)
        or (
            # If line too long AND have imports AND we are
            # NOT using GRID or VERTICAL wrap modes
            len(import_statement) > config.line_length
            and len(imports) > 0
            and config.multi_line_output
            not in (wrap_modes.WrapModes.GRID, wrap_modes.WrapModes.VERTICAL)
        )
    ):
        do_multiline_reformat = True

    has_noqa_comment = any(comment.lower().startswith("noqa") for comment in comments if comment)

    if (
        # When ``include_trailing_comma`` is enabled isort always appends a
        # trailing comma to multi-line imports.  Combined with
        # ``split_on_trailing_comma`` that means any import wrapped across
        # multiple lines would gain a trailing comma and therefore be exploded
        # onto individual lines on the *next* run.  Treat such imports as if they
        # already carried a trailing comma so the explode happens on the first
        # pass too, keeping the output idempotent regardless of the requested
        # ``multi_line_output`` mode.
        config.split_on_trailing_comma
        and (
            module in parsed.trailing_commas
            or (config.include_trailing_comma and do_multiline_reformat)
        )
        and not processed_as_imports_this_iteration
        and not (
            len(imports) == 1
            and comments
            and not has_noqa_comment
            and not preserve_comments_on_statement_line
        )
    ):
        return wrap.import_statement(
            import_start=import_start,
            from_imports=imports,
            comments=comments,
            line_separator=parsed.line_separator,
            config=config,
            explode=True,
        )

    if do_multiline_reformat:
        if (
            comments
            and len(imports) == 1
            and not has_noqa_comment
            and not preserve_comments_on_statement_line
        ):
            return wrap.line(import_statement, parsed.line_separator, config)

        import_statement = wrap.import_statement(
            import_start=import_start,
            from_imports=imports,
            comments=comments,
            line_separator=parsed.line_separator,
            config=config,
        )
        if config.multi_line_output == wrap_modes.WrapModes.GRID:
            other_import_statement = wrap.import_statement(
                import_start=import_start,
                from_imports=imports,
                comments=comments,
                line_separator=parsed.line_separator,
                config=config,
                multi_line_output=wrap_modes.WrapModes.VERTICAL_GRID,
            )
            if (
                max(
                    len(import_line)
                    for import_line in import_statement.split(parsed.line_separator)
                )
                > config.line_length
            ):
                import_statement = other_import_statement
        return import_statement

    if len(import_statement) > config.line_length:
        return wrap.line(import_statement, parsed.line_separator, config)

    return import_statement


def _with_from_imports(
    parsed: parse.ParsedContent,
    config: Config,
    from_modules: Iterable[str],
    section: str,
    remove_imports: list[str],
    import_type: str,
    *,
    is_lazy: bool,
) -> list[str]:
    output: list[str] = []
    import_key: Literal["lazy_from", "from"] = "lazy_from" if is_lazy else "from"

    for module in from_modules:
        module_output = _with_from_imports_for_module(
            module=module,
            parsed=parsed,
            config=config,
            section=section,
            remove_imports=remove_imports,
            import_type=import_type,
            import_key=import_key,
        )
        if module_output is not None:
            output.extend(module_output)

    return output


def _plain_name_joins_group(
    name: str,
    *,
    module_imports: Mapping[str, bool],
    as_imports: Mapping[str, list[str]],
    only_show_as_imports: bool,
) -> bool:
    """Return whether ``name`` is emitted in the plain from-import group."""
    if name in as_imports and not (module_imports[name] and not only_show_as_imports):
        return False
    return True


def _singleton_type_ignore_stays_on_name(
    import_start: str, name: str, comment: str, config: Config
) -> bool:
    """Return whether one ``from module import name  # type: ignore`` keeps that comment.

    A line that fits is parsed as a comment on ``name``. Wrapping keeps it there
    except for the vertical modes that hoist every comment onto the parenthesis
    when parentheses were not requested. That matches ``wrap.line``.
    """
    single_line = f"{import_start}{name}{config.comment_prefix} {comment}"
    if len(single_line) <= config.line_length:
        return True

    hoists_to_parenthesis = (
        config.multi_line_output
        in (
            wrap_modes.WrapModes.VERTICAL_HANGING_INDENT,
            wrap_modes.WrapModes.VERTICAL_GRID_GROUPED,
        )
        and not config.use_parentheses
    )
    return not hoists_to_parenthesis


_FIRST_NAME_COMMENT_WRAP_MODES = frozenset(
    {
        wrap_modes.WrapModes.GRID,
        wrap_modes.WrapModes.VERTICAL,
        wrap_modes.WrapModes.VERTICAL_PREFIX_FROM_MODULE_IMPORT,
        wrap_modes.WrapModes.HANGING_INDENT_WITH_PARENTHESES,
    }
)


def _type_ignore_group_stays_separate(
    import_start: str,
    group: list[str],
    comment: str,
    config: Config,
    *,
    explode_on_wrap: bool = False,
) -> bool:
    """Return whether this predicted type-ignore group still carries the comment."""
    if len(group) == 1:
        return _singleton_type_ignore_stays_on_name(import_start, group[0], comment, config)
    if config.multi_line_output not in _FIRST_NAME_COMMENT_WRAP_MODES or explode_on_wrap:
        return False
    # Several names on one line attach the comment to the statement. Only a
    # wrapped group whose formatted first line still leaves the comment on
    # ``group[0]`` alone round-trips as a name-level comment.
    single_line = with_comments(
        [comment],
        import_start + ", ".join(group),
        removed=config.ignore_comments,
        comment_prefix=config.comment_prefix,
    )
    wraps = len(single_line) > config.line_length or (
        config.force_grid_wrap > 0 and len(group) >= config.force_grid_wrap
    )
    if not wraps:
        return False
    formatted = wrap.import_statement(
        import_start=import_start,
        from_imports=group,
        comments=[comment],
        line_separator="\n",
        config=config,
    )
    lines = formatted.split("\n")
    if (
        config.multi_line_output == wrap_modes.WrapModes.GRID
        and max(len(import_line) for import_line in lines) > config.line_length
    ):
        return False
    code, parsed_comment = parse_comments(lines[0].removeprefix("lazy "))
    if not parsed_comment:
        return False
    line_parts = [part for part in _parse_utils.strip_syntax(code).strip().split(" ") if part]
    return len(line_parts) == 2 and line_parts[-1] == group[0]


def _type_ignore_split_round_trips(
    *,
    name: str,
    comment: str,
    following_names: list[str],
    nested_comments: Mapping[str, str],
    import_start: str,
    config: Config,
    module_imports: Mapping[str, bool],
    as_imports: Mapping[str, list[str]],
    only_show_as_imports: bool,
    explode_on_wrap: bool = False,
) -> bool:
    """Return whether splitting before this ``type: ignore`` survives a second pass.

    Once formatting moves the comment off its name, the next parse treats it as
    a comment on every import from the module and regroups them. Keep the split
    only when this name would still carry the comment.

    Same-comment names are walked from the end by index so a long run does
    not recurse.
    """
    names = [name, *following_names]
    stays_separate = [False] * len(names)
    same_type_ignore = comment.lower().startswith("type: ignore")
    for index in range(len(names) - 1, -1, -1):
        if index > 0 and (not same_type_ignore or nested_comments.get(names[index]) != comment):
            continue
        current_comment = comment
        group = [names[index]]
        for later_index in range(index + 1, len(names)):
            later_name = names[later_index]
            later_comment = nested_comments.get(later_name)
            if later_comment:
                later_is_same_type_ignore = (
                    later_comment == current_comment
                    and later_comment.lower().startswith("type: ignore")
                )
                # The same type: ignore still joins this group when it would not
                # stay separate on its own, which happens when a later
                # uncommented name is pulled in with it.
                if not later_is_same_type_ignore or stays_separate[later_index]:
                    break
            if _plain_name_joins_group(
                later_name,
                module_imports=module_imports,
                as_imports=as_imports,
                only_show_as_imports=only_show_as_imports,
            ):
                group.append(later_name)
        stays_separate[index] = _type_ignore_group_stays_separate(
            import_start,
            group,
            current_comment,
            config,
            explode_on_wrap=explode_on_wrap,
        )
    return stays_separate[0]


# Ignore DeepSource cyclomatic complexity check for this function. It was
# already complex when this check was enabled.
# skipcq: PY-R1000
def _with_from_imports_for_module(
    *,
    module: str,
    parsed: parse.ParsedContent,
    config: Config,
    section: str,
    remove_imports: list[str],
    import_type: str,
    import_key: Literal["lazy_from", "from"],
) -> list[str]:
    """
    Build the from-import lines for a given module and section.
    """
    output: list[str] = []
    if module in remove_imports:
        return output

    import_start = f"from {module} {import_type} "
    if import_key == "lazy_from":
        import_start = f"lazy {import_start}"
    from_imports = list(parsed.imports[section][import_key][module])

    if (
        not config.no_inline_sort
        or (config.force_single_line and module not in config.single_line_exclusions)
    ) and not config.only_sections:
        from_imports = sorting.sort(
            config,
            from_imports,
            key=lambda key: sorting.module_key(
                key,
                config,
                True,
                config.force_alphabetical_sort_within_sections,
                section_name=section,
            ),
            reverse=config.reverse_sort,
        )
    if remove_imports:
        from_imports = [line for line in from_imports if f"{module}.{line}" not in remove_imports]

    sub_modules = [f"{module}.{from_import}" for from_import in from_imports]
    as_imports = {
        from_import: [
            f"{from_import} as {as_module}" for as_module in parsed.as_map["from"][sub_module]
        ]
        for from_import, sub_module in zip(from_imports, sub_modules, strict=False)
        if sub_module in parsed.as_map["from"]
    }
    if config.combine_as_imports and not ("*" in from_imports and config.combine_star):
        if not config.no_inline_sort:
            for as_import in as_imports:
                if not config.only_sections:
                    as_imports[as_import] = sorting.sort(config, as_imports[as_import])
        for from_import in copy.copy(from_imports):
            if from_import in as_imports:
                idx = from_imports.index(from_import)
                if parsed.imports[section][import_key][module][from_import]:
                    from_imports[(idx + 1) : (idx + 1)] = as_imports.pop(from_import)
                else:
                    from_imports[idx : (idx + 1)] = as_imports.pop(from_import)

    opening_line_comments: list[str] = parsed.categorized_comments["from"].pop(module, [])
    comments: list[str] = list(opening_line_comments)
    above_comments = parsed.categorized_comments["above"]["from"].pop(module, None)
    if above_comments:
        output.extend(above_comments)

    only_show_as_imports = False
    if "*" in from_imports:
        from_imports.remove("*")

        output.append(
            wrap.line(
                with_comments(
                    _with_star_comments(
                        parsed,
                        module,
                        # If we are combining the star imports we want to include all from-import
                        # comments we found above.
                        comments if config.combine_star else [],
                    ),
                    f"{import_start}*",
                    removed=config.ignore_comments,
                    comment_prefix=config.comment_prefix,
                ),
                parsed.line_separator,
                config,
            )
        )

        if config.combine_star:
            from_imports = [
                from_import for from_import in from_imports if from_import in as_imports
            ]
            only_show_as_imports = True

    from_import_order = {
        from_import: index
        for index, from_import in enumerate(parsed.as_map["from"])
        if from_import.startswith(f"{module}.")
    }

    # Handle force_single_line
    if config.force_single_line and module not in config.single_line_exclusions:
        for from_import in from_imports:
            if from_import in as_imports:
                output.extend(
                    _build_as_imports(
                        from_import=from_import,
                        as_imports=as_imports[from_import],
                        import_start=import_start,
                        line_separator=parsed.line_separator,
                        config=config,
                        straight_comments=[
                            *comments,
                            *parsed.categorized_comments["straight"].get(
                                f"{module}.{from_import}", []
                            ),
                        ],
                        nested_comments=parsed.categorized_comments["nested"].get(module, {}),
                        include_straight_import=(
                            parsed.imports[section][import_key][module][from_import]
                            and not only_show_as_imports
                        ),
                    )
                )
            else:
                single_import_line = with_comments(
                    [
                        c
                        for c in (
                            *comments,
                            parsed.categorized_comments["nested"]
                            .get(module, {})
                            .pop(from_import, None),
                        )
                        if c is not None
                    ],
                    import_start + from_import,
                    removed=config.ignore_comments,
                    comment_prefix=config.comment_prefix,
                )

                output.append(wrap.line(single_import_line, parsed.line_separator, config))
            comments = []
        return output

    while from_imports:
        # Tracks whether any aliased imports were emitted before the grouped
        # non-aliased imports in this pass of the outer loop.  When True it
        # suppresses the split_on_trailing_comma explode behaviour for the
        # non-aliased group, because those imports are not the sole content
        # of the statement and forcing them onto individual lines would break
        # the intended output structure.
        processed_as_imports_this_iteration = False
        aliased_from_imports = []
        from_import_section = []
        module_imports = parsed.imports[section][import_key][module]
        nested_comments = parsed.categorized_comments["nested"].get(module, {})

        while from_imports:
            from_import = from_imports.pop(0)
            if from_import in as_imports:
                if not module_imports[from_import]:
                    if only_show_as_imports:
                        aliased_from_imports.append(from_import)
                    else:
                        processed_as_imports_this_iteration = True
                        output.extend(
                            _build_as_imports(
                                from_import=from_import,
                                as_imports=as_imports[from_import],
                                import_start=import_start,
                                line_separator=parsed.line_separator,
                                config=config,
                                straight_comments=parsed.categorized_comments["straight"].get(
                                    f"{module}.{from_import}", []
                                ),
                                nested_comments=parsed.categorized_comments["nested"].get(
                                    module, {}
                                ),
                                include_straight_import=False,
                            )
                        )
                    continue

                aliased_from_imports.append(from_import)
                if only_show_as_imports or not module_imports[from_import]:
                    continue

            from_import_section.append(from_import)

            comment = nested_comments.pop(from_import, None)
            if comment is not None:
                comments.append(comment)

            pragma_comments = {
                c for c in comments if c.lower().startswith(("noqa", "type: ignore"))
            }
            has_explanatory_comments = any(
                c and not c.lower().startswith(("noqa", "type: ignore")) for c in comments
            )
            for grouped_plain_import in from_imports[:]:
                grouped_comment = nested_comments.get(grouped_plain_import)
                if grouped_comment:
                    grouped_is_pragma = grouped_comment.lower().startswith(("noqa", "type: ignore"))
                    type_ignore_stays_separate = grouped_comment.lower().startswith(
                        "type: ignore"
                    ) and _type_ignore_split_round_trips(
                        name=grouped_plain_import,
                        comment=grouped_comment,
                        following_names=from_imports[
                            from_imports.index(grouped_plain_import) + 1 :
                        ],
                        nested_comments=nested_comments,
                        import_start=import_start,
                        config=config,
                        module_imports=module_imports,
                        as_imports=as_imports,
                        only_show_as_imports=only_show_as_imports,
                        explode_on_wrap=config.split_on_trailing_comma
                        and (module in parsed.trailing_commas or config.include_trailing_comma),
                    )
                    if grouped_is_pragma and (
                        has_explanatory_comments
                        or (pragma_comments and grouped_comment not in pragma_comments)
                        or type_ignore_stays_separate
                    ):
                        break
                    if not grouped_is_pragma and pragma_comments:
                        break

                include_grouped_import = grouped_plain_import in as_imports and not (
                    module_imports[grouped_plain_import] and not only_show_as_imports
                )
                if include_grouped_import:
                    aliased_from_imports.append(grouped_plain_import)
                    from_imports.remove(grouped_plain_import)
                    continue

                from_import_section.append(grouped_plain_import)
                if grouped_plain_import in as_imports:
                    aliased_from_imports.append(grouped_plain_import)
                from_imports.remove(grouped_plain_import)
                grouped_comment = nested_comments.pop(grouped_plain_import, None)
                if grouped_comment is not None:
                    comments.append(grouped_comment)
                    if grouped_comment.lower().startswith(("noqa", "type: ignore")):
                        pragma_comments.add(grouped_comment)
                    elif grouped_comment:
                        has_explanatory_comments = True

            break

        # If we are combining aliased imports we need to pop any associated comments.
        combined_as_comments: list[str] = []
        if config.combine_as_imports:
            combined_as_comments = parsed.categorized_comments["from"].pop(
                f"{module}.__combined_as__", []
            )
            comments = [*comments, *combined_as_comments]

        grouped_from_import_statement = _build_grouped_from_imports(
            config=config,
            parsed=parsed,
            module=module,
            imports=from_import_section,
            import_start=import_start,
            comments=comments,
            processed_as_imports_this_iteration=processed_as_imports_this_iteration,
            preserve_comments_on_statement_line=bool(opening_line_comments or combined_as_comments),
        )
        if grouped_from_import_statement:
            output.append(grouped_from_import_statement)

        if config.no_inline_sort:
            aliased_from_imports.sort(key=lambda name: from_import_order[f"{module}.{name}"])

        for from_import in aliased_from_imports:
            # Handle all aliased (as) imports for this from import statement.
            output.extend(
                _build_as_imports(
                    from_import=from_import,
                    as_imports=as_imports[from_import],
                    import_start=import_start,
                    line_separator=parsed.line_separator,
                    config=config,
                    straight_comments=parsed.categorized_comments["straight"].get(
                        f"{module}.{from_import}", []
                    ),
                    nested_comments=parsed.categorized_comments["nested"].get(module, {}),
                    include_straight_import=False,
                )
            )

        # Reset comments as we have just parsed them.
        comments = []

    return output


# Ignore DeepSource cyclomatic complexity check for this function.
# skipcq: PY-R1000
def _with_straight_imports(
    parsed: parse.ParsedContent,
    config: Config,
    straight_modules: Iterable[str],
    section: str,
    remove_imports: list[str],
    import_type: str,
    *,
    is_lazy: bool,
) -> list[str]:
    output: list[str] = []

    import_type = f"lazy {import_type}" if is_lazy else import_type

    as_imports = any(module in parsed.as_map["straight"] for module in straight_modules)

    # combine_straight_imports only works for bare imports, 'as' imports not included
    if config.combine_straight_imports and not as_imports:
        if not straight_modules:
            return []

        above_comments: list[str] = []
        inline_comments: list[str] = []

        for module in straight_modules:
            if module in parsed.categorized_comments["above"]["straight"]:
                above_comments.extend(parsed.categorized_comments["above"]["straight"].pop(module))
            if module in parsed.categorized_comments["straight"]:
                inline_comments.extend(parsed.categorized_comments["straight"][module])

        combined_straight_imports = ", ".join(straight_modules)

        output.extend(above_comments)

        if inline_comments:
            combined_inline_comments = " ".join(c for c in inline_comments if c)
            if combined_inline_comments:
                line_content = (
                    f"{import_type} {combined_straight_imports}  # {combined_inline_comments}"
                )
            else:
                line_content = f"{import_type} {combined_straight_imports}  #"
        else:
            line_content = f"{import_type} {combined_straight_imports}"

        if config.multi_line_output == wrap_modes.WrapModes.NOQA:
            line_content = wrap.line(line_content, parsed.line_separator, config)
        output.append(line_content)

        return output

    for module in straight_modules:
        if module in remove_imports:
            continue

        import_definition = []
        if module in parsed.as_map["straight"]:
            if parsed.imports[section]["lazy_straight" if is_lazy else "straight"][module]:
                import_definition.append((f"{import_type} {module}", module))
            import_definition.extend(
                (f"{import_type} {module} as {as_import}", f"{module} as {as_import}")
                for as_import in parsed.as_map["straight"][module]
            )
        else:
            import_definition.append((f"{import_type} {module}", module))

        comments_above = parsed.categorized_comments["above"]["straight"].pop(module, None)
        if comments_above:
            output.extend(comments_above)
        for idef, imodule in import_definition:
            line_content = with_comments(
                parsed.categorized_comments["straight"].get(imodule),
                idef,
                removed=config.ignore_comments,
                comment_prefix=config.comment_prefix,
            )
            if config.multi_line_output == wrap_modes.WrapModes.NOQA:
                line_content = wrap.line(line_content, parsed.line_separator, config)
            output.append(line_content)

    return output


def _output_as_string(lines: list[str], line_separator: str) -> str:
    return line_separator.join(_normalize_empty_lines(lines))


def _normalize_empty_lines(lines: list[str]) -> list[str]:
    while lines and lines[-1].strip() == "":
        lines.pop(-1)

    lines.append("")
    return lines


def _ensure_newline_before_comment(output: list[str]) -> list[str]:
    new_output: list[str] = []

    def is_comment(line: str | None) -> bool:
        return line.startswith("#") if line else False

    for line, prev_line in zip(output, [None, *output], strict=False):
        if is_comment(line) and prev_line != "" and not is_comment(prev_line):
            new_output.append("")
        new_output.append(line)
    return new_output


def _with_star_comments(parsed: parse.ParsedContent, module: str, comments: list[str]) -> list[str]:
    star_comment = parsed.categorized_comments["nested"].get(module, {}).pop("*", None)
    if star_comment is not None:
        return [*comments, star_comment]
    return comments


def _separate_packages(section_output: list[str], config: Config) -> list[str]:
    group_keys: set[str] = set()
    comments_above: list[str] = []
    processed_section_output: list[str] = []

    for section_line in section_output:
        if section_line.startswith("#"):
            comments_above.append(section_line)
            continue

        package_name: str = section_line.split(" ")[1]
        _, reason = module_with_reason(package_name, config)

        if "Matched configured known pattern" in reason:
            package_depth = len(reason.split(".")) - 1  # minus 1 for re.compile
            key = ".".join(package_name.split(".")[: package_depth + 1])
        else:
            key = package_name.split(".", maxsplit=1)[0]

        if key not in group_keys:
            if group_keys:
                processed_section_output.append("")

            group_keys.add(key)

        if comments_above:
            processed_section_output.extend(comments_above)
            comments_above = []

        processed_section_output.append(section_line)

    return processed_section_output
