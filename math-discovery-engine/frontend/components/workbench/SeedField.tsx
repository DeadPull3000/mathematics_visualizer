"use client";

import { useId } from "react";

/** The random seed of a sampled domain. Empty: the server draws one, and the result says which. */
export function SeedField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const id = useId();
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
      <label
        htmlFor={id}
        style={{ color: "#989C9E", fontSize: 10, letterSpacing: "0.06em", fontWeight: 600, textTransform: "uppercase" }}
      >
        Seed
      </label>
      <input
        id={id}
        type="text"
        inputMode="numeric"
        autoComplete="off"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="new each time"
        aria-describedby={`${id}-hint`}
        style={{
          width: 170,
          background: "#0F1113",
          border: "1px solid #2C3133",
          borderRadius: 6,
          color: "#E6E4DF",
          fontSize: 11,
          padding: "6px 8px",
          fontFamily: "'Courier New', monospace",
        }}
      />
      <span id={`${id}-hint`} style={{ color: "#989C9E", fontSize: 10 }}>
        The same seed gives the same sample again.
      </span>
    </div>
  );
}
