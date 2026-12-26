"use client";

import React from "react";

import type { DomainManifest } from "@/lib/api";
import { describeProperty, latexToText, type JsonSchema } from "./schema";
import { ScrollRegion } from "@/components/ScrollRegion";

export interface InvariantsTableProps {
  manifest: DomainManifest;
  result: Record<string, unknown>;
  color: string;
}

/** Fields the client adds, or that the header shows. */
const HIDDEN = new Set(["_cacheStatus", "_latencyMs", "status", "note", "exactness"]);

type PolynomialLike = { degree: number; coefficients: string[]; factored_latex: string; latex: string };

function isPolynomial(value: unknown): value is PolynomialLike {
  return typeof value === "object" && value !== null && "factored_latex" in value && "coefficients" in value;
}

/**
 * Any domain's result as a table, labelled from its result schema. Polynomials
 * (objects with coefficients and a factored form) are shown factored, with the
 * expanded coefficients on demand; other structures as JSON.
 */
export function InvariantsTable({ manifest, result, color }: InvariantsTableProps) {
  const root = manifest.result_schema as JsonSchema;
  const properties = root.properties ?? {};
  const status = typeof result.status === "string" ? result.status : null;
  const note = typeof result.note === "string" ? result.note : "";
  const exactness = typeof result.exactness === "string" ? result.exactness : null;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16, padding: 20 }}>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <span style={{ color, fontFamily: "'Georgia', serif", fontSize: 16, fontWeight: 700 }}>{manifest.name}</span>
        {exactness && <Badge color="#8FA698">{exactness}</Badge>}
        {status && status !== "ok" && <Badge color="#D19E4A">{status}</Badge>}
      </div>
      {note && (
        <p role="note" style={{ color: "#D19E4A", fontSize: 12, lineHeight: 1.6, margin: 0 }}>
          {note}
        </p>
      )}
      <table style={{ borderCollapse: "collapse", width: "100%", fontSize: 13 }}>
        <tbody>
          {Object.entries(result)
            .filter(([key]) => !HIDDEN.has(key))
            .map(([key, value]) => {
              const { label, description } = describeProperty(key, properties[key] ?? {});
              return (
                <tr key={key} style={{ borderTop: "1px solid #2C3133", verticalAlign: "top" }}>
                  <th scope="row" style={{ color: "#989C9E", fontWeight: 500, padding: "10px 12px 10px 0", textAlign: "left", width: "30%" }}>
                    {label}
                    {description && (
                      <div style={{ color: "#989C9E", fontSize: 11, fontWeight: 400, marginTop: 2 }}>{description}</div>
                    )}
                  </th>
                  <td style={{ color: "#E6E4DF", padding: "10px 0" }}>
                    <Value value={value} />
                  </td>
                </tr>
              );
            })}
        </tbody>
      </table>
    </div>
  );
}

function Value({ value }: { value: unknown }) {
  if (value === null || value === undefined) return <span style={{ color: "#989C9E" }}>not computed</span>;
  if (isPolynomial(value)) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
        <code style={{ fontFamily: "'Courier New', monospace", fontSize: 14, wordBreak: "break-word" }}>
          {latexToText(value.factored_latex)}
        </code>
        <details>
          <summary style={{ color: "#989C9E", cursor: "pointer", fontSize: 11 }}>
            Degree {value.degree}: expanded form and coefficients
          </summary>
          <code style={{ display: "block", fontFamily: "'Courier New', monospace", fontSize: 12, marginTop: 6, wordBreak: "break-word" }}>
            {latexToText(value.latex)}
          </code>
          <code style={{ display: "block", color: "#989C9E", fontFamily: "'Courier New', monospace", fontSize: 11, marginTop: 6, wordBreak: "break-word" }}>
            [{value.coefficients.join(", ")}]
          </code>
        </details>
      </div>
    );
  }
  if (typeof value === "object") {
    const text = JSON.stringify(value, null, 2);
    return (
      <ScrollRegion label="Value as JSON" style={{ maxHeight: 240 }}>
        <pre style={{ fontFamily: "'Courier New', monospace", fontSize: 11, margin: 0, whiteSpace: "pre-wrap" }}>
          {text.length > 4000 ? `${text.slice(0, 4000)}…` : text}
        </pre>
      </ScrollRegion>
    );
  }
  return <span style={{ fontFamily: "'Courier New', monospace", wordBreak: "break-all" }}>{String(value)}</span>;
}

function Badge({ color, children }: { color: string; children: React.ReactNode }) {
  return (
    <span
      style={{
        border: `1px solid ${color}`,
        borderRadius: 4,
        color,
        fontSize: 10,
        fontWeight: 700,
        letterSpacing: "0.08em",
        padding: "2px 6px",
        textTransform: "uppercase",
      }}
    >
      {children}
    </span>
  );
}
