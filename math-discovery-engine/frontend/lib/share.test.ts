// @vitest-environment node
import { deflateRawSync } from "node:zlib";
import { describe, expect, it } from "vitest";

import { BAD_LINK, decodeShare, encodeShare, isShareHash, MAX_LINK_CHARS, TOO_LONG } from "./share";

const pack = (text: string | Buffer) => `#s=1.${deflateRawSync(text).toString("base64url")}`;

describe("share links", () => {
  it("round-trip a request, unicode and seeds included", async () => {
    const view = { domainId: "graph", request: { raw_data: "α β\n1 2", seed: 2 ** 53 - 1 }, viewMode: "saliency" as const };
    const hash = await encodeShare(view);
    expect(isShareHash(hash)).toBe(true);
    expect(hash).toMatch(/^#s=1\.[\w-]+$/);
    expect(await decodeShare(hash)).toEqual(view);
  });

  it("open links made by the notebook client", async () => {
    // client/src/mde_client; backend/tests/test_client.py holds a link made by this module.
    const link = "#s=1.q1ZKUbJSSi9KLMhQ0lEqUrKqVsrMKygtiS-pLEgFyqSmpKfG52QWl4BkE8vjUxJLEoHC5zYqnNukVFsLAA";
    expect(await decodeShare(link)).toEqual({ domainId: "graph", request: { input_type: "edge_list", raw_data: "α β" }, viewMode: undefined });
  });

  it("refuse inputs too large for a link", async () => {
    let raw = "";
    for (let i = 0; raw.length < 60_000; i++) raw += `${(i * 7919) % 100_003} ${(i * 104_729) % 99_991}\n`;
    await expect(encodeShare({ domainId: "graph", request: { raw } })).rejects.toThrow(TOO_LONG);
    await expect(encodeShare({ domainId: "graph", request: { raw: "a".repeat(1_000_001) } })).rejects.toThrow(TOO_LONG);
  });

  it("stop decompressing a bomb", async () => {
    const bomb = pack(Buffer.alloc(10_000_000, 32));
    expect(bomb.length).toBeLessThan(MAX_LINK_CHARS); // small enough to pass the first check
    await expect(decodeShare(bomb)).rejects.toThrow(BAD_LINK);
  });

  it.each([
    ["truncated", async () => (await encodeShare({ domainId: "graph", request: { a: "some text here" } })).slice(0, -6)],
    ["not base64", () => "#s=1.%%%"],
    ["another version", () => "#s=9.abc"],
    ["not JSON", () => pack("hello")],
    ["no request", () => pack('{"d":"graph"}')],
    ["a list as request", () => pack('{"d":"graph","r":[1]}')],
    ["a path as domain", () => pack('{"d":"../../admin","r":{}}')],
    ["too long", () => `#s=1.${"A".repeat(MAX_LINK_CHARS)}`],
  ])("refuse a link that is %s", async (_name, make) => {
    await expect(decodeShare(await make())).rejects.toThrow(BAD_LINK);
  });

  it("drop an unknown view mode", async () => {
    expect((await decodeShare(pack('{"d":"graph","r":{},"m":"evil"}'))).viewMode).toBeUndefined();
  });
});
