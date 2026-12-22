"""Omnissiah Sanctum Launcher - Python backend package.

The package is intentionally import-light: only the standard library is
required to import :mod:`app`, while individual modules pull in optional
third-party dependencies (psutil, edge-tts, Pillow, pywebview, ...) lazily
where practical.
"""

from .paths import APP_TITLE, APP_VERSION

__all__ = ["APP_TITLE", "APP_VERSION"]
__version__ = APP_VERSION
