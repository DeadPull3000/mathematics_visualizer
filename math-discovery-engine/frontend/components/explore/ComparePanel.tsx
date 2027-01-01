"use client";

import { useState } from "react";

import { ScrollRegion } from "@/components/ScrollRegion";
import { differs, factText, type Fact } from "@/lib/facts";
import { MAX_PINS, type Pin } from "@/state/workbench";
import { cell, control, Panel } from "./Panel";

export interface ComparePanelProps {
  /** Pinned results of the domain on screen. */
  pins: Pin[];
  /** The result on screen; null while there is none. */
  current: { label: string; facts: Fact[] } | null;
  /** Whether two objects with equal invariants may still differ (graphs). */
  isGraph: boolean;
  onPin: () => void;
  onUnpin: (id: string) => void;
  onOpen: (pin: Pin) => void;
}

const small = { ...control, fontSize: 11, padding: "2px 8px", cursor: "pointer" } as const;

/** Pinned results next to the one on screen, with the invariants on which they disagree. */
export function ComparePanel({ pins, current, isGraph, onPin, onUnpin, onOpen }: ComparePanelProps) {
  const [onlyDifferences, setOnlyDifferences] = useState(true);
  if (pins.length === 0 && !current) return null;

  const columns = [...pins, ...(current ? [{ id: null, label: `On screen: ${current.label}`, facts: current.facts }] : [])];
  const labels = [...new Set(columns.flatMap((c) => c.facts.map((f) => f.label)))];
  const rows = labels.map((label) => {
    const values = columns.map((c) => c.facts.find((f) => f.label === label)?.value);
    return { label, values, isDifferent: differs(values) };
  });
  const different = rows.filter((r) => r.isDifferent).length;
  const shown = onlyDifferences ? rows.filter((r) => r.isDifferent) : rows;

  return (
    <Panel title="Compare" summary="Pin results and see which invariants tell them apart." open={pins.length > 0}>
      <button type="button" onClick={onPin} disabled={!current || pins.length >= MAX_PINS} style={{ ...control, cursor: "pointer", fontWeight: 700 }}>
        Pin the result on screen
      </button>
      {pins.length >= MAX_PINS && <span style={{ color: "#D19E4A", fontSize: 11 }}> {MAX_PINS} is the most. Remove one first.</span>}
      {columns.length >= 2 && (
        <>
          <p role="status" style={{ color: "#C9CCCD", fontSize: 12, margin: "10px 0 6px" }}>
            {different === 0 ? "Every known invariant agrees." : `${different} of ${rows.length} invariants differ.`}
            {different === 0 && isGraph && " That does not make the graphs the same: test it under Graph Isomorphism."}
          </p>
          <label style={{ color: "#C9CCCD", fontSize: 11, display: "flex", alignItems: "center", gap: 6, marginBottom: 8 }}>
            <input type="checkbox" checked={onlyDifferences} onChange={(e) => setOnlyDifferences(e.target.checked)} />
            Show only the differences
          </label>
        </>
      )}
      {pins.length > 0 && (
        <ScrollRegion label="Comparison" style={{ overflowX: "auto" }}>
          <table style={{ borderCollapse: "collapse", fontSize: 11, color: "#C9CCCD" }}>
            <thead>
              <tr>
                <th style={cell}>Invariant</th>
                {columns.map((c) => (
                  <th key={c.id ?? "screen"} style={{ ...cell, minWidth: 120, maxWidth: 240, overflowWrap: "anywhere" }}>
                    <div style={{ color: "#E6E4DF" }}>{c.label}</div>
                    {c.id !== null && (
                      <div style={{ display: "flex", gap: 6, marginTop: 4 }}>
                        <button type="button" style={small} aria-label={`Open ${c.label}`} onClick={() => onOpen(c as Pin)}>Open</button>
                        <button type="button" style={small} aria-label={`Unpin ${c.label}`} onClick={() => onUnpin(c.id as string)}>Unpin</button>
                      </div>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(columns.length < 2 ? rows : shown).map((row) => (
                <tr key={row.label}>
                  <th scope="row" style={{ ...cell, fontWeight: row.isDifferent ? 700 : 400, color: row.isDifferent ? "#D19E4A" : "#C9CCCD" }}>
                    {row.label}{row.isDifferent && !onlyDifferences && <span> ≠</span>}
                  </th>
                  {row.values.map((value, i) => (
                    <td key={columns[i].id ?? "screen"} style={{ ...cell, maxWidth: 240, overflowWrap: "anywhere" }}>{factText(value)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </Panel>
  );
}
