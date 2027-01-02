"""Keeps docs/configuration/isort.schema.json in step with isort's configuration."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

from isort import Config

ROOT = Path(__file__).resolve().parents[2]


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "build_config_schema", ROOT / "scripts/build_config_schema.py"
    )
    assert spec
    assert spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


script = _load_script()
SCHEMA = script.build_schema()


def test_committed_schema_is_up_to_date() -> None:
    assert script.OUTPUT_FILE.read_text(encoding="utf-8") == script.render_schema(), (
        "Run `python scripts/build_config_schema.py` to regenerate the schema"
    )


@pytest.mark.parametrize(
    "name", [name for name, option in SCHEMA["properties"].items() if "default" in option]
)
def test_schema_defaults_are_accepted_by_config(name: str) -> None:
    default = json.loads(json.dumps(SCHEMA["properties"][name]["default"]))
    Config(**{name: default})


@pytest.mark.parametrize("value", SCHEMA["properties"]["multi_line_output"]["enum"])
def test_schema_wrap_modes_are_accepted_in_pyproject(value: object, tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(f"[tool.isort]\nmulti_line_output = {value!r}\n")
    Config(settings_path=tmp_path)


@pytest.mark.parametrize("value", SCHEMA["properties"]["py_version"]["enum"])
def test_schema_python_versions_are_accepted_in_pyproject(value: object, tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(f"[tool.isort]\npy_version = {value!r}\n")
    Config(settings_path=tmp_path)
