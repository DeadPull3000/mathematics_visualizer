// Serves the production build the way the Docker image does: the standalone server with the static
// assets and public/ copied next to it (`next start` does not run an `output: "standalone"` build).
// Usage: node e2e/serve.mjs <port>   (after `npm run build`)
import { cpSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const standalone = join(root, ".next", "standalone");
if (!existsSync(join(standalone, "server.js"))) {
  console.error("No standalone build in .next/standalone: run `npm run build` first.");
  process.exit(1);
}
cpSync(join(root, ".next", "static"), join(standalone, ".next", "static"), { recursive: true });
if (existsSync(join(root, "public"))) cpSync(join(root, "public"), join(standalone, "public"), { recursive: true });

process.env.PORT = process.argv[2] ?? "3000";
process.env.HOSTNAME = "127.0.0.1";
process.chdir(standalone);
await import(pathToFileURL(join(standalone, "server.js")).href);
