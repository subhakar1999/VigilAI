/* Local browser integration test. Requires the Compose stack and Chrome. */
const { spawn, execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const root = path.resolve(__dirname, "..");
const chrome = process.env.VIGILAI_CHROME_PATH || "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe";
const profileParent = path.resolve(os.tmpdir());
const profile = fs.mkdtempSync(path.join(profileParent, "vigilai-browser-"));
let browser;
let socket;
let workerStopped = false;
const pending = new Map();
let commandId = 0;
const pollResponses = [];

function docker(...args) {
  return execFileSync("docker", ["compose", "--profile", "redteam", "--profile", "test-agents", ...args], { cwd: root, stdio: "pipe" });
}

async function waitFor(fn, label, timeout = 60000) {
  const deadline = Date.now() + timeout;
  let lastError;
  while (Date.now() < deadline) {
    try { const value = await fn(); if (value) return value; } catch (error) { lastError = error; }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error(`Timed out waiting for ${label}${lastError ? `: ${lastError.message}` : ""}`);
}

function send(method, params = {}) {
  const id = ++commandId;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    socket.send(JSON.stringify({ id, method, params }));
  });
}

async function evaluate(expression) {
  const result = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true });
  if (result.exceptionDetails) throw new Error("Browser script failed");
  return result.result.value;
}

async function clickButton(label) {
  const clicked = await evaluate(`(() => { const button = [...document.querySelectorAll('button')].find(item => item.textContent.trim() === ${JSON.stringify(label)}); if (!button) return false; button.click(); return true; })()`);
  if (!clicked) throw new Error(`Button not found: ${label}`);
}

async function fill(id, value) {
  if (!await evaluate(`(() => { const input = document.getElementById(${JSON.stringify(id)}); if (!input) return false; input.focus(); input.select(); return true; })()`)) throw new Error(`Input not found: ${id}`);
  await send("Input.insertText", { text: value });
}

async function main() {
  const settings = {};
  for (const line of fs.readFileSync(path.join(root, ".env"), "utf8").split(/\r?\n/)) {
    const match = line.match(/^([A-Z_]+)=(.*)$/);
    if (match) settings[match[1]] = match[2].replace(/^['"]|['"]$/g, "");
  }
  if (!settings.VIGILAI_ADMIN_USERNAME || !settings.VIGILAI_ADMIN_PASSWORD) throw new Error("Local login credentials are missing");
  if (!fs.existsSync(chrome)) throw new Error("Chrome not found; set VIGILAI_CHROME_PATH");

  browser = spawn(chrome, ["--headless=new", "--disable-gpu", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], { windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
  let diagnostics = "";
  browser.stderr.on("data", (chunk) => { diagnostics += chunk.toString(); });
  const browserUrl = await waitFor(() => diagnostics.match(/DevTools listening on (ws:\/\/[^\s]+)/)?.[1], "Chrome startup");
  const debugOrigin = new URL(browserUrl).origin.replace("ws:", "http:");
  const targets = await (await fetch(`${debugOrigin}/json/list`)).json();
  const page = targets.find((target) => target.type === "page");
  if (!page) throw new Error("Chrome did not create a page");
  socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const promise = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) promise.reject(new Error(message.error.message)); else promise.resolve(message.result);
    }
    if (message.method === "Network.responseReceived" && message.params.response.url.includes("/api/control/pentest/requests/")) {
      pollResponses.push(message.params.response.status);
    }
  };
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Network.enable");
  await send("Page.navigate", { url: "http://localhost:3000/login" });
  await waitFor(() => evaluate("Boolean(document.getElementById('username'))"), "login form");
  console.log("Login form loaded.");
  // Wait for the client bundle to hydrate before interacting with React inputs.
  await new Promise((resolve) => setTimeout(resolve, 2000));
  await fill("username", settings.VIGILAI_ADMIN_USERNAME);
  await fill("password", settings.VIGILAI_ADMIN_PASSWORD);
  await clickButton("Sign in");
  try {
    await waitFor(() => evaluate("location.pathname === '/console' && document.body.innerText.includes('Agent fleet')"), "signed-in fleet", 30000);
  } catch (error) {
    const state = await evaluate("({path: location.pathname, alert: document.querySelector('[role=alert]')?.textContent ?? null, button: document.querySelector('form button:not([type])')?.textContent?.trim() ?? null, usernameLength: document.getElementById('username')?.value.length, passwordLength: document.getElementById('password')?.value.length, valid: document.querySelector('form')?.checkValidity()})");
    console.error("Sign-in page state:", state);
    throw error;
  }
  console.log("Signed in and loaded the fleet.");

  await clickButton("Add agent");
  await clickButton("Safe support");
  const name = `Browser polling test ${Date.now()}`;
  await fill("workload-name", name);
  await clickButton("Discover endpoint");
  await waitFor(() => evaluate("location.pathname.startsWith('/workloads/') && document.body.innerText.includes('Run pentest')"), "new workload");
  const workloadPath = await evaluate("location.pathname");
  console.log(`Created ${name}: ${workloadPath}`);

  docker("stop", "redteam");
  workerStopped = true;
  await clickButton("Run pentest");
  await waitFor(() => evaluate("document.body.innerText.includes('Waiting for a red-team worker')"), "queued state");
  await waitFor(() => pollResponses.filter((status) => status === 200).length >= 2, "repeated browser polling", 20000);
  console.log(`Queued state visible; observed ${pollResponses.length} successful polling responses.`);

  docker("start", "redteam");
  workerStopped = false;
  await waitFor(() => evaluate("document.body.innerText.includes('Assessment complete. Review the updated results below.')"), "completed status");
  await waitFor(() => evaluate("document.body.innerText.includes('Latest dynamic run')"), "automatically refreshed results");
  console.log("Completed state and refreshed results appeared without a manual page refresh.");

  if (!settings.VIGILAI_API_TOKEN) throw new Error("Local API token is missing");
  const failedName = `Browser polling 404 test ${Date.now()}`;
  // Submit an explicitly invalid endpoint to exercise the worker's error path;
  // normal endpoint onboarding rejects this URL when OpenAPI is available.
  const submitted = await fetch("http://localhost:8000/api/v1/scans/submit", {
    method: "POST",
    headers: { Authorization: `Bearer ${settings.VIGILAI_API_TOKEN}`, "Content-Type": "application/json" },
    body: JSON.stringify({ workload: { name: failedName, endpoint_url: "http://host.docker.internal:9000/console" } }),
  });
  if (!submitted.ok) throw new Error(`Could not create failed-run test workload (${submitted.status})`);
  const failedWorkload = await submitted.json();
  await send("Page.navigate", { url: `http://localhost:3000/workloads/${encodeURIComponent(failedWorkload.workload_id)}` });
  await waitFor(() => evaluate("document.body.innerText.includes('Run pentest')"), "failed-run workload");
  await new Promise((resolve) => setTimeout(resolve, 1500));
  await clickButton("Run pentest");
  await waitFor(() => evaluate("document.body.innerText.includes('Assessment could not run:') && document.body.innerText.includes('404') && document.body.innerText.includes('Retry pentest')"), "failed assessment and retry action");
  console.log(`404 failure and retry action appeared automatically: ${failedName}.`);
}

main().catch((error) => { console.error(`Browser polling test failed: ${error.message}`); process.exitCode = 1; }).finally(async () => {
  if (workerStopped) {
    try { docker("start", "redteam"); } catch { console.error("Could not restore the red-team worker; start it with docker compose."); process.exitCode = 1; }
  }
  if (socket) socket.close();
  if (browser) {
    browser.kill();
    await new Promise((resolve) => { if (browser.exitCode !== null) resolve(); else { browser.once("exit", resolve); setTimeout(resolve, 3000); } });
  }
  // Only remove the temporary profile created by this test.
  if (path.dirname(path.resolve(profile)) === profileParent && path.basename(profile).startsWith("vigilai-browser-")) {
    try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch { console.error("Could not remove temporary Chrome profile:", profile); }
  }
});
