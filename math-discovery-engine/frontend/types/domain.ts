/**
 * Domains as the web app sees them.
 *
 * The list of domains is not hard-coded: it comes from GET /api/v1/domains
 * (see hooks/useDomains.ts). Each manifest names a renderer kind, and the
 * app picks its view from that, so a new backend domain with the generic
 * "invariants-table" renderer appears in the sidebar with a form built from
 * its input schema, without any frontend change.
 */

import type { DomainManifest, InputType } from "@/lib/api";

export type RendererKind = DomainManifest["renderer"];

export type Domain = {
  id: string;
  label: string;
  subtitle: string;
  icon: string;
  color: string;
  renderer: RendererKind;
  /** Input notation and text of the domain's first example, for graph-style inputs. */
  defaultInputType: InputType;
  defaultRawData: string;
  /** Null only for the placeholder shown before the manifests arrive. */
  manifest: DomainManifest | null;
};

export type InputMode = "upload" | "paste" | "formula" | "draw";

/** Renderers with a bespoke view in this app. Any other renderer gets the generic form and table. */
export const BESPOKE_RENDERERS: ReadonlySet<RendererKind> = new Set<RendererKind>([
  "graph-3d",
  "surface-mesh",
  "knot-3d",
  "circuit-dag",
  "isosurface",
  "dataset",
  "point-cloud",
  "graph-pair",
]);

/** Ids used before /api/v1, as stored in saved sessions and older links. */
export const LEGACY_DOMAIN_IDS: Readonly<Record<string, string>> = {
  topology: "surface",
  combinatorics: "graph",
  "algebraic-geometry": "variety",
  "batch-explorer": "batch",
  wl_test: "isomorphism",
};

export function canonicalDomainId(id: string): string {
  return LEGACY_DOMAIN_IDS[id] ?? id;
}

function isInputType(value: unknown): value is InputType {
  return value === "edge_list" || value === "formula" || value === "json";
}

/** A sidebar domain from its manifest, or null for domains used only inside other views. */
export function domainFromManifest(manifest: DomainManifest): Domain | null {
  const workspace = manifest.workspace;
  if (!workspace) return null;
  const example = (manifest.examples?.[0] ?? {}) as Record<string, unknown>;
  return {
    id: manifest.id,
    label: workspace.label,
    subtitle: workspace.subtitle,
    icon: workspace.icon,
    color: workspace.color,
    renderer: manifest.renderer,
    defaultInputType: isInputType(example.input_type) ? example.input_type : "formula",
    defaultRawData: typeof example.raw_data === "string" ? example.raw_data : "",
    manifest,
  };
}

/** Sidebar domains in their declared order. */
export function workspaceDomains(manifests: DomainManifest[]): Domain[] {
  return manifests
    .filter((m) => m.workspace)
    .sort((a, b) => (a.workspace?.order ?? 0) - (b.workspace?.order ?? 0))
    .map(domainFromManifest)
    .filter((d): d is Domain => d !== null);
}

/**
 * Shown until the manifests load, and if they never do: the graph workspace,
 * which needs nothing from its manifest to work.
 */
export const PLACEHOLDER_DOMAIN: Domain = {
  id: "graph",
  label: "Combinatorics",
  subtitle: "Graphs & Networks",
  icon: "⬡",
  color: "#D19E4A",
  renderer: "graph-3d",
  defaultInputType: "edge_list",
  defaultRawData: "0 1\n1 2\n2 3\n3 4\n4 0\n0 2",
  manifest: null,
};
