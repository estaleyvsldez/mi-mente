// Construye dist/app.js (CodeMirror + UI) con esbuild. Uso: node build.mjs (desde una carpeta con node_modules)
import * as esbuild from "esbuild";
import { fileURLToPath } from "url";
const root = fileURLToPath(new URL(".", import.meta.url));
await esbuild.build({ entryPoints: [root + "src/main.js"], bundle: true, minify: true, format: "esm", target: ["safari15"], outfile: root + "dist/app.js", nodePaths: [process.env.NODE_PATH || "node_modules"], legalComments: "none" });
console.log("ok dist/app.js");
