// Drives the built playground in Chromium, at desktop and phone sizes.
//   node test/browser.mjs <url> [screenshot folder]
// Needs Playwright with its Chromium, which is not a dependency of the build.
import { createRequire } from "node:module";

const { chromium, devices } = createRequire(import.meta.url)("playwright");
const [url, shots] = process.argv.slice(2);
const browser = await chromium.launch();
let failures = 0;
const check = (ok, what) => {
  console.log(`${ok ? "ok  " : "FAIL"} ${what}`);
  if (!ok) failures++;
};

for (const [name, options] of [
  ["desktop", { viewport: { width: 1280, height: 800 } }],
  ["phone", { ...devices["iPhone 13"], defaultBrowserType: undefined }],
]) {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => message.type() === "error" && errors.push(message.text()));
  let bytes = 0;
  context.on("requestfinished", async (request) => {
    try { bytes += (await request.sizes()).responseBodySize; } catch { /* page closed */ }
  });

  const state = () => page.getAttribute("#results", "data-state");
  const status = () => page.textContent("#status");
  const finished = () => page.waitForFunction(
    () => !["busy", "idle"].includes(document.getElementById("results").dataset.state), null, { timeout: 240000 });
  const shot = (label) => shots && page.screenshot({ path: `${shots}/${name}-${label}.png` });

  const opened = Date.now();
  await page.goto(url);
  await page.waitForFunction(() => document.getElementById("engine").textContent === "Ready", null, { timeout: 240000 });
  console.log(`     ${name}: ready in ${(Date.now() - opened) / 1000} s, ${(bytes / 1e6).toFixed(1)} MB`);

  await page.click("#verify");
  await finished();
  check(await state() === "verified" && /7 verified, 0 errors/.test(await status()), `${name}: primer: ${await status()}`);
  await shot("verified");

  await page.selectOption("#examples", { label: "A proof that fails" });
  await page.click("#verify");
  await finished();
  check(await state() === "failed" && /1 error/.test(await status()), `${name}: failing: ${await status()}`);
  check(await page.locator(".cm-lintRange-error").count() > 0, `${name}: error is underlined`);
  await shot("failed");

  await page.click(".cm-content");
  await page.keyboard.press("Control+A");
  await page.keyboard.press("Delete");
  await page.keyboard.insertText("method M( {");
  await page.click("#verify");
  await finished();
  check(await state() === "failed", `${name}: parse error: ${await status()}`);

  // Stop must end a run and leave a verifier that still works.
  await page.selectOption("#examples", { label: "Lemmas by induction" });
  await page.click("#verify");
  await page.click("#verify");
  check(await status() === "Stopped.", `${name}: stop: ${await status()}`);
  await page.click("#verify");
  await finished();
  check(await state() === "verified", `${name}: verify after stop: ${await status()}`);

  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.click("#share");
  await page.waitForFunction(() => location.hash.startsWith("#code="));
  const shared = page.url();
  const source = await page.textContent(".cm-content");
  const other = await context.newPage();
  await other.goto(shared);
  await other.waitForSelector(".cm-content .cm-line");
  await other.waitForTimeout(500);
  check(await other.textContent(".cm-content") === source, `${name}: a shared link restores the program`);
  await other.close();

  // A phone widens its viewport to fit content that is too wide, so measure
  // against the screen, not innerWidth.
  const width = (options.viewport ?? devices["iPhone 13"].viewport).width;
  const widest = await page.evaluate(() => Math.max(...[...document.querySelectorAll("body, body *:not(.cm-scroller *)")]
    .map((element) => Math.round(element.getBoundingClientRect().right))));
  check(widest <= width, `${name}: everything fits the screen (${widest} of ${width}px)`);
  check(errors.length === 0, `${name}: no page errors ${errors.slice(0, 3).join(" | ")}`);
  await context.close();
}
await browser.close();
process.exit(failures ? 1 : 0);
