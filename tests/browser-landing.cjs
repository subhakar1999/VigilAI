/* Run after npm run build in packages/vigilai-console. No API, Docker or login needed. */
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const root = path.resolve(__dirname, "..");
const app = path.join(root, "packages", "vigilai-console");
const chrome = process.env.VIGILAI_CHROME_PATH || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "vigilai-landing-"));
const origin = "http://127.0.0.1:3100";
const pending = new Map();
const errors = [];
const mutations = [];
let browser, server, socket, sequence = 0;
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function waitFor(fn, label, timeout = 30000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) { try { if (await fn()) return; } catch {} await pause(250); }
  throw new Error(`Timed out: ${label}`);
}
function send(method, params = {}) {
  const id = ++sequence;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { pending.delete(id); reject(new Error(`CDP timeout: ${method}`)); }, 15000);
    pending.set(id, { resolve, reject, timer });
    socket.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const result = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true, userGesture: true });
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.text);
  return result.result.value;
}
async function click(label) {
  assert.ok(await evaluate(`(() => { const el = [...document.querySelectorAll('button')].find(el => el.textContent.trim() === ${JSON.stringify(label)}); if (!el) return false; el.click(); return true; })()`), `Missing button: ${label}`);
}
async function screenshot(name) {
  const shot = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
  const directory = path.join(root, ".artifacts");
  fs.mkdirSync(directory, { recursive: true });
  fs.writeFileSync(path.join(directory, name), Buffer.from(shot.data, "base64"));
}
async function main() {
  assert.ok(fs.existsSync(chrome), "Chrome missing; set VIGILAI_CHROME_PATH");
  // Refuse to attach to or stop somebody else's server on the test port.
  let occupied = false;
  try { await fetch(origin, { signal: AbortSignal.timeout(1000) }); occupied = true; } catch {}
  assert.equal(occupied, false, "Test port 3100 is already in use");
  server = spawn(process.execPath, [path.join(app, "node_modules/next/dist/bin/next"), "start", "--hostname", "127.0.0.1", "--port", "3100"], { cwd: app, windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
  let serverErrors = "";
  server.stderr.on("data", (chunk) => { serverErrors += chunk; });
  await waitFor(async () => (await fetch(origin)).ok, `temporary Next server (${serverErrors})`);
  browser = spawn(chrome, ["--headless=new", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], { windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
  let diagnostics = "";
  browser.stderr.on("data", (chunk) => { diagnostics += chunk; });
  await waitFor(() => /DevTools listening on (ws:\/\/\S+)/.test(diagnostics), "Chrome startup");
  const debugOrigin = new URL(diagnostics.match(/DevTools listening on (ws:\/\/\S+)/)[1]).origin.replace("ws:", "http:");
  const targets = await (await fetch(`${debugOrigin}/json/list`)).json();
  socket = new WebSocket(targets.find((target) => target.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (pending.has(message.id)) { const item = pending.get(message.id); pending.delete(message.id); clearTimeout(item.timer); message.error ? item.reject(new Error(message.error.message)) : item.resolve(message.result); }
    if (message.method === "Runtime.exceptionThrown") errors.push(message.params.exceptionDetails.text);
    if (message.method === "Log.entryAdded" && message.params.entry.level === "error") errors.push(message.params.entry.text);
    if (message.method === "Network.requestWillBeSent" && message.params.request.method !== "GET") mutations.push(message.params.request.method);
  };
  await send("Page.enable"); await send("Runtime.enable"); await send("Log.enable"); await send("Network.enable");
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send("Browser.grantPermissions", { origin, permissions: ["clipboardReadWrite", "clipboardSanitizedWrite"] });
  await send("Page.navigate", { url: origin });
  await send("Page.bringToFront");
  await waitFor(() => evaluate("document.querySelector('h1')?.textContent.includes('Your AI app.')"), "landing heading");
  // Wait for a state change to establish hydration instead of a fixed delay.
  await waitFor(async () => { await click("Data exposure"); return evaluate("document.querySelector('h3')?.textContent === 'research-agent'"); }, "interactive preview hydration");
  await click("Suggested fix");
  assert.ok(await evaluate("document.body.innerText.includes('Restrict outbound destinations')"));
  await click("Endpoint only");
  assert.ok(await evaluate("document.body.innerText.includes('Source and model evidence are missing')"));
  await click("Tool misuse");
  assert.ok(await evaluate("document.body.innerText.includes('Unauthorized shell tool observed')"));
  assert.equal(await evaluate("document.querySelectorAll('#platform article').length"), 6);
  assert.equal(await evaluate("document.querySelectorAll('#use-cases article').length"), 3);
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('Build your app. Keep your stack.')"));
  assert.ok(await evaluate("[...document.querySelectorAll('#onboard button')].find(b => b.textContent.includes('Previous')).disabled"));
  await evaluate("document.querySelector('#onboard details summary').click()");
  assert.ok(await evaluate("document.querySelector('#onboard details').open"));
  await click("Next step");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('https://your-agent.example/agent')"));
  assert.equal(await evaluate("document.querySelectorAll('#onboard input').length"), 0, "Walkthrough must not pretend to submit a real app");
  await click("Next step");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('Run pentest')"));
  await click("Next step");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel a[href=\"/console\"]') !== null"));
  assert.ok(await evaluate("[...document.querySelectorAll('#onboard button')].find(b => b.textContent.includes('Next step')).disabled"));
  await click("Previous");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('Choose the evidence you need.')"));
  await click("Let me try an example");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('without a model download')"));
  await click("Next step");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('http://localhost:9000/agents/safe-support')"));
  await click("Use a local AI model");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('Start-AI-Examples.cmd')"));
  await click("Next step");
  assert.ok(await evaluate("document.querySelector('#onboarding-panel').innerText.includes('http://localhost:9100/agent')"));
  await click("I have an AI app");
  await evaluate("document.querySelectorAll('#onboard ol button')[1].click()");
  assert.equal(await evaluate("document.querySelectorAll('#onboard ol button')[1].getAttribute('aria-current')"), "step");
  assert.deepEqual(mutations, [], "Product tour must not submit apps or trigger scans");
  assert.equal(await evaluate("document.documentElement.scrollWidth > innerWidth"), false, "Desktop overflow");
  assert.ok(await evaluate("[...document.images].every(image => image.complete && image.naturalWidth > 0)"), "Brand image did not load");
  assert.equal(await evaluate("[...document.querySelectorAll('a[href^=\"#\"]')].filter(a => !document.getElementById(a.hash.slice(1))).length"), 0, "Broken section link");
  assert.equal(await evaluate("document.querySelector('#quickstart details').open"), false, "Developer setup should be collapsed by default");
  await screenshot("landing-desktop.png");
  await evaluate("document.querySelector('#quickstart summary').click(); document.querySelector('[aria-label=\"Copy setup commands\"]').click()");
  try {
    await waitFor(() => evaluate("document.querySelector('#quickstart [role=status]')?.textContent.includes('copied')"), "copy success", 5000);
  } catch (error) {
    console.error("Clipboard browser state:", await evaluate("({ text: document.querySelector('#quickstart [role=status]')?.textContent, secure: isSecureContext, focused: document.hasFocus(), clipboard: Boolean(navigator.clipboard) })"));
    throw error;
  }
  assert.equal((await evaluate("navigator.clipboard.readText()")).replace(/\r\n/g, "\n"), "git clone https://github.com/subhakar1999/VigilAI.git\ncd VigilAI\n.\\Start-Local.cmd");
  for (const width of [768, 390, 320]) {
    await send("Emulation.setDeviceMetricsOverride", { width, height: 844, deviceScaleFactor: 1, mobile: true });
    await pause(200);
    assert.equal(await evaluate("document.documentElement.scrollWidth > innerWidth"), false, `Overflow at ${width}px`);
    await click("I have an AI app");
    for (let step = 0; step < 4; step += 1) {
      if (step > 0) await click("Next step");
      assert.equal(await evaluate("document.documentElement.scrollWidth > innerWidth"), false, `Onboarding step ${step + 1} overflow at ${width}px`);
    }
  }
  await click("I have an AI app");
  await click("Next step");
  await evaluate("document.querySelector('[aria-label=\"Toggle product navigation\"]').click()");
  assert.ok(await evaluate("document.querySelector('[aria-label=\"Mobile product navigation\"]').parentElement.open"));
  await evaluate("document.querySelector('#faq summary').click()");
  assert.ok(await evaluate("document.querySelector('#faq details').open"));
  await evaluate("document.querySelector('[aria-label=\"Toggle product navigation\"]').click()");
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 1, mobile: true });
  await evaluate("document.querySelector('#quickstart summary').click()");
  await screenshot("landing-mobile.png");
  // A browser denying clipboard permission must leave a useful fallback.
  await evaluate("document.querySelector('#quickstart summary').click(); Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: () => Promise.reject(new Error('denied')) } }); document.querySelector('[aria-label=\"Copy setup commands\"]').click()");
  await waitFor(() => evaluate("document.querySelector('#quickstart [role=status]')?.textContent.includes('Clipboard unavailable')"), "clipboard fallback");
  await send("Page.navigate", { url: `${origin}/integrations` });
  await waitFor(() => evaluate("document.body.innerText.includes('Put source checks in your pipeline.')"), "integration page");
  await waitFor(async () => { await click("Webhook example"); return evaluate("document.body.innerText.includes('No webhook is sent or saved')"); }, "webhook disclosure");
  assert.equal(await evaluate("[...document.querySelectorAll('button')].some(b => b.textContent.includes('Send Test'))"), false);
  assert.equal(await evaluate("document.documentElement.scrollWidth > innerWidth"), false, "Integration mobile overflow");
  await send("Page.navigate", { url: `${origin}/console` });
  await waitFor(() => evaluate("location.pathname === '/login' && Boolean(document.getElementById('username'))"), "protected console redirect");
  assert.deepEqual(errors, [], "Browser runtime errors");
  console.log("PASS: features/use cases, all onboarding paths and steps with no submissions, desktop/mobile preview, remediation, setup clipboard/fallback, navigation, FAQ, integration disclosure and login redirect. Screenshots: .artifacts/landing-{desktop,mobile}.png");
}
async function stop(child) {
  if (!child) return;
  child.kill();
  await Promise.race([new Promise((resolve) => { if (child.exitCode !== null) resolve(); else child.once("exit", resolve); }), pause(3000)]);
}
main().catch((error) => { console.error(error); process.exitCode = 1; }).finally(async () => {
  if (socket) socket.close();
  for (const item of pending.values()) clearTimeout(item.timer);
  await stop(browser); await stop(server);
  if (path.dirname(path.resolve(profile)) === path.resolve(os.tmpdir()) && path.basename(profile).startsWith("vigilai-landing-")) {
    try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch { console.error("Temporary Chrome profile remains:", profile); }
  }
});
