"""Shared pytest configuration: make ``src`` importable and run pygame headless."""

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pygame  # noqa: E402 - after the SDL environment variables
import pytest  # noqa: E402


@pytest.fixture(autouse=True, scope="session")
def _pygame() -> None:
    """Initialise pygame once, so every test file also runs on its own."""
    pygame.init()
