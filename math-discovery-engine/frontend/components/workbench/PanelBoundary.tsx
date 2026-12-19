"use client";

import { catchError, type ErrorInfo } from "next/error";

/**
 * An error boundary around one panel, so a renderer that throws (a malformed result, a WebGL failure) replaces
 * only that panel with a message and a retry button instead of blanking the whole page.
 */
function PanelFallback({ title }: { title: string }, { error, reset }: ErrorInfo) {
  const message = error instanceof Error ? error.message : String(error);
  return (
    <div
      role="alert"
      style={{
        background: "#1C1F21",
        border: "1px solid #E2806A",
        borderRadius: 12,
        padding: 20,
        color: "#E6E4DF",
        display: "flex",
        flexDirection: "column",
        gap: 10,
      }}
    >
      <strong style={{ color: "#E07A5F", fontSize: 13 }}>{title} could not be shown.</strong>
      <span style={{ color: "#B8BCBE", fontSize: 12, fontFamily: "'Courier New', monospace", wordBreak: "break-word" }}>
        {message}
      </span>
      <button
        type="button"
        onClick={() => reset()}
        style={{
          alignSelf: "flex-start",
          background: "transparent",
          border: "1px solid #E2806A",
          borderRadius: 6,
          color: "#E6E4DF",
          padding: "4px 12px",
          fontSize: 12,
          cursor: "pointer",
        }}
      >
        Try again
      </button>
    </div>
  );
}

export const PanelBoundary = catchError(PanelFallback);
