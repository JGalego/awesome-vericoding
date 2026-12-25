// Builds the playground into a folder of static files.
//
//   npm ci && node build.mjs <output folder>
//
// Needs the .NET 8 SDK and Node 22.
import { execFileSync } from "node:child_process";
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { build } from "esbuild";
import { MINIMUM } from "./web/z3-memory.js";

const here = import.meta.dirname;
const out = resolve(process.argv[2] ?? join(here, "dist"));
const modules = join(here, "node_modules");
rmSync(out, { recursive: true, force: true });
mkdirSync(out, { recursive: true });

// Dafny, to WebAssembly.
const published = join(here, "engine/bin/playground");
rmSync(published, { recursive: true, force: true });
execFileSync("dotnet", ["publish", join(here, "engine"), "-c", "Release", "-o", published], { stdio: "inherit" });
// GitHub Pages compresses on its own and would never serve these copies.
cpSync(join(published, "wwwroot/_framework"), join(out, "_framework"), {
  recursive: true,
  filter: (path) => !/\.(br|gz)$/.test(path),
});

// The page and its worker.
await build({
  absWorkingDir: here,
  entryPoints: ["web/app.js"],
  outfile: join(out, "app.js"),
  bundle: true, minify: true, format: "esm", target: "es2022", legalComments: "none",
});
await build({
  absWorkingDir: here,
  entryPoints: ["web/worker.js"],
  outfile: join(out, "worker.js"),
  bundle: true, minify: true, format: "iife", target: "es2022", legalComments: "none",
  define: { global: "globalThis" },
  external: ["./_framework/*"],
});
for (const file of ["index.html", "style.css"]) {
  cpSync(join(here, "web", file), join(out, file));
}
cpSync(join(modules, "coi-serviceworker/coi-serviceworker.min.js"), join(out, "coi-serviceworker.js"));

// Z3, with the smaller minimum memory (see web/z3-memory.js).
for (const file of ["z3-built.js", "z3-built.worker.js"]) {
  cpSync(join(modules, "z3-solver/build", file), join(out, file));
}
writeFileSync(join(out, "z3-built.wasm"),
  lowerMinimumMemory(readFileSync(join(modules, "z3-solver/build/z3-built.wasm")), MINIMUM));

// The examples, read from the files that are already tested.
const examples = JSON.parse(readFileSync(join(here, "web/examples.json"), "utf8")).map(({ id, name, file }) => {
  let source = readFileSync(join(here, file), "utf8");
  // A primer's program is its first code block.
  if (file.endsWith(".md")) source = source.split(/^```.*$/m)[1].replace(/^\n/, "");
  return { id, name, source };
});
writeFileSync(join(out, "examples.json"), JSON.stringify(examples));

writeFileSync(join(out, "notices.txt"), notices());
console.log(`Built ${out}`);

// Rewrites the minimum in the binary's imported memory, keeping its length.
function lowerMinimumMemory(wasm, bytes) {
  let at = 8;
  const number = () => {
    let value = 0;
    let shift = 0;
    let byte;
    do {
      byte = wasm[at++];
      value += (byte & 127) * 2 ** shift;
      shift += 7;
    } while (byte & 128);
    return value;
  };
  const name = () => { const length = number(); at += length; };
  while (at < wasm.length) {
    const section = wasm[at++];
    const end = number() + at;
    if (section === 2) {
      for (let count = number(); count > 0; count--) {
        name();
        name();
        const kind = wasm[at++];
        if (kind === 0) number();
        else if (kind === 3) at += 2;
        else {
          if (kind === 1) at++;
          const flags = wasm[at++];
          const start = at;
          number();
          if (kind === 2) {
            let pages = bytes / 65536;
            for (let i = start; i < at; i++) {
              wasm[i] = (pages & 127) | (i < at - 1 ? 128 : 0);
              pages >>= 7;
            }
            return wasm;
          }
          if (flags & 1) number();
        }
      }
    }
    at = end;
  }
  throw new Error("z3-built.wasm imports no memory: has z3-solver changed?");
}

// What is shipped, and under which licence.
function notices() {
  const lines = [
    "The Dafny playground is built from the following software, unmodified except as",
    "described in playground/dafny/patch and playground/dafny/build.mjs in",
    "https://github.com/JGalego/awesome-vericoding.",
    "",
  ];
  const assets = JSON.parse(readFileSync(join(here, "engine/obj/project.assets.json"), "utf8"));
  const roots = Object.keys(assets.packageFolders);
  for (const [key, library] of Object.entries(assets.libraries).sort()) {
    if (library.type !== "package") continue;
    const folder = roots.map((root) => join(root, library.path)).find((path) => existsSync(path));
    const spec = readFileSync(join(folder, readdirSync(folder).find((file) => file.endsWith(".nuspec"))), "utf8");
    const field = (tag) => spec.match(new RegExp(`<${tag}(?: [^>]*)?>([^<]*)</${tag}>`))?.[1]?.trim() ?? "";
    lines.push(`${key.replace("/", " ")}: ${field("license") || field("licenseUrl")} ${field("copyright") || field("authors")}`);
  }
  lines.push("Mono .NET runtime for WebAssembly: MIT, (c) .NET Foundation and Contributors");
  lines.push("z3-solver 4.12.1 (Z3): MIT, (c) Microsoft Corporation");
  for (const name of ["codemirror", "@codemirror/view", "@codemirror/state", "@codemirror/language",
    "@lezer/highlight", "coi-serviceworker"]) {
    const license = join(modules, name, "LICENSE");
    if (existsSync(license)) lines.push("", `--- ${name}`, readFileSync(license, "utf8").trim());
  }
  lines.push("", "--- The MIT License", "",
    "Permission is hereby granted, free of charge, to any person obtaining a copy of this software and",
    "associated documentation files (the \"Software\"), to deal in the Software without restriction,",
    "including without limitation the rights to use, copy, modify, merge, publish, distribute,",
    "sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is",
    "furnished to do so, subject to the following conditions:", "",
    "The above copyright notice and this permission notice shall be included in all copies or",
    "substantial portions of the Software.", "",
    "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT",
    "NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND",
    "NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,",
    "DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,",
    "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.", "");
  return lines.join("\n");
}
