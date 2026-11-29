"use client";

import { useState } from "react";
import { Check, Copy, Download, Terminal } from "lucide-react";
import { generateIntegration, type IntegrationKind } from "@/lib/integrations";

const formats: { id: IntegrationKind; label: string; file: string }[] = [
  { id: "github", label: "GitHub Actions", file: "vigilai.yml" },
  { id: "gitlab", label: "GitLab CI", file: ".gitlab-ci.yml" },
  { id: "precommit", label: "Pre-commit", file: ".pre-commit-config.yaml" },
  { id: "webhooks", label: "Webhook example", file: "webhook-example.json" },
];

export function CicdWebhookGenerator() {
  const [active, setActive] = useState<IntegrationKind>("github");
  const [branch, setBranch] = useState("main");
  const [failOnGate, setFailOnGate] = useState(true);
  const [message, setMessage] = useState("");
  const content = generateIntegration(active, branch, failOnGate);
  const format = formats.find((item) => item.id === active)!;
  async function copy() {
    try { await navigator.clipboard.writeText(content); setMessage("Configuration copied."); }
    catch { setMessage("Clipboard unavailable. Select and copy the configuration below."); }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([content], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url; link.download = format.file; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setMessage("Download requested.");
  }
  return <div className="space-y-6">
    <section className="surface rounded-2xl p-6">
      <p className="mono text-xs tracking-widest text-[#c7f36a]">SOURCE SCAN INTEGRATIONS</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight">Put source checks in your pipeline.</h1>
      <p className="mt-3 max-w-3xl text-sm leading-7 text-white/60">Generate configuration for the current scanner CLI. These templates inspect checked-out source and write SARIF. Dynamic endpoint testing runs separately through the VigilAI console and worker.</p>
      <div className="mt-5 flex flex-wrap gap-2" aria-label="Integration format">{formats.map((item) => <button key={item.id} type="button" aria-pressed={active === item.id} onClick={() => { setActive(item.id); setMessage(""); }} className={`rounded-lg border px-4 py-2 text-xs ${active === item.id ? "border-[#c7f36a] bg-[#c7f36a] text-black" : "border-white/15 text-white/70 hover:bg-white/5"}`}>{item.label}</button>)}</div>
      {active === "github" && <label className="mt-5 block max-w-sm text-xs text-white/70">Target branch<input value={branch} maxLength={200} onChange={(event) => setBranch(event.target.value)} className="mt-2 block w-full rounded-lg border border-white/15 bg-black/30 p-3 text-sm outline-none focus:border-[#c7f36a]"/></label>}
      {active !== "webhooks" && <label className="mt-5 flex items-center gap-2 text-sm text-white/70"><input type="checkbox" checked={failOnGate} onChange={(event) => setFailOnGate(event.target.checked)} className="accent-[#c7f36a]"/> Fail the source scan on critical or high findings</label>}
      <p className="mt-4 text-xs leading-6 text-[#e5c37e]">{active === "webhooks" ? "Example payload only. No webhook is sent or saved. Provider-specific delivery is not implemented." : "Installation uses the main branch of the source repository. Pin a reviewed commit for reproducible CI. GitHub SARIF upload requires code scanning to be enabled and suitable repository permissions."}</p>
    </section>
    <section className="surface rounded-2xl p-4 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-4"><span className="mono inline-flex items-center gap-2 text-xs"><Terminal size={15}/>{format.file}</span><div className="flex gap-2"><button type="button" onClick={download} className="inline-flex items-center gap-2 rounded-lg border border-white/15 px-3 py-2 text-xs"><Download size={13}/>Download</button><button type="button" onClick={copy} className="inline-flex items-center gap-2 rounded-lg bg-[#c7f36a] px-3 py-2 text-xs text-black">{message === "Configuration copied." ? <Check size={13}/> : <Copy size={13}/>}Copy configuration</button></div></div>
      <pre className="mono overflow-x-auto rounded-xl border border-white/10 bg-black/40 p-5 text-xs leading-6 text-white/80">{content}</pre>
      <p role="status" className="mt-3 min-h-5 text-xs text-white/60">{message}</p>
    </section>
  </div>;
}
