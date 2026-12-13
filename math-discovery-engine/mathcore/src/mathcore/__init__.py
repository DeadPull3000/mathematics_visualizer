"""
mathcore
========
The mathematics behind the Visual Mathematical Discovery Engine, as a library.

It has no web framework, no I/O and no global state, so it can be used and
tested on its own, for example from a notebook::

    from mathcore.graph.parsing import parse_formula
    from mathcore.graph.homology import compute_simplicial_homology

    result = compute_simplicial_homology(parse_formula("C_6"))
    result.value["betti_numbers"]      # [1, 1, 0]
    result.provenance.exactness        # Exactness.NUMERIC (floating-point ranks)

Every computation returns a :class:`mathcore.provenance.Result`, which says
how the value was obtained, whether it is exact, and what it cost.
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("mathcore")
except PackageNotFoundError:  # running from a source tree that was never installed
    __version__ = "0+unknown"
