"use client";

import React from "react";
import { BESPOKE_RENDERERS, Domain } from "@/types/domain";
import { InvariantsTable } from "@/components/generic";
import { OracleResponse } from "@/lib/api";
import {
  MathResponse,
  KnotResponse,
  ManifoldResponse,
  CircuitResponse,
  AlgebraicResponse,
  BatchDataPoint,
  TDAResponse,
  WLResponse,
} from "@/lib/api";
import { ViewMode } from "@/components/GraphVisualizer";
import {
  EmptyMicroscope,
  ResultView,
  AlgebraicResultView,
  CircuitResultView,
  ManifoldResultView,
  KnotResultView,
  TDAResultView,
  WLResultView,
} from "@/components/results";
import BatchVisualizer from "@/components/BatchVisualizer";

export interface MicroscopeProps {
  result: MathResponse | null;
  knotResult: KnotResponse | null;
  manifoldResult: ManifoldResponse | null;
  circuitResult: CircuitResponse | null;
  algebraicResult: AlgebraicResponse | null;
  batchData: BatchDataPoint[] | null;
  tdaResult: TDAResponse | null;
  wlResult: WLResponse | null;
  /** Result of a domain without a bespoke view, shown as a table built from its result schema. */
  genericResult?: Record<string, unknown> | null;
  wlStep: number;
  setWlStep: (s: number) => void;
  conjectures: string[] | null;
  oracleResult?: OracleResponse | null;
  domain: Domain;
  error: string | null;
  viewMode: ViewMode;
  setViewMode: (m: ViewMode) => void;
  onEdgeRemove?: (source: string | number, target: string | number) => void;
  onNodeRemove?: (nodeId: string | number) => void;
  perturbationCount?: number;
  deletedEdges?: (string | number)[][];
}

export function Microscope({
  result,
  knotResult,
  manifoldResult,
  circuitResult,
  algebraicResult,
  batchData,
  tdaResult,
  wlResult,
  genericResult = null,
  wlStep,
  setWlStep,
  conjectures,
  oracleResult,
  domain,
  error,
  viewMode,
  setViewMode,
  onEdgeRemove,
  onNodeRemove,
  perturbationCount,
  deletedEdges,
}: MicroscopeProps) {
  // Views are chosen by the manifest's renderer kind, not by domain id.
  const isKnotDomain = domain.renderer === "knot-3d";
  const isSurfaceDomain = domain.renderer === "surface-mesh";
  const isCircuitDomain = domain.renderer === "circuit-dag";
  const isAlgebraicDomain = domain.renderer === "isosurface";
  const isBatchDomain = domain.renderer === "dataset";
  const isTDADomain = domain.renderer === "point-cloud";
  const isWLDomain = domain.renderer === "graph-pair";
  const isGenericDomain = !BESPOKE_RENDERERS.has(domain.renderer);
  const hasResult = !!(
    result ||
    knotResult ||
    manifoldResult ||
    circuitResult ||
    algebraicResult ||
    batchData ||
    tdaResult ||
    wlResult ||
    genericResult
  );

  return (
    <div
      style={{
        background: "#111315",
        border: "1px solid #2C3133",
        borderRadius: 12,
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
        minHeight: 400,
      }}
    >
      <div
        style={{
          padding: "12px 18px",
          borderBottom: "1px solid #2C3133",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexShrink: 0,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ color: domain.color, fontSize: 14 }}>◉</span>
          <span
            style={{
              color: "#E6E4DF",
              fontSize: 12,
              fontWeight: 600,
              letterSpacing: "0.06em",
            }}
          >
            {isBatchDomain
              ? "BATCH ANALYSIS"
              : isWLDomain
              ? "TWIN TEST RESULTS"
              : "STRUCTURE MICROSCOPE"}
          </span>
        </div>
        {result &&
          !isKnotDomain &&
          !isSurfaceDomain &&
          !isCircuitDomain &&
          !isAlgebraicDomain &&
          !isBatchDomain &&
          !isTDADomain &&
          !isWLDomain && (
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span
                style={{
                  background: "#8FA69820",
                  border: "1px solid #8FA698",
                  color: "#8FA698",
                  borderRadius: 6,
                  padding: "2px 10px",
                  fontSize: 10,
                  fontWeight: 600,
                  letterSpacing: "0.08em",
                }}
              >
                {result.metadata.num_nodes}V · {result.metadata.num_edges}E
              </span>
              {perturbationCount !== undefined && perturbationCount > 0 && (
                <span
                  title={`${perturbationCount} edge${
                    perturbationCount === 1 ? "" : "s"
                  } removed by interactive perturbation`}
                  style={{
                    background: "#E2806A20",
                    border: "1px solid #E2806A",
                    color: "#E2806A",
                    borderRadius: 6,
                    padding: "2px 10px",
                    fontSize: 10,
                    fontWeight: 600,
                    letterSpacing: "0.08em",
                    animation: "pulse 1.8s ease-in-out 1",
                  }}
                >
                  −{perturbationCount}E perturbed
                </span>
              )}
            </div>
          )}
        {knotResult && isKnotDomain && (
          <span
            style={{
              background: `${domain.color}20`,
              border: `1px solid ${domain.color}`,
              color: domain.color,
              borderRadius: 6,
              padding: "2px 10px",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
            }}
          >
            Torus Knot · {knotResult.nodes.length} pts
          </span>
        )}
        {manifoldResult && isSurfaceDomain && (
          <span
            style={{
              background: `${domain.color}20`,
              border: `1px solid ${domain.color}`,
              color: domain.color,
              borderRadius: 6,
              padding: "2px 10px",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
            }}
          >
            {manifoldResult.nodes.length}V · χ ={" "}
            {manifoldResult.invariants.euler_characteristic}
          </span>
        )}
        {circuitResult && isCircuitDomain && (
          <span
            style={{
              background: `${domain.color}20`,
              border: `1px solid ${domain.color}`,
              color: domain.color,
              borderRadius: 6,
              padding: "2px 10px",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
            }}
          >
            Depth {circuitResult.invariants.depth} · {circuitResult.invariants.num_gates} gates
          </span>
        )}
        {algebraicResult && isAlgebraicDomain && (
          <span
            style={{
              background: `${domain.color}20`,
              border: `1px solid ${domain.color}`,
              color: domain.color,
              borderRadius: 6,
              padding: "2px 10px",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
            }}
          >
            {algebraicResult.invariants.num_vertices.toLocaleString()}V ·{" "}
            {algebraicResult.invariants.num_faces.toLocaleString()}F
          </span>
        )}
        {batchData && isBatchDomain && (
          <span
            style={{
              background: `${domain.color}20`,
              border: `1px solid ${domain.color}`,
              color: domain.color,
              borderRadius: 6,
              padding: "2px 10px",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
            }}
          >
            Samples: {batchData.length}
          </span>
        )}
        {tdaResult && isTDADomain && (
          <span
            style={{
              background: `${domain.color}20`,
              border: `1px solid ${domain.color}`,
              color: domain.color,
              borderRadius: 6,
              padding: "2px 10px",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
            }}
          >
            TDA · {tdaResult.nodes.length} pts · H₁: {tdaResult.barcodes?.H1?.length ?? 0} loops
          </span>
        )}
        {wlResult && isWLDomain && (
          <span
            style={{
              background: `${domain.color}20`,
              border: `1px solid ${domain.color}`,
              color: domain.color,
              borderRadius: 6,
              padding: "2px 10px",
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: "0.08em",
            }}
          >
            Twin Test
          </span>
        )}
      </div>
      <div
        style={{
          flex: 1,
          display: "flex",
          alignItems: error || !hasResult ? "center" : "flex-start",
          justifyContent: error || !hasResult ? "center" : "flex-start",
          padding: 24,
          overflowY: "auto",
        }}
      >
        {error ? (
          <div role="alert" style={{ textAlign: "center", maxWidth: 420 }}>
            <div aria-hidden="true" style={{ fontSize: 32, marginBottom: 12 }}>⚠</div>
            <div
              style={{
                color: "#E2806A",
                fontSize: 14,
                fontWeight: 600,
                marginBottom: 10,
              }}
            >
              Parse / Computation Error
            </div>
            <div
              style={{
                color: "#989C9E",
                fontSize: 12,
                lineHeight: 1.7,
                background: "#1C1F21",
                border: "1px solid #E2806A30",
                borderRadius: 8,
                padding: "12px 16px",
                fontFamily: "'Courier New', monospace",
                textAlign: "left",
              }}
            >
              {error}
            </div>
          </div>
        ) : isSurfaceDomain ? (
          manifoldResult ? (
            <ManifoldResultView
              manifoldResult={manifoldResult}
              domain={domain}
              viewMode={viewMode}
              setViewMode={setViewMode}
              onNodeRemove={onNodeRemove}
            />
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : isKnotDomain ? (
          knotResult ? (
            <KnotResultView
              knotResult={knotResult}
              domain={domain}
              viewMode={viewMode}
              setViewMode={setViewMode}
            />
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : isCircuitDomain ? (
          circuitResult ? (
            <CircuitResultView
              circuitResult={circuitResult}
              domain={domain}
              viewMode={viewMode}
              setViewMode={setViewMode}
            />
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : isAlgebraicDomain ? (
          algebraicResult ? (
            <AlgebraicResultView
              algebraicResult={algebraicResult}
              domain={domain}
              viewMode={viewMode}
              setViewMode={setViewMode}
            />
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : isBatchDomain ? (
          batchData ? (
            <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: 20 }}>
              {/* Conjectures & Anomaly Oracle card */}
              {((conjectures && conjectures.length > 0) || (oracleResult && (oracleResult.conjectures.length > 0 || (oracleResult.anomalies && oracleResult.anomalies.length > 0)))) && (
                <div
                  style={{
                    background: "linear-gradient(135deg, #1C1F21, #141617)",
                    border: "1px solid #D19E4A66",
                    borderRadius: 12,
                    padding: "20px 24px",
                    boxShadow: "0 0 40px #D19E4A15, inset 0 1px 0 #D19E4A22",
                    display: "flex",
                    flexDirection: "column",
                    gap: 16,
                  }}
                >
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: 10,
                      borderBottom: "1px solid #2C3133",
                      paddingBottom: 12,
                    }}
                  >
                    <span style={{ fontSize: 18 }}>🔮</span>
                    <div>
                      <div
                        style={{
                          color: "#D19E4A",
                          fontSize: 11,
                          fontWeight: 700,
                          letterSpacing: "0.14em",
                          textTransform: "uppercase",
                        }}
                      >
                        Conjecture Oracle & Anomaly Detector
                      </div>
                      <div style={{ color: "#989C9E", fontSize: 10, marginTop: 2 }}>
                        Automated SVD Null-Space Theorem Extraction & Isolation Forest Outlier Analysis
                      </div>
                    </div>
                    <div style={{ flex: 1 }} />
                    <span
                      style={{
                        background: "#D19E4A20",
                        color: "#D19E4A",
                        border: "1px solid #D19E4A40",
                        borderRadius: 4,
                        padding: "2px 8px",
                        fontSize: 9,
                        fontFamily: "'Courier New', monospace",
                        fontWeight: 700,
                      }}
                    >
                      Confidence: 100% (SVD Null Space)
                    </span>
                  </div>

                  {/* Linear & Polynomial Theorems */}
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    <div style={{ color: "#8FA698", fontSize: 10, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                      Discovered Algebraic Invariant Laws
                    </div>
                    {(oracleResult?.conjectures ?? conjectures ?? []).map((c, i) => (
                      <div
                        key={i}
                        style={{
                          background: "#0F1113",
                          border: "1px solid #2C3133",
                          borderRadius: 8,
                          padding: "12px 16px",
                          display: "flex",
                          alignItems: "center",
                          gap: 14,
                        }}
                      >
                        <span
                          style={{
                            color: "#D19E4A",
                            fontSize: 10,
                            fontWeight: 700,
                            fontFamily: "'Courier New', monospace",
                            flexShrink: 0,
                          }}
                        >
                          Law {(i + 1).toString().padStart(2, "0")}
                        </span>
                        <span
                          style={{
                            color: "#E6E4DF",
                            fontFamily: "'Courier New', monospace",
                            fontSize: 14,
                            fontWeight: 600,
                            letterSpacing: "0.03em",
                            wordBreak: "break-all",
                          }}
                        >
                          {c}
                        </span>
                      </div>
                    ))}
                  </div>

                  {/* Isolation Forest Anomalies */}
                  {oracleResult?.anomalies && oracleResult.anomalies.length > 0 && (
                    <div style={{ display: "flex", flexDirection: "column", gap: 8, marginTop: 4 }}>
                      <div style={{ color: "#E2806A", fontSize: 10, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.08em" }}>
                        Detected Structural Anomalies (Isolation Forest Outliers)
                      </div>
                      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                        {oracleResult.anomalies.map((anom) => (
                          <div
                            key={anom.id}
                            style={{
                              background: "#16191B",
                              border: "1px solid #E2806A50",
                              borderRadius: 6,
                              padding: "10px 12px",
                              display: "flex",
                              flexDirection: "column",
                              gap: 4,
                            }}
                          >
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                              <span style={{ color: "#E6E4DF", fontWeight: 700, fontSize: 11 }}>
                                Graph #{anom.id}
                              </span>
                              <span style={{ color: "#E2806A", fontSize: 10, fontFamily: "'Courier New', monospace" }}>
                                Score: {anom.anomaly_score.toFixed(3)}
                              </span>
                            </div>
                            <div style={{ color: "#D19E4A", fontSize: 10, fontStyle: "italic" }}>
                              {anom.reason}
                            </div>
                            <div style={{ color: "#989C9E", fontSize: 9, fontFamily: "'Courier New', monospace" }}>
                              |V|={anom.vertices} · |E|={anom.edges} · ρ={anom.density.toFixed(2)} · β₀={anom.betti_0}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  <div
                    style={{
                      color: "#989C9E",
                      fontSize: 9,
                      letterSpacing: "0.06em",
                      textAlign: "right",
                    }}
                  >
                    Resolved across {batchData.length} sampled graphs via SVD Null Space & Isolation Forest
                  </div>
                </div>
              )}
              <BatchVisualizer data={batchData} />
            </div>
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : isTDADomain ? (
          tdaResult ? (
            <TDAResultView tdaResult={tdaResult} domain={domain} />
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : isWLDomain ? (
          wlResult ? (
            <WLResultView wlResult={wlResult} wlStep={wlStep} setWlStep={setWlStep} />
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : isGenericDomain ? (
          genericResult && domain.manifest ? (
            <InvariantsTable manifest={domain.manifest} result={genericResult} color={domain.color} />
          ) : (
            <EmptyMicroscope domain={domain} />
          )
        ) : result ? (
          <ResultView
            result={result}
            domain={domain}
            viewMode={viewMode}
            setViewMode={setViewMode}
            onEdgeRemove={onEdgeRemove}
            deletedEdges={deletedEdges}
          />
        ) : (
          <EmptyMicroscope domain={domain} />
        )}
      </div>
    </div>
  );
}
export default Microscope;
