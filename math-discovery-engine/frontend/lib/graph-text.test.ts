import { describe, expect, it } from "vitest";

import { graphBody, groupText } from "./graph-text";

describe("graphBody", () => {
  it("uses an edge list when it describes the whole graph", () => {
    expect(graphBody([0, 1, "a"], [[0, 1], [1, "a"]])).toEqual({ input_type: "edge_list", raw_data: "0 1\n1 a" });
  });

  it("keeps isolated vertices, which an edge list would lose", () => {
    const body = graphBody([0, 1, 2], [[0, 1]]);
    expect(body.input_type).toBe("json");
    expect(JSON.parse(body.raw_data).nodes).toEqual([{ id: 0 }, { id: 1 }, { id: 2 }]);
  });

  it("uses JSON for labels an edge list would change", () => {
    expect(graphBody(["a b", 1], [["a b", 1]]).input_type).toBe("json");
    expect(graphBody(["1", 2], [["1", 2]]).input_type).toBe("json"); // the text "1" would come back as the number 1
  });
});

describe("groupText", () => {
  it("writes free and torsion parts", () => {
    expect(groupText(0)).toBe("0");
    expect(groupText(1)).toBe("ℤ");
    expect(groupText(12)).toBe("ℤ¹²");
    expect(groupText(0, [2])).toBe("ℤ/2");
    expect(groupText(2, [2, 6])).toBe("ℤ² ⊕ ℤ/2 ⊕ ℤ/6");
  });
});
