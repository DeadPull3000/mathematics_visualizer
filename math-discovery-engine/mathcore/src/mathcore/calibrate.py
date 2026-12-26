"""
Calibrate the cost models
=========================
Times every modelled algorithm at increasing input sizes on this machine and
fits t(n) = c * n^k by least squares in log-log space::

    python -m mathcore.calibrate            # full calibration, a few minutes
    python -m mathcore.calibrate --quick    # small sizes only, a smoke test

It prints a table, then the measurements to paste into the models in
:mod:`mathcore.limits`. The constants depend on the hardware; the exponents
should not.

BLAS runs with one thread unless ``--blas-threads`` says otherwise: that is how
the API runs it (see :mod:`mathcore.threads`), and the default pools can make
the dense linear algebra a hundred times slower on many-core machines.
"""

from __future__ import annotations

import argparse
import math
import os
import platform
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import networkx as nx

from mathcore.limits import fit_power_law

Builder = Callable[[int], Callable[[], object]]


@dataclass(frozen=True)
class Benchmark:
    key: str
    sizes: tuple[int, ...]
    quick_sizes: tuple[int, ...]
    build: Builder
    """Given a size n, prepare the input (untimed) and return a zero-argument call to time."""


def _regular(d: int, n: int) -> nx.Graph:
    return nx.random_regular_graph(d, n, seed=0)


def _spectral(n: int) -> Callable[[], object]:
    from mathcore.graph.spectral import compute_spectral_topology

    G = _regular(4, n)
    return lambda: compute_spectral_topology(G)


def _homology(s: int) -> Callable[[], object]:
    from mathcore.graph.homology import compute_simplicial_homology

    # Complete graphs are the densest complexes per vertex: K_n has C(n,3) + C(n,4) triangles and tetrahedra.
    n = next(k for k in range(4, 200) if math.comb(k, 3) + math.comb(k, 4) >= s)
    G = nx.complete_graph(n)
    return lambda: compute_simplicial_homology(G)


def _families(n: int) -> Callable[[], object]:
    from mathcore.graph.families import classify_graph

    G = _regular(4, n)
    return lambda: classify_graph(G)


def _isomorphism(n: int) -> Callable[[], object]:
    from mathcore.graph.isomorphism import exact_isomorphism

    # Two different 3-regular graphs: 1-WL cannot tell them apart, so VF2++ must search.
    G1, G2 = nx.random_regular_graph(3, n, seed=1), nx.random_regular_graph(3, n, seed=2)
    return lambda: exact_isomorphism(G1, G2, True)


def _polynomials(n: int) -> Callable[[], object]:
    from mathcore.graph.polynomials import MAX_CHROMATIC_BLOCK, graph_polynomials

    # Disjoint 4-regular blocks of the largest size the chromatic programme accepts, so both the
    # characteristic polynomials (whole graph) and the chromatic programme (each block) do their most work.
    blocks = [nx.random_regular_graph(4, MAX_CHROMATIC_BLOCK, seed=i) for i in range(n // MAX_CHROMATIC_BLOCK)]
    G = nx.disjoint_union_all(blocks)
    return lambda: graph_polynomials(G)


def _ihara(n: int) -> Callable[[], object]:
    from mathcore.frontiers.ihara import compute_ihara_zeta

    G = _regular(3, n)
    return lambda: compute_ihara_zeta(G)


def _ricci(m: int) -> Callable[[], object]:
    from mathcore.frontiers.ricci import compute_ollivier_ricci

    G = _regular(4, m // 2)  # a 4-regular graph on n vertices has 2n edges
    return lambda: compute_ollivier_ricci(G)


def _tropical(k: int) -> Callable[[], object]:
    from mathcore.frontiers.tropical import analyze_tropical_curve

    # k = a * b monomials written as a product, which stays inside the parser's syntax budget
    # (written out term by term, about 20 monomials exhaust it).
    a = math.isqrt(k)
    b = k // a
    if a * b != k:
        raise ValueError(f"The tropical benchmark needs k = a * b with a = floor(sqrt(k)); got {k}.")
    xs = " + ".join(f"{i + 1}*x**{i}" for i in range(a))
    ys = " + ".join(f"{2 * j + 1}*y**{j}" for j in range(b))
    formula = f"({xs}) * ({ys})"
    return lambda: analyze_tropical_curve(formula)


def _torus_knot(points: int) -> Callable[[], object]:
    from mathcore.knot.torus import generate_torus_knot

    return lambda: generate_torus_knot(3, 2, num_points=points)


def _surface(vertices: int) -> Callable[[], object]:
    from mathcore.manifold.surfaces import generate_manifold

    res = round(math.sqrt(vertices))
    return lambda: generate_manifold("torus", res=res)


def _variety(voxels: int) -> Callable[[], object]:
    from mathcore.variety.implicit import generate_algebraic_variety

    res = round(voxels ** (1 / 3))
    return lambda: generate_algebraic_variety("x^2 + y^2 + z^2 - 4", res=res)


def _persistence(points: int) -> Callable[[], object]:
    from mathcore.tda.persistence import process_tda

    return lambda: process_tda("noisy_circle", points, 0.1, seed=0)


def _gnn(n: int) -> Callable[[], object]:
    from mathcore.gnn.playground import compute_gnn_comparison

    G = _regular(4, n)
    return lambda: compute_gnn_comparison(G, "GAT")


def _oracle(samples: int) -> Callable[[], object]:
    from mathcore.graph.sampling import generate_batch_data
    from mathcore.oracle.laws import discover_all_laws

    batch = generate_batch_data(samples, seed=0).unwrap()
    discover_all_laws(batch)  # the first call also tabulates the 1,252 small graphs, once per process
    return lambda: discover_all_laws(batch)


BENCHMARKS: tuple[Benchmark, ...] = (
    Benchmark("graph.spectral", (100, 200, 400, 700, 1000), (20, 40), _spectral),
    Benchmark("graph.homology", (120, 330, 715, 1365, 2380), (20, 56), _homology),
    Benchmark("graph.families", (100, 250, 500, 750, 1000), (20, 40), _families),
    Benchmark("graph.isomorphism", (30, 60, 90, 120, 150), (10, 20), _isomorphism),
    Benchmark("graph.polynomials", (15, 30, 45, 60), (15, 30), _polynomials),
    Benchmark("frontiers.ihara", (20, 50, 100, 150, 200), (10, 20), _ihara),
    Benchmark("frontiers.ricci", (100, 250, 500, 750, 1000), (20, 40), _ricci),
    Benchmark("frontiers.tropical", (4, 9, 16, 25, 36), (4, 9), _tropical),
    Benchmark("knot.torus", (200, 300, 450, 600, 720), (50, 100), _torus_knot),
    Benchmark("manifold.surface", (64, 144, 256, 576, 1024), (16, 36), _surface),
    Benchmark("variety.isosurface", (4096, 13824, 32768, 110592, 262144), (512, 1000), _variety),
    Benchmark("tda.persistence", (100, 200, 300, 450, 600), (20, 40), _persistence),
    Benchmark("gnn.playground", (50, 100, 200, 350, 500), (10, 20), _gnn),
    Benchmark("oracle.laws", (100, 500, 1000, 2500, 5000), (20, 40), _oracle),
)


def measure(call: Callable[[], object], repeats: int = 3) -> float:
    """Best wall-clock time of ``repeats`` calls; one call when the first takes over half a second."""
    best = math.inf
    for i in range(repeats):
        start = time.perf_counter()
        call()
        best = min(best, time.perf_counter() - start)
        if i == 0 and best > 0.5:
            break
    return best


def reference_machine(blas_threads: int | None = None) -> str:
    """A description of this machine's hardware and software, without anything identifying."""
    import numpy

    cpu = platform.processor() or platform.machine()
    threads = "" if blas_threads is None else f", {blas_threads} BLAS thread{'s' if blas_threads > 1 else ''}"
    return (
        f"{cpu}, {os.cpu_count()} logical CPUs, {platform.system()} {platform.release()}, "
        f"Python {platform.python_version()}, NumPy {numpy.__version__}{threads}"
    )


def calibrate(
    benchmarks: Sequence[Benchmark] = BENCHMARKS,
    quick: bool = False,
    progress: Callable[[str, dict], None] | None = None,
) -> dict[str, dict]:
    """
    Measure every benchmark and fit its model. Returns key -> {sizes, seconds,
    coefficient, exponent}; ``progress(key, fit)`` is called as each one finishes.
    """
    fitted = {}
    for bench in benchmarks:
        sizes = bench.quick_sizes if quick else bench.sizes
        seconds = [measure(bench.build(n)) for n in sizes]
        c, k = fit_power_law(sizes, seconds)
        fitted[bench.key] = {"sizes": list(sizes), "seconds": seconds, "coefficient": c, "exponent": k}
        if progress is not None:
            progress(bench.key, fitted[bench.key])
    return fitted


def _print_fit(key: str, r: dict) -> None:
    timings = ", ".join(f"{n}: {t * 1000:.1f} ms" for n, t in zip(r["sizes"], r["seconds"], strict=True))
    print(f"{key:22s} k = {r['exponent']:.2f}  c = {r['coefficient']:.3e}   [{timings}]", flush=True)


def main(argv: Sequence[str] | None = None) -> None:
    from mathcore.threads import limit_threads

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--quick", action="store_true", help="small sizes only: checks the harness, not the hardware")
    parser.add_argument("--blas-threads", type=int, default=1, help="BLAS and OpenMP threads (default 1, as the API)")
    parser.add_argument("--only", nargs="+", metavar="KEY", help="calibrate these models only, e.g. graph.spectral")
    args = parser.parse_args(argv)
    benchmarks = BENCHMARKS
    if args.only:
        unknown = sorted(set(args.only) - {b.key for b in BENCHMARKS})
        if unknown:
            parser.error(f"unknown model(s): {', '.join(unknown)}")
        benchmarks = tuple(b for b in BENCHMARKS if b.key in args.only)
    limit_threads(args.blas_threads)
    print(f"# {reference_machine(args.blas_threads)}", flush=True)
    results = calibrate(benchmarks, quick=args.quick, progress=_print_fit)
    print("\n# Measurements for mathcore.limits")
    for key, r in results.items():
        timings = ", ".join(f"{n}: {t * 1000:.1f} ms" for n, t in zip(r["sizes"], r["seconds"], strict=True))
        print(f'{key}: "{timings}"')


if __name__ == "__main__":
    main()
