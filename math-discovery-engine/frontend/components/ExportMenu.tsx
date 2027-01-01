"use client";

import { useMutation } from "@tanstack/react-query";

import type { Saveable } from "@/components/SessionVault";
import { errorMessage, exportObject, type ExportFormat } from "@/lib/api";
import { triggerDownload } from "@/lib/exportUtils";
import type { Domain } from "@/types/domain";

const FORMATS: Record<ExportFormat, string> = { python: "Python", sage: "SageMath", macaulay2: "Macaulay2", tikz: "TikZ (LaTeX)" };

/** Downloads the object on screen as a program for another system. Shown when its domain can write one. */
export function ExportMenu({ current, domains }: { current: Saveable | null; domains: Domain[] }) {
  const formats = domains.find((d) => d.id === current?.domainId)?.manifest?.exports ?? [];
  const download = useMutation({
    mutationFn: ({ saved, format }: { saved: Saveable; format: ExportFormat }) => exportObject(saved.domainId, format, saved.request),
    onSuccess: ({ filename, content }) => triggerDownload(filename, content, "text/plain"),
  });
  if (!current || formats.length === 0) return null;
  return (
    <section aria-label="Export">
      <h3 style={{ color: "#989C9E", fontSize: 10, fontWeight: 600, letterSpacing: "0.1em", textTransform: "uppercase", margin: "0 0 8px" }}>
        Export
      </h3>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
        {formats.map((format) => (
          <button
            key={format}
            type="button"
            onClick={() => download.mutate({ saved: current, format })}
            disabled={download.isPending}
            style={{ background: "#0F1113", border: "1px solid #2C3133", borderRadius: 6, color: "#E6E4DF", cursor: "pointer", fontSize: 11, padding: "5px 10px" }}
          >
            {FORMATS[format]}
          </button>
        ))}
      </div>
      <p style={{ color: "#989C9E", fontSize: 10, lineHeight: 1.5, margin: "6px 0 0" }}>
        Recompute this result in another system, or draw it in a paper.
      </p>
      {download.error && <p role="alert" style={{ color: "#E2806A", fontSize: 11, margin: "6px 0 0" }}>{errorMessage(download.error)}</p>}
    </section>
  );
}
