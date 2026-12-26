/**
 * frontend/lib/api.ts
 * -------------------------------------------------------------------------
 * Typed API client for the Visual Mathematical Discovery Engine.
 *
 * Request types are generated from the backend's OpenAPI schema
 * (lib/generated/api.ts); response types are written by hand and checked
 * against the generated ones in lib/api-drift.ts.
 *
 *   - All responses are read as raw text FIRST (never blindly .json()).
 *   - Empty bodies and non-JSON payloads are caught and reported cleanly.
 *   - TopologyMetadata / updated MathResponse schemas added.
 *   - All parsing is delegated entirely to the backend.
 */

// --- Configuration -----------------------------------------------------------

import type { components } from "@/lib/generated/api";
import { workspaceKey } from "@/lib/workspace";

/** Schemas generated from the backend's OpenAPI document (npm run generate:api). */
export type Schemas = components["schemas"];

/** How a result was computed, and how far it can be trusted. */
export type Provenance = Schemas["ProvenanceInfo"];

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

// --- Shared types (mirrors backend models.py) --------------------------------

/** The three parsing strategies accepted by the backend. */
export type InputType = "edge_list" | "formula" | "json";

/** Request body for POST /api/v1/domains/graph */
export type MathRequest = Schemas["MathRequest"];

/** Topological invariants of the parsed graph (mirrors GraphMetadata). */
export interface GraphMetadata {
  /** |V|: cardinality of the vertex set. */
  num_nodes: number;
  /** |E|: cardinality of the edge set. */
  num_edges: number;
  /**
   * Graph density: 2|E| / (|V|(|V|-1)).
   * 0 = empty graph, 1 = complete graph.
   */
  density: number;
  /** True if all vertices are reachable from each other. */
  is_connected: boolean;
  /** beta_0: the 0th Betti number = number of connected components. */
  num_connected_components: number;
  /**
   * True if the graph is planar (Boyer-Myrvold test).
   * null if the planarity test was skipped for large graphs (|E| > 1000).
   */
  is_planar: boolean | null;
}

/** Spectral topology features (mirrors TopologyMetadata). */
export interface TopologyMetadata {
  /** Sorted eigenvalues of the combinatorial Laplacian. */
  laplacian_eigenvalues: number[];
  /**
   * Fiedler vector: mapping from node ID (string key) to its float value.
   * Identifies the optimal spectral bi-partition of the graph.
   */
  fiedler_vector: Record<string, number>;
  /**
   * Second-smallest Laplacian eigenvalue — the algebraic connectivity.
   * λ₂ = 0 iff the graph is disconnected.
   */
  algebraic_connectivity: number;
  /**
   * Betti numbers of the Simplicial Clique Complex lifted from the 1-skeleton.
   * [β₀, β₁, β₂]
   *   β₀ — connected components (same as metadata.num_connected_components)
   *   β₁ — independent 1D cycles / tunnels
   *   β₂ — enclosed 2D voids / bubbles
   */
  betti_numbers: number[] | null;
  /** Invariant factors of the torsion of H₀, H₁, H₂: [[], [2], []] means H₁ has a ℤ/2 summand. Null if not computed. */
  torsion?: (number | string)[][] | null;
  /** "skipped" (complex too large) or "failed" means betti_numbers is null — never a guessed value. */
  homology_status?: "computed" | "skipped" | "failed";
  homology_note?: string;
  /**
   * Gradient saliency scores from the PyTorch GCN engine.
   * Maps node ID (string key) to a normalized float between 0.0 and 1.0.
   * Higher values indicate structurally anomalous / salient nodes.
   */
  saliency_scores?: Record<string, number>;
  /** Exact definition of saliency_scores (two-step random-walk in-flow). */
  saliency_method?: string;
  saliency_note?: string;
  normalized_eigenvalues?: number[];
  spectral_gap?: number;
  cheeger_bounds?: { lower: number; upper: number };
  heat_kernel_signatures?: Record<string, Record<string, number>>;
  h1_generators?: (number | string)[][];
  triangles?: (number | string)[][];
  graph_family?: {
    family_name?: string;
    is_tree?: boolean;
    is_forest?: boolean;
    is_bipartite?: boolean;
    is_eulerian?: boolean;
    is_regular?: boolean;
    regular_degree?: number | null;
    is_chordal?: boolean | null;
    girth?: number | null;
    diameter?: number | null;
    radius?: number | null;
    clustering_coefficient?: number;
    transitivity?: number;
  };
  ihara_zeta?: IharaResponse;
  ricci_curvature?: RicciResponse;
}

/** Response from POST /api/v1/domains/graph */
export interface MathResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** Sorted list of node identifiers (number | string). */
  nodes: (number | string)[];
  /** Edge list as [source, target] pairs. */
  edges: (number | string)[][];
  /** Computed topological invariants. */
  metadata: GraphMetadata;
  /** Spectral graph theory metrics (Laplacian). */
  topology: TopologyMetadata;
  /** Cache status ("HIT" | "MISS") injected by Phase 4 middleware. */
  _cacheStatus?: string;
  /** Execution latency in milliseconds. */
  _latencyMs?: number;
}

/** Response from GET /health */
export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  libraries: Record<string, string>;
}

// --- Knot Theory types -------------------------------------------------------

/** Request body for POST /api/v1/domains/knot */
export type KnotRequest = Schemas["KnotRequest"];

/** A single node with fixed 3D world-space coordinates. */
export interface KnotNode {
  id: number;
  /** Fixed x coordinate (physics-locked in the 3D engine). */
  fx: number;
  /** Fixed y coordinate. */
  fy: number;
  /** Fixed z coordinate. */
  fz: number;
}

/** Topological invariants of a (p, q)-torus knot. */
export interface KnotInvariants {
  crossing_number: number;
  p: number;
  q: number;
  type: string;
  /** Discrete Gauss Linking Integral — chiral self-entanglement. */
  writhe?: number;
}

/** Response from POST /api/v1/domains/knot */
export interface KnotResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  nodes: KnotNode[];
  edges: [number, number][];
  invariants: KnotInvariants;
  /** Local entanglement saliency from the Gauss Linking Integral — node ID → [0, 1]. */
  saliency_scores?: Record<string, number>;
  alexander_polynomial?: string;
  genus?: number;
  bridge_index?: number;
}

// --- Topology (Surfaces & Manifolds) types -----------------------------------

/** Request body for POST /api/v1/domains/surface */
export type ManifoldRequest = Schemas["ManifoldRequest"];

/** Topological invariants of the discretised manifold mesh. */
export interface ManifoldInvariants {
  vertices: number;
  edges: number;
  /** χ = V − E + F. Sphere = 2, Torus = 0. */
  euler_characteristic: number;
}

/** Response from POST /api/v1/domains/surface */
export interface ManifoldResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** Fixed-position nodes: id + fx/fy/fz world-space coordinates (scaled × 50). */
  nodes: KnotNode[];
  /** Edge list as [source, target] integer pairs. */
  edges: [number, number][];
  /**
   * Triangular face list — each entry is [node_i, node_j, node_k].
   * Derived by triangulating the parametric quad grid with two triangles per quad.
   */
  faces?: [number, number, number][];
  /** Euler characteristic and mesh counts. */
  invariants: ManifoldInvariants;
  /**
   * Laplacian eigenmode amplitudes — 2nd non-zero eigenvector of the
   * Cotangent Laplacian (encodes true 3D geometry, not just combinatorics).
   * Maps node ID (string key) to a signed float.
   */
  harmonics: Record<string, number>;
  gaussian_curvature?: Record<string, number>;
  mean_curvature?: Record<string, number>;
}

// --- Typed error class -------------------------------------------------------

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
    message?: string,
    /** Seconds the server asked us to wait (429 and 503 responses). */
    public readonly retryAfter?: number
  ) {
    super(message ?? detail);
    this.name = "ApiError";
  }

  /** The computation ran past the server's request time limit; it can be submitted as a job instead. */
  get isTimeLimit(): boolean {
    return this.status === 504;
  }

  /** The server is busy (503) or rate limiting this client (429): worth retrying after retryAfter seconds. */
  get isBusy(): boolean {
    return this.status === 503 || this.status === 429;
  }
}

/** Options every API call accepts. */
export interface CallOptions {
  /** Aborting it cancels the request (TanStack Query passes one per query). */
  signal?: AbortSignal;
  /** Give up after this many milliseconds (default DEFAULT_TIMEOUT_MS). */
  timeoutMs?: number;
}

/**
 * Longer than the backend's own request limit (15 s by default) plus a wait in its queue, so a slow
 * computation normally ends in the server's 504, which says what to do, rather than in this timeout.
 */
export const DEFAULT_TIMEOUT_MS = 60_000;

/** FastAPI's `detail`: a string, or for 422 a list of validation errors. */
export function formatDetail(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const lines = detail.map((item) => {
      if (item && typeof item === "object" && "msg" in item) {
        const { loc, msg } = item as { loc?: unknown[]; msg: string };
        const where = Array.isArray(loc) ? loc.filter((part) => part !== "body").join(".") : "";
        return where ? `${where}: ${msg}` : msg;
      }
      return String(item);
    });
    return lines.join("\n");
  }
  return null;
}

/** A message for the user from any thrown value. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof Error) return error.message;
  return String(error);
}

function parseRetryAfter(value: string | null): number | undefined {
  if (!value) return undefined;
  const seconds = Number(value);
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : undefined;
}

// --- Bulletproof JSON parser --------------------------------------------------

/**
 * Safely parse a response:
 *  1. Read as plain text so we never hit "Unexpected end of JSON input".
 *  2. Reject empty bodies explicitly.
 *  3. Wrap JSON.parse in try/catch and report the raw body prefix on failure.
 */
function safeParseJSON<T>(text: string, status: number): T {
  if (!text || text.trim() === "") {
    throw new ApiError(
      status,
      "The backend returned an empty response. It may have crashed — check the uvicorn terminal."
    );
  }

  try {
    return JSON.parse(text) as T;
  } catch {
    const preview = text.substring(0, 120).replace(/\n/g, " ");
    throw new ApiError(
      status,
      `Failed to parse JSON from backend. Response started with: "${preview}…"`
    );
  }
}

// --- Internal fetch helper ---------------------------------------------------

async function apiFetch<T>(path: string, init?: RequestInit, call?: CallOptions): Promise<T> {
  const url = `${API_BASE_URL}${path}`;
  const timeoutMs = call?.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const timeout = AbortSignal.timeout(timeoutMs);
  const signal = call?.signal ? AbortSignal.any([call.signal, timeout]) : timeout;

  // ── 1. Network-level failures (offline, wrong port, CORS preflight), cancellation, timeout ──
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      signal,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...init?.headers,
      },
    });
  } catch (networkError) {
    // The caller cancelled: let the AbortError through, so TanStack Query treats it as a cancellation.
    if (call?.signal?.aborted) throw networkError;
    if (timeout.aborted) {
      throw new ApiError(0, `The server did not answer within ${Math.round(timeoutMs / 1000)} s.`);
    }
    throw new ApiError(
      0,
      `Network error — is the FastAPI backend running on port 8000?\n\nDetail: ${String(networkError)}`
    );
  }

  // ── 2. Always read as text first — never trust .json() ───────────────────
  let text: string;
  try {
    text = await response.text();
  } catch (readError) {
    if (call?.signal?.aborted) throw readError;
    throw new ApiError(response.status, `Could not read response body: ${String(readError)}`);
  }

  // ── 3. Non-2xx: try to extract a detail message, fall back to raw text ───
  if (!response.ok) {
    let detail = `HTTP ${response.status} ${response.statusText}`;
    if (text && text.trim() !== "") {
      try {
        const body = JSON.parse(text) as { detail?: unknown };
        detail = formatDetail(body?.detail) ?? detail;
      } catch {
        // FastAPI sometimes returns HTML for unhandled 500s — show a safe slice
        detail = text.substring(0, 200).replace(/\s+/g, " ").trim();
      }
    }
    throw new ApiError(response.status, detail, undefined, parseRetryAfter(response.headers.get("Retry-After")));
  }

  if (response.status === 204) return undefined as T; // done, nothing to say

  // ── 4. Successful response — parse JSON safely ───────────────────────────
  const parsed = safeParseJSON<T>(text, response.status);
  if (typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)) {
    const cacheHeader = response.headers.get("X-Cache");
    const timeHeader = response.headers.get("X-Process-Time-Ms");
    if (cacheHeader) {
      (parsed as Record<string, unknown>)._cacheStatus = cacheHeader;
    }
    if (timeHeader) {
      (parsed as Record<string, unknown>)._latencyMs = parseFloat(timeHeader);
    }
  }
  return parsed;
}

// --- Public API functions ----------------------------------------------------

/**
 * Liveness probe — call before the first user interaction.
 */
export async function checkHealth(call?: CallOptions): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health", undefined, call);
}

/**
 * Send raw user input to the backend for parsing and invariant computation.
 *
 * The backend selects the appropriate parser based on `inputType` and returns
 * the parsed graph as a 1-skeleton together with topological metadata.
 *
 * @param inputType  "edge_list" | "formula" | "json"
 * @param rawData    The raw user text (unvalidated on the frontend)
 *
 * @example
 * // Edge list
 * const result = await processObject("edge_list", "0 1\n1 2\n2 3\n3 0");
 *
 * @example
 * // Formula
 * const result = await processObject("formula", "K_5");
 *
 * @example
 * // JSON file content
 * const result = await processObject("json", fileContentString);
 */
export async function processObject(
  inputType: InputType,
  rawData: string,
  call?: CallOptions
): Promise<MathResponse> {
  const body: MathRequest = {
    input_type: inputType,
    raw_data: rawData,
  };
  return apiFetch<MathResponse>("/api/v1/domains/graph", {
    method: "POST",
    body: JSON.stringify(body),
  }, call);
}

/**
 * Export the current graph state to a runnable Python script and trigger a
 * browser file-download of `discovery_graph.py`.
 *
 * The backend returns plain text (not JSON), so this function uses a raw
 * `fetch` call rather than the JSON-oriented `apiFetch` helper.
 *
 * @param request  A MathRequest describing the current graph (usually an
 *                 edge_list built from the live `currentEdges` state).
 *
 * @throws {ApiError}  On network failure or a non-2xx HTTP status.
 */
export async function exportToPython(request: MathRequest): Promise<void> {
  const url = `${API_BASE_URL}/api/v1/export-python`;

  let response: Response;
  try {
    response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/plain" },
      body: JSON.stringify(request),
    });
  } catch (networkError) {
    throw new ApiError(
      0,
      `Network error — is the FastAPI backend running on port 8000?\n\nDetail: ${String(networkError)}`
    );
  }

  let text: string;
  try {
    text = await response.text();
  } catch (readError) {
    throw new ApiError(response.status, `Could not read export response: ${String(readError)}`);
  }

  if (!response.ok) {
    // Try to extract a structured detail from FastAPI's JSON error body
    let detail = `HTTP ${response.status} ${response.statusText}`;
    if (text && text.trim() !== "") {
      try {
        const body = JSON.parse(text) as { detail?: string };
        detail = body?.detail ?? detail;
      } catch {
        detail = text.substring(0, 200).replace(/\s+/g, " ").trim();
      }
    }
    throw new ApiError(response.status, detail);
  }

  // The backend returns plain-text Python. If it ever wraps it in JSON,
  // gracefully extract the "script" field.
  let script = text;
  if (text.trimStart().startsWith("{")) {
    try {
      const parsed = JSON.parse(text) as { script?: string };
      if (parsed.script) script = parsed.script;
    } catch {
      // Not JSON — use raw text as-is
    }
  }

  // Trigger a browser download
  const blob = new Blob([script], { type: "text/x-python" });
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = "discovery_graph.py";
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(objectUrl);
}

/**
 * Send a knot formula to the backend and receive 3D geometry + invariants.
 *
 * @param request  A KnotRequest with a formula like "T_3_2".
 *
 * @example
 * const knot = await processKnot({ formula: "T_3_2" });
 */
export async function processKnot(request: KnotRequest, call?: CallOptions): Promise<KnotResponse> {
  return apiFetch<KnotResponse>("/api/v1/domains/knot", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

/**
 * Send a manifold shape request to the backend and receive a 3D mesh with
 * Laplacian harmonics (spectral geometry).
 *
 * @param request  ManifoldRequest — shape ("Sphere" | "Torus") + optional resolution.
 *
 * @example
 * const mesh = await processManifold({ shape: "Torus", resolution: 15 });
 */
export async function processManifold(request: ManifoldRequest, call?: CallOptions): Promise<ManifoldResponse> {
  return apiFetch<ManifoldResponse>("/api/v1/domains/surface", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

// ---------------------------------------------------------------------------
// Complexity Theory — Boolean Circuit
// ---------------------------------------------------------------------------

/** Request body for POST /api/v1/domains/circuit */
export type CircuitRequest = Schemas["CircuitRequest"];

/** Single gate/variable node in the circuit DAG. */
export interface CircuitNode {
  /** Unique string ID: the variable name for VAR nodes, "<TYPE>_<n>" (deterministic) for gates. */
  id: string;
  /** Gate type: "VAR", "AND", "OR", "NOT", or "XOR". */
  gate_type: "VAR" | "AND" | "OR" | "NOT" | "XOR";
}

/** Response from POST /api/v1/domains/circuit */
export interface CircuitResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** All gate and variable nodes in the DAG. */
  nodes: CircuitNode[];
  /** Directed edges [source, target] — data flows from inputs to output. */
  edges: [string, string][];
  /** Circuit complexity invariants. */
  invariants: {
    /** Longest path length = circuit depth = time complexity. */
    depth: number;
    /** Number of logic gates (AND, OR, NOT, XOR). */
    num_gates: number;
    /** Number of input variables (VAR nodes). */
    num_vars: number;
    /** Largest number of inputs to a single gate. */
    max_fan_in?: number;
    /** Unparenthesised chains of one operator form a single n-ary gate. */
    fan_in_model?: string;
    /** Operator precedence used by the parser: NOT > AND > XOR > OR. */
    precedence?: string;
  };
  /** Saliency map: 1.0 for nodes on the critical path, 0.2 otherwise. */
  saliency_scores: Record<string, number>;
}

/**
 * Send a boolean circuit formula to the backend and receive the DAG
 * representation with depth and critical path saliency.
 *
 * @param request  A CircuitRequest with a formula like "(x1 & x2) | ~x3".
 *
 * @example
 * const circuit = await processCircuit({ formula: "(x1 & x2) | (~x3 & x4)" });
 */
export async function processCircuit(request: CircuitRequest, call?: CallOptions): Promise<CircuitResponse> {
  return apiFetch<CircuitResponse>("/api/v1/domains/circuit", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

// ---------------------------------------------------------------------------
// Algebraic Geometry — Implicit Varieties
// ---------------------------------------------------------------------------

/** Request body for POST /api/v1/domains/variety */
export type AlgebraicRequest = Schemas["AlgebraicRequest"];

/** Response from POST /api/v1/domains/variety */
export interface AlgebraicResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** Isosurface vertices with 3D display coordinates. */
  nodes: { id: number; fx: number; fy: number; fz: number }[];
  /** Triangular faces as [v0, v1, v2] index triples. */
  faces: [number, number, number][];
  /** Wireframe edges extracted from faces as [src, tgt] pairs. */
  edges: [number, number][];
  /** High-level surface invariants. */
  invariants: {
    /** Total number of isosurface vertices. */
    num_vertices: number;
    /** Total number of triangular faces. */
    num_faces: number;
  };
  /**
   * Singularity scores — maps node ID → [0, 1].
   * Score approaches 1.0 where the spatial gradient ‖∇F‖ ≈ 0,
   * indicating a singular point (cusp, node, pinch).
   */
  saliency_scores: Record<number, number>;
  /**
   * Symbolic Jacobian [∂F/∂x, ∂F/∂y, ∂F/∂z] as SymPy string expressions.
   * e.g. ["2*x", "2*y", "-2*z"]
   */
  jacobian?: string[];
  /**
   * Exact symbolic singular points where F = 0 AND ∇F = 0.
   * Each element maps variable names to exact symbolic values (e.g. "0", "sqrt(2)").
   * May contain an `error` key if the system was too complex to solve in time.
   */
  exact_singularities?: Record<string, string>[];
  grobner_basis?: string[];
  hessian_determinant?: string;
  /** How much of the exact symbolic analysis completed. */
  symbolic_status?: "complete" | "partial" | "timeout" | "failed";
  symbolic_note?: string;
}

/**
 * Submit an implicit polynomial equation to the backend and receive
 * a Marching Cubes isosurface with singularity saliency scores.
 *
 * @param request  An AlgebraicRequest with a formula like "x**2 + y**2 - z**2".
 *
 * @example
 * const variety = await processAlgebraic({ formula: "x**2 + y**2 - z**3" });
 */
export async function processAlgebraic(request: AlgebraicRequest, call?: CallOptions): Promise<AlgebraicResponse> {
  return apiFetch<AlgebraicResponse>("/api/v1/domains/variety", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

// ---------------------------------------------------------------------------
// Batch Dataset Explorer
// ---------------------------------------------------------------------------

/** Request body for POST /api/v1/domains/batch */
export type BatchRequest = Schemas["BatchRequest"];

/** Single data point returned by the batch generator. */
export interface BatchDataPoint {
  /** Sequential index of this sample. */
  id: number;
  /** Number of vertices. */
  vertices: number;
  /** Number of edges. */
  edges: number;
  /** Graph density ∈ [0, 1]. */
  density: number;
  /** Second-smallest Laplacian eigenvalue. 0 ⇒ disconnected. */
  algebraic_connectivity: number;
  /** Betti-0 = number of connected components. */
  betti_0: number;
}

/** Response from POST /api/v1/domains/batch */
export interface BatchResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** Array of graph invariant records. */
  data: BatchDataPoint[];
}

/**
 * Generate a batch of random graphs with computed invariants.
 *
 * @param request  A BatchRequest, optionally specifying num_samples.
 *
 * @example
 * const batch = await processBatch({ num_samples: 200 });
 */
export async function processBatch(request: BatchRequest, call?: CallOptions): Promise<BatchResponse> {
  return apiFetch<BatchResponse>("/api/v1/domains/batch", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

// ---------------------------------------------------------------------------
// Topological Data Analysis (Persistent Homology)
// ---------------------------------------------------------------------------

/** Request body for POST /api/v1/domains/tda */
export type TDARequest = Schemas["TDARequest"];

/** Response from POST /api/v1/domains/tda */
export interface TDAResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** 3D coordinates for each sample point in the point cloud. */
  nodes: { id: number; fx: number; fy: number; fz: number }[];
  /**
   * Persistence barcodes:
   * H0: 0-dimensional components (birth-death pairs)
   * H1: 1-dimensional loops/holes (birth-death pairs)
   */
  barcodes: {
    H0: [number, number][];
    H1: [number, number][];
  };
}

/**
 * Send a TDA request to generate a 3D point cloud and compute Vietoris-Rips
 * persistent homology barcodes (H0 and H1).
 *
 * @param request  A TDARequest specifying shape, num_points, and noise_level.
 *
 * @example
 * const tda = await processTDA({ shape: "noisy_circle", num_points: 150, noise_level: 0.15 });
 */
export async function processTDA(request: TDARequest, call?: CallOptions): Promise<TDAResponse> {
  return apiFetch<TDAResponse>("/api/v1/domains/tda", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

// ---------------------------------------------------------------------------
// Graph Theory — Weisfeiler-Lehman Isomorphism Test
// ---------------------------------------------------------------------------

/** Request body for POST /api/v1/domains/isomorphism */
export type WLRequest = Schemas["WLRequest"];

/** Response from POST /api/v1/domains/isomorphism */
export interface WLResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** Nodes for the first graph. */
  graph1_nodes: { id: string | number; fx?: number; fy?: number; fz?: number }[];
  /** Edges for the first graph. */
  graph1_edges: [string | number, string | number][];
  /** Nodes for the second graph. */
  graph2_nodes: { id: string | number; fx?: number; fy?: number; fz?: number }[];
  /** Edges for the second graph. */
  graph2_edges: [string | number, string | number][];
  /** Color step progression for the first graph. Maps node ID to color ID. */
  wl_steps1: Record<string, number>[];
  /** Color step progression for the second graph. Maps node ID to color ID. */
  wl_steps2: Record<string, number>[];
  /** True if the WL test could not distinguish the graphs (possibly isomorphic). */
  /**
   * True when 1-WL colour refinement could not separate the graphs.
   * This is NOT a proof of isomorphism (e.g. C_6 vs C_3 ⊔ C_3).
   */
  wl_indistinguishable: boolean;
  /** Exact verdict (VF2++). null when the graphs were too large to check exactly. */
  is_isomorphic: boolean | null;
  /** How the exact verdict was reached, in plain language. */
  isomorphism_method: string;
}

/**
 * Send two graphs to the backend to compute their 1-Weisfeiler-Lehman colorings.
 *
 * @param request  A WLRequest with two graph formulas/edge lists.
 *
 * @example
 * const result = await processWL({ formula1: "C_6", formula2: "P_6" });
 */
export async function processWL(request: WLRequest, call?: CallOptions): Promise<WLResponse> {
  return apiFetch<WLResponse>("/api/v1/domains/isomorphism", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

// ---------------------------------------------------------------------------
// Conjecture Oracle — SVD-based linear law discovery
// ---------------------------------------------------------------------------

/** Request body for POST /api/v1/domains/oracle */
export type OracleRequest = Schemas["OracleRequest"];

/** Response from POST /api/v1/domains/oracle */
export interface BatchAnomaly {
  id: number;
  vertices: number;
  edges: number;
  density: number;
  betti_0: number;
  algebraic_connectivity: number;
  anomaly_score: number;
  reason: string;
}

export interface OracleResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  /** Discovered linear and polynomial law strings. */
  conjectures: string[];
  linear_conjectures?: string[];
  polynomial_conjectures?: string[];
  anomalies?: BatchAnomaly[];
  /** The same laws with the evidence for and against each. */
  laws?: ConjecturedLaw[];
}

export type ConjecturedLaw = Schemas["ConjecturedLaw"];

// ---------------------------------------------------------------------------
// Certificates: proofs of a graph's yes/no invariants
// ---------------------------------------------------------------------------

export type CertificateInfo = Schemas["CertificateInfo"];
export type CertificatesResponse = Schemas["CertificatesResponse"];

// ---------------------------------------------------------------------------
// Mathematical Narrator ("Professor's Notes")
// ---------------------------------------------------------------------------

export type NarratorRequest = Schemas["NarratorRequest"];

export interface NarratorResponse {
  summary: string;
  key_insights: string[];
  theoretical_connections: string[];
  open_questions: string[];
}

export async function processNarrator(request: NarratorRequest, call?: CallOptions): Promise<NarratorResponse> {
  return apiFetch<NarratorResponse>("/api/v1/narrate", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

// ---------------------------------------------------------------------------
// GNN Playground (GCN, GAT, GraphSAGE)
// ---------------------------------------------------------------------------

export type GNNInspectRequest = Schemas["GNNInspectRequest"];

export interface GNNInspectResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  model_type: string;
  saliency_scores: Record<string, number>;
  attention_weights: { source: number | string; target: number | string; weight: number }[];
  embeddings_2d: Record<string, [number, number]>;
  /** "unavailable": gradients vanished and saliency_scores is empty. "uniform": all vertices equivalent. */
  saliency_status?: "computed" | "uniform" | "unavailable";
  /** What the (untrained, fixed-seed) model is and is not. */
  note?: string;
}

export async function processGNNInspect(request: GNNInspectRequest, call?: CallOptions): Promise<GNNInspectResponse> {
  return apiFetch<GNNInspectResponse>("/api/v1/domains/gnn", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}

/**
 * Send a batch dataset to the Oracle engine to discover linear algebraic laws
 * via Singular Value Decomposition (SVD) null-space analysis.
 *
 * @param request  An OracleRequest with `batch_data` — list of graph invariant dicts.
 *
 * @example
 * const result = await processOracle({ batch_data: batchData });
 */
export async function processOracle(request: OracleRequest, call?: CallOptions): Promise<OracleResponse> {
  return apiFetch<OracleResponse>("/api/v1/domains/oracle", {
    method: "POST",
    body: JSON.stringify(request),
  }, call);
}



// ---------------------------------------------------------------------------
// Server-Sent Events (SSE) Batch Streaming & Cache Telemetry (Phase 4)
// ---------------------------------------------------------------------------

export interface BatchStreamEvent {
  current: number;
  total: number;
  sample: BatchDataPoint;
}

/** How many times in a row streamBatch reconnects, without receiving a sample in between, before giving up. */
const STREAM_RECONNECTS = 3;

interface ServerSentEvent {
  id?: string;
  event?: string;
  data?: string;
  retry?: string;
}

/** Reads a text/event-stream body, calling onEvent for each event (comment lines, the keep-alives, are skipped). */
async function readServerSentEvents(
  body: ReadableStream<Uint8Array>,
  onEvent: (event: ServerSentEvent) => void
): Promise<void> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    const blocks = buffer.split("\n\n");
    buffer = blocks.pop() ?? "";
    for (const block of blocks) {
      const event: ServerSentEvent = {};
      for (const line of block.split("\n")) {
        if (!line || line.startsWith(":")) continue;
        const colon = line.indexOf(":");
        const field = colon === -1 ? line : line.slice(0, colon);
        const value = colon === -1 ? "" : line.slice(colon + 1).replace(/^ /, "");
        if (field === "id" || field === "event" || field === "data" || field === "retry") event[field] = value;
      }
      if (Object.keys(event).length > 0) onEvent(event);
    }
  }
}

/**
 * Streams a random graph ensemble sample by sample (Server-Sent Events). Every sample event carries an id; if the
 * connection drops, the stream is reopened with that id in Last-Event-ID, and the server continues the same
 * ensemble after it (up to STREAM_RECONNECTS times in a row without progress).
 */
export async function streamBatch(
  numSamples: number,
  onProgress: (event: BatchStreamEvent) => void,
  signal?: AbortSignal,
  seed?: number
): Promise<BatchResponse> {
  const url = `${API_BASE_URL}/api/v1/stream-batch?num_samples=${numSamples}${seed === undefined ? "" : `&seed=${seed}`}`;
  const collected: BatchDataPoint[] = [];
  let provenance: Provenance | null = null;
  let lastEventId: string | null = null;
  let retryMs = 1000;

  for (let failures = 0; ; ) {
    let complete = false;
    const before = collected.length;
    try {
      const response = await fetch(url, {
        headers: lastEventId ? { "Last-Event-ID": lastEventId } : undefined,
        signal,
      });
      if (!response.ok || !response.body) {
        throw new ApiError(response.status, "Failed to initiate Server-Sent Events stream");
      }
      await readServerSentEvents(response.body, (event) => {
        if (event.retry && Number.isFinite(Number(event.retry))) retryMs = Number(event.retry);
        if (event.event === "complete") complete = true;
        let payload: unknown;
        try {
          payload = JSON.parse(event.data ?? "");
        } catch {
          return;
        }
        if (complete) {
          provenance = (payload as { provenance?: Provenance }).provenance ?? null;
          return;
        }
        if (event.event === "error") {
          const detail = (payload as { error?: string }).error ?? "Batch streaming failed.";
          throw new ApiError(500, detail);
        }
        const progress = payload as Partial<BatchStreamEvent>;
        if (!event.event && progress.sample) {
          if (event.id) lastEventId = event.id;
          collected.push(progress.sample);
          onProgress(progress as BatchStreamEvent);
        }
      });
    } catch (error) {
      // The server's own refusals and errors, and the caller's abort, end the stream; a dropped connection does not.
      if (error instanceof ApiError || signal?.aborted) throw error;
    }
    if (complete) return { data: collected, provenance };
    failures = collected.length > before ? 1 : failures + 1;
    if (failures > STREAM_RECONNECTS) {
      throw new ApiError(0, `The batch stream was interrupted after ${collected.length} of ${numSamples} samples.`);
    }
    await new Promise((resolve) => setTimeout(resolve, retryMs));
  }
}

export interface CacheStats {
  size: number;
  max_size: number;
  bytes: number;
  max_bytes: number | null;
  max_entry_bytes: number | null;
  hits: number;
  misses: number;
  evictions: number;
  /** Results too large for the per-entry cap, which were served but not stored. */
  rejected: number;
  total_requests: number;
  hit_ratio: number;
}

export async function getCacheStats(call?: CallOptions): Promise<CacheStats> {
  return apiFetch<CacheStats>("/api/v1/cache/stats", undefined, call);
}

export async function clearCache(call?: CallOptions): Promise<{ status: string }> {
  return apiFetch<{ status: string }>("/api/v1/cache/clear", { method: "POST" }, call);
}


// ---------------------------------------------------------------------------
// Session Persistence & Domain Registry (Phase 5)
// ---------------------------------------------------------------------------

export type DomainManifest = Schemas["DomainManifest"];

/** Every registered domain: its input and result schemas, renderer kind, cost model and sidebar entry. */
export async function listDomainManifests(call?: CallOptions): Promise<DomainManifest[]> {
  return apiFetch<DomainManifest[]>("/api/v1/domains", undefined, call);
}

/**
 * Run any domain's computation: POST its manifest's endpoint with a body that
 * satisfies its input schema. Used for domains the web app has no bespoke view for.
 */
export async function computeDomain(endpoint: string, body: unknown, call?: CallOptions): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(endpoint, {
    method: "POST",
    body: JSON.stringify(body),
  }, call);
}

// ---------------------------------------------------------------------------
// Background jobs (POST /api/v1/jobs): computations allowed to run past the request time limit
// ---------------------------------------------------------------------------

export type JobView = Schemas["JobView"];
export type JobState = JobView["state"];

const FINISHED_JOB_STATES: ReadonlySet<JobState> = new Set(["succeeded", "failed", "cancelled", "timed_out"]);

export async function submitJob(domain: string, input: unknown, call?: CallOptions): Promise<JobView> {
  return apiFetch<JobView>("/api/v1/jobs", { method: "POST", body: JSON.stringify({ domain, input }) }, call);
}

export async function getJob(jobId: string, call?: CallOptions): Promise<JobView> {
  return apiFetch<JobView>(`/api/v1/jobs/${encodeURIComponent(jobId)}`, undefined, call);
}

export async function cancelJob(jobId: string, call?: CallOptions): Promise<JobView> {
  return apiFetch<JobView>(`/api/v1/jobs/${encodeURIComponent(jobId)}`, { method: "DELETE" }, call);
}

const sleep = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason);
      return;
    }
    const timer = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(signal.reason);
    }, { once: true });
  });

/**
 * Runs a domain computation as a job and resolves with its result. Polls the job (every 0.5 s, slowing to 2 s);
 * aborting the signal cancels the job on the server, which stops the worker running it. A failed job rejects
 * with an ApiError carrying the status the synchronous route would have given.
 */
export async function runAsJob(
  domain: string,
  input: unknown,
  options: { signal?: AbortSignal; onState?: (job: JobView) => void } = {}
): Promise<Record<string, unknown>> {
  const { signal, onState } = options;
  let job = await submitJob(domain, input, { signal });
  onState?.(job);
  let interval = 500;
  try {
    while (!FINISHED_JOB_STATES.has(job.state)) {
      await sleep(interval, signal);
      interval = Math.min(interval * 1.5, 2000);
      job = await getJob(job.id, { signal });
      onState?.(job);
    }
  } catch (error) {
    if (signal?.aborted) {
      // Best effort: the job may have finished in the meantime (409) or already expired (404).
      cancelJob(job.id).catch(() => undefined);
    }
    throw error;
  }
  if (job.state === "succeeded" && job.result) return job.result;
  throw new ApiError(job.error?.status ?? 500, job.error?.detail ?? `The job ended as ${job.state}.`);
}

export type SessionItem = Schemas["SessionInfo"];
export type SessionDetail = Schemas["SessionDetail"];
export type ExplorationItem = Schemas["Exploration"];

/** Sessions belong to this browser's workspace key (lib/workspace.ts). */
const owned = (init?: RequestInit): RequestInit => ({ ...init, headers: { "X-Workspace-Key": workspaceKey() } });

export async function listSessions(call?: CallOptions): Promise<SessionItem[]> {
  return apiFetch<SessionItem[]>("/api/v1/sessions", owned(), call);
}

export async function createSession(title: string, call?: CallOptions): Promise<SessionItem> {
  return apiFetch<SessionItem>("/api/v1/sessions", owned({ method: "POST", body: JSON.stringify({ title }) }), call);
}

export async function getSession(sessionId: string, call?: CallOptions): Promise<SessionDetail> {
  return apiFetch<SessionDetail>(`/api/v1/sessions/${encodeURIComponent(sessionId)}`, owned(), call);
}

/** Saves a request, not its result: opening it computes it again. A sampled domain's request must have its seed. */
export async function saveExploration(
  sessionId: string,
  exploration: { domain: string; request: Record<string, unknown>; label: string },
  call?: CallOptions
): Promise<ExplorationItem> {
  return apiFetch<ExplorationItem>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/explorations`,
    owned({ method: "POST", body: JSON.stringify(exploration) }),
    call
  );
}

export async function deleteSession(sessionId: string, call?: CallOptions): Promise<void> {
  return apiFetch<void>(`/api/v1/sessions/${encodeURIComponent(sessionId)}`, owned({ method: "DELETE" }), call);
}

export async function deleteExploration(sessionId: string, explorationId: string, call?: CallOptions): Promise<void> {
  return apiFetch<void>(
    `/api/v1/sessions/${encodeURIComponent(sessionId)}/explorations/${encodeURIComponent(explorationId)}`,
    owned({ method: "DELETE" }),
    call
  );
}

// --- Phase 6: Mathematical Frontiers types ----------------------------------

export interface IharaPole {
  re: number;
  im: number;
  abs: number;
}

export interface IharaResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  num_vertices: number;
  num_edges: number;
  cyclomatic_rank: number;
  bass_polynomial_coeffs: number[];
  is_regular: boolean;
  degree: number;
  is_ramanujan: boolean;
  ramanujan_bound: number;
  critical_radius: number;
  lambda_2: number;
  girth: number | null;
  poles_count: number;
  poles: IharaPole[];
  latex_formula: string;
  explanation: string;
}

export interface RicciEdge {
  u: number | string;
  v: number | string;
  curvature: number;
  type: "cluster" | "flat" | "bottleneck";
}

export interface RicciResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  edges: RicciEdge[];
  average_curvature: number;
  min_curvature: number;
  max_curvature: number;
  bottlenecks: (number | string)[][];
  clusters: (number | string)[][];
  diameter: number;
  explanation: string;
}

export interface TropicalResponse {
  /** How this result was computed. */
  provenance?: Provenance | null;
  formula: string;
  monomials: { x_pow: number; y_pow: number; coeff: number }[];
  newton_polygon_vertices: number[][];
  area: number;
  boundary_points_count: number;
  interior_lattice_points: number[][];
  tropical_genus: number;
  corner_vertices: { x: number; y: number; terms: number[] }[];
  latex_summary: string;
  explanation: string;
}

export async function computeIharaZeta(rawData: string, inputType: string = "edge_list", call?: CallOptions): Promise<IharaResponse> {
  return apiFetch<IharaResponse>("/api/v1/domains/ihara", {
    method: "POST",
    body: JSON.stringify({ raw_data: rawData, input_type: inputType }),
  }, call);
}

export async function computeOllivierRicci(rawData: string, inputType: string = "edge_list", alpha: number = 0.0, call?: CallOptions): Promise<RicciResponse> {
  return apiFetch<RicciResponse>("/api/v1/domains/ricci", {
    method: "POST",
    body: JSON.stringify({ raw_data: rawData, input_type: inputType, alpha }),
  }, call);
}

export async function analyzeTropicalCurve(formula: string, call?: CallOptions): Promise<TropicalResponse> {
  return apiFetch<TropicalResponse>("/api/v1/domains/tropical", {
    method: "POST",
    body: JSON.stringify({ formula }),
  }, call);
}
