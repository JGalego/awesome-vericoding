# Dafny Playground

Write and verify Dafny in the browser, at
<https://jgalego.github.io/awesome-vericoding/play/dafny/>. There is no server:
Dafny runs as WebAssembly on the reader's device.

## What It Is Made Of

| Part      | What we use                                                       |
| --------- | ----------------------------------------------------------------- |
| Verifier  | `DafnyDriver` 4.11.0 from NuGet, with its Boogie                  |
| Solver    | `z3-solver` 4.12.1 from npm, the version native Dafny defaults to |
| Runtime   | .NET 8 for WebAssembly                                            |
| Editor    | CodeMirror 6                                                      |
| Isolation | `coi-serviceworker`, since GitHub Pages cannot send the headers   |

Our own code is the bridge from Boogie to Z3 (`engine/`), a build step
(`patch/`) and the page (`web/`).

## Where It Differs From Native Dafny

- Dafny and Boogie are patched to start no threads and set no console colours.
  See [`patch/Program.cs`](patch/Program.cs).
- It runs Dafny's synchronous pipeline, because the one behind `dafny verify`
  hangs without threads. Verdicts match on the test programs, and some messages
  are worded differently.
- The Z3 binary's declared minimum memory is lowered, so that phones can load it.
  Phones get 512 MB or less, so a large proof can run out of memory there.
- One file at a time, and verification only: nothing is compiled or run.
- Very deep recursion can overflow the browser's stack.

For anything that matters, check with native Dafny.

## Build and Test

This needs Node 22 and the .NET 8 SDK.

```sh
npm ci
node build.mjs dist
node --test test/result.test.mjs
node test/compare.mjs engine/bin/playground /path/to/dafny   # against native Dafny 4.11.0
python3 -m http.server --directory dist                      # then open the printed address
node test/browser.mjs http://127.0.0.1:8000/                 # needs Playwright
```

## Upgrading Dafny

Change the version in `engine/Engine.csproj` and in `scripts/primers/dafny.sh`,
and check which Z3 it defaults to: that version goes in `package.json` and
`engine/Program.cs`. The build reaches into two private fields of
`DafnyOptions`, so expect it to fail loudly if they move, then run the tests.
