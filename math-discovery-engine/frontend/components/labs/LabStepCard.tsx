"use client";

import { useMutation } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";

import { checkLabAnswer, errorMessage, type LabInfo, type LabStep } from "@/lib/api";
import { markDone } from "./progress";

export interface LabStepCardProps {
  lab: LabInfo;
  step: LabStep;
  onStart: (lab: LabInfo, step: LabStep) => void;
  onLeave: () => void;
}

const button = { borderRadius: 6, fontSize: 12, fontWeight: 600, padding: "6px 14px", cursor: "pointer", border: "1px solid #989C9E", background: "#2C3133", color: "#E6E4DF" } as const;

/** Accepts "1.38", "1,38" and "−1"; null for anything that is not one number. */
function parseNumber(text: string): number | null {
  const value = Number(text.trim().replace("−", "-").replace(",", "."));
  return text.trim() === "" || !Number.isFinite(value) ? null : value;
}

/** The lab step being worked on. It stays above the workbench, next to the experiment it asks about. */
export function LabStepCard({ lab, step, onStart, onLeave }: LabStepCardProps) {
  const [text, setText] = useState("");
  const [invalid, setInvalid] = useState(false);
  const input = useId();
  const check = useMutation({
    mutationFn: (answer: number | boolean) => checkLabAnswer(lab.id, step.id, answer),
    onSuccess: ({ correct }) => {
      if (correct) markDone(lab.id, step.id);
    },
  });
  const index = lab.steps.findIndex((s) => s.id === step.id);
  const next = lab.steps[index + 1];
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const value = parseNumber(text);
    setInvalid(value === null);
    if (value !== null) check.mutate(value);
  };

  return (
    <section aria-label="Lab step" style={{ flexShrink: 0, background: "#1C1F21", border: "1px solid #D19E4A66", borderRadius: 12, padding: "16px 20px", color: "#C9CCCD", fontSize: 12, lineHeight: 1.6 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12 }}>
        <h3 style={{ color: "#D19E4A", fontSize: 13, fontWeight: 700, margin: 0 }}>
          {lab.title} · Step {index + 1} of {lab.steps.length}: {step.title}
        </h3>
        <button type="button" onClick={onLeave} style={{ background: "none", border: "none", color: "#A3A7A9", fontSize: 11, cursor: "pointer", textDecoration: "underline" }}>
          Leave the lab
        </button>
      </div>
      <p style={{ margin: "6px 0 0" }}>{step.theory}</p>
      <p style={{ margin: "6px 0 0", color: "#E6E4DF" }}>{step.task}</p>

      {step.answer_kind === "number" ? (
        <form onSubmit={submit} noValidate style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10, marginTop: 10 }}>
          <label htmlFor={input} style={{ color: "#E6E4DF", fontWeight: 700 }}>{step.question}</label>
          <input
            id={input}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            value={text}
            onChange={(e) => setText(e.target.value)}
            aria-invalid={invalid}
            style={{ width: 90, background: "#0F1113", border: `1px solid ${invalid ? "#E2806A" : "#2C3133"}`, borderRadius: 6, color: "#E6E4DF", padding: "6px 10px", fontSize: 13 }}
          />
          <button type="submit" disabled={check.isPending} style={button}>Check</button>
        </form>
      ) : (
        <div role="group" aria-label={step.question} style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10, marginTop: 10 }}>
          <span style={{ color: "#E6E4DF", fontWeight: 700 }}>{step.question}</span>
          <button type="button" disabled={check.isPending} onClick={() => check.mutate(true)} style={button}>Yes</button>
          <button type="button" disabled={check.isPending} onClick={() => check.mutate(false)} style={button}>No</button>
        </div>
      )}

      <div role="status" style={{ marginTop: 8 }}>
        {invalid ? (
          <span style={{ color: "#E2806A" }}>Enter a number.</span>
        ) : check.isError ? (
          <span style={{ color: "#E2806A" }}>{errorMessage(check.error)}</span>
        ) : check.data ? (
          <span style={{ color: check.data.correct ? "#8FA698" : "#E2806A" }}>
            <strong>{check.data.correct ? "Correct." : "Not yet."}</strong> {check.data.feedback}
          </span>
        ) : null}
      </div>
      {check.data?.correct &&
        (next ? (
          <button type="button" onClick={() => onStart(lab, next)} style={{ ...button, marginTop: 8 }}>Next: {next.title}</button>
        ) : (
          <button type="button" onClick={onLeave} style={{ ...button, marginTop: 8 }}>Finish the lab</button>
        ))}
    </section>
  );
}
