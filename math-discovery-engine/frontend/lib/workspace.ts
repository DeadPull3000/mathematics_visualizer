/**
 * The workspace key: a random string made once per browser. Saved sessions belong to it (the server keeps only
 * its hash), and there are no accounts: whoever has the key can open and delete the workspace's sessions.
 */

const STORAGE_KEY = "mde-workspace-key";
const VALID = /^[A-Za-z0-9_-]{32,128}$/;

/** Used when the browser blocks storage: the workspace then lasts until the page is closed. */
let inMemory: string | null = null;

function newKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export const isWorkspaceKey = (text: string) => VALID.test(text);

export function setWorkspaceKey(key: string): void {
  if (!VALID.test(key)) throw new Error("A workspace key is 32 to 128 letters, digits, '-' or '_'.");
  inMemory = key;
  try {
    localStorage.setItem(STORAGE_KEY, key);
  } catch {
    // storage is blocked or full: the key stays in memory
  }
}

export function workspaceKey(): string {
  let stored: string | null = null;
  try {
    stored = localStorage.getItem(STORAGE_KEY);
  } catch {
    // storage is blocked
  }
  if (stored && VALID.test(stored)) return stored;
  if (!inMemory) setWorkspaceKey(newKey());
  return inMemory!;
}
