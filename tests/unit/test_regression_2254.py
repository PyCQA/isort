"""Regression test for formatting imports inside Jupyter notebooks."""

import json

from isort import api


def test_sort_code_string_formats_imports_in_jupyter_notebook() -> None:
    notebook = {
        "cells": [
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": ["import b\n", "import a"],
            }
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }

    sorted_notebook = api.sort_code_string(json.dumps(notebook), extension="ipynb")
    result = json.loads(sorted_notebook)

    source = result["cells"][0]["source"]
    if isinstance(source, list):
        source = "".join(source)
    assert source.splitlines() == ["import a", "import b"]
