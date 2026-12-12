"""Visual Mathematical Discovery Engine: backend package."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("math-discovery-engine")
except PackageNotFoundError:  # a source tree that was never installed
    __version__ = "0+unknown"
