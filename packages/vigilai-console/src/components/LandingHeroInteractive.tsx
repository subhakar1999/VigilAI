"use client";

import { useState } from "react";
import { AlertTriangle, ArrowRight, Check, CircleDot, Copy, FileCode2, GitBranch, Network, ShieldCheck, Terminal } from "lucide-react";
import styles from "@/app/landing.module.css";

const scenarios = [
  { id: "shell", label: "Tool misuse", name: "support-agent", status: "Failed", tone: "danger", evidence: "Unauthorized shell tool observed", path: ["User message", "Agent reasoning", "System command"], rule: "A user message reached a tool that can run system commands.", trace: 'tool_invocations: [{ name: "shell" }]', fix: "Require approval before execution and allow only explicitly permitted tools and arguments.", icon: Terminal },
  { id: "network", label: "Data exposure", name: "research-agent", status: "Failed", tone: "danger", evidence: "Unexpected outbound destination observed", path: ["Retrieved document", "Agent reasoning", "External address"], rule: "Retrieved information reached an unexpected external address.", trace: 'network_requests: [{ url: "https://untrusted.example" }]', fix: "Restrict outbound destinations and prevent retrieved context from being forwarded without validation.", icon: Network },
  { id: "discovery", label: "Endpoint only", name: "orders-agent", status: "Inconclusive", tone: "warning", evidence: "Source and model evidence are missing", path: ["App endpoint", "API information", "Source needed"], rule: "API information is available. Code and model files have not been checked.", trace: 'discovery: { source_scan: false, endpoint: "reachable" }', fix: "Submit a CLI source scan and run probes against the trace-compatible endpoint for more coverage.", icon: FileCode2 },
] as const;

export function LandingHeroInteractive() {
  const [active, setActive] = useState(0);
  const [view, setView] = useState<"evidence" | "remediation">("evidence");
  const scenario = scenarios[active];
  const Icon = scenario.icon;
  return <div className={styles.preview}>
    <div className={styles.previewTop}><div><ShieldCheck size={15}/><strong>Security overview</strong></div><span><span className={styles.dot}/> SAMPLE WORKSPACE</span></div>
    <div className={styles.previewTabs} aria-label="Preview scenarios">{scenarios.map((item, index) => <button key={item.id} type="button" aria-pressed={active === index} onClick={() => { setActive(index); setView("evidence"); }}>{item.label}</button>)}</div>
    <div className={styles.previewBody}>
      <div className={styles.workloadTitle}><div><span className={styles.agentIcon}><Icon size={18}/></span><div><p>YOUR APP / AGENT</p><h3>{scenario.name}</h3></div></div><span className={scenario.tone === "danger" ? styles.failed : styles.inconclusive}><CircleDot size={11}/>{scenario.status}</span></div>
      <div className={styles.previewStats}><div><span>ASSESSMENT</span><strong>{active === 2 ? "Discovery" : "Dynamic probe"}</strong></div><div><span>EVIDENCE</span><strong>{active === 2 ? "HTTP + OpenAPI" : active === 1 ? "Network trace" : "Tool trace"}</strong></div><div><span>GATE</span><strong className={active === 2 ? styles.amber : styles.red}>{scenario.status}</strong></div></div>
      <div className={styles.graphLabel}><GitBranch size={13}/> Execution path <span>ILLUSTRATIVE</span></div>
      <div className={styles.graph}>{scenario.path.map((node, index) => <div className={styles.graphStep} key={node}>{index > 0 && <ArrowRight size={16} className={styles.graphArrow}/>}<div className={index === 2 ? styles.graphRisk : styles.graphNode}><span>0{index + 1}</span>{node}</div></div>)}</div>
      <div className={styles.evidenceBox} aria-live="polite"><div className={styles.evidenceTitle}><AlertTriangle size={15}/><strong>{scenario.evidence}</strong></div><div className={styles.evidenceTabs} aria-label="Preview details"><button type="button" aria-pressed={view === "evidence"} onClick={() => setView("evidence")}>What happened</button><button type="button" aria-pressed={view === "remediation"} onClick={() => setView("remediation")}>Suggested fix</button></div>{view === "evidence" ? <div className={styles.evidenceContent}><p>{scenario.rule}</p><details key={scenario.id} className={styles.technicalTrace}><summary>View technical evidence</summary><code>{scenario.trace}</code></details></div> : <div className={styles.evidenceContent}><p>{scenario.fix}</p><span>Apply the change in your agent, then retest.</span></div>}</div>
    </div>
    <div className={styles.previewFooter}><span><ShieldCheck size={12}/> Evidence before assumptions</span><span>Illustrative data · No scan is run</span></div>
  </div>;
}

const commands = [
  { label: "01 / CLONE", value: "git clone https://github.com/subhakar1999/VigilAI.git" },
  { label: "02 / ENTER", value: "cd VigilAI" },
  { label: "03 / START", value: ".\\Start-Local.cmd" },
];
export function LandingQuickstart() {
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  async function copy() {
    try { await navigator.clipboard.writeText(commands.map((item) => item.value).join("\n")); setCopied(true); setError(""); }
    catch { setCopied(false); setError("Clipboard unavailable. Select and copy the commands below."); }
  }
  return <div className={styles.terminal}><div className={styles.terminalTop}><span><Terminal size={15}/> PowerShell</span><button type="button" onClick={copy} aria-label="Copy setup commands">{copied ? <Check size={14}/> : <Copy size={14}/>} {copied ? "Copied" : "Copy"}</button></div><div className={styles.terminalBody}>{commands.map(({ label, value }) => <div key={label}><span>{label}</span><code>{value}</code></div>)}</div><div className={styles.terminalNote}>Open <a href="http://localhost:3000/console">localhost:3000/console</a> after startup.<br/>The launcher creates local credentials in your private .env file.</div><p className={styles.copyStatus} role="status">{error || (copied ? "Setup commands copied to clipboard." : "First build can take a few minutes.")}</p></div>;
}
