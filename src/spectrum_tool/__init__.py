"""Spectrum Tool: обработка и исследование спектральных файлов."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("spectrum-tool")
except PackageNotFoundError:
    __version__ = "0.1.0"

__all__ = ["__version__"]
