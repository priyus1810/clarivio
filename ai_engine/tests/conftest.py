"""Pytest configuration ensuring project root imports and markers always resolve."""

from pathlib import Path
import sys

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)


def pytest_configure(config) -> None:
    """Register custom markers even when pytest runs without -c ai_engine/pytest.ini."""
    config.addinivalue_line(
        "markers",
        "live: tests that call the local Ollama server and qwen3.5:4b model",
    )

