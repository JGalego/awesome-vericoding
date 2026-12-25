// Turns what Dafny printed into what the page shows.
const DIAGNOSTIC = /^input\.dfy\((\d+),(\d+)\): (Error|Warning|Related location|Related message)\b:? ?(.*)$/gm;

export function read(output) {
  const exit = output.match(/^exit (\d+)\s*$/m);
  const summary = output.match(/^Dafny program verifier finished with (.*)$/m)?.[1];
  const diagnostics = [...output.matchAll(DIAGNOSTIC)].map(([, line, column, kind, message]) => ({
    line: Number(line),
    column: Number(column),
    severity: kind === "Error" ? "error" : kind === "Warning" ? "warning" : "info",
    message: message || "related to the message above",
  }));
  const text = output
    .replace(/^exit \d+\s*$/m, "")
    .replace(/^No Dafny location information, so snippet can't be generated\.\n/gm, "")
    .trim();

  // Success only when Dafny itself says so. Anything else, including a crash,
  // must never read as verified.
  if (exit?.[1] === "0" && summary) {
    return { state: "verified", title: `Verified: ${summary}`, diagnostics, text };
  }
  if (!exit) {
    return { state: "crashed", title: "The verifier crashed", diagnostics, text };
  }
  return { state: "failed", title: summary ? `Not verified: ${summary}` : "Not verified", diagnostics, text };
}
