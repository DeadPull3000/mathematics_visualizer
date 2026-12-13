"""
GNN Architecture Playground
===========================
Untrained GCN (Kipf & Welling), GAT (Velickovic et al.) and GraphSAGE
(Hamilton et al.) forward passes, for *inspecting* how each architecture
mixes information. Reports first-layer attention (GAT), a 2-D PCA projection
of hidden states, and input-gradient saliency.

Honesty notes (each was a defect in the previous version):

* Weights are **untrained**, initialised from a fixed seed. Identical inputs
  give identical outputs, so results are reproducible and safe to cache.
* Input features are structural (degree, clustering, bias), not constant ones.
  With constant features every node had the same hidden state, so GAT
  attention was exactly uniform (1/degree) and all embeddings coincided.
* The output layer has no ReLU. A final ReLU zeroed every gradient whenever
  the random output weights were negative, so 25-75% of calls returned
  all-zero "saliency" that the UI displayed as a real result. If gradients
  still vanish, the response says so (saliency_status = "unavailable").

The topology pipeline does **not** use this module: its saliency is the
closed-form structural quantity in mathcore.graph.saliency.
"""

from __future__ import annotations

from typing import Any

import networkx as nx
import numpy as np
import scipy.linalg as la
import torch
import torch.nn as nn
import torch.nn.functional as F

from mathcore.provenance import Exactness, Provenance, Result, libraries, skipped, timed

SEED = 0
HIDDEN_DIM = 16
# Budget: the layers use dense n x n adjacency tensors.
MAX_NODES = 500
FEATURE_NAMES = ("normalised degree", "local clustering", "bias")
UNTRAINED_NOTE = (
    "Untrained network with fixed-seed weights: this shows how the architecture mixes structural "
    "features (degree, clustering), not anything learned from data."
)


def _xavier(shape: tuple[int, ...], generator: torch.Generator) -> nn.Parameter:
    tensor = torch.empty(shape)
    nn.init.xavier_uniform_(tensor, generator=generator)
    return nn.Parameter(tensor)


class GCNLayer(nn.Module):
    def __init__(self, in_features: int, out_features: int, generator: torch.Generator, activate: bool = True):
        super().__init__()
        self.W = _xavier((in_features, out_features), generator)
        self.activate = activate

    def forward(self, A_norm: torch.Tensor, X: torch.Tensor) -> torch.Tensor:
        out = A_norm @ X @ self.W
        return F.relu(out) if self.activate else out


class GATLayer(nn.Module):
    def __init__(self, in_features: int, out_features: int, generator: torch.Generator, activate: bool = True):
        super().__init__()
        self.W = _xavier((in_features, out_features), generator)
        self.a_src = _xavier((out_features, 1), generator)
        self.a_dst = _xavier((out_features, 1), generator)
        self.activate = activate

    def forward(self, adj_mask: torch.Tensor, X: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        h = X @ self.W
        scores = F.leaky_relu(h @ self.a_src + (h @ self.a_dst).T, 0.2)
        scores = torch.where(adj_mask > 0, scores, torch.full_like(scores, -1e9))
        alpha = F.softmax(scores, dim=1)
        out = alpha @ h
        return (F.relu(out) if self.activate else out), alpha


class SAGELayer(nn.Module):
    def __init__(self, in_features: int, out_features: int, generator: torch.Generator, activate: bool = True):
        super().__init__()
        self.W = _xavier((2 * in_features, out_features), generator)
        self.activate = activate

    def forward(self, A_mean: torch.Tensor, X: torch.Tensor) -> torch.Tensor:
        out = torch.cat([X, A_mean @ X], dim=1) @ self.W
        return F.relu(out) if self.activate else out


def _structural_features(G: nx.Graph, nodes: list) -> np.ndarray:
    degrees = np.array([G.degree(v) for v in nodes], dtype=np.float32)
    max_degree = degrees.max() if degrees.size and degrees.max() > 0 else 1.0
    clustering = nx.clustering(G)
    return np.column_stack([
        degrees / max_degree,
        np.array([clustering[v] for v in nodes], dtype=np.float32),
        np.ones(len(nodes), dtype=np.float32),
    ]).astype(np.float32)


def _project_embeddings_2d(H: np.ndarray, nodes: list) -> dict[Any, list[float]]:
    """Project hidden states onto their first two principal components, scaled to [-1, 1]."""
    n = H.shape[0]
    if n == 0:
        return {}
    if n <= 2:
        return {node: [float(i), 0.0] for i, node in enumerate(nodes)}
    centred = H - H.mean(axis=0, keepdims=True)
    U, s, _ = la.svd(centred, full_matrices=False)
    coords = U[:, :2] * s[:2] if len(s) >= 2 else np.pad(U[:, :1] * s[:1], ((0, 0), (0, 1)))
    scale = np.max(np.abs(coords))
    if scale > 1e-8:
        coords = coords / scale
    return {node: [round(float(coords[i, 0]), 4), round(float(coords[i, 1]), 4)] for i, node in enumerate(nodes)}


@timed
def compute_gnn_comparison(G: nx.Graph, model_type: str = "GCN") -> Result[dict[str, Any]]:
    """
    Run one untrained, fixed-seed forward/backward pass of the chosen
    architecture (GCN, GAT or GraphSAGE): first-layer attention (GAT), a 2-D PCA
    projection of the hidden states, and input-gradient saliency.
    """
    provenance = Provenance(
        f"Untrained two-layer {model_type} with Xavier-uniform weights from torch seed {SEED}; structural input "
        "features (normalised degree, clustering, bias); saliency = L1 norm of the input gradient of the summed "
        "output, min-max scaled; 2-D embeddings by PCA of the hidden layer (scipy.linalg.svd)",
        # A deterministic computation, but of an untrained model: it illustrates the architecture,
        # it does not measure the graph.
        Exactness.HEURISTIC,
        f"O(n^2 h) for n vertices and hidden width h = {HIDDEN_DIM}",
        libraries=libraries("torch", "numpy", "scipy", "networkx"),
    )
    if G.number_of_nodes() > MAX_NODES:
        return skipped(
            provenance,
            f"The GNN playground is limited to {MAX_NODES} vertices (this graph has {G.number_of_nodes()}).",
        )
    if G.number_of_nodes() == 0:
        return Result({
            "model_type": model_type,
            "saliency_scores": {},
            "attention_weights": [],
            "embeddings_2d": {},
            "saliency_status": "unavailable",
            "note": "The graph has no vertices.",
        }, provenance, note="The graph has no vertices.")

    nodes = list(G.nodes())
    index = {node: i for i, node in enumerate(nodes)}
    n = len(nodes)
    generator = torch.Generator().manual_seed(SEED)

    A = nx.adjacency_matrix(G, nodelist=nodes).toarray().astype(np.float32)
    A_loop = A + np.eye(n, dtype=np.float32)
    A_mean = A_loop / A_loop.sum(axis=1, keepdims=True)

    A_mean_t = torch.tensor(A_mean)
    mask_t = torch.tensor(A_loop)
    X = torch.tensor(_structural_features(G, nodes), requires_grad=True)
    d_in = X.shape[1]

    attention: list[dict[str, Any]] = []
    kind = model_type.upper()
    layer1: nn.Module
    layer2: nn.Module
    if "GAT" in kind:
        layer1 = GATLayer(d_in, HIDDEN_DIM, generator)
        layer2 = GATLayer(HIDDEN_DIM, 1, generator, activate=False)
        h1, alpha = layer1(mask_t, X)
        out, _ = layer2(mask_t, h1)
        alpha_np = alpha.detach().numpy()
        for u, v in G.edges():
            iu, iv = index[u], index[v]
            attention.append({"source": u, "target": v, "weight": round(float(alpha_np[iu, iv]), 4)})
            attention.append({"source": v, "target": u, "weight": round(float(alpha_np[iv, iu]), 4)})
        arch_name = "Graph Attention Network (GAT)"
    elif "SAGE" in kind:
        layer1 = SAGELayer(d_in, HIDDEN_DIM, generator)
        layer2 = SAGELayer(HIDDEN_DIM, 1, generator, activate=False)
        h1 = layer1(A_mean_t, X)
        out = layer2(A_mean_t, h1)
        arch_name = "GraphSAGE (Mean Pooling)"
    else:
        layer1 = GCNLayer(d_in, HIDDEN_DIM, generator)
        layer2 = GCNLayer(HIDDEN_DIM, 1, generator, activate=False)
        h1 = layer1(A_mean_t, X)
        out = layer2(A_mean_t, h1)
        arch_name = "Graph Convolutional Network (GCN)"

    out.sum().backward()
    if X.grad is None:
        raise RuntimeError("Autograd produced no input gradient.")
    grads = X.grad.abs().sum(dim=1).numpy()  # per-node L1 norm over input features

    note = UNTRAINED_NOTE
    if float(grads.max()) <= 1e-10:
        saliency: dict[Any, float] = {}
        status = "unavailable"
        note += " Saliency is unavailable: every input gradient vanished for this graph."
    else:
        lo, hi = float(grads.min()), float(grads.max())
        if hi - lo <= 1e-10 * hi:
            saliency = {node: 0.0 for node in nodes}
            status = "uniform"
            note += " Saliency is uniform: all vertices are structurally equivalent to this model."
        else:
            saliency = {node: round(float((g - lo) / (hi - lo)), 4) for node, g in zip(nodes, grads, strict=True)}
            status = "computed"

    return Result({
        "model_type": arch_name,
        "saliency_scores": saliency,
        "attention_weights": attention,
        "embeddings_2d": _project_embeddings_2d(h1.detach().numpy(), nodes),
        "saliency_status": status,
        "note": note,
    }, provenance, note=note)
