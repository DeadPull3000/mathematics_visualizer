"use client";

import { useId, useState } from "react";

import type { Provenance } from "@/lib/api";

const LEVELS = {
  exact: { label: "Exact", color: "#8FA698", meaning: "The true answer. Decimals are the true value, rounded for display." },
  numeric: { label: "Numeric", color: "#D19E4A", meaning: "Computed in floating-point arithmetic." },
  heuristic: { label: "Heuristic", color: "#E2806A", meaning: "Sampled, learned or approximate: a hint, not a theorem." },
} as const;

/** How far a value can be trusted, as a word: colour alone would not do. */
export function ExactnessBadge({ exactness }: { exactness: Provenance["exactness"] }) {
  const { label, color, meaning } = LEVELS[exactness];
  return (
    <span
      title={meaning}
      style={{ color, border: `1px solid ${color}`, borderRadius: 4, padding: "1px 6px", fontSize: 10, fontWeight: 700, whiteSpace: "nowrap" }}
    >
      {label}
    </span>
  );
}

const words = (name: string) => name.replace(/[_.]/g, " ");
const scientific = (value: number) => (value === 0 ? "0" : value.toExponential(1));

function duration(seconds: number): string {
  if (seconds >= 1) return `${seconds.toFixed(1)} s`;
  const ms = seconds * 1000;
  return ms >= 1 ? `${ms.toFixed(0)} ms` : "under 1 ms";
}

/** Every part, at any depth, with its path as its name. */
function flatten(parts: Provenance["parts"], prefix = ""): [string, Provenance][] {
  return Object.entries(parts ?? {}).flatMap(([name, part]) => [
    [prefix + words(name), part] as [string, Provenance],
    ...flatten(part.parts, `${prefix}${words(name)} › `),
  ]);
}

function Facts({ provenance }: { provenance: Provenance }) {
  const { algorithm, complexity, error_bound, note, status } = provenance;
  return (
    <>
      <div>{algorithm}</div>
      <div style={{ color: "#989C9E" }}>
        {[
          complexity && `Cost ${complexity}`,
          error_bound != null && `error at most ${scientific(error_bound)}`,
          status === "partial" && "partly computed",
          status === "skipped" && "not computed",
        ]
          .filter(Boolean)
          .join(" · ")}
      </div>
      {note && <div style={{ color: "#D19E4A" }}>{note}</div>}
    </>
  );
}

export interface ProvenancePanelProps {
  provenance: Provenance;
  /** Offered for sampled results: put this seed into the input form. */
  onKeepSeed?: (seed: number) => void;
}

/** How the result on screen was computed: exactness, algorithm, error bound, seed, time and library versions. */
export function ProvenancePanel({ provenance, onKeepSeed }: ProvenancePanelProps) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const { exactness, seed, seconds, libraries, status } = provenance;
  const parts = flatten(provenance.parts);
  return (
    <section
      aria-label="How this was computed"
      style={{ background: "#1C1F21", border: "1px solid #2C3133", borderRadius: 12, padding: "12px 18px", fontSize: 11, lineHeight: 1.7, color: "#C9CCCD" }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <ExactnessBadge exactness={exactness} />
        {status !== "ok" && <span style={{ color: "#E2806A", fontWeight: 600 }}>Incomplete</span>}
        <span>{LEVELS[exactness].meaning}</span>
        {seed != null && (
          <span>
            Seed <code data-testid="result-seed">{seed}</code>
            {onKeepSeed && (
              <button
                type="button"
                onClick={() => onKeepSeed(seed)}
                style={{ marginLeft: 8, background: "transparent", border: "1px solid #2C3133", borderRadius: 4, color: "#E6E4DF", cursor: "pointer", fontSize: 10, padding: "1px 6px" }}
              >
                Keep this seed
              </button>
            )}
          </span>
        )}
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen(!open)}
          style={{ marginLeft: "auto", background: "transparent", border: "none", color: "#D19E4A", cursor: "pointer", fontSize: 11, fontWeight: 600 }}
        >
          {open ? "Hide details" : "How this was computed"}
        </button>
      </div>
      <div id={id} hidden={!open} style={{ marginTop: 10 }}>
        <Facts provenance={provenance} />
        {parts.length > 0 && (
          <dl style={{ margin: "10px 0 0", display: "grid", gap: 8 }}>
            {parts.map(([name, part]) => (
              <div key={name} style={{ borderTop: "1px solid #2C3133", paddingTop: 8 }}>
                <dt style={{ display: "flex", gap: 8, alignItems: "center", fontWeight: 600, color: "#E6E4DF" }}>
                  {name} <ExactnessBadge exactness={part.exactness} />
                </dt>
                <dd style={{ margin: 0 }}>
                  <Facts provenance={part} />
                </dd>
              </div>
            ))}
          </dl>
        )}
        <p style={{ color: "#989C9E", margin: "10px 0 0", borderTop: "1px solid #2C3133", paddingTop: 8 }}>
          {[
            seconds ? `Computed in ${duration(seconds)}` : "",
            ...Object.entries(libraries ?? {}).map(([name, version]) => `${name} ${version}`),
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      </div>
    </section>
  );
}
