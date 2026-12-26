"use client";

import type { BatchAnomaly, ConjecturedLaw, OracleResponse } from "@/lib/api";

const mono = "'Courier New', monospace";
const heading = { fontSize: 10, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.08em", margin: 0 } as const;
const count = (n: number, one: string, many: string) => `${n.toLocaleString("en")} ${n === 1 ? one : many}`;

function LawItem({ law }: { law: ConjecturedLaw }) {
  const { counterexample } = law;
  return (
    <li style={{ background: "#0F1113", border: `1px solid ${counterexample ? "#E2806A" : "#2C3133"}`, borderRadius: 8, padding: "12px 16px" }}>
      <div style={{ color: "#E6E4DF", fontFamily: mono, fontSize: 14, fontWeight: 600, overflowWrap: "anywhere" }}>{law.equation}</div>
      <p style={{ color: "#989C9E", fontSize: 11, lineHeight: 1.6, margin: "6px 0 0" }}>
        Found on {count(law.training_samples, "graph", "graphs")}
        {law.held_out_samples > 0 ? `, then held on ${law.held_out_samples.toLocaleString("en")} others it had not seen.` : ". There were too few to hold any back for testing."}
      </p>
      {counterexample ? (
        <p style={{ color: "#E2806A", fontSize: 11, lineHeight: 1.6, margin: "2px 0 0" }}>
          <strong>False in general.</strong> It fails for the graph with {count(counterexample.vertices.length, "vertex", "vertices")} and{" "}
          {counterexample.edges.length === 0 ? "no edges" : `edges ${counterexample.edges.map(([u, v]) => `${u}–${v}`).join(", ")}`}, so it
          describes this sample only.
        </p>
      ) : law.graphs_tested > 0 ? (
        <p style={{ color: "#8FA698", fontSize: 11, lineHeight: 1.6, margin: "2px 0 0" }}>
          No counterexample among all {law.graphs_tested.toLocaleString("en")} graphs with up to 7 vertices. That is evidence, not a proof.
        </p>
      ) : null}
    </li>
  );
}

function AnomalyItem({ anomaly }: { anomaly: BatchAnomaly }) {
  return (
    <li style={{ background: "#16191B", border: "1px solid #E2806A50", borderRadius: 6, padding: "10px 12px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
        <span style={{ color: "#E6E4DF", fontWeight: 700 }}>Graph #{anomaly.id}</span>
        <span style={{ color: "#E2806A", fontFamily: mono }}>Score {anomaly.anomaly_score.toFixed(3)}</span>
      </div>
      <div style={{ color: "#D19E4A", fontSize: 11 }}>{anomaly.reason}</div>
    </li>
  );
}

/** What the conjecture oracle found in the batch: laws with the evidence for and against each, and outliers. */
export function OracleView({ oracle }: { oracle: OracleResponse }) {
  const laws = oracle.laws ?? [];
  const anomalies = oracle.anomalies ?? [];
  return (
    <section
      aria-label="Conjectures"
      style={{ background: "#1C1F21", border: "1px solid #D19E4A66", borderRadius: 12, padding: "20px 24px", display: "flex", flexDirection: "column", gap: 14 }}
    >
      <div>
        <h4 style={{ ...heading, color: "#D19E4A", fontSize: 11 }}>Conjectures</h4>
        <p style={{ color: "#989C9E", fontSize: 11, margin: "2px 0 0" }}>
          Equations every sampled graph satisfies, each tested on graphs it was not found on.
        </p>
      </div>
      {laws.length === 0 ? (
        <p style={{ color: "#C9CCCD", fontSize: 12, margin: 0 }}>No equation holds on all of these graphs.</p>
      ) : (
        <ul aria-label="Laws" style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 8 }}>
          {laws.map((law) => <LawItem key={`${law.kind}:${law.equation}`} law={law} />)}
        </ul>
      )}
      {anomalies.length > 0 && (
        <div>
          <h5 style={{ ...heading, color: "#E2806A", marginBottom: 8 }}>Unusual graphs (isolation forest)</h5>
          <ul aria-label="Unusual graphs" style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
            {anomalies.map((a) => <AnomalyItem key={a.id} anomaly={a} />)}
          </ul>
        </div>
      )}
    </section>
  );
}
