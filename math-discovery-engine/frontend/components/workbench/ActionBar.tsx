"use client";

import type { JobView } from "@/lib/api";
import type { Failure, Inputs } from "@/state/workbench";
import type { Domain } from "@/types/domain";
import type { Feature } from "./registry";

export interface ActionBarProps {
  domain: Domain;
  feature: Feature;
  inputs: Inputs;
  isComputing: boolean;
  job: JobView | null;
  error: Failure | null;
  onCompute: () => void;
  onCancel: () => void;
  onRetryAsJob: () => void;
  /** Batch explorer only. */
  batch?: {
    streaming: { current: number; total: number } | null;
    onStream: () => void;
    onStopStream: () => void;
    canDivine: boolean;
    divining: boolean;
    /** Why the last conjecture request failed. */
    divineError: string | null;
    onDivine: () => void;
  };
}

const secondary = {
  borderRadius: 10,
  padding: "16px 20px",
  fontSize: 13,
  fontWeight: 700,
  display: "flex",
  alignItems: "center",
  gap: 8,
  whiteSpace: "nowrap",
  flexShrink: 0,
  transition: "all 0.2s ease",
} as const;

const Spinner = () => (
  <span aria-hidden="true" style={{ animation: "spin 1s linear infinite", display: "inline-block" }}>⟳</span>
);

function jobStatus(job: JobView): string {
  const seconds = job.elapsed_ms ? ` · ${(job.elapsed_ms / 1000).toFixed(0)} s` : "";
  return `Background job ${job.state}${seconds}`;
}

/** The compute button and what goes with it: cancel, the job fallback after a 504, and the batch tools. */
export function ActionBar(props: ActionBarProps) {
  const { domain, feature, inputs, isComputing, job, error, onCompute, onCancel, onRetryAsJob, batch } = props;
  const busy = isComputing || !!batch?.streaming;
  const offerJob = !isComputing && error?.status === 504;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 10, flexShrink: 0 }}>
      <div style={{ display: "flex", gap: 12 }}>
        {!feature.ownComputeButton && (
          <button
            id="discover-btn"
            type="button"
            onClick={onCompute}
            disabled={busy}
            aria-busy={isComputing}
            style={{
              flex: 1,
              background: busy ? "#2C3133" : `linear-gradient(135deg, ${domain.color}, ${domain.color}cc)`,
              border: "none",
              borderRadius: 10,
              color: busy ? "#A3A7A9" : "#141617",
              cursor: busy ? "not-allowed" : "pointer",
              fontSize: 14,
              fontWeight: 700,
              letterSpacing: "0.06em",
              padding: "16px 24px",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 10,
              textTransform: "uppercase",
            }}
          >
            {isComputing ? (
              <>
                <Spinner /> {feature.busy(inputs)}
              </>
            ) : (
              <>
                <span aria-hidden="true">{feature.icon}</span> {feature.action(inputs)}
              </>
            )}
          </button>
        )}

        {isComputing && (
          <button
            type="button"
            onClick={onCancel}
            style={{ ...secondary, background: "#1C1F21", border: "1px solid #E2806A", color: "#E07A5F", cursor: "pointer" }}
          >
            Cancel
          </button>
        )}

        {batch && (
          <>
            <button
              id="stream-batch-btn"
              type="button"
              onClick={batch.streaming ? batch.onStopStream : batch.onStream}
              disabled={isComputing}
              style={{
                ...secondary,
                background: batch.streaming ? "#D19E4A" : "#1C1F21",
                border: "1px solid #D19E4A",
                color: batch.streaming ? "#141617" : "#D19E4A",
                cursor: isComputing ? "not-allowed" : "pointer",
                fontFamily: "'Courier New', monospace",
              }}
              title="Stream the ensemble one graph at a time (Server-Sent Events)"
            >
              <span aria-hidden="true">⚡</span>
              <span>{batch.streaming ? `${batch.streaming.current}/${batch.streaming.total} · Stop` : "STREAM (SSE)"}</span>
            </button>
            <button
              type="button"
              onClick={batch.onDivine}
              disabled={!batch.canDivine || batch.divining}
              aria-busy={batch.divining}
              style={{
                ...secondary,
                background: !batch.canDivine || batch.divining ? "#1C1F21" : "linear-gradient(135deg, #D19E4A22, #D19E4A11)",
                border: `1px solid ${!batch.canDivine || batch.divining ? "#2C3133" : "#D19E4A"}`,
                color: !batch.canDivine || batch.divining ? "#8A8F92" : "#D19E4A",
                cursor: !batch.canDivine || batch.divining ? "not-allowed" : "pointer",
                fontWeight: 600,
              }}
            >
              {batch.divining ? (
                <>
                  <Spinner /> Divining Laws…
                </>
              ) : (
                <>
                  <span aria-hidden="true">🔮</span> Generate Conjecture
                </>
              )}
            </button>
          </>
        )}
      </div>

      {batch?.divineError && (
        <p role="alert" style={{ margin: 0, color: "#E2806A", fontSize: 12 }}>
          No conjectures: {batch.divineError}
        </p>
      )}

      {job && (
        <p role="status" style={{ margin: 0, color: "#D19E4A", fontSize: 12 }}>
          {jobStatus(job)}
        </p>
      )}

      {offerJob && (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 12,
            background: "#1C1F21",
            border: "1px solid #D19E4A",
            borderRadius: 10,
            padding: "10px 14px",
          }}
        >
          <span style={{ color: "#E6E4DF", fontSize: 12, flex: 1 }}>
            This computation needs longer than an interactive request allows. It can run as a background job instead.
          </span>
          <button
            type="button"
            onClick={onRetryAsJob}
            style={{
              background: "#D19E4A",
              border: "none",
              borderRadius: 6,
              color: "#141617",
              padding: "6px 12px",
              fontSize: 12,
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            Run as a background job
          </button>
        </div>
      )}
    </div>
  );
}
