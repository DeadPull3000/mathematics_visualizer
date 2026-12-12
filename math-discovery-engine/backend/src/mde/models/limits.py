"""
Request Size Limits
===================
Single source of truth for the field constraints on every request model.
Each value is sized so that the algorithm behind it finishes in a few seconds
on commodity hardware; the measurements behind them are recorded in
docs/AUDIT-AND-ARCHITECTURE.md (section 1.3).
"""

# Raw graph input: edge lists and node-link JSON (graphs are further capped by parsers.MAX_NODES/MAX_EDGES).
MAX_GRAPH_INPUT_CHARS = 500_000
# Symbolic formulas: algebraic varieties, parametric surfaces, tropical curves (see expressions.py).
MAX_FORMULA_CHARS = 500
# Boolean circuit formulas (see complexity.py).
MAX_CIRCUIT_CHARS = 2_000
# Short identifiers and labels.
MAX_SHORT_TEXT = 200

# Algebraic varieties: the voxel grid is resolution^3 samples.
ALGEBRAIC_MIN_RESOLUTION = 8
ALGEBRAIC_MAX_RESOLUTION = 64
ALGEBRAIC_MAX_BOUNDS = 100.0

# Parametric manifolds: the dense cotangent Laplacian is (resolution^2)^2 and is fully diagonalised.
MANIFOLD_MIN_RESOLUTION = 4
MANIFOLD_MAX_RESOLUTION = 32
MANIFOLD_MAX_DELETED_NODES = MANIFOLD_MAX_RESOLUTION**2
PARAMETER_ABS_MAX = 1e6

# Torus knots T(p, q).
KNOT_MAX_PQ = 30

# Persistent homology: Vietoris-Rips cost grows rapidly with the number of points.
TDA_MIN_POINTS = 3
TDA_MAX_POINTS = 600
TDA_MAX_NOISE = 10.0

# Batch ensembles and the conjecture oracle.
BATCH_MIN_SAMPLES = 1
BATCH_MAX_SAMPLES = 500
ORACLE_MAX_ROWS = 5_000

# GNN playground: dense N x N adjacency tensors.
GNN_MAX_NODES = 500
GNN_MAX_EDGES = 5_000

# Narrator: the invariants payload is echoed into templated text.
NARRATOR_MAX_KEYS = 200
