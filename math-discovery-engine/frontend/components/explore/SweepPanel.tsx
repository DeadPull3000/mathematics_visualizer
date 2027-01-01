"use client";

import { useEffect, useId, useState, type FormEvent } from "react";

import { ScrollRegion } from "@/components/ScrollRegion";
import { useSweep, type SweepStep } from "@/hooks/useSweep";
import { factsOf, factText, numeric } from "@/lib/facts";
import { fill, SWEEPS, sweepValues } from "@/lib/sweep";
import type { Domain } from "@/types/domain";
import { LineChart } from "./LineChart";
import { cell, control, Panel } from "./Panel";

const FRAME_MS = 900;

export interface SweepPanelProps {
  domain: Domain;
  /** Puts a step's result, already computed, on the workbench. */
  onShow: (step: SweepStep) => void;
}

/** Computes a family of inputs, plots an invariant over it, and plays the results through the main view. */
export function SweepPanel({ domain, onShow }: SweepPanelProps) {
  const preset = SWEEPS[domain.id];
  const id = useId();
  const [form, setForm] = useState({ template: preset.template, from: String(preset.from), to: String(preset.to), step: String(preset.step) });
  const [problem, setProblem] = useState<string | null>(null);
  const [plot, setPlot] = useState(preset.plot);
  const [index, setIndex] = useState(0);
  const [playing, setPlaying] = useState(false);
  const { steps, total, start, stop } = useSweep(domain);
  const running = total !== null;

  const facts = steps.map((step) => (step.result === undefined ? [] : factsOf(domain.renderer, step.result)));
  const names = [...new Set(facts.flatMap((f) => f.filter((fact) => numeric(fact.value) !== null).map((fact) => fact.label)))];
  const shownPlot = names.includes(plot) ? plot : (names[0] ?? plot);
  const valueAt = (i: number) => facts[i].find((f) => f.label === shownPlot)?.value;
  const failed = steps.filter((s) => s.error !== undefined);

  const show = (next: number) => {
    setIndex(next);
    if (steps[next]?.result !== undefined) onShow(steps[next]);
  };
  const next = index + 1;
  useEffect(() => {
    if (!playing) return;
    const timer = setTimeout(() => {
      if (next < steps.length) show(next);
      else setPlaying(false);
    }, FRAME_MS);
    return () => clearTimeout(timer);
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    try {
      const number = (text: string) => (text.trim() === "" ? NaN : Number(text));
      const values = sweepValues({ from: number(form.from), to: number(form.to), step: number(form.step) });
      const planned = values.map((t) => {
        const text = fill(form.template.trim(), t, domain.id);
        return { t, text, body: preset.body(text) };
      });
      setProblem(null);
      setPlaying(false);
      setIndex(0);
      void start(planned);
    } catch (error) {
      setProblem((error as Error).message);
    }
  };
  const field = (name: keyof typeof form, label: string, width: number) => (
    <label htmlFor={`${id}-${name}`} style={{ display: "flex", flexDirection: "column", gap: 4, color: "#989C9E", fontSize: 11 }}>
      {label}
      <input id={`${id}-${name}`} type="text" autoComplete="off" value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} style={{ ...control, width }} />
    </label>
  );

  const current = steps[index];
  return (
    <Panel title="Sweep a parameter" summary="Compute a whole family and watch an invariant change along it.">
      <form onSubmit={submit} style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "flex-end" }}>
        {field("template", "Input, with {t} for the parameter", 260)}
        {field("from", "From", 60)}
        {field("to", "To", 60)}
        {field("step", "Step", 60)}
        {running ? (
          <button type="button" onClick={stop} style={{ ...control, cursor: "pointer" }}>Stop</button>
        ) : (
          <button type="submit" style={{ ...control, cursor: "pointer", fontWeight: 700 }}>Run the sweep</button>
        )}
      </form>
      <p style={{ color: "#989C9E", fontSize: 11, margin: "6px 0 0" }}>{preset.hint}</p>
      {problem && <p role="alert" style={{ color: "#E2806A", fontSize: 11, margin: "6px 0 0" }}>{problem}</p>}
      <p role="status" style={{ color: "#C9CCCD", fontSize: 11, margin: "6px 0 0" }}>
        {running
          ? `Computing step ${Math.min(steps.length + 1, total)} of ${total}…`
          : steps.length > 0
            ? `${steps.length} steps${failed.length > 0 ? `, ${failed.length} of them could not be computed` : ""}.`
            : ""}
      </p>

      {steps.length > 0 && (
        <>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center", margin: "10px 0" }}>
            <label style={{ color: "#989C9E", fontSize: 11 }}>
              Plot{" "}
              <select value={shownPlot} onChange={(e) => setPlot(e.target.value)} style={control}>
                {names.map((name) => <option key={name}>{name}</option>)}
              </select>
            </label>
            <label style={{ color: "#989C9E", fontSize: 11, display: "flex", alignItems: "center", gap: 8, flex: 1, minWidth: 220 }}>
              Step
              <input
                type="range"
                min={0}
                max={steps.length - 1}
                value={index}
                aria-valuetext={current?.text}
                onChange={(e) => {
                  setPlaying(false);
                  show(Number(e.target.value));
                }}
                style={{ flex: 1, accentColor: "#D19E4A" }}
              />
              <code style={{ color: "#E6E4DF" }}>{current?.text}</code>
            </label>
            <button
              type="button"
              disabled={running || steps.length < 2}
              onClick={() => {
                if (!playing) show(next < steps.length ? index : 0);
                setPlaying(!playing);
              }}
              style={{ ...control, cursor: "pointer" }}
            >
              {playing ? "Pause" : "Play"}
            </button>
          </div>
          {current?.error && <p style={{ color: "#E2806A", fontSize: 11, margin: "0 0 8px" }}>{current.text}: {current.error}</p>}
          {names.length > 0 && (
            <LineChart
              points={steps.map((s, i) => ({ x: s.t, y: numeric(valueAt(i)) }))}
              xLabel="t"
              yLabel={shownPlot}
              selected={index}
              onSelect={(i) => {
                setPlaying(false);
                show(i);
              }}
            />
          )}
          <details style={{ marginTop: 8 }}>
            <summary style={{ color: "#D19E4A", fontSize: 11, cursor: "pointer" }}>Show the values</summary>
            <ScrollRegion label="Values of the sweep" style={{ maxHeight: 240, marginTop: 6 }}>
              <table style={{ borderCollapse: "collapse", fontSize: 11, color: "#C9CCCD" }}>
                <thead><tr><th style={cell}>Input</th><th style={cell}>{shownPlot}</th></tr></thead>
                <tbody>
                  {steps.map((s, i) => (
                    <tr key={s.t}><td style={cell}><code>{s.text}</code></td><td style={cell}>{s.error ?? factText(valueAt(i))}</td></tr>
                  ))}
                </tbody>
              </table>
            </ScrollRegion>
          </details>
        </>
      )}
    </Panel>
  );
}
