// The barcode reader's WebAssembly is served from our own domain, in step with the installed
// package, instead of from a CDN. Runs after every `npm install`, including on Vercel.
import { copyFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const wasm = fileURLToPath(import.meta.resolve("zxing-wasm/reader/zxing_reader.wasm"));
const out = join(import.meta.dirname, "..", "public", "zxing");
mkdirSync(out, { recursive: true });
copyFileSync(wasm, join(out, "zxing_reader.wasm"));
