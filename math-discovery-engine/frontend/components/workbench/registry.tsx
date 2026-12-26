"use client";

/**
 * The renderer registry: everything the workbench needs to know about one kind of view, in one record.
 * The page used to repeat seven-way if-chains for each of these (labels, icons, input panel, request);
 * now it looks the selected domain's renderer kind up here. A renderer kind without an entry gets the
 * generic one: a form built from the manifest's input schema and a table built from its result schema.
 */

import type { ComponentType, Dispatch } from "react";

import { GenericDomainForm } from "@/components/generic";
import {
  AlgebraicDropzone,
  CircuitDropzone,
  Dropzone,
  KnotDropzone,
  ManifoldDropzone,
  TDADropzone,
  WLDropzone,
} from "@/components/dropzones";
import type { BatchResponse, InputType, ManifoldRequest } from "@/lib/api";
import type { Action, Inputs, ResultSlot, WorkbenchState } from "@/state/workbench";
import { slotFor } from "@/state/workbench";
import type { Domain, RendererKind } from "@/types/domain";
import { drawingBody, readDrawing } from "@/lib/drawing";
import { BatchConfig } from "./BatchConfig";
import { GraphEditor } from "./GraphEditor";
import { SeedField } from "./SeedField";

export interface InputPanelProps {
  domain: Domain;
  state: WorkbenchState;
  dispatch: Dispatch<Action>;
  onCompute: () => void;
  /** Computes again without clearing the result on screen, for inputs that change continuously. */
  onLiveCompute: () => void;
  isComputing: boolean;
}

/** What to send for a computation. `ledger` starts the laboratory ledger when it succeeds. */
export interface ComputeRequest {
  body: Record<string, unknown>;
  ledger?: string;
}

export interface Feature {
  /** Heading and hint of the input card. */
  inputTitle: string;
  inputHint: string;
  icon: string;
  action: (inputs: Inputs) => string;
  busy: (inputs: Inputs) => string;
  Input: ComponentType<InputPanelProps>;
  /** Builds the request from what the user entered; throws an Error whose message tells them what is missing. */
  request: (state: WorkbenchState, domain: Domain) => ComputeRequest;
  /** The inverse, for saved and shared requests: the inputs that show this request. Its values are not trusted. */
  restore: (request: Record<string, unknown>, inputs: Inputs) => Partial<Inputs>;
  /** Shapes the response into what the view shows (default: the response itself). */
  transform?: (response: Record<string, unknown>) => unknown;
  /** The input panel has its own compute button. */
  ownComputeButton?: boolean;
  /** Clicking an edge of the drawn graph cuts it and recomputes. */
  edgeCuts?: boolean;
  /** Clicking a vertex of the drawn mesh cuts it out and recomputes. */
  nodeCuts?: boolean;
}

const required = (value: string, message: string): string => {
  const trimmed = value.trim();
  if (!trimmed) throw new Error(message);
  return trimmed;
};

const text = (value: unknown, fallback = "") => (typeof value === "string" ? value : fallback);
const numeral = (value: unknown, fallback: string) => (typeof value === "number" ? String(value) : fallback);
const number = (value: unknown, fallback: number) => (typeof value === "number" ? value : fallback);
const oneOf = <T extends string>(value: unknown, options: readonly T[], fallback: T): T =>
  options.includes(value as T) ? (value as T) : fallback;

/** The seed field's value: absent when empty, so that the server draws one. */
export function seedFrom(input: string): { seed?: number } {
  const digits = input.trim();
  if (!digits) return {};
  const seed = Number(digits);
  if (!/^\d+$/.test(digits) || !Number.isSafeInteger(seed)) {
    throw new Error(`The seed must be a whole number from 0 to ${Number.MAX_SAFE_INTEGER}, or empty for a new one.`);
  }
  return { seed };
}

const clip = (value: string, length = 40) => value.slice(0, length).replace(/\n/g, " · ");

/** The graph request for what the graph input panel holds. */
export function graphRequestBody(inputs: Inputs, domain: Domain): { input_type: InputType; raw_data: string } {
  const graph = inputs.graph;
  if (graph.mode === "upload") {
    return { input_type: "json", raw_data: required(graph.file, "No file loaded. Drop or select a JSON file first.") };
  }
  if (graph.mode === "formula") {
    return {
      input_type: "formula",
      raw_data: required(graph.formula, "Formula is empty. Enter a formula such as K_5, C_6, or P_4."),
    };
  }
  if (graph.mode === "draw") {
    if (graph.drawing.vertices.length === 0) throw new Error("The canvas is empty. Click it to add a vertex.");
    return drawingBody(graph.drawing);
  }
  if (!graph.pasted.trim()) return { input_type: domain.defaultInputType, raw_data: domain.defaultRawData };
  return { input_type: "edge_list", raw_data: graph.pasted };
}

/** The surface request, including the vertices the user has cut out. */
export function surfaceRequestBody(state: WorkbenchState): ManifoldRequest {
  const s = state.inputs.surface;
  return {
    shape: s.shape,
    resolution: 15,
    deformation: s.deformation,
    ...(state.deletedSurfaceNodes.length > 0 && { deleted_nodes: state.deletedSurfaceNodes }),
    ...(s.shape === "Custom" && {
      expr_x: s.exprX,
      expr_y: s.exprY,
      expr_z: s.exprZ,
      u_min: parseFloat(s.uMin) || 0,
      u_max: parseFloat(s.uMax) || 6.283,
      v_min: parseFloat(s.vMin) || 0,
      v_max: parseFloat(s.vMax) || 6.283,
    }),
  };
}

const GraphInput = ({ domain, state, dispatch, onLiveCompute }: InputPanelProps) => {
  const graph = state.inputs.graph;
  const result = state.results["graph-3d"];
  const set = (patch: Partial<Inputs["graph"]>) => dispatch({ type: "input", slice: "graph", patch });
  return (
    <Dropzone
      domain={domain}
      inputMode={graph.mode}
      setInputMode={(mode) => set({ mode })}
      pastedText={graph.pasted}
      setPastedText={(pasted) => set({ pasted })}
      formulaText={graph.formula}
      setFormulaText={(formula) => set({ formula })}
      onFileLoad={(file) => set({ file, mode: "upload" })}
      isDragging={state.ui.dragging}
      setIsDragging={(value) => dispatch({ type: "toggle", flag: "dragging", value })}
      editor={
        <GraphEditor
          drawing={graph.drawing}
          onChange={(drawing) => set({ drawing })}
          onLiveCompute={onLiveCompute}
          onScreen={result ? { nodes: result.nodes, edges: result.edges } : null}
          color={domain.color}
        />
      }
    />
  );
};

const SurfaceInput = ({ domain, state, dispatch }: InputPanelProps) => {
  const s = state.inputs.surface;
  const set = (patch: Partial<Inputs["surface"]>) => dispatch({ type: "input", slice: "surface", patch });
  return (
    <ManifoldDropzone
      domain={domain}
      manifoldShape={s.shape}
      setManifoldShape={(shape) => set({ shape })}
      deformation={s.deformation}
      setDeformation={(deformation) => set({ deformation })}
      exprX={s.exprX}
      setExprX={(exprX) => set({ exprX })}
      exprY={s.exprY}
      setExprY={(exprY) => set({ exprY })}
      exprZ={s.exprZ}
      setExprZ={(exprZ) => set({ exprZ })}
      uMin={s.uMin}
      setUMin={(uMin) => set({ uMin })}
      uMax={s.uMax}
      setUMax={(uMax) => set({ uMax })}
      vMin={s.vMin}
      setVMin={(vMin) => set({ vMin })}
      vMax={s.vMax}
      setVMax={(vMax) => set({ vMax })}
    />
  );
};

const KnotInput = ({ domain, state, dispatch }: InputPanelProps) => (
  <KnotDropzone
    domain={domain}
    knotFormula={state.inputs.knot.formula}
    setKnotFormula={(formula) => dispatch({ type: "input", slice: "knot", patch: { formula } })}
  />
);

const CircuitInput = ({ domain, state, dispatch }: InputPanelProps) => (
  <CircuitDropzone
    domain={domain}
    circuitFormula={state.inputs.circuit.formula}
    setCircuitFormula={(formula) => dispatch({ type: "input", slice: "circuit", patch: { formula } })}
  />
);

const VarietyInput = ({ domain, state, dispatch }: InputPanelProps) => (
  <AlgebraicDropzone
    domain={domain}
    algebraicFormula={state.inputs.variety.formula}
    setAlgebraicFormula={(formula) => dispatch({ type: "input", slice: "variety", patch: { formula } })}
  />
);

const CloudInput = ({ domain, state, dispatch, onCompute, isComputing }: InputPanelProps) => {
  const tda = state.inputs.tda;
  const set = (patch: Partial<Inputs["tda"]>) => dispatch({ type: "input", slice: "tda", patch });
  return (
    <>
      <TDADropzone
        domain={domain}
        shape={tda.shape}
        setShape={(shape) => set({ shape })}
        numPoints={tda.numPoints}
        setNumPoints={(numPoints) => set({ numPoints })}
        noiseLevel={tda.noiseLevel}
        setNoiseLevel={(noiseLevel) => set({ noiseLevel })}
        onCompute={onCompute}
        isLoading={isComputing}
      />
      <SeedField value={tda.seed} onChange={(seed) => set({ seed })} />
    </>
  );
};

const TwinInput = ({ domain, state, dispatch }: InputPanelProps) => {
  const iso = state.inputs.isomorphism;
  const set = (patch: Partial<Inputs["isomorphism"]>) => dispatch({ type: "input", slice: "isomorphism", patch });
  return (
    <WLDropzone
      domain={domain}
      formula1={iso.formula1}
      setFormula1={(formula1) => set({ formula1 })}
      formula2={iso.formula2}
      setFormula2={(formula2) => set({ formula2 })}
    />
  );
};

const GenericInput = ({ domain, state, dispatch }: InputPanelProps) =>
  domain.manifest ? (
    <GenericDomainForm
      key={domain.id}
      manifest={domain.manifest}
      color={domain.color}
      value={state.inputs.generic}
      onChange={(value) => dispatch({ type: "replaceGenericInput", value })}
    />
  ) : (
    <p role="status" style={{ color: "#989C9E", fontSize: 12 }}>Loading this domain&apos;s form…</p>
  );

const fixed = (label: string) => () => label;

export const FEATURES: Partial<Record<RendererKind, Feature>> = {
  "graph-3d": {
    inputTitle: "⬆ Input / Data Source",
    inputHint: "All parsing is performed server-side",
    icon: "⚗",
    action: fixed("Discover Structure"),
    busy: fixed("Computing Invariants…"),
    Input: GraphInput,
    edgeCuts: true,
    request: (state, domain) => {
      const body = graphRequestBody(state.inputs, domain);
      const { mode, drawing } = state.inputs.graph;
      const origin = mode === "draw" ? `drawing, ${drawing.vertices.length} vertices, ${drawing.edges.length} edges` : clip(body.raw_data);
      return { body, ledger: `Origin: ${origin}` };
    },
    restore: ({ input_type, raw_data }, { graph }) => {
      const raw = text(raw_data);
      if (input_type === "formula") return { graph: { ...graph, mode: "formula", formula: raw } };
      if (input_type === "json") {
        const drawing = readDrawing(raw);
        return { graph: drawing ? { ...graph, mode: "draw", drawing } : { ...graph, mode: "upload", file: raw } };
      }
      return { graph: { ...graph, mode: "paste", pasted: raw } };
    },
  },
  "surface-mesh": {
    inputTitle: "◎ Manifold Shape",
    inputHint: "Parametric mesh · Laplacian harmonics",
    icon: "◎",
    action: fixed("Generate Manifold"),
    busy: fixed("Generating Mesh…"),
    Input: SurfaceInput,
    nodeCuts: true,
    request: (state) => ({ body: surfaceRequestBody(state), ledger: `Origin: ${state.inputs.surface.shape}` }),
    restore: (r, { surface }) => ({
      surface: {
        shape: oneOf(r.shape, ["Sphere", "Torus", "Custom"], surface.shape),
        deformation: oneOf(r.deformation, ["none", "stretch", "ripple"], "none"),
        exprX: text(r.expr_x, surface.exprX),
        exprY: text(r.expr_y, surface.exprY),
        exprZ: text(r.expr_z, surface.exprZ),
        uMin: numeral(r.u_min, surface.uMin),
        uMax: numeral(r.u_max, surface.uMax),
        vMin: numeral(r.v_min, surface.vMin),
        vMax: numeral(r.v_max, surface.vMax),
      },
    }),
  },
  "knot-3d": {
    inputTitle: "∞ Knot Formula",
    inputHint: "Torus knot parametric engine",
    icon: "∞",
    action: fixed("Generate Knot"),
    busy: fixed("Generating Knot…"),
    Input: KnotInput,
    request: (state) => {
      const formula = required(state.inputs.knot.formula, "Knot formula is empty. Try T_3_2 for a Trefoil.");
      return { body: { formula }, ledger: `Knot: ${formula}` };
    },
    restore: ({ formula }) => ({ knot: { formula: text(formula) } }),
  },
  "circuit-dag": {
    inputTitle: "⊕ Boolean Circuit",
    inputHint: "AST parser · DAG · Critical path",
    icon: "⊕",
    action: fixed("Analyse Circuit"),
    busy: fixed("Parsing Circuit…"),
    Input: CircuitInput,
    request: (state) => {
      const formula = required(state.inputs.circuit.formula, "Formula is empty. Try: (x1 & x2) | (~x3 & x4)");
      return { body: { formula }, ledger: `Circuit: ${clip(formula)}` };
    },
    restore: ({ formula }) => ({ circuit: { formula: text(formula) } }),
  },
  isosurface: {
    inputTitle: "∿ Implicit Polynomial",
    inputHint: "Marching Cubes · Singularity scores",
    icon: "∿",
    action: fixed("Extract Variety"),
    busy: fixed("Tracing Variety…"),
    Input: VarietyInput,
    request: (state) => {
      const formula = required(state.inputs.variety.formula, "Formula is empty. Try: x**2 + y**2 - z**2");
      return { body: { formula }, ledger: `Variety: F(x,y,z) = ${clip(formula)}` };
    },
    restore: ({ formula }) => ({ variety: { formula: text(formula) } }),
  },
  dataset: {
    inputTitle: "⋯ Batch Configuration",
    inputHint: "Erdős-Rényi · G(N, p) random ensemble",
    icon: "⋯",
    action: (inputs) => `Generate ${inputs.batch.samples} Random Graphs`,
    busy: (inputs) => `Sampling ${inputs.batch.samples} Graphs…`,
    Input: BatchConfig,
    request: (state) => ({
      body: { num_samples: state.inputs.batch.samples, ...seedFrom(state.inputs.batch.seed) },
      ledger: `Batch: ${state.inputs.batch.samples} random graphs`,
    }),
    restore: (r, { batch }) => ({ batch: { samples: number(r.num_samples, batch.samples), seed: numeral(r.seed, "") } }),
    transform: (response) => (response as unknown as BatchResponse).data,
  },
  "point-cloud": {
    inputTitle: "⧖ Point Cloud & Filtration",
    inputHint: "Vietoris-Rips filtration · H₀ & H₁ barcodes",
    icon: "⧖",
    action: fixed("Compute Homology"),
    busy: fixed("Computing Homology…"),
    Input: CloudInput,
    ownComputeButton: true,
    request: (state) => {
      const { shape, numPoints, noiseLevel, seed } = state.inputs.tda;
      return {
        body: { shape, num_points: numPoints, noise_level: noiseLevel, ...seedFrom(seed) },
        ledger: `TDA: ${shape} (${numPoints} pts, σ=${noiseLevel})`,
      };
    },
    restore: (r, { tda }) => ({
      tda: {
        shape: oneOf(r.shape, ["noisy_circle", "noisy_sphere", "random_noise"], tda.shape),
        numPoints: number(r.num_points, tda.numPoints),
        noiseLevel: number(r.noise_level, tda.noiseLevel),
        seed: numeral(r.seed, ""),
      },
    }),
  },
  "graph-pair": {
    inputTitle: "⋍ Graph Twins",
    inputHint: "Weisfeiler-Lehman Graph Isomorphism",
    icon: "⋍",
    action: fixed("Run Twin Test"),
    busy: fixed("Testing Twins…"),
    Input: TwinInput,
    request: (state) => ({
      body: { formula1: state.inputs.isomorphism.formula1, formula2: state.inputs.isomorphism.formula2 },
      ledger: "Twin Test: Graph A vs Graph B",
    }),
    restore: ({ formula1, formula2 }) => ({ isomorphism: { formula1: text(formula1), formula2: text(formula2) } }),
  },
};

export const GENERIC_FEATURE: Feature = {
  inputTitle: "⬆ Input",
  inputHint: "Form built from the domain's input schema",
  icon: "⚗",
  action: fixed("Compute"),
  busy: fixed("Computing…"),
  Input: GenericInput,
  request: (state, domain) => {
    if (!domain.manifest) throw new Error("This domain's manifest has not loaded yet.");
    return { body: state.inputs.generic, ledger: domain.label };
  },
  restore: (request) => ({ generic: request }),
};

export function featureFor(renderer: RendererKind): Feature {
  return FEATURES[renderer] ?? GENERIC_FEATURE;
}

export function resultSlotFor(domain: Domain): ResultSlot {
  return slotFor(domain.renderer);
}

/** Where a domain's computation is POSTed. */
export function endpointOf(domain: Domain): string {
  return domain.manifest?.endpoint ?? `/api/v1/domains/${domain.id}`;
}
