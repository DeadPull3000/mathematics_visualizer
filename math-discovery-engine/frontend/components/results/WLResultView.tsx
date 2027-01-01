"use client";

import React, { useMemo } from "react";
import { WLResponse } from "@/lib/api";
import GraphVisualizer from "@/components/GraphVisualizer";

export interface WLResultViewProps {
  wlResult: WLResponse;
  wlStep: number;
  setWlStep: (s: number) => void;
}

export function WLResultView({
  wlResult,
  wlStep,
  setWlStep,
}: WLResultViewProps) {
  const maxSteps = wlResult.wl_steps1.length - 1;
  const ids1 = useMemo(() => wlResult.graph1_nodes.map((n) => n.id), [wlResult.graph1_nodes]);
  const ids2 = useMemo(() => wlResult.graph2_nodes.map((n) => n.id), [wlResult.graph2_nodes]);

  // 1-WL is one-sided: differing colour histograms prove non-isomorphism, but equal histograms prove nothing.
  // The headline therefore comes from the exact verdict, and the WL outcome is reported separately.
  const verdict = wlResult.is_isomorphic;
  const wlBlindSpot = wlResult.wl_indistinguishable && verdict === false;
  const headline =
    verdict === true
      ? "Isomorphic"
      : verdict === false
        ? "Not isomorphic"
        : "Undetermined";
  const wlLine = wlResult.wl_indistinguishable
    ? "1-WL colour refinement could not distinguish these graphs."
    : "1-WL colour refinement separated these graphs.";
  const tone = verdict === true ? "#8FA698" : verdict === false && !wlBlindSpot ? "#E2806A" : "#D19E4A";

  return (
    <div style={{ width: "100%", display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Verdict */}
      <div
        role="status"
        style={{
          background: `${tone}20`,
          border: `1px solid ${tone}`,
          borderRadius: 10,
          padding: "16px 20px",
          textAlign: "center",
        }}
      >
        <div
          style={{
            color: tone,
            fontSize: 20,
            fontWeight: 700,
            letterSpacing: "0.1em",
            textTransform: "uppercase",
          }}
        >
          Result: {headline}
        </div>
        <div style={{ color: "#E6E4DF", fontSize: 12, marginTop: 8 }}>{wlLine}</div>
        {wlBlindSpot && (
          <div style={{ color: "#D19E4A", fontSize: 12, marginTop: 6 }}>
            This pair sits in 1-WL&apos;s blind spot: identical colour refinement, yet no isomorphism exists.
          </div>
        )}
        {wlResult.isomorphism_method && (
          <div style={{ color: "#989C9E", fontSize: 11, marginTop: 6 }}>{wlResult.isomorphism_method}</div>
        )}
      </div>

      {/* Split-screen graphs */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
        <div
          style={{
            border: "1px solid #2C3133",
            borderRadius: 10,
            background: "#0F1113",
            padding: "14px 14px 10px",
          }}
        >
          <div
            style={{
              color: "#989C9E",
              fontSize: 10,
              marginBottom: 10,
              textAlign: "center",
              textTransform: "uppercase",
              letterSpacing: "0.08em",
            }}
          >
            Graph A
          </div>
          <GraphVisualizer
            nodes={ids1}
            edges={wlResult.graph1_edges as (string | number)[][]}
            wlColors={wlResult.wl_steps1[wlStep]}
            viewMode="spectral"
            height={300}
          />
        </div>
        <div
          style={{
            border: "1px solid #2C3133",
            borderRadius: 10,
            background: "#0F1113",
            padding: "14px 14px 10px",
          }}
        >
          <div
            style={{
              color: "#989C9E",
              fontSize: 10,
              marginBottom: 10,
              textAlign: "center",
              textTransform: "uppercase",
              letterSpacing: "0.08em",
            }}
          >
            Graph B
          </div>
          <GraphVisualizer
            nodes={ids2}
            edges={wlResult.graph2_edges as (string | number)[][]}
            wlColors={wlResult.wl_steps2[wlStep]}
            viewMode="spectral"
            height={300}
          />
        </div>
      </div>

      {/* Playback Control */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          background: "#1C1F21",
          border: "1px solid #2C3133",
          borderRadius: 10,
          padding: "14px 20px",
        }}
      >
        <div style={{ color: "#E6E4DF", fontSize: 13, fontWeight: 600 }}>
          WL Iteration Step: <span style={{ color: "#D19E4A" }}>{wlStep}</span> of {maxSteps}
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button
            onClick={() => setWlStep(0)}
            disabled={wlStep === 0}
            style={{
              background: "#2C3133",
              border: "none",
              borderRadius: 6,
              color: wlStep === 0 ? "#989C9E" : "#E6E4DF",
              padding: "6px 14px",
              cursor: wlStep === 0 ? "not-allowed" : "pointer",
              transition: "all 0.15s",
            }}
          >
            Reset
          </button>
          <button
            onClick={() => setWlStep(wlStep + 1)}
            disabled={wlStep >= maxSteps}
            style={{
              background: wlStep >= maxSteps ? "#2C3133" : "#D19E4A",
              border: "none",
              borderRadius: 6,
              color: wlStep >= maxSteps ? "#989C9E" : "#111315",
              padding: "6px 14px",
              fontWeight: 600,
              cursor: wlStep >= maxSteps ? "not-allowed" : "pointer",
              transition: "all 0.15s",
            }}
          >
            Next Iteration
          </button>
        </div>
      </div>
    </div>
  );
}
