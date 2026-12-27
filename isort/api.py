__all__ = (
    "ImportKey",
    "check_code_string",
    "check_file",
    "check_stream",
    "find_imports_in_code",
    "find_imports_in_file",
    "find_imports_in_paths",
    "find_imports_in_stream",
    "place_module",
    "place_module_with_reason",
    "sort_code_string",
    "sort_file",
    "sort_stream",
)

import contextlib
import json
import os
import shutil
import sys
from collections.abc import Iterator
from contextlib import AbstractContextManager, nullcontext
from enum import Enum
from io import StringIO
from itertools import chain
from pathlib import Path
from threading import Event
from typing import Any, TextIO, cast
from warnings import warn

from isort import core

from . import files, identify, io
from .exceptions import (
    ExistingSyntaxErrors,
    FileSkipComment,
    FileSkipSetting,
    IntroducedSyntaxErrors,
)
from .format import ask_whether_to_apply_changes_to_file, create_terminal_printer, show_unified_diff
from .io import File
from .place import module as place_module  # noqa: F401
from .place import module_with_reason as place_module_with_reason  # noqa: F401
from .settings import CYTHON_EXTENSIONS, DEFAULT_CONFIG, Config


class ImportKey(Enum):
    """Defines how to key an individual import, generally for deduping.

    Import keys are defined from less to more specific:

        from x.y import z as a

        PACKAGE: x
        MODULE: y
        ATTRIBUTE: z
        ALIAS: a
    """

    PACKAGE = 1
    MODULE = 2
    ATTRIBUTE = 3
    ALIAS = 4


def sort_code_string(
    code: str,
    extension: str | None = None,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    disregard_skip: bool = False,
    show_diff: bool | TextIO = False,
    **config_kwargs: Any,
) -> str:
    """Sorts any imports within the provided code string, returning a new string with them sorted.

    - **code**: The string of code with imports that need to be sorted.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **disregard_skip**: set to `True` if you want to ignore a skip set in config for this file.
    - **show_diff**: If `True` the changes that need to be done will be printed to stdout, if a
      TextIO stream is provided results will be written to it, otherwise no diff will be computed.
    - ****config_kwargs**: Any config modifications.
    """
    input_stream = StringIO(code)
    output_stream = StringIO()
    config = _config(path=file_path, config=config, **config_kwargs)
    sort_stream(
        input_stream,
        output_stream,
        extension=extension,
        config=config,
        file_path=file_path,
        disregard_skip=disregard_skip,
        show_diff=show_diff,
    )
    output_stream.seek(0)
    return output_stream.read()


def check_code_string(
    code: str,
    show_diff: bool | TextIO = False,
    extension: str | None = None,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    disregard_skip: bool = False,
    **config_kwargs: Any,
) -> bool:
    """Checks the order, format, and categorization of imports within the provided code string.
    Returns `True` if everything is correct, otherwise `False`.

    - **code**: The string of code with imports that need to be sorted.
    - **show_diff**: If `True` the changes that need to be done will be printed to stdout, if a
      TextIO stream is provided results will be written to it, otherwise no diff will be computed.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **disregard_skip**: set to `True` if you want to ignore a skip set in config for this file.
    - ****config_kwargs**: Any config modifications.
    """
    config = _config(path=file_path, config=config, **config_kwargs)
    return check_stream(
        StringIO(code),
        show_diff=show_diff,
        extension=extension,
        config=config,
        file_path=file_path,
        disregard_skip=disregard_skip,
    )


def _check_stream_syntax(
    content: str,
    content_source: str,
    extension: str,
    config: Config,
    *,
    existing: bool,
) -> None:
    try:
        compile(content, content_source, "exec", flags=0, dont_inherit=True)
    except SyntaxError:
        if extension not in CYTHON_EXTENSIONS:
            error_type = ExistingSyntaxErrors if existing else IntroducedSyntaxErrors
            raise error_type(content_source)
        if config.verbose:
            warn(
                f"{content_source} Python AST errors found but ignored due to Cython extension",
                stacklevel=4,
            )


def _prepare_atomic_stream(
    input_stream: TextIO,
    output_stream: TextIO,
    content_source: str,
    extension: str,
    config: Config,
) -> tuple[TextIO, TextIO]:
    file_content = input_stream.read()
    _check_stream_syntax(file_content, content_source, extension, config, existing=True)
    internal_output = output_stream if output_stream.readable() else StringIO()
    return StringIO(file_content), internal_output


def _finalize_atomic_output(
    internal_output: TextIO,
    output_stream: TextIO,
    content_source: str,
    extension: str,
    config: Config,
) -> None:
    internal_output.seek(0)
    _check_stream_syntax(
        internal_output.read(), content_source, extension, config, existing=False
    )
    internal_output.seek(0)
    if internal_output != output_stream:
        output_stream.write(internal_output.read())


def sort_stream(
    input_stream: TextIO,
    output_stream: TextIO,
    extension: str | None = None,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    disregard_skip: bool = False,
    show_diff: bool | TextIO = False,
    raise_on_skip: bool = True,
    **config_kwargs: Any,
) -> bool:
    """Sorts any imports within the provided code stream, outputs to the provided output stream.
     Returns `True` if anything is modified from the original input stream, otherwise `False`.

    - **input_stream**: The stream of code with imports that need to be sorted.
    - **output_stream**: The stream where sorted imports should be written to.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **disregard_skip**: set to `True` if you want to ignore a skip set in config for this file.
    - **show_diff**: If `True` the changes that need to be done will be printed to stdout, if a
      TextIO stream is provided results will be written to it, otherwise no diff will be computed.
    - ****config_kwargs**: Any config modifications.
    """
    extension = extension or (file_path and file_path.suffix.lstrip(".")) or "py"
    if show_diff:
        _output_stream = StringIO()
        _input_stream = StringIO(input_stream.read())
        changed = sort_stream(
            input_stream=_input_stream,
            output_stream=_output_stream,
            extension=extension,
            config=config,
            file_path=file_path,
            disregard_skip=disregard_skip,
            raise_on_skip=raise_on_skip,
            **config_kwargs,
        )
        _output_stream.seek(0)
        _input_stream.seek(0)
        show_unified_diff(
            file_input=_input_stream.read(),
            file_output=_output_stream.read(),
            file_path=file_path,
            output=output_stream if show_diff is True else show_diff,
            color_output=config.color_output,
        )
        return changed

    config = _config(path=file_path, config=config, **config_kwargs)
    content_source = str(file_path or "Passed in content")
    if not disregard_skip and file_path and config.is_skipped(file_path):
        raise FileSkipSetting(content_source)

    if extension.lower() == "ipynb":
        notebook_content = input_stream.read()
        sorted_notebook, changed = _sort_notebook(notebook_content, config)
        output_stream.write(sorted_notebook)
        return changed

    _internal_output = output_stream
    if config.atomic:
        input_stream, _internal_output = _prepare_atomic_stream(
            input_stream, output_stream, content_source, extension, config
        )

    try:
        changed = core.process(
            input_stream,
            _internal_output,
            extension=extension,
            config=config,
            raise_on_skip=raise_on_skip,
        )
    except FileSkipComment:
        raise FileSkipComment(content_source)

    if config.atomic:
        _finalize_atomic_output(
            _internal_output, output_stream, content_source, extension, config
        )

    return changed


def _sort_notebook_code(code: str, config: Config) -> tuple[str, bool]:
    output = StringIO()
    try:
        changed = sort_stream(
            StringIO(code),
            output,
            extension="py",
            config=config,
            disregard_skip=True,
            raise_on_skip=False,
        )
    except (ExistingSyntaxErrors, IntroducedSyntaxErrors):
        return code, False

    if not changed:
        return code, False

    output.seek(0)
    return output.read(), True


def _detect_json_indent(content: str) -> str | None:
    for line in content.splitlines()[1:]:
        stripped = line.lstrip(" \t")
        if stripped:
            indent = line[: len(line) - len(stripped)]
            return indent or None
    return None


def _notebook_code_cells(notebook: Any) -> Iterator[dict[str, Any]]:
    if not isinstance(notebook, dict):
        return

    cells: list[Any] = []
    if isinstance(notebook.get("cells"), list):
        cells.extend(notebook["cells"])
    if isinstance(notebook.get("worksheets"), list):
        for worksheet in notebook["worksheets"]:
            if isinstance(worksheet, dict) and isinstance(worksheet.get("cells"), list):
                cells.extend(worksheet["cells"])

    for cell in cells:
        if isinstance(cell, dict) and cell.get("cell_type") == "code":
            yield cell


def _notebook_cell_source(cell: dict[str, Any]) -> str | None:
    source = cell.get("source")
    if isinstance(source, str):
        return source
    if isinstance(source, list) and all(isinstance(part, str) for part in source):
        return "".join(source)
    return None


def _sort_notebook(content: str, config: Config) -> tuple[str, bool]:
    try:
        notebook = json.loads(content)
    except json.JSONDecodeError:
        return content, False
    if not isinstance(notebook, dict):
        return content, False

    cell_config = Config(config=config, atomic=False)
    changed = False

    for cell in _notebook_code_cells(notebook):
        source = cell.get("source")
        code = _notebook_cell_source(cell)
        if code is None:
            continue

        sorted_source, cell_changed = _sort_notebook_code(code, cell_config)
        if not cell_changed:
            continue

        changed = True
        if isinstance(source, list):
            cell["source"] = sorted_source.splitlines(keepends=True)
        else:
            cell["source"] = sorted_source

    if not changed:
        return content, False

    serialized = json.dumps(
        notebook, indent=_detect_json_indent(content), ensure_ascii=False
    )
    if "\r\n" in content:
        serialized = serialized.replace("\n", "\r\n")
    elif "\r" in content:
        serialized = serialized.replace("\n", "\r")

    trailing = content[len(content.rstrip("\r\n")) :]
    if trailing:
        serialized += trailing
    return serialized, True


def check_stream(
    input_stream: TextIO,
    show_diff: bool | TextIO = False,
    extension: str | None = None,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    disregard_skip: bool = False,
    **config_kwargs: Any,
) -> bool:
    """Checks any imports within the provided code stream, returning `False` if any unsorted or
    incorrectly imports are found or `True` if no problems are identified.

    - **input_stream**: The stream of code with imports that need to be sorted.
    - **show_diff**: If `True` the changes that need to be done will be printed to stdout, if a
      TextIO stream is provided results will be written to it, otherwise no diff will be computed.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **disregard_skip**: set to `True` if you want to ignore a skip set in config for this file.
    - ****config_kwargs**: Any config modifications.
    """
    config = _config(path=file_path, config=config, **config_kwargs)

    if show_diff:
        input_stream = StringIO(input_stream.read())

    with open(os.devnull, "w", encoding="utf-8") as devnull:
        changed: bool = sort_stream(
            input_stream=input_stream,
            output_stream=devnull,
            extension=extension,
            config=config,
            file_path=file_path,
            disregard_skip=disregard_skip,
        )
    printer = create_terminal_printer(
        color=config.color_output, error=config.format_error, success=config.format_success
    )
    if not changed:
        if config.verbose and not config.only_modified:
            printer.success(f"{file_path or ''} Everything Looks Good!")
        return True

    printer.error(f"{file_path or ''} Imports are incorrectly sorted and/or formatted.")
    if show_diff:
        output_stream = StringIO()
        input_stream.seek(0)
        file_contents = input_stream.read()
        sort_stream(
            input_stream=StringIO(file_contents),
            output_stream=output_stream,
            extension=extension,
            config=config,
            file_path=file_path,
            disregard_skip=disregard_skip,
        )
        output_stream.seek(0)

        show_unified_diff(
            file_input=file_contents,
            file_output=output_stream.read(),
            file_path=file_path,
            output=None if show_diff is True else show_diff,
            color_output=config.color_output,
        )
    return False


def check_file(
    filename: str | Path,
    show_diff: bool | TextIO = False,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    disregard_skip: bool = True,
    extension: str | None = None,
    **config_kwargs: Any,
) -> bool:
    """Checks any imports within the provided file, returning `False` if any unsorted or
    incorrectly imports are found or `True` if no problems are identified.

    - **filename**: The name or Path of the file to check.
    - **show_diff**: If `True` the changes that need to be done will be printed to stdout, if a
      TextIO stream is provided results will be written to it, otherwise no diff will be computed.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **disregard_skip**: set to `True` if you want to ignore a skip set in config for this file.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - ****config_kwargs**: Any config modifications.
    """
    file_config: Config = config

    if "config_trie" in config_kwargs:
        config_trie = config_kwargs.pop("config_trie", None)
        if config_trie:
            config_info = config_trie.search(filename)
            if config.verbose:
                print(f"{config_info[0]} used for file {filename}")

            file_config = Config(**config_info[1])

    with io.File.read(filename) as source_file:
        return check_stream(
            source_file.stream,
            show_diff=show_diff,
            extension=extension,
            config=file_config,
            file_path=file_path or source_file.path,
            disregard_skip=disregard_skip,
            **config_kwargs,
        )


@contextlib.contextmanager
def _in_memory_output_stream_context(source_file: File, changed: Event) -> Iterator[TextIO]:
    """
    Output stream that is kept in memory.

    If `changed` is set at exit it will copy the stream to the source file.
    """
    stream = StringIO(newline="")
    yield stream

    if changed.is_set():
        # Encode before opening the file, so an encoding error cannot leave it truncated.
        output = stream.getvalue().encode(source_file.encoding)
        source_file.stream.close()
        source_file.path.write_bytes(output)


@contextlib.contextmanager
def _file_output_stream_context(
    filename: str | Path, source_file: File, changed: Event
) -> Iterator[TextIO]:
    """
    Output stream that is written to disk, using a "temporary" `.isorted` file.

    If `changed` is set at exit it will replace the source file with the temporary file.
    """
    tmp_file = source_file.path.with_suffix(source_file.path.suffix + ".isorted")

    try:
        with tmp_file.open("w+", encoding=source_file.encoding, newline="") as output_stream:
            shutil.copymode(filename, tmp_file)
            yield output_stream

        if changed.is_set():
            source_file.stream.close()
            tmp_file.replace(source_file.path)
    finally:
        # Make sure to remove the temporary file, whatever is the outcoming of sorting.
        tmp_file.unlink(missing_ok=True)


# Ignore DeepSource cyclomatic complexity check for this function. It is one
# the main entrypoints so sort of expected to be complex.
# skipcq: PY-R1000
def sort_file(
    filename: str | Path,
    extension: str | None = None,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    disregard_skip: bool = True,
    ask_to_apply: bool = False,
    show_diff: bool | TextIO = False,
    write_to_stdout: bool = False,
    output: TextIO | None = None,
    **config_kwargs: Any,
) -> bool:
    """Sorts and formats any groups of imports within the provided file or Path.
     Returns `True` if the file has been changed, otherwise `False`.

    - **filename**: The name or Path of the file to format.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **disregard_skip**: set to `True` if you want to ignore a skip set in config for this file.
    - **ask_to_apply**: If `True`, prompt before applying any changes.
    - **show_diff**: If `True` the changes that need to be done will be printed to stdout, if a
      TextIO stream is provided results will be written to it, otherwise no diff will be computed.
    - **write_to_stdout**: If `True`, write to stdout instead of the input file.
    - **output**: If a TextIO is provided, results will be written there rather than replacing
      the original file content.
    - ****config_kwargs**: Any config modifications.
    """
    file_config: Config = config

    if "config_trie" in config_kwargs:
        config_trie = config_kwargs.pop("config_trie", None)
        if config_trie:
            config_info = config_trie.search(filename)
            if config.verbose:
                print(f"{config_info[0]} used for file {filename}")

            file_config = Config(**config_info[1])

    with io.File.read(filename) as source_file:
        actual_file_path = file_path or source_file.path
        config = _config(path=actual_file_path, config=file_config, **config_kwargs)

        if write_to_stdout:
            output = sys.stdout

        # Prepare the output stream. Using the `is_changed_event` we propagate whether the file
        # should flush the output to the source file.
        is_changed_event = Event()
        if output:
            output_stream_context: AbstractContextManager[TextIO] = nullcontext(output)
        elif config.overwrite_in_place:
            output_stream_context = _in_memory_output_stream_context(source_file, is_changed_event)
        else:
            output_stream_context = _file_output_stream_context(
                filename, source_file, is_changed_event
            )

        with output_stream_context as output_stream:
            try:
                changed = sort_stream(
                    input_stream=source_file.stream,
                    output_stream=output_stream,
                    config=config,
                    file_path=actual_file_path,
                    disregard_skip=disregard_skip,
                    extension=extension,
                )
            except ExistingSyntaxErrors:
                warn(
                    f"{actual_file_path} unable to sort due to existing syntax errors",
                    stacklevel=2,
                )
                return False
            except IntroducedSyntaxErrors:  # pragma: no cover
                warn(
                    f"{actual_file_path} unable to sort as isort introduces new syntax errors",
                    stacklevel=2,
                )
                return False

            if not changed or write_to_stdout:
                return changed

            if show_diff or ask_to_apply:
                output_stream.seek(0)
                source_file.stream.seek(0)
                show_unified_diff(
                    file_input=source_file.stream.read(),
                    file_output=output_stream.read(),
                    file_path=actual_file_path,
                    output=(None if show_diff is True else cast(TextIO, show_diff)),
                    color_output=config.color_output,
                )
                if show_diff or (
                    ask_to_apply and not ask_whether_to_apply_changes_to_file(str(source_file.path))
                ):
                    return False

            if not config.quiet and not output:
                print(f"Fixing {source_file.path}")

            is_changed_event.set()

            return True


def find_imports_in_code(
    code: str,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    unique: bool | ImportKey = False,
    top_only: bool = False,
    **config_kwargs: Any,
) -> Iterator[identify.Import]:
    """Finds and returns all imports within the provided code string.

    - **code**: The string of code with imports that need to be sorted.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **unique**: If True, only the first instance of an import is returned.
    - **top_only**: If True, only return imports that occur before the first function or class.
    - ****config_kwargs**: Any config modifications.
    """
    yield from find_imports_in_stream(
        input_stream=StringIO(code),
        config=config,
        file_path=file_path,
        unique=unique,
        top_only=top_only,
        **config_kwargs,
    )


def _import_key(identified_import: identify.Import, unique: bool | ImportKey) -> str | None:
    if unique in (True, ImportKey.ALIAS):
        return identified_import.statement()
    if unique == ImportKey.ATTRIBUTE:
        return f"{identified_import.module}.{identified_import.attribute}"
    if unique == ImportKey.MODULE:
        return identified_import.module
    if unique == ImportKey.PACKAGE:
        return identified_import.module.split(".")[0]
    return None


def _find_imports_in_code_stream(
    input_stream: TextIO,
    config: Config,
    file_path: Path | None,
    unique: bool | ImportKey,
    top_only: bool,
    seen: set[str] | None,
) -> Iterator[identify.Import]:
    identified_imports = identify.imports(
        input_stream, config=config, file_path=file_path, top_only=top_only
    )
    if not unique:
        yield from identified_imports
        return

    seen = set() if seen is None else seen
    for identified_import in identified_imports:
        key = _import_key(identified_import, unique)
        if key and key not in seen:
            seen.add(key)
            yield identified_import


def _find_imports_in_notebook_stream(
    input_stream: TextIO,
    config: Config,
    file_path: Path | None,
    unique: bool | ImportKey,
    top_only: bool,
    seen: set[str] | None,
) -> Iterator[identify.Import]:
    try:
        notebook = json.load(input_stream)
    except json.JSONDecodeError:
        return

    notebook_seen = seen if seen is not None else (set() if unique else None)
    for cell in _notebook_code_cells(notebook):
        source = _notebook_cell_source(cell)
        if source is not None:
            yield from _find_imports_in_code_stream(
                StringIO(source),
                config=config,
                file_path=file_path,
                unique=unique,
                top_only=top_only,
                seen=notebook_seen,
            )


def find_imports_in_stream(
    input_stream: TextIO,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    unique: bool | ImportKey = False,
    top_only: bool = False,
    _seen: set[str] | None = None,
    **config_kwargs: Any,
) -> Iterator[identify.Import]:
    """Finds and returns all imports within the provided code stream.

    - **input_stream**: The stream of code with imports that need to be sorted.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **unique**: If True, only the first instance of an import is returned.
    - **top_only**: If True, only return imports that occur before the first function or class.
    - **_seen**: An optional set of imports already seen. Generally meant only for internal use.
    - ****config_kwargs**: Any config modifications.
    """
    config = _config(config=config, **config_kwargs)
    if file_path and file_path.suffix.lower() == ".ipynb":
        yield from _find_imports_in_notebook_stream(
            input_stream, config, file_path, unique, top_only, _seen
        )
        return

    yield from _find_imports_in_code_stream(
        input_stream, config, file_path, unique, top_only, _seen
    )


def find_imports_in_file(
    filename: str | Path,
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    unique: bool | ImportKey = False,
    top_only: bool = False,
    **config_kwargs: Any,
) -> Iterator[identify.Import]:
    """Finds and returns all imports within the provided source file.

    - **filename**: The name or Path of the file to look for imports in.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - **config**: The config object to use when sorting imports.
    - **file_path**: The disk location where the code string was pulled from.
    - **unique**: If True, only the first instance of an import is returned.
    - **top_only**: If True, only return imports that occur before the first function or class.
    - ****config_kwargs**: Any config modifications.
    """
    try:
        with io.File.read(filename) as source_file:
            yield from find_imports_in_stream(
                input_stream=source_file.stream,
                config=config,
                file_path=file_path or source_file.path,
                unique=unique,
                top_only=top_only,
                **config_kwargs,
            )
    except OSError as error:
        warn(f"Unable to parse file {filename} due to {error}", stacklevel=2)


def find_imports_in_paths(
    paths: Iterator[str | Path],
    config: Config = DEFAULT_CONFIG,
    file_path: Path | None = None,
    unique: bool | ImportKey = False,
    top_only: bool = False,
    **config_kwargs: Any,
) -> Iterator[identify.Import]:
    """Finds and returns all imports within the provided source paths.

    - **paths**: A collection of paths to recursively look for imports within.
    - **extension**: The file extension that contains imports. Defaults to filename extension or py.
    - **config**: The config object to use when sorting imports.
    - **file_path**: An optional override for the source path reported for each import.
    - **unique**: If True, only the first instance of an import is returned.
    - **top_only**: If True, only return imports that occur before the first function or class.
    - ****config_kwargs**: Any config modifications.
    """
    config = _config(config=config, **config_kwargs)
    seen: set[str] | None = set() if unique else None
    yield from chain(
        *(
            find_imports_in_file(
                file_name,
                unique=unique,
                config=config,
                file_path=file_path,
                top_only=top_only,
                _seen=seen,
            )
            for file_name in files.find(map(str, paths), config, [], [])
        )
    )


def _config(
    path: Path | None = None, config: Config = DEFAULT_CONFIG, **config_kwargs: Any
) -> Config:
    if path and (
        config is DEFAULT_CONFIG
        and "settings_path" not in config_kwargs
        and "settings_file" not in config_kwargs
    ):
        config_kwargs["settings_path"] = path

    if config_kwargs:
        if config is not DEFAULT_CONFIG:
            raise ValueError(
                "You can either specify custom configuration options using kwargs or "
                "passing in a Config object. Not Both!"
            )

        config = Config(**config_kwargs)

    return config
