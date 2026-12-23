#! /bin/env python
"""Generate the JSON Schema of the `[tool.isort]` table from isort's configuration.

The option names and defaults come from `_Config`, and the descriptions from the CLI
help, so the schema follows the code. Run this script after changing either of them.
"""

import dataclasses
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from isort.main import _build_arg_parser
from isort.profiles import profiles
from isort.settings import VALID_PY_TARGETS, _Config
from isort.wrap_modes import WrapModes

OUTPUT_FILE = Path(__file__).resolve().parent.parent / "docs/configuration/isort.schema.json"
# Fields that isort fills in by itself and are not meant to be set in a config file
IGNORED = {"sources", "directory", "git_ls_files", "formatting_function", "known_other"}
# These are computed when isort runs, take several spellings or cannot be set to ""
NO_DEFAULT = {"formatter", "known_standard_library", "multi_line_output", "src_paths"}

STRING = {"type": "string"}
# isort also splits a single comma or newline separated string into a list
STRING_LIST = {"anyOf": [{"type": "array", "items": STRING}, STRING]}
STRING_MAP = {"type": "object", "additionalProperties": STRING}
TYPES: dict[object, dict[str, Any]] = {
    bool: {"type": "boolean"},
    int: {"type": "integer"},
    str: STRING,
    frozenset[str]: STRING_LIST,
    tuple[str, ...]: STRING_LIST,
    tuple[Path, ...]: STRING_LIST,
    dict[str, str]: STRING_MAP,
}


def _enum_values() -> dict[str, dict[str, Any]]:
    wrap_modes = [mode.name for mode in WrapModes] + [mode.value for mode in WrapModes]
    py_versions = ["auto", *VALID_PY_TARGETS]
    py_versions += [int(version) for version in VALID_PY_TARGETS if version.isdigit()]
    return {
        "multi_line_output": {"enum": wrap_modes},
        "py_version": {"enum": py_versions},
        "indent": {"type": ["string", "integer"]},
        # Plugins can add their own profiles and sort orders, so these are only suggestions
        "profile": {"type": "string", "examples": sorted(profiles)},
        "sort_order": {"type": "string", "examples": ["natural", "native"]},
    }


def build_schema() -> dict[str, Any]:
    descriptions = {
        action.dest: action.help.replace("%%", "%")
        for action in _build_arg_parser()._actions
        if action.help
    }
    # The CLI help names the running interpreter, which would differ between machines
    descriptions["py_version"] = re.sub(r" \(currently: \d+\)", "", descriptions["py_version"])
    overrides = _enum_values()
    properties: dict[str, dict[str, Any]] = {}
    for field in dataclasses.fields(_Config):
        if field.name in IGNORED:
            continue
        schema = dict(overrides.get(field.name) or TYPES[field.type])
        if field.name in descriptions:
            schema["description"] = descriptions[field.name]
        if field.name not in NO_DEFAULT:
            default: object | Callable[[], object] = field.default
            if field.default_factory is not dataclasses.MISSING:
                default = field.default_factory()
            if isinstance(default, frozenset):
                default = sorted(default)
            schema["default"] = default
        properties[field.name] = schema

    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "isort configuration",
        "description": "The [tool.isort] table of pyproject.toml",
        "type": "object",
        "properties": properties,
        # Settings for custom sections, e.g. known_django or import_heading_stdlib
        "patternProperties": {
            "^known_": STRING_LIST,
            "^import_heading_": STRING,
            "^import_footer_": STRING,
        },
        "additionalProperties": False,
    }


def render_schema() -> str:
    return json.dumps(build_schema(), indent=2) + "\n"


def main() -> None:
    OUTPUT_FILE.write_text(render_schema(), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
