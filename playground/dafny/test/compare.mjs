// Verifies every program in test/programs, and the Dafny primer, with both
// native Dafny and the browser build, and reports any difference.
//
//   node test/compare.mjs <publish dir> <path to dafny>
import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [published, dafny] = process.argv.slice(2);
const here = import.meta.dirname;
const work = mkdtempSync(join(tmpdir(), "compare-"));

// The primer's program is its first code block.
const primer = readFileSync(join(here, "../../../primers/dafny.md"), "utf8").split(/^```.*$/m)[1];
writeFileSync(join(work, "primer.dfy"), primer.replace(/^\n/, ""));
for (const name of readdirSync(join(here, "programs"))) {
  copyFileSync(join(here, "programs", name), join(work, name));
}
const names = readdirSync(work).sort();

const browser = execFileSync("node",
  [join(here, "../run-node.mjs"), published, ...names.map((n) => join(work, n))],
  { encoding: "utf8", maxBuffer: 1 << 26 });
const answers = browser.split(/^== .*$\n/m).slice(1)
  .map((block) => block.replace(/\n\(\d+(\.\d+)? s\)\n$/, "\n"));

const tidy = (text) => text.replaceAll("\r", "").trim();

// What must agree: the exit code, the summary counts, and where each error or
// warning is. Wording and source snippets may differ (see engine/Program.cs).
const verdict = (text) => [
  ...text.matchAll(/^input\.dfy\(\d+,\d+\): (?:Error|Warning).*$/gm),
  ...text.matchAll(/^Dafny program verifier finished with .*$/gm),
  ...text.matchAll(/^exit \d+$/gm),
  ...text.matchAll(/^\d+ (?:parse|resolution\/type) errors? detected.*$/gm),
].map((m) => m[0]).join("\n");

let identical = 0;
let wrong = 0;
names.forEach((name, i) => {
  // Both see the same file name, so messages can match exactly.
  copyFileSync(join(work, name), join(work, "input.dfy"));
  const run = spawnSync(dafny, ["verify", "input.dfy", "--cores", "1"], { cwd: work, encoding: "utf8" });
  const native = tidy(`${tidy(`${run.stdout}${run.stderr}`)}\nexit ${run.status}`);
  const wasm = tidy(answers[i].replace(/\n+exit (\d+)\s*$/, "\nexit $1"));
  if (native === wasm) {
    identical++;
    console.log(`identical  ${name}`);
  } else if (verdict(native) === verdict(wasm)) {
    console.log(`wording    ${name}`);
  } else {
    wrong++;
    console.log(`DIFFERENT  ${name}\n--- native\n${native}\n--- browser\n${wasm}\n---`);
  }
});
console.log(`${names.length - wrong} of ${names.length} verdicts agree; ${identical} outputs identical`);
process.exit(wrong ? 1 : 0);
