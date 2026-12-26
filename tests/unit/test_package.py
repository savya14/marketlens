import importlib

import pytest

PACKAGES = [
    "core",
    "db",
    "ingestion",
    "ingestion.parsers",
    "api",
    "workers",
]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    assert importlib.import_module(f"marketlens.{name}")
