"""Severinium — a stdlib-only visual test harness for Severin apps.

Published as severinium.zip on the Severin release; see README.md.
Launch the app headlessly, drive it over WebDriver, assert on the live
DOM, and capture screenshots that verify themselves (no human eyes needed).
"""

__version__ = "0.2.0"

from .harness import Harness
from .runner import run_plan
from . import fetch, pngstat, wd
from . import session

__all__ = ["Harness", "run_plan", "fetch", "pngstat", "wd", "session", "__version__"]
