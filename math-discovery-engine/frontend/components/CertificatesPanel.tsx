"use client";

import { useMutation } from "@tanstack/react-query";

import { ScrollRegion } from "@/components/ScrollRegion";
import { computeDomain, errorMessage, type CertificateInfo, type CertificatesResponse } from "@/lib/api";
import { graphBody, type GraphEdge, type GraphNode } from "@/lib/graph-text";

const QUESTIONS: Record<CertificateInfo["claim"], [yes: string, no: string]> = {
  connected: ["Connected", "Not connected"],
  acyclic: ["Has no cycle", "Has a cycle"],
  bipartite: ["Bipartite", "Not bipartite"],
  eulerian: ["Has an Euler circuit", "Has no Euler circuit"],
  regular: ["Regular", "Not regular"],
  chordal: ["Chordal", "Not chordal"],
  planar: ["Planar", "Not planar"],
};

const words = (name: string) => name.replace(/_/g, " ").replace(/euler|kuratowski/, (n) => n[0].toUpperCase() + n.slice(1));

function valueText(name: string, value: unknown): string {
  if (Array.isArray(value)) {
    if (value.length === 0) return "none";
    if (value.every((item) => Array.isArray(item))) return value.map((item) => `(${item.join(", ")})`).join(" ");
    return value.join(name === "cycle" || name === "walk" ? " → " : ", ") + (name === "cycle" || name === "walk" ? ` → ${value[0]}` : "");
  }
  if (value !== null && typeof value === "object") {
    return Object.entries(value).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : String(v)}`).join("\n");
  }
  return String(value);
}

function CertificateItem({ certificate }: { certificate: CertificateInfo }) {
  const { claim, holds, kind, witness, explanation } = certificate;
  const color = holds ? "#8FA698" : "#E2806A";
  return (
    <li style={{ background: "#141617", border: "1px solid #2C3133", borderRadius: 8, padding: "10px 14px" }}>
      <div style={{ color, fontSize: 12, fontWeight: 700 }}>{QUESTIONS[claim][holds ? 0 : 1]}</div>
      <p style={{ color: "#C9CCCD", fontSize: 11, lineHeight: 1.6, margin: "4px 0 0" }}>{explanation}</p>
      {Object.keys(witness).length > 0 && (
        <details style={{ marginTop: 6, fontSize: 11 }}>
          <summary style={{ color: "#D19E4A", cursor: "pointer" }}>Show the {words(kind)}</summary>
          <ScrollRegion label={`The ${words(kind)}`} style={{ marginTop: 6, maxHeight: 180 }}>
          <dl style={{ margin: 0 }}>
            {Object.entries(witness).map(([name, value]) => (
              <div key={name}>
                <dt style={{ color: "#989C9E" }}>{words(name)}</dt>
                <dd style={{ margin: "0 0 4px", color: "#E6E4DF", fontFamily: "'Courier New', monospace", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                  {valueText(name, value)}
                </dd>
              </div>
            ))}
          </dl>
          </ScrollRegion>
        </details>
      )}
    </li>
  );
}

/** Proofs of the yes/no answers about the graph on screen: each comes with something a reader can check by hand. */
export function CertificatesPanel({ nodes, edges }: { nodes: GraphNode[]; edges: GraphEdge[] }) {
  const proofs = useMutation({
    mutationFn: async () =>
      (await computeDomain("/api/v1/domains/certificates", graphBody(nodes, edges))) as unknown as CertificatesResponse,
  });
  return (
    <section aria-label="Proofs" style={{ background: "#1C1F21", border: "1px solid #2C3133", borderRadius: 10, padding: "16px 20px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
        <div>
          <h4 style={{ color: "#8FA698", fontSize: 10, fontWeight: 700, letterSpacing: "0.1em", textTransform: "uppercase", margin: 0 }}>
            Proofs
          </h4>
          <p style={{ color: "#989C9E", fontSize: 11, margin: "2px 0 0" }}>
            Evidence for each yes or no answer that you can check by hand.
          </p>
        </div>
        <button
          id="prove-btn"
          type="button"
          onClick={() => proofs.mutate()}
          disabled={proofs.isPending}
          style={{ background: "#2C3133", color: "#E6E4DF", border: "1px solid #989C9E", borderRadius: 6, padding: "6px 14px", fontSize: 11, fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap" }}
        >
          {proofs.isPending ? "Proving…" : "Prove the answers"}
        </button>
      </div>
      {proofs.error && <p role="alert" style={{ color: "#E2806A", fontSize: 11, margin: "10px 0 0" }}>{errorMessage(proofs.error)}</p>}
      {proofs.data && (
        <>
          <ul aria-label="Proved answers" style={{ listStyle: "none", margin: "12px 0 0", padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
            {proofs.data.certificates.map((c) => <CertificateItem key={c.claim} certificate={c} />)}
          </ul>
          {proofs.data.note && <p style={{ color: "#D19E4A", fontSize: 11, margin: "8px 0 0" }}>{proofs.data.note}</p>}
        </>
      )}
    </section>
  );
}
