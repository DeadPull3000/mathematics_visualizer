"""
Request Size Limits
===================
Single source of truth for the field constraints on every request model.
Each value is sized so that the algorithm behind it finishes in a few seconds
on commodity hardware.

Limits that belong to an algorithm are mathcore's own budgets, imported here
so the API and the library cannot disagree. mathcore.limits holds the
measured cost of each algorithm.
"""

from mathcore.gnn.playground import MAX_NODES as _GNN_MAX_NODES
from mathcore.knot.torus import MAX_PQ as _KNOT_MAX_PQ
from mathcore.manifold.surfaces import MAX_RESOLUTION as _MANIFOLD_MAX_RESOLUTION
from mathcore.oracle.laws import MAX_ROWS as _ORACLE_MAX_ROWS
from mathcore.tda.persistence import MAX_POINTS as _TDA_MAX_POINTS
from mathcore.variety.implicit import MAX_RESOLUTION as _ALGEBRAIC_MAX_RESOLUTION

# Raw graph input: edge lists and node-link JSON (graphs are further capped by mathcore.graph.parsing).
MAX_GRAPH_INPUT_CHARS = 500_000
# Symbolic formulas: algebraic varieties, parametric surfaces, tropical curves (see mathcore.expressions).
MAX_FORMULA_CHARS = 500
# Boolean circuit formulas (see mathcore.circuit.boolean).
MAX_CIRCUIT_CHARS = 2_000
# Short identifiers and labels.
MAX_SHORT_TEXT = 200

# Algebraic varieties: the voxel grid is resolution^3 samples.
ALGEBRAIC_MIN_RESOLUTION = 8
ALGEBRAIC_MAX_RESOLUTION = _ALGEBRAIC_MAX_RESOLUTION
ALGEBRAIC_MAX_BOUNDS = 100.0

# Parametric manifolds: the dense cotangent Laplacian is (resolution^2)^2 and is fully diagonalised.
MANIFOLD_MIN_RESOLUTION = 4
MANIFOLD_MAX_RESOLUTION = _MANIFOLD_MAX_RESOLUTION
MANIFOLD_MAX_DELETED_NODES = MANIFOLD_MAX_RESOLUTION**2
PARAMETER_ABS_MAX = 1e6

# Torus knots T(p, q).
KNOT_MAX_PQ = _KNOT_MAX_PQ

# Persistent homology: Vietoris-Rips cost grows rapidly with the number of points.
TDA_MIN_POINTS = 3
TDA_MAX_POINTS = _TDA_MAX_POINTS
TDA_MAX_NOISE = 10.0

# Batch ensembles and the conjecture oracle.
BATCH_MIN_SAMPLES = 1
BATCH_MAX_SAMPLES = 500
ORACLE_MAX_ROWS = _ORACLE_MAX_ROWS

# GNN playground: dense N x N adjacency tensors.
GNN_MAX_NODES = _GNN_MAX_NODES
GNN_MAX_EDGES = 5_000

# Narrator: the invariants payload is echoed into templated text.
NARRATOR_MAX_KEYS = 200
