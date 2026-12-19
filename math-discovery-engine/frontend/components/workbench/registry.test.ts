import { describe, expect, it } from "vitest";

import { initialState, type WorkbenchState } from "@/state/workbench";
import { PLACEHOLDER_DOMAIN, type Domain } from "@/types/domain";
import { endpointOf, featureFor, FEATURES, GENERIC_FEATURE, graphRequestBody, surfaceRequestBody } from "./registry";

const withInputs = (patch: Partial<WorkbenchState["inputs"]>): WorkbenchState => ({
  ...initialState,
  inputs: { ...initialState.inputs, ...patch },
});

describe("renderer registry", () => {
  it("has a feature for every bespoke renderer and falls back to the generic one", () => {
    for (const kind of ["graph-3d", "surface-mesh", "knot-3d", "circuit-dag", "isosurface", "dataset", "point-cloud", "graph-pair"] as const) {
      expect(FEATURES[kind]).toBeDefined();
    }
    expect(featureFor("invariants-table")).toBe(GENERIC_FEATURE);
  });

  it("builds graph requests from each input mode", () => {
    const graph = initialState.inputs.graph;
    expect(graphRequestBody(withInputs({ graph: { ...graph, mode: "formula", formula: " C_6 " } }).inputs, PLACEHOLDER_DOMAIN))
      .toEqual({ input_type: "formula", raw_data: "C_6" });
    expect(graphRequestBody(withInputs({ graph: { ...graph, mode: "paste", pasted: "0 1" } }).inputs, PLACEHOLDER_DOMAIN))
      .toEqual({ input_type: "edge_list", raw_data: "0 1" });
    // Nothing pasted: the domain's own example.
    expect(graphRequestBody(initialState.inputs, PLACEHOLDER_DOMAIN))
      .toEqual({ input_type: PLACEHOLDER_DOMAIN.defaultInputType, raw_data: PLACEHOLDER_DOMAIN.defaultRawData });
    expect(() => graphRequestBody(withInputs({ graph: { ...graph, mode: "upload", file: "" } }).inputs, PLACEHOLDER_DOMAIN))
      .toThrow(/No file loaded/);
    expect(() => graphRequestBody(withInputs({ graph: { ...graph, mode: "formula", formula: "  " } }).inputs, PLACEHOLDER_DOMAIN))
      .toThrow(/Formula is empty/);
  });

  it("explains what is missing instead of sending an empty formula", () => {
    const state = withInputs({ knot: { formula: "" } });
    expect(() => FEATURES["knot-3d"]!.request(state, PLACEHOLDER_DOMAIN)).toThrow(/Trefoil/);
  });

  it("sends the cut vertices and the custom surface's expressions", () => {
    const surface = { ...initialState.inputs.surface, shape: "Custom" as const, uMax: "oops" };
    const body = surfaceRequestBody({ ...withInputs({ surface }), deletedSurfaceNodes: [3, 9] });
    expect(body).toMatchObject({ shape: "Custom", deleted_nodes: [3, 9], expr_x: surface.exprX, u_max: 6.283 });
    expect(surfaceRequestBody(initialState)).not.toHaveProperty("deleted_nodes");
  });

  it("unwraps the batch response into its rows", () => {
    const request = FEATURES.dataset!.request(withInputs({ batch: { samples: 40 } }), PLACEHOLDER_DOMAIN);
    expect(request.body).toEqual({ num_samples: 40 });
    expect(request.transform!({ data: [1, 2] })).toEqual([1, 2]);
    expect(FEATURES.dataset!.action(withInputs({ batch: { samples: 40 } }).inputs)).toContain("40");
  });

  it("generic domains post their form and need their manifest", () => {
    const domain = { ...PLACEHOLDER_DOMAIN, id: "polynomials", renderer: "invariants-table" } as Domain;
    expect(() => GENERIC_FEATURE.request(initialState, domain)).toThrow(/manifest/);
    const withManifest = { ...domain, manifest: { endpoint: "/api/v1/domains/polynomials" } } as unknown as Domain;
    const state = withInputs({ generic: { raw_data: "C_7" } });
    expect(GENERIC_FEATURE.request(state, withManifest).body).toEqual({ raw_data: "C_7" });
    expect(endpointOf(withManifest)).toBe("/api/v1/domains/polynomials");
    expect(endpointOf(domain)).toBe("/api/v1/domains/polynomials");
  });
});
