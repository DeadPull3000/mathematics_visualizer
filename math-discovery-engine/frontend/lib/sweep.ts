/** Parameter sweeps: one computation for each value of t put into a template. */

export const MAX_STEPS = 40;

export interface SweepRange {
  from: number;
  to: number;
  step: number;
}

export interface SweepPreset extends SweepRange {
  template: string;
  hint: string;
  /** The request for one value of the template. */
  body: (text: string) => Record<string, unknown>;
  /** The invariant plotted first. */
  plot: string;
}

const formula = (raw_data: string) => ({ input_type: "formula", raw_data });

/** The domains that have a natural parameter. */
export const SWEEPS: Readonly<Record<string, SweepPreset>> = {
  graph: { template: "C_{t}", from: 3, to: 20, step: 1, body: formula, plot: "Algebraic connectivity λ₂", hint: "Try K_{t}, G_3_{t} or ER_40_{t} with t from 0 to 0.3." },
  polynomials: { template: "K_{t}", from: 2, to: 10, step: 1, body: formula, plot: "Spanning trees", hint: "Try C_{t}, or G_3_{t} up to 5." },
  knot: { template: "T_{t}_2", from: 3, to: 15, step: 2, body: (text) => ({ formula: text }), plot: "Genus", hint: "The two numbers of a torus knot must share no factor." },
  variety: { template: "x**2 + y**2 - z**2 - {t}", from: -1, to: 1, step: 0.25, body: (text) => ({ formula: text }), plot: "Singular points", hint: "Watch the hyperboloid pinch into a cone at t = 0." },
};

/** The values of t, or an Error that says what is wrong with the range. */
export function sweepValues({ from, to, step }: SweepRange): number[] {
  if (![from, to, step].every(Number.isFinite)) throw new Error("Enter numbers for the start, end and step.");
  if (step <= 0) throw new Error("The step must be greater than 0.");
  if (to < from) throw new Error("The end must not be smaller than the start.");
  const count = Math.floor((to - from) / step + 1e-9) + 1;
  if (count > MAX_STEPS) throw new Error(`That is ${count.toLocaleString("en")} steps; the most is ${MAX_STEPS}. Use a larger step.`);
  // Rounded, so that 0.1 + 0.2 is written 0.3 in the request.
  return Array.from({ length: count }, (_, i) => Number((from + i * step).toPrecision(12)));
}

/** The template with t put in. Negative numbers get brackets where the text is an algebraic expression. */
export function fill(template: string, t: number, domainId: string): string {
  if (!template.includes("{t}")) throw new Error("Write {t} where the parameter goes.");
  const text = Math.abs(t) < 1e-6 && t !== 0 ? t.toFixed(12) : String(t);
  return template.replaceAll("{t}", domainId === "variety" ? `(${text})` : text);
}

/** Round tick values covering [low, high]. */
export function ticks(low: number, high: number, about = 4): number[] {
  if (low === high) return [low];
  const rough = (high - low) / about;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough)!;
  const first = Math.ceil(low / step - 1e-9);
  const last = Math.floor(high / step + 1e-9);
  return Array.from({ length: last - first + 1 }, (_, i) => Number(((first + i) * step).toPrecision(12)));
}
