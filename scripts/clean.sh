#!/usr/bin/env bash
set -euxo pipefail

uv run isort --profile hug src/ tests/ scripts/ example_*/
uv run ruff format
