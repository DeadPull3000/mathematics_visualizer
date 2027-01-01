/** Which lab steps this browser has answered. Losing the list only resets the ticks. */

const KEY = "mde.labs.done";

export const stepKey = (labId: string, stepId: string) => `${labId}/${stepId}`;

export function doneSteps(): ReadonlySet<string> {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return new Set(Array.isArray(stored) ? stored.filter((item): item is string => typeof item === "string") : []);
  } catch {
    return new Set(); // storage blocked or edited by hand
  }
}

export function markDone(labId: string, stepId: string): void {
  try {
    localStorage.setItem(KEY, JSON.stringify([...new Set([...doneSteps(), stepKey(labId, stepId)])]));
  } catch {
    // private mode: progress is not kept
  }
}
