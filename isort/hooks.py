"""Defines a git hook to allow pre-commit warnings and errors about import order.

usage:
    exit_code = git_hook(strict=True|False, modify=True|False)
"""

import os
import subprocess  # nosec
from io import BytesIO
from pathlib import Path

from isort import Config, api, exceptions, io


def get_output(command: list[str]) -> str:
    """Run a command and return raw output

    :param str command: the command to run
    :returns: the stdout output of the command
    """
    result = subprocess.run(command, stdout=subprocess.PIPE, check=True)  # nosec
    return result.stdout.decode("utf-8", "surrogateescape")  # file names can be any bytes


def get_source(command: list[str], filename: str) -> str:
    """Run a command and decode its output with the encoding that the source declares

    :param str command: the command to run
    :param str filename: the name of the source file that the command prints
    :returns: the stdout output of the command
    """
    result = subprocess.run(command, stdout=subprocess.PIPE, check=True)  # nosec
    try:
        encoding = io.File.detect_encoding(filename, BytesIO(result.stdout).readline)
    except exceptions.UnsupportedEncoding:
        encoding = "utf-8"  # one unknown coding cookie must not stop the whole hook
    return result.stdout.decode(encoding)


def get_lines(command: list[str]) -> list[str]:
    """Run a command and return lines of output

    :param str command: the command to run
    :returns: list of whitespace-stripped lines output by command
    """
    stdout = get_output(command)
    return [line.strip() for line in stdout.splitlines()]


def git_hook(
    strict: bool = False,
    modify: bool = False,
    lazy: bool = False,
    settings_file: str = "",
    directories: list[str] | None = None,
) -> int:
    """Git pre-commit hook to check staged files for isort errors

    :param bool strict - if True, return number of errors on exit,
        causing the hook to fail. If False, return zero so it will
        just act as a warning.
    :param bool modify - if True, fix the sources if they are not
        sorted properly. If False, only report result without
        modifying anything.
    :param bool lazy - if True, also check/fix unstaged files.
        This is useful if you frequently use ``git commit -a`` for example.
        If False, only check/fix the staged files for isort errors.
    :param str settings_file - A path to a file to be used as
                               the configuration file for this run.
        When settings_file is the empty string, the configuration file
        will be searched starting at the directory containing the first
        staged file, if any, and going upward in the directory structure.
    :param list[str] directories - A list of directories to restrict the hook to.

    :return number of errors if in strict mode, 0 otherwise.
    """
    # Get list of modified files which are staged for commit...
    diff_cmd = [
        "git",
        "-c",
        "core.quotePath=false",  # print non-ASCII file names as they are
        "diff-index",
        "--cached",
        "--name-only",
        "--diff-filter=ACMRTUXB",
        "HEAD",
    ]
    if lazy:
        # ...or *all* modified files if lazy=True
        diff_cmd.remove("--cached")
    if directories:
        diff_cmd.extend(directories)

    files_modified = get_lines(diff_cmd)
    if not files_modified:
        return 0

    errors = 0
    config = Config(
        settings_file=settings_file,
        settings_path=os.path.dirname(os.path.abspath(files_modified[0])),
    )
    for filename in files_modified:
        if filename.endswith(".py"):
            try:
                check_passed = False
                if lazy:
                    # Check the file as-is on disk
                    check_passed = api.check_file(filename, config=config, disregard_skip=False)
                else:
                    # Read and check the git *staged* contents of the file
                    staged_cmd = ["git", "show", f":{filename}"]
                    staged_contents = get_source(staged_cmd, filename)
                    check_passed = api.check_code_string(
                        staged_contents, file_path=Path(filename), config=config
                    )
                if not check_passed:
                    errors += 1
                    if modify:
                        api.sort_file(filename, config=config)
            except exceptions.FileSkipped:  # pragma: no cover
                pass

    return errors if strict else 0
