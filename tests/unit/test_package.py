import importlib

import pytest

PACKAGES = [
    "core",
    "db",
    "ingestion",
    "ingestion.parsers",
    "retrieval",
    "qa",
    "changes",
    "market",
    "news",
    "ml",
    "ml.risk_classifier",
    "ml.anomaly",
    "alerts",
    "llm",
    "api",
    "workers",
    "mcp_server",
    "ui",
]


@pytest.mark.parametrize("name", PACKAGES)
def test_package_imports(name: str) -> None:
    assert importlib.import_module(f"marketlens.{name}")
