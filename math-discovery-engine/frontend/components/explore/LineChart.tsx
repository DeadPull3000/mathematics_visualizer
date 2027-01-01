"use client";

import { useState, type PointerEvent } from "react";

import { factText } from "@/lib/facts";
import { ticks } from "@/lib/sweep";

export interface Point {
  x: number;
  /** null: nothing to plot here, so the line breaks. */
  y: number | null;
}

export interface LineChartProps {
  points: Point[];
  xLabel: string;
  yLabel: string;
  /** Index of the point the rest of the panel shows. */
  selected: number;
  onSelect: (index: number) => void;
}

const [W, H] = [640, 240];
const M = { left: 62, right: 20, top: 16, bottom: 38 };
/** The app's gold, darkened into the range that reads well on a dark surface. */
const LINE = "#BD8A34";
const SURFACE = "#1C1F21";

const compact = new Intl.NumberFormat("en", { notation: "compact", maximumSignificantDigits: 3 });
const tickText = (value: number) => (Math.abs(value) >= 10_000 ? compact.format(value) : factText(value));

/** One invariant against the parameter. The crosshair follows the pointer; a click selects the step. */
export function LineChart({ points, xLabel, yLabel, selected, onSelect }: LineChartProps) {
  const [hover, setHover] = useState<number | null>(null);
  const ys = points.map((p) => p.y).filter((y): y is number => y !== null);
  if (ys.length === 0) return <p style={{ color: "#989C9E", fontSize: 12 }}>{yLabel} is not a number at any step, so there is nothing to plot.</p>;

  const xs = points.map((p) => p.x);
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  let [y0, y1] = [Math.min(...ys), Math.max(...ys)];
  if (y0 === y1) [y0, y1] = [y0 - 1, y1 + 1];
  const px = (x: number) => (x0 === x1 ? (M.left + W - M.right) / 2 : M.left + ((x - x0) / (x1 - x0)) * (W - M.left - M.right));
  const py = (y: number) => H - M.bottom - ((y - y0) / (y1 - y0)) * (H - M.top - M.bottom);

  let path = "";
  points.forEach(({ x, y }, i) => {
    if (y !== null) path += `${i > 0 && points[i - 1].y !== null ? "L" : "M"}${px(x).toFixed(1)} ${py(y).toFixed(1)}`;
  });

  const nearest = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const x = ((event.clientX - box.left) * W) / (box.width || W);
    return points.reduce((best, p, i) => (Math.abs(px(p.x) - x) < Math.abs(px(points[best].x) - x) ? i : best), 0);
  };
  const active = Math.min(hover ?? selected, points.length - 1);
  const point = points[active];
  const right = px(point.x) > W / 2;
  const readout = point.y === null ? "—" : factText(point.y);

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      role="img"
      aria-label={`${yLabel} against ${xLabel}, from ${factText(Math.min(...ys))} to ${factText(Math.max(...ys))}. The table below holds every value.`}
      onPointerMove={(e) => setHover(nearest(e))}
      onPointerLeave={() => setHover(null)}
      onPointerDown={(e) => onSelect(nearest(e))}
      style={{ width: "100%", maxWidth: 760, display: "block", cursor: "crosshair", fontVariantNumeric: "tabular-nums" }}
    >
      {ticks(y0, y1).map((y) => (
        <g key={y}>
          <line x1={M.left} x2={W - M.right} y1={py(y)} y2={py(y)} stroke="#2C3133" />
          <text x={M.left - 8} y={py(y)} dy="0.35em" textAnchor="end" fontSize={11} fill="#989C9E">{tickText(y)}</text>
        </g>
      ))}
      {ticks(x0, x1, 8).map((x) => (
        <text key={x} x={px(x)} y={H - M.bottom + 16} textAnchor="middle" fontSize={11} fill="#989C9E">{tickText(x)}</text>
      ))}
      <text x={(M.left + W - M.right) / 2} y={H - 4} textAnchor="middle" fontSize={11} fill="#C9CCCD">{xLabel}</text>
      <line x1={px(point.x)} x2={px(point.x)} y1={M.top} y2={H - M.bottom} stroke="#989C9E" />
      <path d={path} fill="none" stroke={LINE} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
      {points.map(({ x, y }, i) => y !== null && (
        <circle key={x} cx={px(x)} cy={py(y)} r={i === active ? 6 : 4} fill={LINE} stroke={SURFACE} strokeWidth={2} />
      ))}
      <g transform={`translate(${px(point.x) + (right ? -10 : 10)} ${M.top + 10})`} fontSize={12} textAnchor={right ? "end" : "start"} stroke={SURFACE} strokeWidth={4} paintOrder="stroke" data-testid="chart-readout">
        <text fill="#E6E4DF" fontWeight={700}>{readout.length > 24 ? `${readout.slice(0, 24)}…` : readout}</text>
        <text y={15} fill="#989C9E" fontSize={11}>at t = {factText(point.x)}</text>
      </g>
    </svg>
  );
}
