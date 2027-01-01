import type { ReactNode } from "react";

export const control = { background: "#0F1113", border: "1px solid #2C3133", borderRadius: 6, color: "#E6E4DF", fontSize: 12, padding: "6px 10px" } as const;
export const cell = { border: "1px solid #2C3133", padding: "5px 10px", textAlign: "left", verticalAlign: "top" } as const;

/** A tool under the results, closed until it is wanted. */
export function Panel({ title, summary, open, children }: { title: string; summary: string; open?: boolean; children: ReactNode }) {
  return (
    <details open={open} style={{ flexShrink: 0, background: "#1C1F21", border: "1px solid #2C3133", borderRadius: 12, padding: "12px 18px" }}>
      <summary style={{ cursor: "pointer", color: "#E6E4DF", fontSize: 12, fontWeight: 700 }}>
        {title} <span style={{ color: "#989C9E", fontSize: 11, fontWeight: 400 }}>{summary}</span>
      </summary>
      <div style={{ marginTop: 12 }}>{children}</div>
    </details>
  );
}
