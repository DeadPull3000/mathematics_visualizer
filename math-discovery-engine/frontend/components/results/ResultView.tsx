"use client";

import React from "react";
import { Domain } from "@/types/domain";
import { MathResponse } from "@/lib/api";
import GraphVisualizer, { ViewMode } from "@/components/GraphVisualizer";
import { generateLaTeXTable } from "@/lib/exportUtils";
import { CertificatesPanel } from "@/components/CertificatesPanel";
import { groupText } from "@/lib/graph-text";
import { ProfessorNotes } from "@/components/ProfessorNotes";
import { GNNPlayground } from "@/components/GNNPlayground";
import { FrontiersInspector } from "@/components/FrontiersInspector";

export interface ResultViewProps {
  result: MathResponse;
  domain: Domain;
  viewMode: ViewMode;
  setViewMode: (m: ViewMode) => void;
  onEdgeRemove?: (source: string | number, target: string | number) => void;
  deletedEdges?: (string | number)[][];
}

export function ResultView({
  result,
  domain,
  viewMode,
  setViewMode,
  onEdgeRemove,
  deletedEdges,
}: ResultViewProps) {
  const m = result.metadata;
  const densityColor = m.density > 0.7 ? "#E2806A" : m.density > 0.3 ? "#D19E4A" : "#8FA698";
  const densityPct = (m.density * 100).toFixed(1);
  const planarLabel =
    m.is_planar === null ? "Skipped (|E| > 1 000)" : m.is_planar ? "Yes ✓" : "No ✗";
  const planarColor = m.is_planar === null ? "#989C9E" : m.is_planar ? "#8FA698" : "#E2806A";

  const [copiedLatex, setCopiedLatex] = React.useState(false);
  // Saliency from the GNN playground, shown instead of the default overlay until the result changes.
  const [gnnSaliency, setGnnSaliency] = React.useState<{ result: MathResponse; scores: Record<string, number> } | null>(null);
  const playgroundSaliency = gnnSaliency?.result === result ? gnnSaliency.scores : null;
  // betti_numbers is null when exact homology was skipped (complex too large) or failed.
  // Show "—" in that case: a missing value must never be displayed as a 0.
  const homologyKnown = Array.isArray(result.topology?.betti_numbers);
  const betti = result.topology?.betti_numbers ?? [];
  const bettiText = (i: number): string => (homologyKnown ? String(betti[i] ?? 0) : "—");
  const beta1 = betti[1] ?? 0;
  const beta2 = betti[2] ?? 0;
  const group = (i: number): string => groupText(betti[i] ?? 0, result.topology?.torsion?.[i]);
  const unknownColor = "#989C9E";
  const homologyNote = result.topology?.homology_note ?? "";

  const rows = [
    { name: "Vertices |V|", value: m.num_nodes, color: "#D19E4A", desc: "Cardinality of the vertex set" },
    { name: "Edges |E|", value: m.num_edges, color: "#E2806A", desc: "Cardinality of the edge set" },
    {
      name: "Connected",
      value: m.is_connected ? "Yes ✓" : "No ✗",
      color: m.is_connected ? "#8FA698" : "#E2806A",
      desc: "All vertices reachable from each other",
    },
    {
      name: "β₀ Components",
      value: m.num_connected_components,
      color: m.num_connected_components === 1 ? "#8FA698" : "#D19E4A",
      desc: "0th Betti number — path-connected components",
    },
    {
      name: "β₁ Cycles (Holes)",
      value: bettiText(1),
      color: !homologyKnown || beta1 === 0 ? unknownColor : "#E2806A",
      desc: homologyKnown ? `1st Betti number — 1D loops / tunnels; H₁ ≅ ${group(1)}` : "Not computed — see the homology note",
    },
    {
      name: "β₂ Voids (Bubbles)",
      value: bettiText(2),
      color: !homologyKnown || beta2 === 0 ? unknownColor : "#D19E4A",
      desc: homologyKnown ? `2nd Betti number — 2D enclosed voids; H₂ ≅ ${group(2)}` : "Not computed — see the homology note",
    },
    { name: "Density", value: `${densityPct}%`, color: densityColor, desc: "2|E| / (|V|(|V|−1))  ∈ [0, 1]" },
    { name: "Planar", value: planarLabel, color: planarColor, desc: "Boyer–Myrvold planarity test" },
  ];

  return (
    <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Summary cards */}
      <div style={{ display: "flex", gap: 12 }}>
        {[
          { label: "Nodes", value: m.num_nodes, color: "#D19E4A" },
          { label: "Edges", value: m.num_edges, color: "#E2806A" },
          { label: "Components", value: m.num_connected_components, color: "#8FA698" },
        ].map((s) => (
          <div
            key={s.label}
            style={{
              flex: 1,
              background: "#1C1F21",
              border: "1px solid #2C3133",
              borderRadius: 10,
              padding: "14px 16px",
              textAlign: "center",
            }}
          >
            <div
              style={{
                color: s.color,
                fontSize: 26,
                fontWeight: 700,
                fontFamily: "'Georgia', serif",
                lineHeight: 1,
                marginBottom: 6,
              }}
            >
              {s.value}
            </div>
            <div
              style={{
                color: "#989C9E",
                fontSize: 10,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
              }}
            >
              {s.label}
            </div>
          </div>
        ))}
      </div>

      {/* Graph Family & Metric Classification Strip */}
      {result.topology?.graph_family && (
        <div
          style={{
            background: "#16191B",
            border: "1px solid #2C3133",
            borderRadius: 10,
            padding: "12px 18px",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: 12,
          }}
        >
          <div>
            <span style={{ color: "#989C9E", fontSize: 10, textTransform: "uppercase", letterSpacing: "0.08em" }}>
              Graph Family:{" "}
            </span>
            <span style={{ color: "#D19E4A", fontWeight: 700, fontSize: 13, fontFamily: "'Georgia', serif" }}>
              {result.topology.graph_family.family_name ?? "General Graph"}
            </span>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
            {result.topology.graph_family.is_tree && (
              <span style={{ background: "#8FA69830", color: "#8FA698", border: "1px solid #8FA698", borderRadius: 4, padding: "2px 8px", fontSize: 10, fontWeight: 700 }}>
                TREE
              </span>
            )}
            {result.topology.graph_family.is_bipartite && (
              <span style={{ background: "#D19E4A30", color: "#D19E4A", border: "1px solid #D19E4A", borderRadius: 4, padding: "2px 8px", fontSize: 10, fontWeight: 700 }}>
                BIPARTITE
              </span>
            )}
            {result.topology.graph_family.is_eulerian && (
              <span style={{ background: "#E2806A30", color: "#E2806A", border: "1px solid #E2806A", borderRadius: 4, padding: "2px 8px", fontSize: 10, fontWeight: 700 }}>
                EULERIAN
              </span>
            )}
            {result.topology.graph_family.girth !== null && result.topology.graph_family.girth !== undefined && (
              <span style={{ background: "#2C3133", color: "#E6E4DF", borderRadius: 4, padding: "2px 8px", fontSize: 10, fontFamily: "'Courier New', monospace" }}>
                Girth: {result.topology.graph_family.girth}
              </span>
            )}
            {result.topology.graph_family.diameter !== null && result.topology.graph_family.diameter !== undefined && (
              <span style={{ background: "#2C3133", color: "#E6E4DF", borderRadius: 4, padding: "2px 8px", fontSize: 10, fontFamily: "'Courier New', monospace" }}>
                Diam: {result.topology.graph_family.diameter}
              </span>
            )}
            {result.topology.graph_family.clustering_coefficient !== undefined && (
              <span style={{ background: "#2C3133", color: "#E6E4DF", borderRadius: 4, padding: "2px 8px", fontSize: 10, fontFamily: "'Courier New', monospace" }}>
                Clustering: {result.topology.graph_family.clustering_coefficient}
              </span>
            )}
          </div>
        </div>
      )}

      {/* Density bar */}
      <div
        style={{
          background: "#1C1F21",
          border: "1px solid #2C3133",
          borderRadius: 10,
          padding: "14px 18px",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
          <span
            style={{
              color: "#989C9E",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
              textTransform: "uppercase",
            }}
          >
            Graph Density
          </span>
          <span
            style={{
              color: densityColor,
              fontSize: 12,
              fontWeight: 700,
              fontFamily: "'Courier New', monospace",
            }}
          >
            {densityPct}%
          </span>
        </div>
        <div style={{ height: 6, background: "#2C3133", borderRadius: 3, overflow: "hidden" }}>
          <div
            style={{
              height: "100%",
              width: `${densityPct}%`,
              background: `linear-gradient(90deg, ${densityColor}80, ${densityColor})`,
              borderRadius: 3,
              transition: "width 0.6s ease",
            }}
          />
        </div>
        <div style={{ color: "#989C9E", fontSize: 10, marginTop: 6 }}>
          2|E| / (|V|(|V|−1)) — 0 = empty, 1 = complete graph
        </div>
      </div>

      {/* Invariants table */}
      <div
        style={{
          border: "1px solid #2C3133",
          borderRadius: 10,
          background: "#1C1F21",
          overflow: "hidden",
        }}
      >
        <div
          style={{
            padding: "10px 16px",
            borderBottom: "1px solid #2C3133",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            background: "#16191B",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <span style={{ color: "#989C9E", fontSize: 10, letterSpacing: "0.08em", fontWeight: 700, textTransform: "uppercase" }}>
              Topological Invariants Ledger
            </span>
            {(result._cacheStatus || result._latencyMs !== undefined) && (
              <span
                style={{
                  background: result._cacheStatus === "HIT" ? "#8FA69830" : "#2C313380",
                  border: `1px solid ${result._cacheStatus === "HIT" ? "#8FA698" : "#2C3133"}`,
                  borderRadius: 4,
                  padding: "2px 7px",
                  fontSize: 9,
                  fontFamily: "'Courier New', monospace",
                  fontWeight: 700,
                  color: result._cacheStatus === "HIT" ? "#8FA698" : "#989C9E",
                }}
                title="Response served from sub-millisecond calculation cache"
              >
                {result._cacheStatus === "HIT" ? "⚡ CACHE HIT" : "⚡ COMPUTED"}{" "}
                {result._latencyMs?.toFixed(1)}ms
              </span>
            )}
          </div>
          <button
            onClick={() => {
              const tableRows = rows.map((r) => ({
                name: r.name,
                formula: r.name.includes("|V|") ? "|V|" : r.name.includes("|E|") ? "|E|" : r.name.includes("β₀") ? "\\beta_0" : r.name.includes("β₁") ? "\\beta_1" : r.name.includes("β₂") ? "\\beta_2" : r.name,
                value: String(r.value),
              }));
              const tex = generateLaTeXTable("Graph_Invariants", tableRows);
              navigator.clipboard.writeText(tex);
              setCopiedLatex(true);
              setTimeout(() => setCopiedLatex(false), 2000);
            }}
            style={{
              background: copiedLatex ? "#8FA698" : "#2C313380",
              border: "1px solid #2C3133",
              borderRadius: 5,
              color: copiedLatex ? "#141617" : "#E6E4DF",
              fontSize: 10,
              fontWeight: 700,
              padding: "4px 10px",
              cursor: "pointer",
              fontFamily: "'Courier New', monospace",
              transition: "all 0.2s ease",
            }}
          >
            {copiedLatex ? "✓ COPIED LATEX" : "📋 COPY LATEX"}
          </button>
        </div>
        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
          <thead>
            <tr style={{ borderBottom: "1px solid #2C3133" }}>
              {["Invariant", "Value", "Mathematical Meaning"].map((h) => (
                <th
                  key={h}
                  style={{
                    padding: "10px 14px",
                    color: "#989C9E",
                    fontWeight: 600,
                    fontSize: 10,
                    letterSpacing: "0.08em",
                    textAlign: "left",
                    textTransform: "uppercase",
                  }}
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr
                key={row.name}
                style={{
                  borderBottom: i < rows.length - 1 ? "1px solid #2C3133" : "none",
                  transition: "background 0.1s",
                }}
                onMouseEnter={(e) => {
                  (e.currentTarget as HTMLTableRowElement).style.background = "#22262850";
                }}
                onMouseLeave={(e) => {
                  (e.currentTarget as HTMLTableRowElement).style.background = "transparent";
                }}
              >
                <td
                  style={{
                    padding: "11px 14px",
                    color: "#E6E4DF",
                    fontWeight: 500,
                    whiteSpace: "nowrap",
                  }}
                >
                  {row.name}
                </td>
                <td style={{ padding: "11px 14px" }}>
                  <span
                    style={{
                      background: "#2C3133",
                      color: row.color,
                      borderRadius: 5,
                      padding: "3px 10px",
                      fontFamily: "'Courier New', monospace",
                      fontSize: 12,
                      fontWeight: 700,
                      whiteSpace: "nowrap",
                    }}
                  >
                    {String(row.value)}
                  </span>
                </td>
                <td style={{ padding: "11px 14px", color: "#989C9E", fontSize: 11, lineHeight: 1.5 }}>
                  {row.desc}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* ── 3D Force-Directed Graph ─────────────────────────────── */}
      <div
        style={{
          border: "1px solid #2C3133",
          borderRadius: 10,
          background: "#0F1113",
          padding: "14px 14px 10px",
        }}
      >
        {/* Header row with title + toggle */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: 10,
          }}
        >
          <div
            style={{
              color: "#989C9E",
              fontSize: 9,
              letterSpacing: "0.08em",
              textTransform: "uppercase",
            }}
          >
            1-Skeleton · 3D Force Graph (WebGL)
          </div>
          {/* View Mode Toggle — premium segmented control */}
          <div
            role="group"
            aria-label="View mode"
            id="view-mode-toggle"
            style={{
              display: "flex",
              background: "#1C1F21",
              border: "1px solid #2C3133",
              borderRadius: 8,
              padding: 3,
              gap: 2,
            }}
          >
            {(["spectral", "saliency"] as const).map((mode) => {
              const isActive = viewMode === mode;
              const labels: Record<string, string> = {
                spectral: "⟡ Spectral Clusters",
                saliency: "◈ Gradient Saliency",
              };
              return (
                <button
                  key={mode}
                  id={`view-toggle-${mode}`}
                  type="button"
                  aria-pressed={isActive}
                  onClick={() => setViewMode(mode)}
                  style={{
                    background: isActive
                      ? mode === "saliency"
                        ? "#E2806A"
                        : "#8FA698"
                      : "transparent",
                    border: "none",
                    borderRadius: 6,
                    color: isActive ? "#141617" : "#989C9E",
                    cursor: "pointer",
                    fontSize: 10,
                    fontWeight: isActive ? 700 : 400,
                    letterSpacing: "0.04em",
                    padding: "5px 12px",
                    transition: "all 0.2s ease",
                    whiteSpace: "nowrap",
                  }}
                  onMouseEnter={(e) => {
                    if (!isActive)
                      (e.currentTarget as HTMLButtonElement).style.color = "#E6E4DF";
                  }}
                  onMouseLeave={(e) => {
                    if (!isActive)
                      (e.currentTarget as HTMLButtonElement).style.color = "#989C9E";
                  }}
                >
                  {labels[mode]}
                </button>
              );
            })}
          </div>
        </div>
        {/* Active view legend pill */}
        <div style={{ marginBottom: 8 }}>
          {viewMode === "spectral" ? (
            <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
              {[
                { color: "#E2806A", label: "Partition A  (Fiedler > 0)" },
                { color: "#8FA698", label: "Partition B  (Fiedler < 0)" },
                { color: "#D19E4A", label: "Bridge / Isolated" },
              ].map(({ color, label }) => (
                <span
                  key={label}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 5,
                    fontSize: 9,
                    color: "#989C9E",
                    letterSpacing: "0.04em",
                  }}
                >
                  <span
                    style={{
                      width: 7,
                      height: 7,
                      borderRadius: "50%",
                      background: color,
                      display: "inline-block",
                      flexShrink: 0,
                    }}
                  />
                  {label}
                </span>
              ))}
            </div>
          ) : (
            <div style={{ display: "flex", gap: 12, alignItems: "center" }}>
              {[
                { color: "#E2806A", label: "High Saliency  (> 0.6)" },
                { color: "#D19E4A", label: "Moderate  (0.3–0.6)" },
                { color: "#989C9E", label: "Low  (< 0.3)" },
              ].map(({ color, label }) => (
                <span
                  key={label}
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: 5,
                    fontSize: 9,
                    color: "#989C9E",
                    letterSpacing: "0.04em",
                  }}
                >
                  <span
                    style={{
                      width: 7,
                      height: 7,
                      borderRadius: "50%",
                      background: color,
                      display: "inline-block",
                      flexShrink: 0,
                    }}
                  />
                  {label}
                </span>
              ))}
              <span
                style={{ fontSize: 9, color: "#989C9E", marginLeft: 4 }}
                title={playgroundSaliency ? undefined : result.topology?.saliency_method || undefined}
              >
                {playgroundSaliency
                  ? "· node size ∝ gradient saliency from the GNN playground (untrained model)"
                  : `· node size ∝ two-step random-walk in-flow${result.topology?.saliency_note ? ` — ${result.topology.saliency_note}` : ""}`}
              </span>
            </div>
          )}
        </div>
        <GraphVisualizer
          nodes={result.nodes}
          edges={result.edges}
          deletedEdges={deletedEdges}
          fiedlerVector={result.topology?.fiedler_vector}
          saliencyScores={playgroundSaliency ?? result.topology?.saliency_scores}
          viewMode={viewMode}
          height={380}
          onEdgeRemove={onEdgeRemove}
        />
      </div>

      {/* ── Spectral + Betti Stats Grid ─────────────────────────── */}
      {result.topology && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12 }}>
          {/* Algebraic Connectivity */}
          <div
            style={{
              background: "#1C1F21",
              border: "1px solid #2C3133",
              borderRadius: 10,
              padding: "14px 18px",
            }}
          >
            <div
              style={{
                color: "#989C9E",
                fontSize: 9,
                fontWeight: 600,
                letterSpacing: "0.1em",
                textTransform: "uppercase",
                marginBottom: 8,
              }}
            >
              Algebraic Connectivity  λ₂
            </div>
            <div
              style={{
                color: "#D19E4A",
                fontSize: 22,
                fontWeight: 700,
                fontFamily: "'Georgia', serif",
                marginBottom: 4,
              }}
            >
              {result.topology.algebraic_connectivity.toFixed(4)}
            </div>
            <div style={{ color: "#989C9E", fontSize: 10, lineHeight: 1.6 }}>
              λ₂ = 0 → disconnected graph
              <br />
              λ₂ ↑ → more robust connectivity
            </div>
          </div>

          {/* Laplacian Spectrum */}
          <div
            style={{
              background: "#1C1F21",
              border: "1px solid #2C3133",
              borderRadius: 10,
              padding: "14px 18px",
            }}
          >
            <div
              style={{
                color: "#989C9E",
                fontSize: 9,
                fontWeight: 600,
                letterSpacing: "0.1em",
                textTransform: "uppercase",
                marginBottom: 8,
              }}
            >
              Laplacian Spectrum  (first 5 eigenvalues)
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 8 }}>
              {result.topology.laplacian_eigenvalues.slice(0, 5).map((ev, i) => (
                <span
                  key={i}
                  style={{
                    background: i === 0 ? "#8FA69820" : i === 1 ? "#D19E4A20" : "#2C3133",
                    border: `1px solid ${i === 0 ? "#8FA698" : i === 1 ? "#D19E4A" : "#2C3133"}`,
                    color: i === 0 ? "#8FA698" : i === 1 ? "#D19E4A" : "#E6E4DF",
                    borderRadius: 5,
                    padding: "3px 10px",
                    fontFamily: "'Courier New', monospace",
                    fontSize: 11,
                    fontWeight: 700,
                  }}
                >
                  {ev.toFixed(4)}
                </span>
              ))}
            </div>
            <div style={{ color: "#989C9E", fontSize: 10, lineHeight: 1.6 }}>
              <span style={{ color: "#8FA698" }}>λ₁ = 0</span> always ·{" "}
              <span style={{ color: "#D19E4A" }}>λ₂</span> = Fiedler value
            </div>
          </div>

          {/* Topological Signature (Betti numbers) */}
          <div
            style={{
              background: "#1C1F21",
              border: "1px solid #2C3133",
              borderRadius: 10,
              padding: "14px 18px",
            }}
          >
            <div
              style={{
                color: "#989C9E",
                fontSize: 9,
                fontWeight: 600,
                letterSpacing: "0.1em",
                textTransform: "uppercase",
                marginBottom: 8,
              }}
            >
              Topological Signature (Betti)
            </div>
            <div
              style={{
                fontFamily: "'Georgia', serif",
                fontSize: 13,
                marginBottom: 10,
                color: "#E6E4DF",
                lineHeight: 1.5,
              }}
            >
              <span style={{ color: "#989C9E" }}>(β₀, β₁, β₂) =</span>{" "}
              <span style={{ color: "#D19E4A", fontWeight: 700, fontSize: 18 }}>
                ({bettiText(0)}, {bettiText(1)}, {bettiText(2)})
              </span>
            </div>
            {homologyNote && (
              <p role="note" style={{ color: "#989C9E", fontSize: 10, lineHeight: 1.5, margin: "0 0 8px" }}>
                {homologyNote}
              </p>
            )}
            <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
              {[
                { label: "β₀", desc: "Components", val: bettiText(0), color: homologyKnown ? "#8FA698" : unknownColor },
                {
                  label: "β₁",
                  desc: "1D Holes",
                  val: bettiText(1),
                  color: homologyKnown && beta1 ? "#E2806A" : unknownColor,
                },
                {
                  label: "β₂",
                  desc: "2D Voids",
                  val: bettiText(2),
                  color: homologyKnown && beta2 ? "#D19E4A" : unknownColor,
                },
              ].map(({ label, desc, val, color }) => (
                <div key={label} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span
                    style={{
                      color,
                      fontFamily: "'Courier New', monospace",
                      fontSize: 11,
                      fontWeight: 700,
                      minWidth: 20,
                    }}
                  >
                    {label}
                  </span>
                  <span style={{ color: "#989C9E", fontSize: 10 }}>{desc}</span>
                  <span
                    style={{
                      marginLeft: "auto",
                      background: "#2C3133",
                      color,
                      borderRadius: 4,
                      padding: "1px 8px",
                      fontFamily: "'Courier New', monospace",
                      fontSize: 11,
                      fontWeight: 700,
                    }}
                  >
                    {val}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ── Spectral Expansion & Cheeger Bounds ── */}
      {result.topology?.cheeger_bounds && (
        <div
          style={{
            background: "#1C1F21",
            border: "1px solid #2C3133",
            borderRadius: 10,
            padding: "16px 20px",
          }}
        >
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: 10,
            }}
          >
            <div>
              <div
                style={{
                  color: "#D19E4A",
                  fontSize: 10,
                  fontWeight: 700,
                  letterSpacing: "0.1em",
                  textTransform: "uppercase",
                }}
              >
                Cheeger Conductance Bounds & Spectral Gap
              </div>
              <div style={{ color: "#989C9E", fontSize: 11, marginTop: 2 }}>
                Cheeger Inequality: ν₁ / 2 ≤ h(G) ≤ √(2ν₁)
              </div>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <div
                style={{
                  background: "#2C3133",
                  borderRadius: 6,
                  padding: "4px 10px",
                  fontSize: 11,
                  fontFamily: "'Courier New', monospace",
                  color: "#8FA698",
                  fontWeight: 700,
                }}
              >
                h_lower: {result.topology.cheeger_bounds.lower?.toFixed(4) ?? "0.0000"}
              </div>
              <div
                style={{
                  background: "#2C3133",
                  borderRadius: 6,
                  padding: "4px 10px",
                  fontSize: 11,
                  fontFamily: "'Courier New', monospace",
                  color: "#E2806A",
                  fontWeight: 700,
                }}
              >
                h_upper: {result.topology.cheeger_bounds.upper?.toFixed(4) ?? "0.0000"}
              </div>
            </div>
          </div>
          <div style={{ color: "#E6E4DF", fontSize: 12, fontFamily: "'Georgia', serif" }}>
            Normalized Spectral Gap ν₁ ={" "}
            <span style={{ color: "#D19E4A", fontWeight: 700 }}>
              {result.topology.spectral_gap?.toFixed(4) ?? "0.0000"}
            </span>
          </div>
        </div>
      )}

      {/* ── Simplicial Homology H1 Generators & 2-Simplices ── */}
      {result.topology && (
        <div
          style={{
            background: "#1C1F21",
            border: "1px solid #2C3133",
            borderRadius: 10,
            padding: "16px 20px",
          }}
        >
          <div
            style={{
              color: "#8FA698",
              fontSize: 10,
              fontWeight: 700,
              letterSpacing: "0.1em",
              textTransform: "uppercase",
              marginBottom: 8,
            }}
          >
            Simplicial Complex: 2-Simplices & Non-Bounding Cycle Generators
          </div>
          <div style={{ display: "flex", gap: 16, marginBottom: 12 }}>
            <div style={{ fontSize: 12, color: "#989C9E" }}>
              Filled 2-Simplices (Triangles):{" "}
              <span style={{ color: "#E6E4DF", fontWeight: 700 }}>
                {result.topology.triangles?.length ?? 0}
              </span>
            </div>
            <div style={{ fontSize: 12, color: "#989C9E" }}>
              H₁ over the integers:{" "}
              <span data-testid="h1-group" style={{ color: "#E2806A", fontWeight: 700 }}>
                {homologyKnown ? group(1) : "—"}
              </span>
            </div>
          </div>

          {result.topology.h1_generators && result.topology.h1_generators.length > 0 ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <div style={{ fontSize: 11, color: "#989C9E", marginBottom: 4 }}>
                Independent Non-Bounding 1-Cycle Generators (ker D₁ / im D₂):
              </div>
              {result.topology.h1_generators.map((gen, idx) => (
                <div
                  key={idx}
                  style={{
                    background: "#0F1113",
                    border: "1px solid #2C3133",
                    borderRadius: 6,
                    padding: "6px 12px",
                    fontFamily: "'Courier New', monospace",
                    fontSize: 11,
                    color: "#D19E4A",
                    display: "flex",
                    alignItems: "center",
                    gap: 8,
                  }}
                >
                  <span style={{ color: "#989C9E" }}>Generator #{idx + 1}:</span>
                  <span>[{gen.join(" → ")} → {gen[0]}]</span>
                </div>
              ))}
            </div>
          ) : (
            <div style={{ fontSize: 11, color: "#989C9E", fontStyle: "italic" }}>
              {!homologyKnown || beta1 > 0
                ? "The cycle generators were not computed."
                : result.topology.torsion?.[1]?.length
                  ? "Every cycle is filled by triangles, but some only after going round more than once: that is the torsion."
                  : "Every 1-cycle is filled by triangles: there is no hole."}
            </div>
          )}
        </div>
      )}

      <CertificatesPanel key={JSON.stringify(result.edges)} nodes={result.nodes} edges={result.edges} />

      {/* ── GNN Message Passing & Architecture Playground ── */}
      <GNNPlayground
        nodes={result.nodes}
        edges={result.edges}
        onSaliencyUpdate={(scores) => setGnnSaliency({ result, scores })}
      />

      {/* ── Mathematical Frontiers (Ihara Zeta & Ollivier-Ricci Curvature) ── */}
      <FrontiersInspector
        nodes={result.nodes}
        edges={result.edges}
        initialIhara={result.topology?.ihara_zeta}
        initialRicci={result.topology?.ricci_curvature}
      />

      {/* ── Professor's Notes (Academic Commentary) ── */}
      <ProfessorNotes domain={domain.id} invariants={result as unknown as Record<string, unknown>} />
    </div>
  );
}
