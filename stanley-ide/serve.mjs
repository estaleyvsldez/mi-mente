// Servidor local de desarrollo con COOP/COEP. Uso: node serve.mjs [puerto]
import http from "http"; import fs from "fs"; import path from "path"; import { fileURLToPath } from "url";
const root = path.dirname(fileURLToPath(import.meta.url)), port = +process.argv[2] || 8080;
const T = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".wasm": "application/wasm", ".json": "application/json", ".py": "text/plain", ".png": "image/png", ".webmanifest": "application/manifest+json", ".zip": "application/zip", ".whl": "application/zip" };
http.createServer((req, res) => {
  let p = decodeURIComponent(new URL(req.url, "http://x").pathname); if (p.endsWith("/")) p += "index.html";
  const f = path.join(root, p);
  if (!f.startsWith(root) || !fs.existsSync(f)) { res.writeHead(404); return res.end("404"); }
  const coi = process.argv.includes("--no-coi") ? {} : { "Cross-Origin-Opener-Policy": "same-origin", "Cross-Origin-Embedder-Policy": "require-corp" };
  res.writeHead(200, { "Content-Type": T[path.extname(f)] || "application/octet-stream", ...coi, "Cache-Control": "no-cache" });
  fs.createReadStream(f).pipe(res);
}).listen(port, () => console.log("http://localhost:" + port));
