import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => cleanup());

// jsdom has no PointerEvent, so testing-library would send plain events without a button or coordinates.
if (typeof window !== "undefined") window.PointerEvent ??= window.MouseEvent as typeof PointerEvent;
