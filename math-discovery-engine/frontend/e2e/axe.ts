import { expect, type Page } from "@playwright/test";
import axe, { type AxeResults, type Result } from "axe-core";

/** WCAG 2.1 A and AA: what the workbench is held to. */
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

function describe(violations: Result[]): string {
  return violations
    .map((v) => {
      const nodes = v.nodes
        .slice(0, 5)
        .map((n) => `      ${n.target.join(" ")}\n        ${n.failureSummary?.replace(/\n/g, "\n        ")}`)
        .join("\n");
      return `  ${v.id} (${v.impact}): ${v.help}\n${nodes}`;
    })
    .join("\n");
}

/** Runs axe-core in the page and fails with a readable list of violations. */
export async function expectNoAxeViolations(page: Page, context = "page"): Promise<void> {
  await page.addScriptTag({ content: axe.source });
  const results = await page.evaluate(
    (tags) =>
      (window as unknown as { axe: { run: (ctx: unknown, opts: unknown) => Promise<AxeResults> } }).axe.run(document, {
        runOnly: { type: "tag", values: tags },
      }),
    TAGS
  );
  expect(results.violations, `axe violations on ${context}:\n${describe(results.violations)}`).toEqual([]);
}
