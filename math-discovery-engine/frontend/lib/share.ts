/**
 * Share links: the request behind the result on screen, compressed into the URL's fragment, as
 * `#s=1.<base64url of deflated JSON>`. The browser never sends the fragment to a server, so what is shared is
 * known only to those who have the link. Opening it computes the request again.
 *
 * A link can come from anyone, so decoding trusts nothing: its size is capped before and during decompression
 * (a small link can decompress to gigabytes), and its shape is checked. The server validates the request itself.
 */

import type { ViewMode } from "@/state/workbench";

export interface SharedView {
  domainId: string;
  request: Record<string, unknown>;
  viewMode?: ViewMode;
}

const PREFIX = "#s=1.";
/** Longer links are cut off by some chat and mail programs. */
export const MAX_LINK_CHARS = 16_000;
/** The server's own limit on a saved request (MAX_REQUEST_CHARS). */
const MAX_JSON_BYTES = 1_000_000;

export const BAD_LINK = "This share link is damaged or incomplete, so it cannot be opened.";
export const TOO_LONG = "This input is too large for a link. Save it to a session instead.";

export const isShareHash = (hash: string) => hash.startsWith("#s=");

function toBase64Url(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function fromBase64Url(text: string): Uint8Array<ArrayBuffer> {
  return Uint8Array.from(atob(text.replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0));
}

/** Everything the stream yields, or an error once it exceeds `limit` bytes. */
async function readUpTo(stream: ReadableStream<Uint8Array>, limit: number): Promise<Uint8Array> {
  const reader = stream.getReader();
  const chunks: Uint8Array[] = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > limit) {
      await reader.cancel().catch(() => undefined);
      throw new Error("too large");
    }
    chunks.push(value);
  }
  const all = new Uint8Array(size);
  let offset = 0;
  for (const chunk of chunks) {
    all.set(chunk, offset);
    offset += chunk.length;
  }
  return all;
}

const through = (bytes: Uint8Array<ArrayBuffer>, transform: CompressionStream | DecompressionStream) =>
  new Blob([bytes]).stream().pipeThrough(transform);

/** The fragment that opens this view, or an error (TOO_LONG) when it would make an unwieldy link. */
export async function encodeShare(view: SharedView): Promise<string> {
  const json = JSON.stringify({ d: view.domainId, r: view.request, ...(view.viewMode && { m: view.viewMode }) });
  const bytes = new TextEncoder().encode(json);
  if (bytes.length > MAX_JSON_BYTES) throw new Error(TOO_LONG);
  const packed = await readUpTo(through(bytes, new CompressionStream("deflate-raw")), Infinity);
  const hash = PREFIX + toBase64Url(packed);
  if (hash.length > MAX_LINK_CHARS) throw new Error(TOO_LONG);
  return hash;
}

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export async function decodeShare(hash: string): Promise<SharedView> {
  try {
    if (!hash.startsWith(PREFIX) || hash.length > MAX_LINK_CHARS) throw new Error("not a link we made");
    const packed = fromBase64Url(hash.slice(PREFIX.length));
    const bytes = await readUpTo(through(packed, new DecompressionStream("deflate-raw")), MAX_JSON_BYTES);
    const data: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
    if (!isRecord(data) || typeof data.d !== "string" || !/^[\w-]{1,64}$/.test(data.d) || !isRecord(data.r)) {
      throw new Error("wrong shape");
    }
    const viewMode = data.m === "spectral" || data.m === "saliency" ? data.m : undefined;
    return { domainId: data.d, request: data.r, viewMode };
  } catch {
    throw new Error(BAD_LINK);
  }
}
