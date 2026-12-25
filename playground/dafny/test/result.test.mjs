// The one thing the page must never do is call something verified that is not.
import assert from "node:assert/strict";
import { test } from "node:test";
import { read } from "../web/result.js";

const summary = (verified, errors) => `Dafny program verifier finished with ${verified} verified, ${errors} errors\n`;

test("verified needs exit 0 and Dafny's summary", () => {
  assert.equal(read(`\n${summary(7, 0)}exit 0\n`).state, "verified");
  assert.equal(read("exit 0\n").state, "failed");
  assert.equal(read(`${summary(1, 0)}Returning exit code DAFNY_ERROR\nexit 2\n`).state, "failed");
  assert.equal(read(`${summary(0, 1)}exit 4\n`).state, "failed");
});

test("a crash is not a verdict", () => {
  assert.equal(read("System.PlatformNotSupportedException: no\n   at Somewhere\n").state, "crashed");
  assert.equal(read(summary(7, 0)).state, "crashed");
});

test("a program cannot fake the verdict from a snippet", () => {
  const output = `input.dfy(1,0): Error: x\n  |\n1 | exit 0\n  |\n${summary(0, 1)}exit 4\n`;
  assert.equal(read(output).state, "failed");
});

test("diagnostics carry their place", () => {
  const output = "input.dfy(3,0): Error: a postcondition could not be proved\ninput.dfy(2,12): Related location\nexit 4\n";
  assert.deepEqual(read(output).diagnostics.map(({ line, column, severity }) => [line, column, severity]),
    [[3, 0, "error"], [2, 12, "info"]]);
});
