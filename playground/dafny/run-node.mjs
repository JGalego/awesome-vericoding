// Runs the browser build under Node: node run-node.mjs <publish dir> file.dfy...
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { z3Imports } from "./web/z3-bridge.js";

const [published, ...files] = process.argv.slice(2);
const { init } = createRequire(import.meta.url)("z3-solver");
const { Z3, em } = await init();
const framework = resolve(published, "wwwroot/_framework/dotnet.js");
const { dotnet } = await import(pathToFileURL(framework));
const { setModuleImports, getAssemblyExports, getConfig, runMain } = await dotnet.create();
// Dafny's command line needs a program name, which only running Main sets.
await runMain(getConfig().mainAssemblyName, []);
const imports = z3Imports(Z3);
if (process.env.Z3_TRACE) {
  const evaluate = imports.eval;
  let calls = 0;
  imports.eval = async (id, commands) => {
    const n = ++calls;
    const start = Date.now();
    const answer = await evaluate(id, commands);
    console.error(`z3 #${n} context ${id}, ${commands.length} chars, ${Date.now() - start} ms -> `
      + JSON.stringify(answer.slice(0, 160)) + " <= " + JSON.stringify(commands.slice(-120)));
    return answer;
  };
}
setModuleImports("z3", imports);
const exports = await getAssemblyExports(getConfig().mainAssemblyName);
for (const file of files) {
  const start = Date.now();
  console.log(`== ${file}`);
  console.log(await exports.Engine.Verify(await readFile(file, "utf8")));
  console.log(`(${(Date.now() - start) / 1000} s)`);
}
em.PThread.terminateAllThreads();
process.exit(0);
