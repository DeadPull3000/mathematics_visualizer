"use client";

import React, { useState, useCallback } from "react";
import {
  processObject,
  processKnot,
  processManifold,
  processCircuit,
  processAlgebraic,
  processBatch,
  streamBatch,
  processTDA,
  processWL,
  processOracle,
  computeDomain,
  OracleResponse,
  ApiError,
  type InputType,
  type MathResponse,
  type KnotResponse,
  type ManifoldResponse,
  type CircuitResponse,
  type AlgebraicResponse,
  type BatchDataPoint,
  type TDAResponse,
  type WLResponse,
  type ManifoldRequest,
} from "@/lib/api";
import { BESPOKE_RENDERERS, canonicalDomainId, Domain, InputMode, PLACEHOLDER_DOMAIN } from "@/types/domain";
import { useDomains } from "@/hooks/useDomains";
import { initialValues, type JsonSchema } from "@/components/generic/schema";
import { GenericDomainForm } from "@/components/generic";
import { Sidebar } from "@/components/Sidebar";
import { Microscope } from "@/components/Microscope";
import { RightPanel } from "@/components/RightPanel";
import { CurriculumModal } from "@/components/CurriculumModal";
import {
  Dropzone,
  AlgebraicDropzone,
  CircuitDropzone,
  KnotDropzone,
  TDADropzone,
  WLDropzone,
  ManifoldDropzone,
} from "@/components/dropzones";
import { ViewMode } from "@/components/GraphVisualizer";

export default function HomePage() {
  const domainList = useDomains();
  // The selection is an id; the domain itself comes from the manifests once they arrive.
  const [selectedDomainId, setSelectedDomainId] = useState<string>(PLACEHOLDER_DOMAIN.id);
  const selectedDomain: Domain =
    domainList.domains.find((d) => d.id === selectedDomainId) ??
    (selectedDomainId === PLACEHOLDER_DOMAIN.id ? PLACEHOLDER_DOMAIN : domainList.domains[0] ?? PLACEHOLDER_DOMAIN);
  // Domains without a bespoke view: the input built from the manifest's schema, and the raw result.
  const [genericInput, setGenericInput] = useState<Record<string, unknown>>({});
  const [genericResult, setGenericResult] = useState<Record<string, unknown> | null>(null);
  const [inputMode, setInputMode] = useState<InputMode>("paste");
  const [pastedText, setPastedText] = useState("");
  const [formulaText, setFormulaText] = useState("K_5");
  const [knotFormula, setKnotFormula] = useState("T_3_2");
  const [manifoldShape, setManifoldShape] = useState<"Sphere" | "Torus" | "Custom">("Sphere");
  const [deformation, setDeformation] = useState<"none" | "stretch" | "ripple">("none");
  const [exprX, setExprX] = useState("(2 + v*cos(u/2))*cos(u)");
  const [exprY, setExprY] = useState("(2 + v*cos(u/2))*sin(u)");
  const [exprZ, setExprZ] = useState("v*sin(u/2)");
  const [uMin, setUMin] = useState("0");
  const [uMax, setUMax] = useState("6.283");
  const [vMin, setVMin] = useState("-1");
  const [vMax, setVMax] = useState("1");
  const [fileContent, setFileContent] = useState<string>("");
  const [isDragging, setIsDragging] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [result, setResult] = useState<MathResponse | null>(null);
  const [knotResult, setKnotResult] = useState<KnotResponse | null>(null);
  const [manifoldResult, setManifoldResult] = useState<ManifoldResponse | null>(null);
  const [circuitResult, setCircuitResult] = useState<CircuitResponse | null>(null);
  const [algebraicResult, setAlgebraicResult] = useState<AlgebraicResponse | null>(null);
  const [circuitFormula, setCircuitFormula] = useState("(x1 & x2) | (~x3 & x4)");
  const [algebraicFormula, setAlgebraicFormula] = useState("x**2 + y**2 - z**2");
  const [error, setError] = useState<string | null>(null);
  const [paramsOpen, setParamsOpen] = useState(false);
  const [params, setParams] = useState<Record<string, number>>({
    max_filtration_radius: 1.5,
    gnn_layers: 3,
    persistence_threshold: 0.1,
    homology_degree: 1,
  });
  const [viewMode, setViewMode] = useState<ViewMode>("spectral");
  // currentEdges tracks the live edge list after any user perturbations.
  const [currentEdges, setCurrentEdges] = useState<(string | number)[][]>([]);
  const [perturbationCount, setPerturbationCount] = useState(0);
  // deletedEdges: kept in 3D as ghost strands, removed from maths.
  const [deletedEdges, setDeletedEdges] = useState<(string | number)[][]>([]);
  // deletedManifoldNodes: node IDs excised from the current manifold mesh.
  const [deletedManifoldNodes, setDeletedManifoldNodes] = useState<number[]>([]);
  // history: the Laboratory Ledger timeline.
  const [history, setHistory] = useState<{ id: string; type: "genesis" | "cut"; detail: string }[]>([]);
  // batchData: results from the Batch Dataset Explorer.
  const [batchData, setBatchData] = useState<BatchDataPoint[] | null>(null);
  const [batchSamples, setBatchSamples] = useState(100);
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamProgress, setStreamProgress] = useState<{ current: number; total: number } | null>(null);
  // Oracle: discovered conjectures from SVD null-space analysis.
  const [conjectures, setConjectures] = useState<string[] | null>(null);
  const [oracleResult, setOracleResult] = useState<OracleResponse | null>(null);
  const [isThinking, setIsThinking] = useState(false);
  const [isCurriculumOpen, setIsCurriculumOpen] = useState(false);
  const [isPresentationMode, setIsPresentationMode] = useState(false);
  // tdaResult: results from the Topological Data Analysis (Persistent Homology) engine.
  const [tdaResult, setTDAResult] = useState<TDAResponse | null>(null);
  const [tdaShape, setTdaShape] = useState<"noisy_circle" | "noisy_sphere" | "random_noise">("noisy_circle");
  const [tdaNumPoints, setTdaNumPoints] = useState(150);
  const [tdaNoiseLevel, setTdaNoiseLevel] = useState(0.15);
  // wlResult: results from the Weisfeiler-Lehman Graph Isomorphism test.
  const [wlResult, setWLResult] = useState<WLResponse | null>(null);
  const [wlFormula1, setWLFormula1] = useState("C_6");
  const [wlFormula2, setWLFormula2] = useState("0 1\n1 2\n2 3\n3 4\n4 5\n5 0");
  const [wlStep, setWlStep] = useState(0);

  // Views are chosen by the manifest's renderer kind, not by domain id.
  const renderer = selectedDomain.renderer;
  const isKnotDomain = renderer === "knot-3d";
  const isSurfaceDomain = renderer === "surface-mesh";
  const isCircuitDomain = renderer === "circuit-dag";
  const isAlgebraicDomain = renderer === "isosurface";
  const isBatchDomain = renderer === "dataset";
  const isTDADomain = renderer === "point-cloud";
  const isWLDomain = renderer === "graph-pair";
  const isGenericDomain = !BESPOKE_RENDERERS.has(renderer);

  /** Clears every domain's result. Called by the handlers that change the active domain. */
  const clearResults = useCallback(() => {
    setResult(null);
    setKnotResult(null);
    setManifoldResult(null);
    setCircuitResult(null);
    setAlgebraicResult(null);
    setBatchData(null);
    setTDAResult(null);
    setWLResult(null);
    setGenericResult(null);
    setError(null);
  }, []);

  // Clear results when switching domain
  const handleDomainSelect = useCallback((d: Domain) => {
    setSelectedDomainId(d.id);
    if (d.manifest) {
      setGenericInput(initialValues(d.manifest.input_schema as JsonSchema, d.manifest.examples?.[0] as Record<string, unknown>));
    }
    clearResults();
    setHistory([]);
    setDeletedEdges([]);
    setCurrentEdges([]);
    setPerturbationCount(0);
  }, [clearResults]);

  const handleFileLoad = useCallback((raw: string) => {
    setFileContent(raw);
    setInputMode("upload");
  }, []);

  const handleDiscover = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    setResult(null);
    setKnotResult(null);
    setManifoldResult(null);
    setCircuitResult(null);
    setAlgebraicResult(null);
    setTDAResult(null);
    setWLResult(null);
    setGenericResult(null);

    // ── Domains without a bespoke view: POST the schema-built input to the manifest's endpoint ──
    if (isGenericDomain) {
      if (!selectedDomain.manifest) {
        setError("This domain's manifest has not loaded yet.");
        setIsLoading(false);
        return;
      }
      try {
        const response = await computeDomain(selectedDomain.manifest.endpoint, genericInput);
        setGenericResult(response);
        setHistory([{ id: Date.now().toString(), type: "genesis", detail: `${selectedDomain.label}` }]);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    // ── Surfaces & Manifolds ──────────────────────────────────────────────────
    if (isSurfaceDomain) {
      setDeletedManifoldNodes([]);
      try {
        const req: ManifoldRequest = {
          shape: manifoldShape,
          resolution: 15,
          deformation,
          ...(manifoldShape === "Custom" && {
            expr_x: exprX,
            expr_y: exprY,
            expr_z: exprZ,
            u_min: parseFloat(uMin) || 0,
            u_max: parseFloat(uMax) || 6.283,
            v_min: parseFloat(vMin) || 0,
            v_max: parseFloat(vMax) || 6.283,
          }),
        };
        const response = await processManifold(req);
        setManifoldResult(response);
        setHistory([{ id: Date.now().toString(), type: "genesis", detail: `Origin: ${manifoldShape}` }]);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    // ── Complexity Theory (Boolean Circuits) ───────────────────────────────
    if (isCircuitDomain) {
      const trimmed = circuitFormula.trim();
      if (!trimmed) {
        setError("Formula is empty. Try: (x1 & x2) | (~x3 & x4)");
        setIsLoading(false);
        return;
      }
      try {
        const response = await processCircuit({ formula: trimmed });
        setCircuitResult(response);
        setHistory([{ id: Date.now().toString(), type: "genesis", detail: `Circuit: ${trimmed.slice(0, 40)}` }]);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    // ── Algebraic Geometry (Implicit Varieties) ───────────────────────────
    if (isAlgebraicDomain) {
      const trimmed = algebraicFormula.trim();
      if (!trimmed) {
        setError("Formula is empty. Try: x**2 + y**2 - z**2");
        setIsLoading(false);
        return;
      }
      try {
        const response = await processAlgebraic({ formula: trimmed });
        setAlgebraicResult(response);
        setHistory([{ id: Date.now().toString(), type: "genesis", detail: `Variety: F(x,y,z) = ${trimmed.slice(0, 40)}` }]);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    // ── Knot Theory domain ─────────────────────────────────────────────────
    if (isKnotDomain) {
      const trimmed = knotFormula.trim();
      if (!trimmed) {
        setError("Knot formula is empty. Try T_3_2 for a Trefoil.");
        setIsLoading(false);
        return;
      }
      try {
        const response = await processKnot({ formula: trimmed });
        setKnotResult(response);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    // ── Topological Data Analysis (Persistent Homology) ───────────────────
    if (isTDADomain) {
      try {
        const response = await processTDA({
          shape: tdaShape,
          num_points: tdaNumPoints,
          noise_level: tdaNoiseLevel,
        });
        setTDAResult(response);
        setHistory([{
          id: Date.now().toString(),
          type: "genesis",
          detail: `TDA: ${tdaShape} (${tdaNumPoints} pts, σ=${tdaNoiseLevel})`,
        }]);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    // ── Weisfeiler-Lehman Graph Isomorphism ──────────────────────────────────
    if (isWLDomain) {
      try {
        const response = await processWL({
          formula1: wlFormula1,
          formula2: wlFormula2,
        });
        setWLResult(response);
        setWlStep(0);
        setHistory([{
          id: Date.now().toString(),
          type: "genesis",
          detail: `Twin Test: Graph A vs Graph B`,
        }]);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    // ── Combinatorics / other graph domains ────────────────────────────────
    try {
      let inputType: InputType;
      let rawData: string;
      if (inputMode === "upload") {
        if (!fileContent.trim()) throw new Error("No file loaded. Drop or select a JSON file first.");
        inputType = "json";
        rawData = fileContent;
      } else if (inputMode === "paste") {
        if (!pastedText.trim()) {
          inputType = selectedDomain.defaultInputType;
          rawData = selectedDomain.defaultRawData;
        } else {
          inputType = "edge_list";
          rawData = pastedText;
        }
      } else {
        const trimmed = formulaText.trim();
        if (!trimmed) throw new Error("Formula is empty. Enter a formula such as K_5, C_6, or P_4.");
        inputType = "formula";
        rawData = trimmed;
      }
      const response = await processObject(inputType, rawData);
      setResult(response);
      setCurrentEdges(response.edges);
      setDeletedEdges([]);
      setPerturbationCount(0);
      setHistory([{ id: "genesis", type: "genesis", detail: `Origin: ${rawData.slice(0, 40).replace(/\n/g, " · ")}` }]);
    } catch (err) {
      let msg: string;
      if (err instanceof ApiError) {
        msg = err.detail;
      } else if (err instanceof Error) {
        msg = err.message;
      } else {
        msg = String(err);
      }
      setError(msg);
    } finally {
      setIsLoading(false);
    }
  }, [
    isGenericDomain,
    genericInput,
    isSurfaceDomain,
    manifoldShape,
    deformation,
    exprX,
    exprY,
    exprZ,
    uMin,
    uMax,
    vMin,
    vMax,
    isKnotDomain,
    knotFormula,
    isCircuitDomain,
    circuitFormula,
    isAlgebraicDomain,
    algebraicFormula,
    isTDADomain,
    tdaShape,
    tdaNumPoints,
    tdaNoiseLevel,
    isWLDomain,
    wlFormula1,
    wlFormula2,
    selectedDomain,
    inputMode,
    pastedText,
    formulaText,
    fileContent,
  ]);

  /** handleBatchGenerate — called by the Batch Explorer "generate" button. */
  const handleBatchGenerate = useCallback(async (n: number) => {
    setIsLoading(true);
    setError(null);
    setBatchData(null);
    setConjectures(null);
    setOracleResult(null);
    try {
      const response = await processBatch({ num_samples: n });
      setBatchData(response.data);
      setHistory([{ id: Date.now().toString(), type: "genesis", detail: `Batch: ${n} random graphs` }]);
    } catch (err) {
      let msg: string;
      if (err instanceof ApiError) msg = err.detail;
      else if (err instanceof Error) msg = err.message;
      else msg = String(err);
      setError(msg);
    } finally {
      setIsLoading(false);
    }
  }, []);

  /** handleBatchStream — streams graph evaluations progressively via SSE (Phase 4). */
  const handleBatchStream = useCallback(async (n: number) => {
    setIsStreaming(true);
    setError(null);
    setBatchData([]);
    setConjectures(null);
    setOracleResult(null);
    setStreamProgress({ current: 0, total: n });
    try {
      const items: BatchDataPoint[] = [];
      await streamBatch(n, (event) => {
        items.push(event.sample);
        setBatchData([...items]);
        setStreamProgress({ current: event.current, total: event.total });
      });
      setHistory([{ id: Date.now().toString(), type: "genesis", detail: `Streamed ${n} graphs (SSE)` }]);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg);
    } finally {
      setIsStreaming(false);
      setStreamProgress(null);
    }
  }, []);

  /** handleLaunchScenario — launches guided curriculum scenario into active workspace. */
  const handleLaunchScenario = useCallback(
    (domainId: string, inputType: "edge_list" | "formula" | "json", rawData: string) => {
      // Scenarios name domains by id; older ones use the pre-v1 ids.
      const id = canonicalDomainId(domainId);
      setSelectedDomainId(id);
      clearResults();
      setInputMode(inputType === "formula" ? "formula" : "paste");
      if (inputType === "formula") {
        setFormulaText(rawData);
        setAlgebraicFormula(rawData);
      } else {
        setPastedText(rawData);
      }
      setIsLoading(true);
      setError(null);
      if (id === "graph") {
        processObject(inputType, rawData)
          .then((res) => {
            setResult(res);
            setCurrentEdges(res.edges);
            setHistory([{ id: Date.now().toString(), type: "genesis", detail: `Curriculum Lab: ${rawData.substring(0, 24)}` }]);
          })
          .catch((err) => setError(String(err)))
          .finally(() => setIsLoading(false));
      } else if (id === "variety") {
        processAlgebraic({ formula: rawData })
          .then((res) => {
            setAlgebraicResult(res);
            setHistory([{ id: Date.now().toString(), type: "genesis", detail: `Curriculum Lab: ${rawData}` }]);
          })
          .catch((err) => setError(String(err)))
          .finally(() => setIsLoading(false));
      } else {
        setIsLoading(false);
      }
    },
    [clearResults]
  );

  /** handleOracle — sends batch data to the SVD Conjecture Oracle. */
  const handleOracle = useCallback(async () => {
    if (!batchData || batchData.length === 0) return;
    setIsThinking(true);
    setConjectures(null);
    setOracleResult(null);
    try {
      const response = await processOracle({ batch_data: batchData as unknown as Record<string, number>[] });
      setConjectures(response.conjectures);
    } catch (err) {
      let msg: string;
      if (err instanceof ApiError) msg = err.detail;
      else if (err instanceof Error) msg = err.message;
      else msg = String(err);
      setError(msg);
    } finally {
      setIsThinking(false);
    }
  }, [batchData]);

  /**
   * handleEdgeRemove — called by GraphVisualizer when the user clicks an edge.
   * Filters out the clicked edge from currentEdges, serialises the remainder
   * as an edge_list string, and silently re-submits to the backend for a full
   * topology + AI saliency recalculation.
   */
  const handleEdgeRemove = useCallback(
    async (source: string | number, target: string | number) => {
      const src = String(source);
      const tgt = String(target);

      const nextEdges = currentEdges.filter(([u, v]) => {
        const us = String(u);
        const vs = String(v);
        return !((us === src && vs === tgt) || (us === tgt && vs === src));
      });

      if (nextEdges.length === 0) return; // refuse empty graph

      setDeletedEdges((prev) => [...prev, [src, tgt]]);
      setCurrentEdges(nextEdges);
      setPerturbationCount((c) => c + 1);
      setHistory((prev) => [
        ...prev,
        { id: Date.now().toString(), type: "cut", detail: `Cut (${src}, ${tgt})` },
      ]);

      const rawData = nextEdges.map(([u, v]) => `${u} ${v}`).join("\n");

      setIsLoading(true);
      setError(null);
      try {
        const response = await processObject("edge_list", rawData);
        setResult(response);
        setCurrentEdges(response.edges);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
    },
    [currentEdges]
  );

  /**
   * handleManifoldNodeRemove — called by GraphVisualizer when user clicks a manifold node.
   * Adds the nodeId to deletedManifoldNodes, records a surgery entry in the Ledger,
   * and silently re-submits the manifold to the backend for Cotangent Laplacian recomputation.
   */
  const handleManifoldNodeRemove = useCallback(
    async (nodeId: string | number) => {
      const id = Number(nodeId);
      if (isNaN(id)) return;

      const nextDeleted = [...deletedManifoldNodes, id];
      setDeletedManifoldNodes(nextDeleted);
      setHistory((prev) => [
        ...prev,
        { id: Date.now().toString(), type: "cut", detail: `🔪 Surgery: Node ${id} excised` },
      ]);

      setIsLoading(true);
      setError(null);
      try {
        const req: ManifoldRequest = {
          shape: manifoldShape,
          resolution: 15,
          deformation,
          deleted_nodes: nextDeleted,
          ...(manifoldShape === "Custom" && {
            expr_x: exprX,
            expr_y: exprY,
            expr_z: exprZ,
            u_min: parseFloat(uMin) || 0,
            u_max: parseFloat(uMax) || 6.283,
            v_min: parseFloat(vMin) || 0,
            v_max: parseFloat(vMax) || 6.283,
          }),
        };
        const response = await processManifold(req);
        setManifoldResult(response);
      } catch (err) {
        let msg: string;
        if (err instanceof ApiError) msg = err.detail;
        else if (err instanceof Error) msg = err.message;
        else msg = String(err);
        setError(msg);
      } finally {
        setIsLoading(false);
      }
    },
    [deletedManifoldNodes, manifoldShape, deformation, exprX, exprY, exprZ, uMin, uMax, vMin, vMax]
  );

  return (
    <>
      <div style={{ display: "flex", flexDirection: "column", height: "100vh", overflow: "hidden" }}>
        {/* Top bar */}
        <header
          style={{
            background: "#1C1F21",
            borderBottom: "1px solid #2C3133",
            padding: "0 24px",
            height: 52,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexShrink: 0,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
            <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 20, lineHeight: 1 }}>𝕄</span>
              <span style={{ color: "#E6E4DF", fontSize: 13, fontWeight: 700, letterSpacing: "0.04em", fontFamily: "'Georgia', serif" }}>
                Visual Mathematical Discovery Engine
              </span>
            </span>
            <span
              style={{
                background: "#2C313350",
                color: "#6B8075",
                fontSize: 9,
                fontWeight: 600,
                letterSpacing: "0.1em",
                padding: "2px 8px",
                borderRadius: 4,
                textTransform: "uppercase",
              }}
            >
              Phase 6 · v1.0
            </span>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
            {/* Guided Labs Button (Phase 5) */}
            <button
              id="curriculum-btn"
              onClick={() => setIsCurriculumOpen(true)}
              style={{
                background: "linear-gradient(135deg, #D19E4A25, #D19E4A10)",
                border: "1px solid #D19E4A",
                borderRadius: 6,
                color: "#D19E4A",
                fontSize: 10,
                fontWeight: 700,
                padding: "4px 10px",
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: 6,
                transition: "all 0.2s ease",
              }}
              title="Open interactive guided curriculum laboratories and scenarios"
            >
              <span>🎓</span>
              <span>GUIDED LABS</span>
            </button>

            {/* Lecture / Presentation Mode Button (Phase 5) */}
            <button
              id="presentation-btn"
              onClick={() => setIsPresentationMode(!isPresentationMode)}
              style={{
                background: isPresentationMode ? "#C05640" : "#2C313380",
                border: `1px solid ${isPresentationMode ? "#C05640" : "#2C3133"}`,
                borderRadius: 6,
                color: isPresentationMode ? "#141617" : "#E6E4DF",
                fontSize: 10,
                fontWeight: 700,
                padding: "4px 10px",
                cursor: "pointer",
                display: "flex",
                alignItems: "center",
                gap: 6,
                transition: "all 0.2s ease",
              }}
              title="Toggle distraction-free lecture presentation mode"
            >
              <span>📽️</span>
              <span>{isPresentationMode ? "EXIT LECTURE" : "LECTURE MODE"}</span>
            </button>

            <span style={{ color: "#888C8E", fontSize: 11, display: "flex", alignItems: "center", gap: 6 }}>
              <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#6B8075", display: "inline-block" }} />
              Backend · localhost:8000
            </span>
            <span style={{ color: "#888C8E", fontSize: 11 }}>
              Domain: <span style={{ color: selectedDomain.color, fontWeight: 600 }}>{selectedDomain.label}</span>
            </span>
          </div>
        </header>

        {/* Body */}
        <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
          {!isPresentationMode && (
            <Sidebar
              domains={domainList.domains}
              status={domainList.status}
              error={domainList.error}
              onRetry={domainList.retry}
              selected={selectedDomain}
              onSelect={handleDomainSelect}
            />
          )}

          {/* Central scrollable column */}
          <main style={{ flex: 1, minWidth: 0, overflowY: "auto", padding: isPresentationMode ? 20 : 32, display: "flex", flexDirection: "column", gap: isPresentationMode ? 20 : 32 }}>
            {/* Presentation Mode Control Bar */}
            {isPresentationMode && (
              <div
                style={{
                  background: "#16191B",
                  border: "1px solid #C05640",
                  borderRadius: 10,
                  padding: "10px 18px",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: 12,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                  <span style={{ color: "#C05640", fontWeight: 700, fontSize: 12, letterSpacing: "0.08em" }}>
                    📽️ LECTURE PRESENTATION MODE:
                  </span>
                  <span style={{ color: selectedDomain.color, fontWeight: 700, fontSize: 13, fontFamily: "'Georgia', serif" }}>
                    {selectedDomain.label}
                  </span>
                </div>
                {/* Domain Quick Switchers */}
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {domainList.domains.map((d) => (
                    <button
                      key={d.id}
                      onClick={() => handleDomainSelect(d)}
                      style={{
                        background: selectedDomain.id === d.id ? d.color : "#2C313360",
                        color: selectedDomain.id === d.id ? "#141617" : "#E6E4DF",
                        border: "1px solid #2C3133",
                        borderRadius: 4,
                        padding: "3px 8px",
                        fontSize: 10,
                        fontWeight: 700,
                        cursor: "pointer",
                      }}
                    >
                      {d.icon} {d.id}
                    </button>
                  ))}
                  <button
                    onClick={() => setIsPresentationMode(false)}
                    style={{
                      background: "#C05640",
                      border: "none",
                      borderRadius: 4,
                      color: "#141617",
                      padding: "3px 8px",
                      fontSize: 10,
                      fontWeight: 700,
                      cursor: "pointer",
                      marginLeft: 8,
                    }}
                  >
                    ✕ EXIT
                  </button>
                </div>
              </div>
            )}

            {/* Breadcrumb */}
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span style={{ color: selectedDomain.color, fontSize: 10, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" }}>
                {selectedDomain.icon} {selectedDomain.label}
              </span>
              <span style={{ color: "#2C3133", fontSize: 12 }}>·</span>
              <span style={{ color: "#888C8E", fontSize: 11 }}>{selectedDomain.subtitle}</span>
            </div>

            {/* Dropzone card */}
            <section style={{ flexShrink: 0, background: "#1C1F21", border: "1px solid #2C3133", borderRadius: 12, padding: 24, display: "flex", flexDirection: "column", gap: 16, minHeight: 280 }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
                <span style={{ color: "#888C8E", fontSize: 10, fontWeight: 600, letterSpacing: "0.1em", textTransform: "uppercase" }}>
                  {isSurfaceDomain
                    ? "◎ Manifold Shape"
                    : isKnotDomain
                    ? "∞ Knot Formula"
                    : isCircuitDomain
                    ? "⊕ Boolean Circuit"
                    : isAlgebraicDomain
                    ? "∿ Implicit Polynomial"
                    : isBatchDomain
                    ? "⋯ Batch Configuration"
                    : isTDADomain
                    ? "⧖ Point Cloud & Filtration"
                    : isWLDomain
                    ? "⋍ Graph Twins"
                    : "⬆ Input / Data Source"}
                </span>
                <span style={{ color: "#888C8E", fontSize: 10 }}>
                  {isSurfaceDomain
                    ? "Parametric mesh · Laplacian harmonics"
                    : isKnotDomain
                    ? "Torus knot parametric engine"
                    : isCircuitDomain
                    ? "AST parser · DAG · Critical path"
                    : isAlgebraicDomain
                    ? "Marching Cubes · Singularity scores"
                    : isBatchDomain
                    ? "Erdős-Rényi · G(N, p) random ensemble"
                    : isTDADomain
                    ? "Vietoris-Rips filtration · H₀ & H₁ barcodes"
                    : isWLDomain
                    ? "Weisfeiler-Lehman Graph Isomorphism"
                    : "All parsing is performed server-side"}
                </span>
              </div>
              {isSurfaceDomain ? (
                <ManifoldDropzone
                  domain={selectedDomain}
                  manifoldShape={manifoldShape}
                  setManifoldShape={setManifoldShape}
                  deformation={deformation}
                  setDeformation={setDeformation}
                  exprX={exprX}
                  setExprX={setExprX}
                  exprY={exprY}
                  setExprY={setExprY}
                  exprZ={exprZ}
                  setExprZ={setExprZ}
                  uMin={uMin}
                  setUMin={setUMin}
                  uMax={uMax}
                  setUMax={setUMax}
                  vMin={vMin}
                  setVMin={setVMin}
                  vMax={vMax}
                  setVMax={setVMax}
                />
              ) : isKnotDomain ? (
                <KnotDropzone domain={selectedDomain} knotFormula={knotFormula} setKnotFormula={setKnotFormula} />
              ) : isCircuitDomain ? (
                <CircuitDropzone domain={selectedDomain} circuitFormula={circuitFormula} setCircuitFormula={setCircuitFormula} />
              ) : isAlgebraicDomain ? (
                <AlgebraicDropzone domain={selectedDomain} algebraicFormula={algebraicFormula} setAlgebraicFormula={setAlgebraicFormula} />
              ) : isBatchDomain ? (
                /* Batch Explorer configuration panel */
                <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
                  <div style={{ color: "#888C8E", fontSize: 11, lineHeight: 1.7 }}>
                    Generates a random ensemble of Erdős-Rényi graphs G(N,&nbsp;p) with N&nbsp;∈&nbsp;[5,&nbsp;30] and p&nbsp;∈&nbsp;[0.05,&nbsp;0.95],
                    then computes their topological invariants for scatter analysis.
                  </div>
                  {/* Sample count selector */}
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
                      <span style={{ color: "#888C8E", fontSize: 10, letterSpacing: "0.06em", fontWeight: 600, textTransform: "uppercase" }}>Sample Count</span>
                      <span style={{ color: selectedDomain.color, fontFamily: "'Courier New', monospace", fontSize: 14, fontWeight: 700 }}>{batchSamples}</span>
                    </div>
                    <input
                      type="range"
                      min={20}
                      max={500}
                      step={10}
                      value={batchSamples}
                      onChange={(e) => setBatchSamples(Number(e.target.value))}
                      style={{ width: "100%", accentColor: selectedDomain.color }}
                    />
                    <div style={{ display: "flex", justifyContent: "space-between", color: "#3A3F42", fontSize: 9 }}>
                      <span>20</span>
                      <span>500</span>
                    </div>
                  </div>
                  {/* Quick presets */}
                  <div style={{ display: "flex", gap: 8 }}>
                    {[50, 100, 200, 500].map((n) => (
                      <button
                        key={n}
                        onClick={() => setBatchSamples(n)}
                        style={{
                          flex: 1,
                          background: batchSamples === n ? `${selectedDomain.color}30` : "#111315",
                          border: `1px solid ${batchSamples === n ? selectedDomain.color : "#2C3133"}`,
                          borderRadius: 7,
                          padding: "6px 0",
                          color: batchSamples === n ? selectedDomain.color : "#888C8E",
                          cursor: "pointer",
                          fontSize: 11,
                          fontWeight: 600,
                          transition: "all 0.15s ease",
                        }}
                      >
                        {n}
                      </button>
                    ))}
                  </div>
                  {/* Invariant legend */}
                  <div style={{ background: "#111315", border: "1px solid #2C3133", borderRadius: 8, padding: "10px 14px", fontSize: 10, lineHeight: 1.9, color: "#555A5D" }}>
                    <span style={{ color: "#888C8E", fontWeight: 600 }}>Scatter axes</span>
                    {"  "}
                    X: <code style={{ color: "#E6E4DF" }}>density  ρ</code>
                    {"  ·  "}
                    Y: <code style={{ color: "#E6E4DF" }}>algebraic connectivity  λ₂</code>
                    <br />
                    <span style={{ color: "#C05640" }}>●</span> Connected (β₀=1){"  "}
                    <span style={{ color: "#6B8075" }}>●</span> Disconnected (β₀&gt;1)
                  </div>
                </div>
              ) : isTDADomain ? (
                <TDADropzone
                  domain={selectedDomain}
                  shape={tdaShape}
                  setShape={setTdaShape}
                  numPoints={tdaNumPoints}
                  setNumPoints={setTdaNumPoints}
                  noiseLevel={tdaNoiseLevel}
                  setNoiseLevel={setTdaNoiseLevel}
                  onCompute={handleDiscover}
                  isLoading={isLoading}
                />
              ) : isGenericDomain && selectedDomain.manifest ? (
                <GenericDomainForm
                  key={selectedDomain.id}
                  manifest={selectedDomain.manifest}
                  color={selectedDomain.color}
                  value={genericInput}
                  onChange={setGenericInput}
                />
              ) : isWLDomain ? (
                <WLDropzone
                  domain={selectedDomain}
                  formula1={wlFormula1}
                  setFormula1={setWLFormula1}
                  formula2={wlFormula2}
                  setFormula2={setWLFormula2}
                />
              ) : (
                <Dropzone
                  domain={selectedDomain}
                  inputMode={inputMode}
                  setInputMode={setInputMode}
                  pastedText={pastedText}
                  setPastedText={setPastedText}
                  formulaText={formulaText}
                  setFormulaText={setFormulaText}
                  onFileLoad={handleFileLoad}
                  isDragging={isDragging}
                  setIsDragging={setIsDragging}
                />
              )}
            </section>

            {/* Discover / Generate button row */}
            <div style={{ display: "flex", gap: 12, flexShrink: 0 }}>
              <button
                id="discover-btn"
                onClick={isBatchDomain ? () => handleBatchGenerate(batchSamples) : handleDiscover}
                disabled={isLoading || (isTDADomain && !!tdaResult)}
                style={{
                  flex: 1,
                  background:
                    isLoading || (isTDADomain && !!tdaResult)
                      ? "#2C3133"
                      : `linear-gradient(135deg, ${selectedDomain.color}, ${selectedDomain.color}cc)`,
                  border: "none",
                  borderRadius: 10,
                  color: isLoading || (isTDADomain && !!tdaResult) ? "#888C8E" : "#E6E4DF",
                  cursor: isLoading || (isTDADomain && !!tdaResult) ? "not-allowed" : "pointer",
                  fontSize: 14,
                  fontWeight: 600,
                  letterSpacing: "0.06em",
                  padding: "16px 24px",
                  transition: "all 0.2s ease",
                  display: isTDADomain ? "none" : "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: 10,
                  textTransform: "uppercase",
                }}
                onMouseEnter={(e) => {
                  if (!isLoading && !(isTDADomain && !!tdaResult))
                    (e.currentTarget as HTMLButtonElement).style.transform = "translateY(-2px)";
                }}
                onMouseLeave={(e) => {
                  if (!(isTDADomain && !!tdaResult))
                    (e.currentTarget as HTMLButtonElement).style.transform = "translateY(0)";
                }}
              >
                {isLoading ? (
                  <>
                    <span style={{ animation: "spin 1s linear infinite", display: "inline-block" }}>⟳</span>{" "}
                    {isSurfaceDomain
                      ? "Generating Mesh…"
                      : isKnotDomain
                      ? "Generating Knot…"
                      : isCircuitDomain
                      ? "Parsing Circuit…"
                      : isAlgebraicDomain
                      ? "Tracing Variety…"
                      : isBatchDomain
                      ? `Sampling ${batchSamples} Graphs…`
                      : isTDADomain
                      ? "Computing Homology…"
                      : isWLDomain
                      ? "Testing Twins…"
                      : "Computing Invariants…"}
                  </>
                ) : (
                  <>
                    <span>
                      {isSurfaceDomain
                        ? "◎"
                        : isKnotDomain
                        ? "∞"
                        : isCircuitDomain
                        ? "⊕"
                        : isAlgebraicDomain
                        ? "∿"
                        : isBatchDomain
                        ? "⋯"
                        : isTDADomain
                        ? "⧖"
                        : isWLDomain
                        ? "⋍"
                        : "⚗"}
                    </span>{" "}
                    {isSurfaceDomain
                      ? "Generate Manifold"
                      : isKnotDomain
                      ? "Generate Knot"
                      : isCircuitDomain
                      ? "Analyse Circuit"
                      : isAlgebraicDomain
                      ? "Extract Variety"
                      : isBatchDomain
                      ? `Generate ${batchSamples} Random Graphs`
                      : isTDADomain
                      ? "Compute Homology"
                      : isWLDomain
                      ? "Run Twin Test"
                      : "Discover Structure"}
                  </>
                )}
              </button>

              {/* Stream Batch button (Phase 4 SSE) */}
              {isBatchDomain && (
                <button
                  id="stream-batch-btn"
                  onClick={() => handleBatchStream(batchSamples)}
                  disabled={isLoading || isStreaming}
                  style={{
                    background: isStreaming ? "#D19E4A" : "#1C1F21",
                    border: "1px solid #D19E4A",
                    borderRadius: 10,
                    padding: "16px 20px",
                    color: isStreaming ? "#141617" : "#D19E4A",
                    cursor: isLoading || isStreaming ? "not-allowed" : "pointer",
                    fontSize: 13,
                    fontWeight: 700,
                    fontFamily: "'Courier New', monospace",
                    letterSpacing: "0.05em",
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    transition: "all 0.2s ease",
                  }}
                  title="Progressively stream graph generation one-by-one via Server-Sent Events"
                >
                  <span>⚡</span>
                  <span>
                    {isStreaming && streamProgress
                      ? `${streamProgress.current}/${streamProgress.total}...`
                      : "STREAM (SSE)"}
                  </span>
                </button>
              )}

              {/* Oracle button — only visible in Batch Explorer when data exists */}
              {isBatchDomain && (
                <button
                  onClick={handleOracle}
                  disabled={!batchData || isThinking}
                  style={{
                    background:
                      !batchData || isThinking
                        ? "#1C1F21"
                        : "linear-gradient(135deg, #D19E4A22, #D19E4A11)",
                    border: `1px solid ${!batchData || isThinking ? "#2C3133" : "#D19E4A"}`,
                    borderRadius: 10,
                    padding: "16px 22px",
                    color: !batchData || isThinking ? "#555A5D" : "#D19E4A",
                    cursor: !batchData || isThinking ? "not-allowed" : "pointer",
                    fontSize: 13,
                    fontWeight: 600,
                    letterSpacing: "0.05em",
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                    whiteSpace: "nowrap",
                    flexShrink: 0,
                    transition: "all 0.25s ease",
                    boxShadow: batchData && !isThinking ? "0 0 18px #D19E4A22" : "none",
                  }}
                  onMouseEnter={(e) => {
                    if (batchData && !isThinking) {
                      (e.currentTarget as HTMLButtonElement).style.boxShadow = "0 0 32px #D19E4A44";
                      (e.currentTarget as HTMLButtonElement).style.transform = "translateY(-2px)";
                    }
                  }}
                  onMouseLeave={(e) => {
                    (e.currentTarget as HTMLButtonElement).style.boxShadow =
                      batchData && !isThinking ? "0 0 18px #D19E4A22" : "none";
                    (e.currentTarget as HTMLButtonElement).style.transform = "translateY(0)";
                  }}
                >
                  {isThinking ? (
                    <>
                      <span style={{ animation: "spin 1s linear infinite", display: "inline-block" }}>⟳</span> Divining Laws…
                    </>
                  ) : (
                    <>🔮 Generate Conjecture</>
                  )}
                </button>
              )}
            </div>

            {/* Structure Microscope */}
            <section style={{ flexShrink: 0, minHeight: 400 }}>
              <Microscope
                result={result}
                knotResult={knotResult}
                manifoldResult={manifoldResult}
                circuitResult={circuitResult}
                algebraicResult={algebraicResult}
                batchData={batchData}
                tdaResult={tdaResult}
                wlResult={wlResult}
                genericResult={genericResult}
                wlStep={wlStep}
                setWlStep={setWlStep}
                conjectures={conjectures}
                oracleResult={oracleResult}
                domain={selectedDomain}
                error={error}
                viewMode={viewMode}
                setViewMode={setViewMode}
                onEdgeRemove={
                  isKnotDomain ||
                  isSurfaceDomain ||
                  isCircuitDomain ||
                  isAlgebraicDomain ||
                  isBatchDomain ||
                  isTDADomain ||
                  isWLDomain ||
                  isGenericDomain
                    ? undefined
                    : handleEdgeRemove
                }
                onNodeRemove={isSurfaceDomain ? handleManifoldNodeRemove : undefined}
                perturbationCount={perturbationCount}
                deletedEdges={deletedEdges}
              />
            </section>
          </main>

          {/* Right panel */}
          {!isPresentationMode && (
            <RightPanel
              domain={selectedDomain}
              params={params}
              setParams={setParams}
              isOpen={paramsOpen}
              setIsOpen={setParamsOpen}
              history={history}
              currentEdges={currentEdges}
              currentResult={result || knotResult || manifoldResult || algebraicResult || circuitResult}
              rawInput={formulaText || pastedText || algebraicFormula || circuitFormula}
            />
          )}
        </div>
      </div>

      {/* Curriculum Modal (Phase 5) */}
      <CurriculumModal
        isOpen={isCurriculumOpen}
        onClose={() => setIsCurriculumOpen(false)}
        onLaunchScenario={handleLaunchScenario}
      />
    </>
  );
}
