"use client";

import { useId } from "react";

import type { InputPanelProps } from "./registry";
import { SeedField } from "./SeedField";

const PRESETS = [50, 100, 200, 500];

/** Sample count for the batch explorer: a slider and presets. */
export function BatchConfig({ domain, state, dispatch }: InputPanelProps) {
  const samples = state.inputs.batch.samples;
  const sliderId = useId();
  const setSamples = (value: number) => dispatch({ type: "input", slice: "batch", patch: { samples: value } });
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <p style={{ color: "#989C9E", fontSize: 11, lineHeight: 1.7, margin: 0 }}>
        Generates a random ensemble of Erdős-Rényi graphs G(N,&nbsp;p) with N&nbsp;∈&nbsp;[5,&nbsp;30] and
        p&nbsp;∈&nbsp;[0.05,&nbsp;0.95], then computes their topological invariants for scatter analysis.
      </p>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          <label
            htmlFor={sliderId}
            style={{ color: "#989C9E", fontSize: 10, letterSpacing: "0.06em", fontWeight: 600, textTransform: "uppercase" }}
          >
            Sample Count
          </label>
          <output
            htmlFor={sliderId}
            style={{ color: domain.color, fontFamily: "'Courier New', monospace", fontSize: 14, fontWeight: 700 }}
          >
            {samples}
          </output>
        </div>
        <input
          id={sliderId}
          type="range"
          min={20}
          max={500}
          step={10}
          value={samples}
          onChange={(e) => setSamples(Number(e.target.value))}
          style={{ width: "100%", accentColor: domain.color }}
        />
        <div aria-hidden="true" style={{ display: "flex", justifyContent: "space-between", color: "#989C9E", fontSize: 9 }}>
          <span>20</span>
          <span>500</span>
        </div>
      </div>
      <div role="group" aria-label="Sample count presets" style={{ display: "flex", gap: 8 }}>
        {PRESETS.map((n) => (
          <button
            key={n}
            type="button"
            aria-pressed={samples === n}
            onClick={() => setSamples(n)}
            style={{
              flex: 1,
              background: samples === n ? `${domain.color}30` : "#111315",
              border: `1px solid ${samples === n ? domain.color : "#2C3133"}`,
              borderRadius: 7,
              padding: "6px 0",
              color: samples === n ? domain.color : "#989C9E",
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
      <SeedField
        value={state.inputs.batch.seed}
        onChange={(seed) => dispatch({ type: "input", slice: "batch", patch: { seed } })}
      />
      <div style={{ background: "#111315", border: "1px solid #2C3133", borderRadius: 8, padding: "10px 14px", fontSize: 10, lineHeight: 1.9, color: "#8A8F92" }}>
        <span style={{ color: "#B8BCBE", fontWeight: 600 }}>Scatter axes</span>
        {"  "}
        X: <code style={{ color: "#E6E4DF" }}>density ρ</code>
        {"  ·  "}
        Y: <code style={{ color: "#E6E4DF" }}>algebraic connectivity λ₂</code>
        <br />
        <span style={{ color: "#E2806A" }} aria-hidden="true">●</span> Connected (β₀=1){"  "}
        <span style={{ color: "#8FA698" }} aria-hidden="true">●</span> Disconnected (β₀&gt;1)
      </div>
    </div>
  );
}
