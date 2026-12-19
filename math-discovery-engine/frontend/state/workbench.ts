/**
 * The workbench's state: what the user has typed for each domain, the latest result of each view, the
 * laboratory ledger, and the UI toggles. One reducer replaces the page's former 53 useState hooks, so every
 * change of state is an action that can be read, logged and unit-tested (state/workbench.test.ts).
 *
 * Whether a computation is running is not here: TanStack Query's mutation owns that (hooks/useCompute.ts).
 */

import type {
  AlgebraicResponse,
  BatchDataPoint,
  CircuitResponse,
  InputType,
  KnotResponse,
  ManifoldResponse,
  MathResponse,
  TDAResponse,
  WLResponse,
} from "@/lib/api";
import type { InputMode, RendererKind } from "@/types/domain";
import { PLACEHOLDER_DOMAIN } from "@/types/domain";

export type { ViewMode } from "@/components/GraphVisualizer";
import type { ViewMode } from "@/components/GraphVisualizer";

export type ManifoldShape = "Sphere" | "Torus" | "Custom";
export type Deformation = "none" | "stretch" | "ripple";
export type CloudShape = "noisy_circle" | "noisy_sphere" | "random_noise";
export type Edge = (string | number)[];

/** What the user has entered in each bespoke view. Kept across domain switches, like the old page did. */
export interface Inputs {
  graph: { mode: InputMode; pasted: string; formula: string; file: string };
  surface: {
    shape: ManifoldShape;
    deformation: Deformation;
    exprX: string;
    exprY: string;
    exprZ: string;
    uMin: string;
    uMax: string;
    vMin: string;
    vMax: string;
  };
  knot: { formula: string };
  circuit: { formula: string };
  variety: { formula: string };
  tda: { shape: CloudShape; numPoints: number; noiseLevel: number };
  isomorphism: { formula1: string; formula2: string };
  batch: { samples: number };
  /** The schema-built form of the selected generic domain. */
  generic: Record<string, unknown>;
}

/** The latest result of each view, keyed by renderer kind; generic domains share one slot. */
export interface Results {
  "graph-3d"?: MathResponse;
  "surface-mesh"?: ManifoldResponse;
  "knot-3d"?: KnotResponse;
  "circuit-dag"?: CircuitResponse;
  isosurface?: AlgebraicResponse;
  dataset?: BatchDataPoint[];
  "point-cloud"?: TDAResponse;
  "graph-pair"?: WLResponse;
  generic?: Record<string, unknown>;
}

export type ResultSlot = keyof Results;

export interface LedgerEntry {
  id: string;
  type: "genesis" | "cut";
  detail: string;
}

export interface Failure {
  message: string;
  /** HTTP status, 0 for network errors. 504 means the request may be retried as a job. */
  status: number;
}

export interface WorkbenchState {
  domainId: string;
  inputs: Inputs;
  results: Results;
  error: Failure | null;
  /** Edges of the graph on screen after the user's cuts, and the cut edges, drawn as ghosts. */
  graph: { currentEdges: Edge[]; deletedEdges: Edge[]; perturbations: number };
  /** Vertices cut out of the current surface mesh. */
  deletedSurfaceNodes: number[];
  history: LedgerEntry[];
  oracle: { conjectures: string[] | null };
  stream: { current: number; total: number } | null;
  wlStep: number;
  ui: {
    presentation: boolean;
    curriculumOpen: boolean;
    paramsOpen: boolean;
    dragging: boolean;
    viewMode: ViewMode;
    params: Record<string, number>;
  };
}

export const initialState: WorkbenchState = {
  domainId: PLACEHOLDER_DOMAIN.id,
  inputs: {
    graph: { mode: "paste", pasted: "", formula: "K_5", file: "" },
    surface: {
      shape: "Sphere",
      deformation: "none",
      exprX: "(2 + v*cos(u/2))*cos(u)",
      exprY: "(2 + v*cos(u/2))*sin(u)",
      exprZ: "v*sin(u/2)",
      uMin: "0",
      uMax: "6.283",
      vMin: "-1",
      vMax: "1",
    },
    knot: { formula: "T_3_2" },
    circuit: { formula: "(x1 & x2) | (~x3 & x4)" },
    variety: { formula: "x**2 + y**2 - z**2" },
    tda: { shape: "noisy_circle", numPoints: 150, noiseLevel: 0.15 },
    isomorphism: { formula1: "C_6", formula2: "0 1\n1 2\n2 3\n3 4\n4 5\n5 0" },
    batch: { samples: 100 },
    generic: {},
  },
  results: {},
  error: null,
  graph: { currentEdges: [], deletedEdges: [], perturbations: 0 },
  deletedSurfaceNodes: [],
  history: [],
  oracle: { conjectures: null },
  stream: null,
  wlStep: 0,
  ui: {
    presentation: false,
    curriculumOpen: false,
    paramsOpen: false,
    dragging: false,
    viewMode: "spectral",
    params: { max_filtration_radius: 1.5, gnn_layers: 3, persistence_threshold: 0.1, homology_degree: 1 },
  },
};

/** The result slot a renderer kind writes to. */
export function slotFor(renderer: RendererKind): ResultSlot {
  switch (renderer) {
    case "graph-3d":
    case "surface-mesh":
    case "knot-3d":
    case "circuit-dag":
    case "isosurface":
    case "dataset":
    case "point-cloud":
    case "graph-pair":
      return renderer;
    default:
      return "generic";
  }
}

type InputPatch = { [K in keyof Inputs]: { slice: K; patch: Partial<Inputs[K]> } }[keyof Inputs];

export type Action =
  | { type: "selectDomain"; domainId: string; genericInput?: Record<string, unknown> }
  | ({ type: "input" } & InputPatch)
  | { type: "replaceGenericInput"; value: Record<string, unknown> }
  /** keep: leave the current result on screen while recomputing (after a cut), instead of clearing it. */
  | { type: "computeStarted"; slot: ResultSlot; keep?: boolean }
  | { type: "computeSucceeded"; slot: ResultSlot; result: unknown; ledger?: string; now: number }
  | { type: "computeFailed"; failure: Failure }
  | { type: "dismissError" }
  | { type: "edgeCut"; source: string; target: string; now: number }
  | { type: "surfaceNodeCut"; nodeId: number; now: number }
  | { type: "streamStarted"; total: number }
  | { type: "streamSample"; sample: BatchDataPoint; current: number; total: number }
  | { type: "streamFinished"; ledger?: string; now: number }
  | { type: "conjectures"; conjectures: string[] | null }
  | { type: "launchScenario"; domainId: string; inputType: InputType; rawData: string }
  | { type: "wlStep"; step: number }
  | { type: "setViewMode"; viewMode: ViewMode }
  | { type: "setParams"; params: Record<string, number> }
  | { type: "toggle"; flag: "presentation" | "curriculumOpen" | "paramsOpen" | "dragging"; value?: boolean };

const sameEdge = (edge: Edge, a: string, b: string) => {
  const [u, v] = edge.map(String);
  return (u === a && v === b) || (u === b && v === a);
};

/** The graph's edges after cutting (source, target); null if the cut would leave no edge at all. */
export function edgesAfterCut(edges: Edge[], source: string, target: string): Edge[] | null {
  const next = edges.filter((edge) => !sameEdge(edge, source, target));
  return next.length === 0 ? null : next;
}

export function edgeListText(edges: Edge[]): string {
  return edges.map(([u, v]) => `${u} ${v}`).join("\n");
}

function genesis(detail: string, now: number): LedgerEntry[] {
  return [{ id: String(now), type: "genesis", detail }];
}

export function workbenchReducer(state: WorkbenchState, action: Action): WorkbenchState {
  switch (action.type) {
    case "selectDomain":
      return {
        ...state,
        domainId: action.domainId,
        inputs: action.genericInput ? { ...state.inputs, generic: action.genericInput } : state.inputs,
        results: {},
        error: null,
        history: [],
        graph: { currentEdges: [], deletedEdges: [], perturbations: 0 },
        deletedSurfaceNodes: [],
        oracle: { conjectures: null },
        stream: null,
      };

    case "input":
      return {
        ...state,
        inputs: { ...state.inputs, [action.slice]: { ...state.inputs[action.slice], ...action.patch } },
      };

    case "replaceGenericInput":
      return { ...state, inputs: { ...state.inputs, generic: action.value } };

    case "computeStarted": {
      const results = { ...state.results };
      if (!action.keep) delete results[action.slot];
      return {
        ...state,
        results,
        error: null,
        deletedSurfaceNodes: action.slot === "surface-mesh" && !action.keep ? [] : state.deletedSurfaceNodes,
        oracle: action.slot === "dataset" ? { conjectures: null } : state.oracle,
      };
    }

    case "computeSucceeded": {
      const next: WorkbenchState = {
        ...state,
        results: { ...state.results, [action.slot]: action.result },
        error: null,
        history: action.ledger ? genesis(action.ledger, action.now) : state.history,
      };
      if (action.slot === "graph-3d") {
        const edges = (action.result as MathResponse).edges;
        // A recomputation after a cut keeps the record of cuts; a new graph starts afresh.
        next.graph = action.ledger
          ? { currentEdges: edges, deletedEdges: [], perturbations: 0 }
          : { ...state.graph, currentEdges: edges };
      }
      if (action.slot === "graph-pair") next.wlStep = 0;
      return next;
    }

    case "computeFailed":
      return { ...state, error: action.failure };

    case "dismissError":
      return { ...state, error: null };

    case "edgeCut": {
      const remaining = edgesAfterCut(state.graph.currentEdges, action.source, action.target);
      if (remaining === null) return state; // refuse to cut the last edge
      return {
        ...state,
        graph: {
          currentEdges: remaining,
          deletedEdges: [...state.graph.deletedEdges, [action.source, action.target]],
          perturbations: state.graph.perturbations + 1,
        },
        history: [
          ...state.history,
          { id: String(action.now), type: "cut", detail: `Cut (${action.source}, ${action.target})` },
        ],
      };
    }

    case "surfaceNodeCut":
      if (state.deletedSurfaceNodes.includes(action.nodeId)) return state;
      return {
        ...state,
        deletedSurfaceNodes: [...state.deletedSurfaceNodes, action.nodeId],
        history: [
          ...state.history,
          { id: String(action.now), type: "cut", detail: `Surgery: vertex ${action.nodeId} excised` },
        ],
      };

    case "streamStarted":
      return {
        ...state,
        error: null,
        results: { ...state.results, dataset: [] },
        oracle: { conjectures: null },
        stream: { current: 0, total: action.total },
      };

    case "streamSample":
      return {
        ...state,
        results: { ...state.results, dataset: [...(state.results.dataset ?? []), action.sample] },
        stream: { current: action.current, total: action.total },
      };

    case "streamFinished":
      return {
        ...state,
        stream: null,
        history: action.ledger ? genesis(action.ledger, action.now) : state.history,
      };

    case "conjectures":
      return { ...state, oracle: { conjectures: action.conjectures } };

    case "launchScenario": {
      const isFormula = action.inputType === "formula";
      const graph = isFormula
        ? { ...state.inputs.graph, mode: "formula" as const, formula: action.rawData }
        : { ...state.inputs.graph, mode: "paste" as const, pasted: action.rawData };
      const inputs: Inputs = { ...state.inputs, graph };
      if (action.domainId === "variety") inputs.variety = { formula: action.rawData };
      return {
        ...workbenchReducer(state, { type: "selectDomain", domainId: action.domainId }),
        inputs,
      };
    }

    case "wlStep":
      return { ...state, wlStep: action.step };

    case "setViewMode":
      return { ...state, ui: { ...state.ui, viewMode: action.viewMode } };

    case "setParams":
      return { ...state, ui: { ...state.ui, params: action.params } };

    case "toggle":
      return { ...state, ui: { ...state.ui, [action.flag]: action.value ?? !state.ui[action.flag] } };
  }
}
