"use client";

import { useRef, useState } from "react";

import { useFocusTrap } from "@/hooks/useFocusTrap";
import { useLabs } from "@/hooks/useLabs";
import { errorMessage, type LabInfo, type LabStep } from "@/lib/api";
import { doneSteps, stepKey } from "./progress";

export interface LabsDialogProps {
  onClose: () => void;
  onStart: (lab: LabInfo, step: LabStep) => void;
}

function LabContent({ lab, done, onStart }: { lab: LabInfo; done: ReadonlySet<string>; onStart: LabsDialogProps["onStart"] }) {
  return (
    <div style={{ flex: 1, padding: 24, overflowY: "auto" }}>
      <h3 style={{ color: "#E6E4DF", fontSize: 18, fontFamily: "'Georgia', serif", margin: 0 }}>{lab.title}</h3>
      <p style={{ color: "#989C9E", fontSize: 12, margin: "6px 0 18px", lineHeight: 1.6 }}>{lab.description}</p>
      <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "flex", flexDirection: "column", gap: 12 }}>
        {lab.steps.map((step, i) => {
          const isDone = done.has(stepKey(lab.id, step.id));
          return (
            <li key={step.id} style={{ background: "#141617", border: "1px solid #2C3133", borderRadius: 10, padding: "14px 18px", display: "flex", alignItems: "center", gap: 16 }}>
              <div style={{ flex: 1 }}>
                <div style={{ color: "#D19E4A", fontWeight: 700, fontSize: 13 }}>
                  {i + 1}. {step.title}
                  {isDone && <span style={{ color: "#8FA698", fontSize: 11 }}> ✓ Answered</span>}
                </div>
                <p style={{ color: "#C9CCCD", fontSize: 12, lineHeight: 1.6, margin: "4px 0 0" }}>{step.theory}</p>
              </div>
              <button
                type="button"
                onClick={() => onStart(lab, step)}
                aria-label={`Start step ${i + 1}: ${step.title}`}
                style={{ background: "#D19E4A", border: "none", borderRadius: 6, color: "#141617", fontWeight: 700, fontSize: 12, padding: "8px 16px", cursor: "pointer" }}
              >
                Start
              </button>
            </li>
          );
        })}
      </ol>
    </div>
  );
}

/** The list of guided labs. Mounted only while open. */
export function LabsDialog({ onClose, onStart }: LabsDialogProps) {
  const dialog = useRef<HTMLDivElement>(null);
  useFocusTrap(dialog, true, onClose);
  const labs = useLabs(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [done] = useState(doneSteps);
  const lab = labs.data?.find((l) => l.id === selected) ?? labs.data?.[0];

  return (
    <div style={{ position: "fixed", inset: 0, backgroundColor: "rgba(15, 17, 19, 0.85)", backdropFilter: "blur(8px)", zIndex: 100, display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <div
        ref={dialog}
        role="dialog"
        aria-modal="true"
        aria-labelledby="labs-title"
        tabIndex={-1}
        style={{ width: "100%", maxWidth: 960, maxHeight: "90vh", background: "#1C1F21", border: "1px solid #D19E4A66", borderRadius: 14, display: "flex", flexDirection: "column", overflow: "hidden" }}
      >
        <div style={{ padding: "18px 24px", borderBottom: "1px solid #2C3133", display: "flex", alignItems: "center", justifyContent: "space-between", background: "#16191B" }}>
          <div>
            <h2 id="labs-title" style={{ margin: 0, color: "#D19E4A", fontSize: 13, fontWeight: 700, letterSpacing: "0.12em", textTransform: "uppercase" }}>
              Guided labs
            </h2>
            <p style={{ color: "#A3A7A9", fontSize: 11, margin: "2px 0 0" }}>Each step loads an example, asks a question, and checks your answer.</p>
          </div>
          <button type="button" onClick={onClose} aria-label="Close guided labs" style={{ background: "#2C3133", border: "1px solid #2C3133", borderRadius: 6, color: "#E6E4DF", fontSize: 14, padding: "4px 10px", cursor: "pointer" }}>
            ✕
          </button>
        </div>
        {labs.isError ? (
          <p role="alert" style={{ color: "#E2806A", fontSize: 12, padding: 24, margin: 0 }}>
            {errorMessage(labs.error)}{" "}
            <button type="button" onClick={() => void labs.refetch()} style={{ background: "none", border: "none", color: "#D19E4A", cursor: "pointer", textDecoration: "underline" }}>Try again</button>
          </p>
        ) : !labs.data || !lab ? (
          <p style={{ color: "#989C9E", fontSize: 12, padding: 24, margin: 0 }}>Loading the labs…</p>
        ) : (
          <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
            <div role="group" aria-label="Labs" style={{ width: 260, borderRight: "1px solid #2C3133", background: "#141617", padding: 16, display: "flex", flexDirection: "column", gap: 8, overflowY: "auto" }}>
              {labs.data.map((l) => {
                const isSelected = l.id === lab.id;
                const answered = l.steps.filter((s) => done.has(stepKey(l.id, s.id))).length;
                return (
                  <button
                    key={l.id}
                    type="button"
                    aria-pressed={isSelected}
                    onClick={() => setSelected(l.id)}
                    style={{ background: isSelected ? "#2C3133" : "transparent", border: `1px solid ${isSelected ? "#D19E4A" : "transparent"}`, borderRadius: 8, padding: "10px 14px", textAlign: "left", cursor: "pointer" }}
                  >
                    <div style={{ color: isSelected ? "#E6E4DF" : "#A3A7A9", fontSize: 12, fontWeight: 700 }}>{l.title}</div>
                    <div style={{ color: isSelected ? "#D19E4A" : "#A3A7A9", fontSize: 10, marginTop: 4 }}>
                      {l.category} · {answered} of {l.steps.length} answered
                    </div>
                  </button>
                );
              })}
            </div>
            <LabContent lab={lab} done={done} onStart={onStart} />
          </div>
        )}
      </div>
    </div>
  );
}
