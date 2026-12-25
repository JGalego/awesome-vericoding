import { indentWithTab } from "@codemirror/commands";
import { setDiagnostics } from "@codemirror/lint";
import { Prec } from "@codemirror/state";
import { EditorView, keymap } from "@codemirror/view";
import { basicSetup } from "codemirror";
import { dafny } from "./dafny-mode.js";
import { read } from "./result.js";

const element = (id) => document.getElementById(id);
const verifyButton = element("verify");
const examplesMenu = element("examples");
const STORED = "awesome-vericoding:dafny-source";

const editor = new EditorView({
  parent: element("editor"),
  extensions: [
    Prec.highest(keymap.of([{ key: "Mod-Enter", run: () => (verify(), true) }])),
    basicSetup,
    keymap.of([indentWithTab]),
    dafny,
    EditorView.lineWrapping,
    EditorView.contentAttributes.of({ "aria-label": "Dafny program", autocapitalize: "off", autocorrect: "off" }),
    EditorView.updateListener.of((update) => {
      if (update.docChanged) remember(update.state.doc.toString());
    }),
  ],
});

function setSource(source) {
  editor.dispatch({ changes: { from: 0, to: editor.state.doc.length, insert: source } });
  show("idle", "Press Verify to check this program.");
  editor.dispatch(setDiagnostics(editor.state, []));
}

function remember(source) {
  try { localStorage.setItem(STORED, source); } catch { /* storage is off */ }
}

// A shared program travels compressed in the URL fragment, which the browser
// never sends to a server.
async function pipe(bytes, stream) {
  return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(stream)).arrayBuffer());
}
async function encode(source) {
  const packed = await pipe(new TextEncoder().encode(source), new CompressionStream("deflate-raw"));
  return btoa(Array.from(packed, (byte) => String.fromCharCode(byte)).join(""))
    .replaceAll("+", "-").replaceAll("/", "_").replaceAll("=", "");
}
async function decode(text) {
  const binary = atob(text.replaceAll("-", "+").replaceAll("_", "/"));
  const packed = Uint8Array.from(binary, (character) => character.charCodeAt(0));
  return new TextDecoder().decode(await pipe(packed, new DecompressionStream("deflate-raw")));
}

element("share").addEventListener("click", async () => {
  history.replaceState(null, "", `#code=${await encode(editor.state.doc.toString())}`);
  try {
    await navigator.clipboard.writeText(location.href);
    element("share").textContent = "Copied";
  } catch {
    element("share").textContent = "In address bar";
  }
  setTimeout(() => (element("share").textContent = "Share"), 2000);
});

async function start() {
  const examples = await (await fetch("examples.json")).json();
  for (const [index, example] of examples.entries()) {
    examplesMenu.add(new Option(example.name, String(index)));
  }
  examplesMenu.addEventListener("change", () => {
    const example = examples[Number(examplesMenu.value)];
    if (example) setSource(example.source);
    history.replaceState(null, "", location.pathname);
    examplesMenu.value = "";
  });

  let source;
  const shared = location.hash.match(/^#code=([\w-]+)$/);
  const named = location.hash.match(/^#example=([\w-]+)$/);
  try {
    if (shared) source = await decode(shared[1]);
    else if (named) source = examples.find((example) => example.id === named[1])?.source;
    else source = localStorage.getItem(STORED);
  } catch { /* a broken link or no storage: fall through to the first example */ }
  setSource(source || examples[0].source);
}

// --- The verifier ---------------------------------------------------------

let worker;
let ready = false;
let pending = false;
let busy = false;
let started = 0;
let timer;

function show(state, title, diagnostics = [], text = "") {
  element("results").dataset.state = state;
  element("status").textContent = title;
  element("output").textContent = text;
  element("raw").hidden = !text;
  element("diagnostics").replaceChildren(...diagnostics.map((diagnostic) => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = diagnostic.severity;
    button.textContent = `Line ${diagnostic.line}: ${diagnostic.message}`;
    button.addEventListener("click", () => {
      const position = offset(diagnostic);
      editor.dispatch({ selection: { anchor: position }, scrollIntoView: true });
      editor.focus();
    });
    item.append(button);
    return item;
  }));
}

// Dafny counts lines from 1 and columns from 0.
function offset({ line, column }) {
  const found = editor.state.doc.line(Math.min(line, editor.state.doc.lines));
  return Math.min(found.from + column, found.to);
}

function underline(diagnostics) {
  editor.dispatch(setDiagnostics(editor.state, diagnostics.map((diagnostic) => {
    const from = offset(diagnostic);
    const word = editor.state.doc.sliceString(from, from + 40).match(/^(\w+|\S+)/);
    return {
      from,
      to: from + (word ? word[0].length : 0),
      severity: diagnostic.severity,
      message: diagnostic.message,
    };
  }).sort((a, b) => a.from - b.from)));
}

function label() {
  verifyButton.textContent = busy || pending ? "Stop" : "Verify";
  verifyButton.classList.toggle("stop", busy || pending);
}

function finish() {
  busy = false;
  pending = false;
  clearInterval(timer);
  label();
}

// Phones often refuse large allocations, so they start lower.
const memorySizes = matchMedia("(pointer: coarse)").matches ? [512, 384, 256] : [1024, 768, 512, 256];

function load() {
  ready = false;
  worker = new Worker("worker.js");
  const fail = (message) => {
    worker.terminate();
    worker = undefined;
    finish();
    element("engine").textContent = "Verifier stopped";
    show("crashed", "The verifier could not continue", [], message);
  };
  worker.onerror = (event) => fail(event.message || "The verifier's worker failed.");
  worker.onmessage = ({ data }) => {
    if (data.type === "progress") {
      element("engine").textContent = data.text;
    } else if (data.type === "ready") {
      ready = true;
      element("engine").textContent = "Ready";
      if (pending) run();
    } else if (data.type === "result") {
      const seconds = ((performance.now() - started) / 1000).toFixed(1);
      finish();
      const result = read(data.output);
      underline(result.diagnostics);
      show(result.state, `${result.title} (${seconds} s)`, result.diagnostics, result.text);
    } else if (data.type === "failed") {
      fail(data.message);
    }
  };
  worker.postMessage({ type: "load", memorySizes });
}

function run() {
  pending = false;
  busy = true;
  started = performance.now();
  show("busy", "Verifying…");
  timer = setInterval(() => {
    element("status").textContent = `Verifying… ${Math.round((performance.now() - started) / 1000)} s`;
  }, 1000);
  label();
  worker.postMessage({ type: "verify", source: editor.state.doc.toString() });
}

function verify() {
  if (busy || pending) return;
  editor.dispatch(setDiagnostics(editor.state, []));
  if (!worker) load();
  if (ready) return run();
  pending = true;
  label();
  show("busy", "Waiting for the verifier to load…");
}

// Z3 cannot be interrupted from outside, so stopping replaces the worker.
function stop() {
  worker?.terminate();
  finish();
  show("idle", "Stopped.");
  load();
}

verifyButton.addEventListener("click", () => (busy || pending ? stop() : verify()));

await start();

// Z3 needs SharedArrayBuffer, which the service worker unlocks after one reload.
if (window.crossOriginIsolated) {
  load();
} else {
  setTimeout(() => {
    element("engine").textContent = "Unavailable";
    show("crashed", "This browser cannot run the verifier", [],
      "It needs SharedArrayBuffer. Private browsing, some in-app browsers and blocked service " +
      "workers turn it off. Try reloading, or open the page in Safari, Chrome, Edge or Firefox.");
  }, 6000);
}
