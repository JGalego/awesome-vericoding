// Dafny and Z3 run here, off the page's main thread, so typing stays smooth.
import { init } from "z3-solver";
import { allocate } from "./z3-memory.js";
import { z3Imports } from "./z3-bridge.js";

let z3;
let engine;

async function load(memorySizes) {
  const memory = allocate(memorySizes);
  importScripts("z3-built.js");
  const initZ3 = self.initZ3;
  self.initZ3 = () => initZ3({
    wasmMemory: memory,
    INITIAL_MEMORY: memory.buffer.byteLength,
    // Z3's own threads load this script again.
    mainScriptUrlOrBlob: "z3-built.js",
  });
  const { Z3 } = await init();
  z3 = z3Imports(Z3);
  postMessage({ type: "progress", text: "Loading Dafny…" });

  const { dotnet } = await import("./_framework/dotnet.js");
  const runtime = await dotnet
    .withModuleConfig({
      onDownloadResourceProgress: (done, total) =>
        postMessage({ type: "progress", text: `Loading Dafny… ${done}/${total} files` }),
    })
    .create();
  runtime.setModuleImports("z3", z3);
  const name = runtime.getConfig().mainAssemblyName;
  // Dafny's command line needs a program name, which only running Main sets.
  await runtime.runMain(name, []);
  engine = (await runtime.getAssemblyExports(name)).Engine;
}

onmessage = async ({ data }) => {
  try {
    if (data.type === "load") {
      await load(data.memorySizes);
      postMessage({ type: "ready" });
    } else if (data.type === "verify") {
      const output = await engine.Verify(data.source);
      z3.closeAll();
      postMessage({ type: "result", output });
    }
  } catch (error) {
    postMessage({ type: "failed", message: String(error?.message ?? error) });
  }
};
