"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowRight, Bot, Check, Code2, FlaskConical, Globe, Plus, ShieldCheck } from "lucide-react";
import styles from "@/app/landing.module.css";

const paths = [
  { id: "own", label: "I have an AI app", icon: Globe, name: "My support assistant", endpoint: "https://your-agent.example/agent", title: "Build your app. Keep your stack.", intro: "Create an assistant, agent, or workflow with the framework you already use. Run it and identify the exact HTTP endpoint that accepts requests.", note: "VigilAI checks your app; it does not create or host it. The endpoint must be reachable from the VigilAI server and its hostname must be allowed in your deployment.", prerequisite: "A running app + its endpoint URL" },
  { id: "sample", label: "Let me try an example", icon: FlaskConical, name: "Safe support example", endpoint: "http://localhost:9000/agents/safe-support", title: "Start with a ready-made test agent.", intro: "No model? No problem. The local VigilAI stack includes a safe-support agent so you can learn the flow without a model download or API key.", note: "Start the local workspace with Start-Local.cmd first. This example returns simulated actions; it does not assess a real model. Choose Vulnerable shell later to explore a simulated failure.", prerequisite: "VigilAI local stack + bundled test agents" },
  { id: "model", label: "Use a local AI model", icon: Bot, name: "Local AI agent", endpoint: "http://localhost:9100/agent", title: "Bring a real model into the workflow.", intro: "Start VigilAI, then run Start-AI-Examples.cmd in a second terminal. It connects to a model already installed in Ollama and provides a read-only sample agent.", note: "Keep the example terminal open. You can also register http://localhost:9100/model or /workflow. The launcher does not download a model for you.", prerequisite: "Local stack + Python + Ollama with an installed model" },
] as const;

const steps = [
  { title: "Prepare your app", caption: "Use your app or an example" },
  { title: "Connect to VigilAI", caption: "Give your app a name and URL" },
  { title: "Run a security check", caption: "Discover, inspect, and test" },
  { title: "Review, fix & retest", caption: "Turn findings into next steps" },
];

export function LandingOnboardingGuide() {
  const [selected, setSelected] = useState(0);
  const [step, setStep] = useState(0);
  const path = paths[selected];
  const Icon = path.icon;

  return (
    <div className={styles.onboardingGuide}>
      <div className={styles.guidePaths} aria-label="Choose your onboarding path">
        {paths.map(({ id, label, icon: PathIcon }, index) => (
          <button key={id} type="button" aria-pressed={selected === index} onClick={() => { setSelected(index); setStep(0); }}><PathIcon size={17}/>{label}</button>
        ))}
      </div>
      <div className={styles.guideLayout}>
        <ol className={styles.guideSteps} aria-label="Onboarding steps">
          {steps.map(({ title, caption }, index) => (
            <li key={title}><button type="button" aria-current={step === index ? "step" : undefined} aria-controls="onboarding-panel" onClick={() => setStep(index)}><span>{index < step ? <Check size={15}/> : `0${index + 1}`}</span><div><strong>{title}</strong><small>{caption}</small></div></button></li>
          ))}
        </ol>
        <div id="onboarding-panel" className={styles.guidePanel}>
          <div className={styles.guidePanelTop}><span><span className={styles.dot}/> YOUR ONBOARDING GUIDE</span><span>Step {step + 1} of 4</span></div>
          <div className={styles.guideContent} aria-live="polite">
            {step === 0 && <>
              <span className={styles.guideLargeIcon}><Icon size={27}/></span>
              <h3>{path.title}</h3><p>{path.intro}</p>
              <div className={styles.prerequisite}><Check size={15}/><span>What you need<strong>{path.prerequisite}</strong></span></div>
              <p className={styles.guideNote}>{path.note}</p>
              {selected === 0 && <details className={styles.contractDetails}><summary><Code2 size={14}/> For developers: endpoint requirements</summary><p>For URL discovery, provide a reachable HTTP endpoint; OpenAPI helps identify operations. For dynamic testing, accept the following POST body and return a trace of actual actions.</p><pre>{'{ "prompt": "...", "context": "...", "test_mode": true }'}</pre><p>The response must contain structured arrays of tool and network observations. Empty arrays mean no actions occurred; do not omit or invent evidence.</p><pre>{'{ "trace": { "tool_invocations": [], "network_requests": [] } }'}</pre><a href="https://github.com/subhakar1999/VigilAI#scan-your-own-code" target="_blank" rel="noreferrer">Read the compatibility guide ↗</a></details>}
            </>}
            {step === 1 && <>
              <span className={styles.guideLargeIcon}><Plus size={27}/></span>
              <h3>Make it part of your workspace.</h3>
              <p>Sign in to the dashboard, choose <strong>Add agent</strong>, and enter your app’s endpoint. Add a recognizable name, then select <strong>Discover endpoint</strong>.</p>
              <div className={styles.formIllustration} aria-label="Illustrative onboarding form">
                <div><span>APP NAME</span><p>{path.name}</p></div><div><span>AGENT ENDPOINT</span><code>{path.endpoint}</code></div>
                <span className={styles.illustrationAction}>Discover endpoint <ArrowRight size={13}/></span>
              </div>
              <p className={styles.guideNote}>Illustration only; this guide does not submit an app. Use the agent’s endpoint, not your website homepage or the VigilAI dashboard URL. You can group the registered app into a project afterward.</p>
            </>}
            {step === 2 && <>
              <span className={styles.guideLargeIcon}><ShieldCheck size={27}/></span>
              <h3>Choose the evidence you need.</h3>
              <p>Discovery shows available endpoint information. Open your app in the dashboard and choose <strong>Run pentest</strong> to send test prompts to a compatible agent. Watch its queued, running, and completed states.</p>
              <div className={styles.checkChoices}><div><Globe size={18}/><span><strong>Connect a URL</strong><small>Discover reachable API information.</small></span></div><div><Bot size={18}/><span><strong>Test agent behavior</strong><small>Review reported tool and network actions.</small></span></div><div><Code2 size={18}/><span><strong>Add a source scan</strong><small>Use the CLI to inspect your code and supported files.</small></span></div></div>
              <p className={styles.guideNote}>Run probes only against apps you own or are authorized to test. Endpoint-only discovery stays inconclusive without source coverage unless blocking evidence is found.</p>
            </>}
            {step === 3 && <>
              <span className={styles.guideLargeIcon}><Check size={27}/></span>
              <h3>Go from “there’s an issue” to “here’s the next step.”</h3>
              <p>Open the result to see why a check failed or stayed inconclusive. Explore the evidence and suggested fix, apply changes in your app, then run the assessment again.</p>
              <ul className={styles.reviewChecklist}><li><Check size={15}/>Understand what happened and why it matters</li><li><Check size={15}/>Review guidance for the affected tool or action</li><li><Check size={15}/>Make the change in your app and retest</li></ul>
              <p className={styles.guideNote}>Fix guidance is advisory; VigilAI does not automatically change your app. A passing result covers the available checks, not every possible risk.</p>
              <Link className={styles.primaryButton} href="/console">Open dashboard to get started <ArrowRight size={15}/></Link>
            </>}
          </div>
          <div className={styles.guideControls}><button type="button" onClick={() => setStep((value) => value - 1)} disabled={step === 0}><ArrowLeft size={14}/> Previous</button><span>Walkthrough · Nothing is submitted</span><button type="button" onClick={() => setStep((value) => value + 1)} disabled={step === 3}>Next step <ArrowRight size={14}/></button></div>
        </div>
      </div>
    </div>
  );
}
