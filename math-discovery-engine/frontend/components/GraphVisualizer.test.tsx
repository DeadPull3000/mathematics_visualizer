import { act, render } from "@testing-library/react";
import type { ComponentType } from "react";
import { beforeEach, expect, it, vi } from "vitest";

// The WebGL component is replaced by a recorder: what matters here is what it is given, and how often.
const seen = vi.hoisted(() => ({ props: [] as Record<string, unknown>[] }));

vi.mock("next/dynamic", async () => {
  const React = await import("react");
  return {
    default: (load: () => Promise<unknown>) => {
      const Lazy = React.lazy(async () => {
        const loaded = (await load()) as { default?: ComponentType } & ComponentType;
        return { default: loaded.default ?? loaded };
      });
      return function Dynamic(props: Record<string, unknown>) {
        return React.createElement(React.Suspense, { fallback: null }, React.createElement(Lazy, props));
      };
    },
  };
});
vi.mock("react-force-graph-3d", () => ({
  default: (props: Record<string, unknown>) => {
    seen.props.push(props);
    return null;
  },
}));

import GraphVisualizer from "./GraphVisualizer";

const nodes = [0, 1, 2];
const edges = [[0, 1], [1, 2]];

beforeEach(() => {
  seen.props.length = 0;
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} });
});

/** Renders and lets both lazy components load, so that what was recorded last is what is on screen. */
async function mount() {
  const view = render(<GraphVisualizer nodes={nodes} edges={edges} />);
  // Each act() commits what has loaded so far.
  for (let i = 0; i < 50 && seen.props.length === 0; i++) {
    await act(async () => {
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
  }
  expect(seen.props.length).toBeGreaterThan(0);
  return view;
}

it("keeps the same graph data when a node is hovered, so the layout does not restart", async () => {
  await mount();
  const first = seen.props.at(-1)!;
  const renders = seen.props.length;
  const graph = first.graphData as { nodes: unknown[] };

  act(() => (first.onNodeHover as (n: unknown) => void)(graph.nodes[0]));

  expect(seen.props.length).toBeGreaterThan(renders);
  expect(seen.props.at(-1)!.linkVisibility).not.toBe(first.linkVisibility); // the hover did reach the component
  expect(seen.props.at(-1)!.graphData).toBe(first.graphData);
});

it("does not render the scene again when the parent re-renders with the same props", async () => {
  const { rerender } = await mount();
  const renders = seen.props.length;
  rerender(<GraphVisualizer nodes={nodes} edges={edges} />);
  expect(seen.props.length).toBe(renders);
});
