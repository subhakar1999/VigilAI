/* Test-only HTTPS stack started by tests/production-containers.py. */
const { spawn } = require("node:child_process");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const chrome = process.env.VIGILAI_CHROME_PATH || (process.platform === "win32" ? "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" : "/usr/bin/google-chrome");
const origin = "https://localhost:3443";
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "vigilai-production-browser-"));
let browser, socket, sequence = 0;
let pausedLogin;
const pending = new Map();
const errors = [];
async function waitFor(fn, label, timeout = 30000) {
  const until = Date.now() + timeout;
  while (Date.now() < until) { try { if (await fn()) return; } catch {} await new Promise(r => setTimeout(r, 250)); }
  throw new Error("Timed out: " + label);
}
function send(method, params = {}) {
  const id = ++sequence;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { pending.delete(id); reject(new Error("CDP timeout: " + method)); }, 15000);
    pending.set(id, { resolve, reject, timer }); socket.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const result = await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true, userGesture: true });
  if (result.exceptionDetails) throw new Error("Browser script failed: " + result.exceptionDetails.text);
  return result.result.value;
}
async function fill(selector, value) {
  assert.ok(await evaluate(`(() => { const el=document.querySelector(${JSON.stringify(selector)}); if(!el) return false; el.focus(); el.select(); return true; })()`));
  await send("Input.insertText", { text: value });
}
async function click(label) {
  assert.ok(await evaluate(`(() => { const b=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()===${JSON.stringify(label)}); if(!b) return false; b.click(); return true; })()`), label);
}
async function api(route, method = "GET", payload) {
  return evaluate(`fetch('/api/control/'+${JSON.stringify(route)}, {method:${JSON.stringify(method)},headers:{'Content-Type':'application/json'},${payload ? `body:JSON.stringify(${JSON.stringify(payload)}),` : ""}}).then(async r=>({status:r.status,body:r.status===204?null:await r.json()}))`);
}
async function login(username) {
  await send("Page.navigate", { url: origin + "/login" });
  await waitFor(() => evaluate("Boolean(document.getElementById('username'))"), "login form");
  // Use real input events after hydration.
  await new Promise(r => setTimeout(r, 600));
  await fill("#username", username); await fill("#password", "Container-test-password-DoNotUse99"); await click("Sign in");
  await waitFor(() => evaluate("location.pathname==='/console' && document.body.innerText.includes('Agent fleet')"), "production sign-in");
}
async function logout() {
  const result = await evaluate("fetch('/api/auth/logout',{method:'POST'}).then(r=>r.status)");
  assert.equal(result, 200);
}
async function main() {
  assert.ok(fs.existsSync(chrome), "Chrome not found");
  // The isolated stack uses its own local CA. Never reuse this flag for release checks.
  browser = spawn(chrome, ["--headless=new", "--disable-gpu", "--ignore-certificate-errors", "--no-first-run", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"], { windowsHide: true, stdio: ["ignore", "ignore", "pipe"] });
  let diagnostics = ""; browser.stderr.on("data", c => diagnostics += c);
  await waitFor(() => /DevTools listening on (ws:\/\/\S+)/.test(diagnostics), "Chrome");
  const debug = new URL(diagnostics.match(/DevTools listening on (ws:\/\/\S+)/)[1]).origin.replace("ws:", "http:");
  const targets = await (await fetch(debug + "/json/list")).json();
  socket = new WebSocket(targets.find(t => t.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve,reject) => { socket.onopen=resolve; socket.onerror=reject; });
  socket.onmessage = event => {
    const message=JSON.parse(event.data);
    if(pending.has(message.id)){const p=pending.get(message.id);pending.delete(message.id);clearTimeout(p.timer);message.error?p.reject(new Error(message.error.message)):p.resolve(message.result);}
    if(message.method==='Runtime.exceptionThrown')errors.push(message.params.exceptionDetails.text);
    if(message.method==='Fetch.requestPaused')pausedLogin=message.params.requestId;
  };
  await send("Page.enable"); await send("Runtime.enable"); await send("Network.enable");
  await send("Page.bringToFront");
  await send("Page.navigate", { url: origin + "/login" });
  await waitFor(() => evaluate("Boolean(document.getElementById('username'))"), "timeout test form");
  await new Promise(r=>setTimeout(r,600));
  await send("Fetch.enable", { patterns: [{ urlPattern: "*api/auth/login", requestStage: "Request" }] });
  await fill("#username", "owner-a"); await fill("#password", "Container-test-password-DoNotUse99"); await click("Sign in");
  await waitFor(()=>evaluate("document.querySelector('[role=alert]')?.textContent.includes('timed out')"),"bounded stalled sign-in",25000);
  if(pausedLogin)try{await send("Fetch.failRequest",{requestId:pausedLogin,errorReason:"Aborted"});}catch{}
  await send("Fetch.disable");
  await login("owner-b");
  const bravo = await api("scans/submit", "POST", {workload:{name:"browser-bravo-"+Date.now(),source_path:"agent.py"}});
  assert.equal(bravo.status, 201);
  await logout();
  await login("owner-a");
  assert.equal((await api("auth/me")).body.tenant_id,"alpha");
  assert.equal((await api("workloads/"+bravo.body.workload_id)).status,404);
  assert.equal((await api("workloads/"+bravo.body.workload_id,"DELETE")).status,404);
  const cookies=(await send("Network.getAllCookies")).cookies;
  const session=cookies.find(c=>c.name==='vigilai_session');
  assert.ok(session.secure && session.httpOnly && session.sameSite==='Lax');
  await send("Page.navigate",{url:origin+"/settings"});
  await waitFor(()=>evaluate("document.body.innerText.includes('Tenant accounts')"),"production access settings");
  await fill('input[name="label"]',"Browser test key");
  await click("Create API key");
  await waitFor(()=>evaluate("document.body.innerText.includes('Save this key privately')"),"one-time API key display");
  const visibleKey=await evaluate("[...document.querySelectorAll('code')].find(c=>c.textContent.startsWith('vai_'))?.textContent");
  assert.ok(visibleKey);
  const keyList=await api("auth/keys");
  assert.equal(JSON.stringify(keyList).includes(visibleKey),false);
  await click("I saved it — hide key");
  assert.equal(await evaluate("document.body.innerText.includes('Save this key privately')"),false);
  await logout();
  await login("viewer-a");
  assert.equal((await api("scans/submit","POST",{workload:{name:"forbidden"}})).status,403);
  assert.equal((await api("auth/accounts")).status,403);
  assert.equal((await api("workloads/"+bravo.body.workload_id)).status,404);
  await logout();
  assert.deepEqual(errors,[]);
  console.log("PASS: bounded stalled sign-in, HTTPS production login, Secure/HttpOnly/SameSite cookie, two-tenant isolation, role enforcement, access settings, one-time API keys and logout. Local CA exception used only by this test.");
}
main().catch(error=>{console.error(error.message);process.exitCode=1;}).finally(async()=>{
  if(socket)socket.close();for(const p of pending.values())clearTimeout(p.timer);
  if(browser){browser.kill();await new Promise(r=>setTimeout(r,1000));}
  if(path.dirname(path.resolve(profile))===path.resolve(os.tmpdir())&&path.basename(profile).startsWith('vigilai-production-browser-')){try{fs.rmSync(profile,{recursive:true,force:true,maxRetries:5,retryDelay:200});}catch{}}
});
