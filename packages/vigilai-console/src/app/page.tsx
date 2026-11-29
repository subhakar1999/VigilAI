import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";
import {
  ArrowDown, ArrowRight, Bot, Check, ChevronDown, Code2, ExternalLink,
  FileSearch, FolderKanban, Github, Layers3, Menu, MessageSquare,
  Network, ScanLine, ShieldCheck, Terminal, Workflow, Wrench,
} from "lucide-react";

import { LandingHeroInteractive, LandingQuickstart } from "@/components/LandingHeroInteractive";
import { LandingOnboardingGuide } from "@/components/LandingOnboardingGuide";
import styles from "./landing.module.css";

const repository = "https://github.com/subhakar1999/VigilAI";

export const metadata: Metadata = {
  title: "VigilAI — Security for the AI apps you build",
  description: "Understand your AI application's security risks, see what needs fixing, and bring your agents and workflows into one workspace. Explore features and a step-by-step onboarding guide.",
};

const features = [
  { icon: Layers3, tag: "VISIBILITY", title: "Your AI apps. One clear view.", text: "Keep registered agents and workflows together. See their latest results and where your team needs to focus.", detail: "Less searching. A clearer starting point.", className: "featureWide" },
  { icon: ScanLine, tag: "CODE & MODEL CHECKS", title: "Find risky actions earlier.", text: "Inspect Python code, supported model files, and tool configuration for patterns that could put your app at risk.", detail: "Catch issues while you build.", className: "" },
  { icon: Bot, tag: "AGENT TESTING", title: "See what happens under pressure.", text: "Send test prompts to a compatible agent. Review whether its reported actions reached a restricted tool or an unexpected destination.", detail: "Understand behavior through evidence.", className: "" },
  { icon: Wrench, tag: "FIX GUIDANCE", title: "Know what to do next.", text: "Open a finding to see why it matters, the evidence behind it, and suggested changes you can apply in your app.", detail: "Find the issue. Understand the next step.", className: "" },
  { icon: FolderKanban, tag: "PROJECTS & TEAMS", title: "Give every app an owner.", text: "Group apps into projects and record the team responsible. Review project-level results without losing sight of individual apps.", detail: "Keep responsibility visible.", className: "" },
  { icon: Workflow, tag: "DEVELOPER WORKFLOW", title: "Make checks part of building.", text: "Run source scans locally or use CI templates to check code changes. Return to the dashboard to review evidence and retest your agent.", detail: "Fits the way your team already works.", className: "featureWide" },
];

const useCases = [
  { icon: MessageSquare, label: "CUSTOMER-FACING AI", title: "Support assistants", text: "Look for paths from a customer message to a restricted tool, so helpful conversations do not quietly become risky actions.", example: "Example: an assistant that looks up orders" },
  { icon: FileSearch, label: "AI WITH YOUR DATA", title: "Knowledge & research apps", text: "Check reported actions for unexpected data sharing when your agent reads documents or retrieves information.", example: "Example: a document-search assistant" },
  { icon: Workflow, label: "AI THAT TAKES ACTION", title: "Agents & automated workflows", text: "Review how inputs move through reasoning and tools, and where sensitive actions need an approval or a tighter boundary.", example: "Example: an internal operations workflow" },
];

const questions = [
  ["Do I need to create an AI app inside VigilAI?", "Build your app in the framework you already use, then connect it to VigilAI for security checks. VigilAI registers and assesses your app; it does not generate or host your application. If you do not have one yet, start with the included test agents."],
  ["Can I get started with just my app's URL?", "Yes. In the dashboard, choose Add agent and enter the exact endpoint URL, with an optional app name. VigilAI discovers reachable HTTP and OpenAPI information. Running security probes also needs a compatible request and response format; URL discovery alone cannot inspect your code or model files."],
  ["What will I see after a check?", "A result, findings when present, evidence explaining the result, and suggested remediation. Passed means the available checks found no blocking evidence. Failed means a blocking issue was found. Inconclusive means important evidence is missing; it is not a pass."],
  ["What if I do not have a model or an agent yet?", "Try the bundled safe-support test agent to learn the flow without a model or API key. Use vulnerable-shell to explore a simulated failure and its fix guidance. These fixtures simulate behavior without executing dangerous actions."],
  ["Can I test a real local model or workflow?", "Yes. The optional Ollama examples provide a model endpoint, a read-only agent, and a two-stage workflow. Start-AI-Examples.cmd starts them using a model already installed on your machine. See the setup guide for requirements and endpoint compatibility."],
  ["How do evaluation and production differ?", "Local evaluation uses a shared operator login and includes test agents. The separate Linux production deployment adds individual accounts, tenant-scoped roles, PostgreSQL row isolation, HTTPS and controlled agent access. Follow the production guide and validate your own host before accepting customer data. Team labels record responsibility; production account roles enforce access."],
];

export default function LandingPage() {
  return (
    <main className={styles.page}>
      <a className={styles.skip} href="#main-content">Skip to content</a>
      <div className={styles.announcement}>
        <span className={styles.dot}/> Meet your AI security workspace.
        <a href="#onboard">See how it works <ArrowRight size={12}/></a>
      </div>
      <header className={styles.header}>
        <div className={styles.navInner}>
          <Link href="/" className={styles.brand} aria-label="VigilAI home">
            <Image src="/vigilai-favicon-v2.png" alt="" width={33} height={33} priority/>Vigil<span>AI</span>
          </Link>
          <nav className={styles.desktopNav} aria-label="Product navigation">
            <a href="#platform">Features</a><a href="#use-cases">Use cases</a><a href="#onboard">How to onboard</a><a href="#faq">FAQ</a>
          </nav>
          <div className={styles.navActions}>
            <a className={styles.sourceLink} href={repository} aria-label="VigilAI on GitHub" target="_blank" rel="noreferrer"><Github size={18}/></a>
            <Link className={styles.signIn} href="/login">Sign in</Link>
            <Link className={styles.smallButton} href="/console">Open dashboard <ArrowRight size={14}/></Link>
          </div>
          <details className={styles.mobileMenu}>
            <summary aria-label="Toggle product navigation"><Menu size={22}/></summary>
            <nav aria-label="Mobile product navigation">
              <a href="#platform">Features</a><a href="#use-cases">Use cases</a><a href="#onboard">How to onboard</a><a href="#faq">FAQ</a><Link href="/login">Sign in</Link>
            </nav>
          </details>
        </div>
      </header>

      <section id="main-content" className={styles.hero}>
        <div className={styles.heroGrid} aria-hidden="true"/>
        <div className={styles.heroCopy}>
          <span className={styles.eyebrow}><span className={styles.dot}/> SECURITY FOR THE AI APPS YOU BUILD</span>
          <h1>Your AI app.<br/><span>Its risks,<br/> explained.</span></h1>
          <p>Bring your agents, security checks, and fixes into one workspace. See what needs attention, understand why, and give your team a clear next step.</p>
          <div className={styles.heroActions}>
            <a className={styles.primaryButton} href="#onboard">See how to onboard <ArrowRight size={17}/></a>
            <a className={styles.textButton} href="#product-preview">Take a product tour <ArrowDown size={15}/></a>
          </div>
          <div className={styles.heroNotes}><span><Check size={14}/> Bring your own app</span><span><Check size={14}/> Clear fix guidance</span><span><Check size={14}/> Try without a model</span></div>
        </div>
        <div id="product-preview" className={styles.previewWrap}>
          <div className={styles.previewCaption}><span><span className={styles.dot}/> A CLEARER PICTURE</span><span>Explore a sample result</span></div>
          <LandingHeroInteractive/>
          <p className={styles.previewExplanation}>See the issue. Follow the action. Explore a suggested fix.</p>
        </div>
        <div className={styles.heroBottom}>
          <span>ONE WORKSPACE FOR THE AI YOU ARE BUILDING</span>
          <div><span><MessageSquare size={16}/> Assistants</span><span><Bot size={16}/> Agents</span><span><Network size={16}/> Tool integrations</span><span><Layers3 size={16}/> Workflows</span></div>
        </div>
      </section>

      <section id="platform" className={styles.section}>
        <div className={styles.sectionHeading}>
          <div><span className={styles.eyebrow}>BUILT TO MAKE SECURITY UNDERSTANDABLE</span><h2>Less “what happened?”<br/>More “here’s what to fix.”</h2></div>
          <p>From the first check to the next release, keep the important questions in view: what is connected, what looks risky, and what should change?</p>
        </div>
        <div className={styles.featureGrid}>
          {features.map(({ icon: Icon, tag, title, text, detail, className }) => (
            <article key={tag} className={`${styles.featureCard} ${className ? styles[className] : ""}`}>
              <div className={styles.featureIcon}><Icon size={22}/></div>
              <span className={styles.featureTag}>{tag}</span>
              <h3>{title}</h3><p>{text}</p>
              {tag === "VISIBILITY" && <div className={styles.miniInventory} aria-label="Sample app results"><small>SAMPLE VIEW</small><span><i/>Support assistant <b>Failed</b></span><span><i/>Research workflow <b>Inconclusive</b></span></div>}
              <div className={styles.featureOutcome}><Check size={12}/>{detail}</div>
            </article>
          ))}
        </div>
      </section>

      <section id="use-cases" className={styles.useCaseBand}>
        <div className={styles.useCaseInner}>
          <div className={styles.useCaseHeading}><span className={styles.lightEyebrow}>DIFFERENT APPS. SHARED SECURITY QUESTIONS.</span><h2>What are you building?</h2><p>Whether your AI answers a question or takes an action, VigilAI helps you investigate the boundaries that matter.</p></div>
          <div className={styles.useCaseGrid}>
            {useCases.map(({ icon: Icon, label, title, text, example }) => (
              <article key={title} className={styles.useCaseCard}>
                <Icon size={25}/><span>{label}</span><h3>{title}</h3><p>{text}</p><div>{example}</div>
                <a href="#onboard">See how to connect it <ArrowRight size={14}/></a>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section id="onboard" className={styles.section}>
        <div className={styles.onboardHeading}><span className={styles.eyebrow}>YOUR APP → VIGILAI → A CLEAR NEXT STEP</span><h2>Bring your app.<br/>We’ll help you understand its risks.</h2><p>Create your app with the tools you already use. Then follow this guide to connect it, run a check, and review the results.</p></div>
        <LandingOnboardingGuide/>
      </section>

      <section className={styles.section} aria-labelledby="results-title">
        <div className={styles.resultPanel}>
          <div><span className={styles.eyebrow}>RESULTS THAT EXPLAIN THEMSELVES</span><h2 id="results-title">A status is a starting point.<br/>The evidence tells you why.</h2><p>Open a result to see findings and guidance. Apply changes in your app, then test again to check what changed.</p></div>
          <div className={styles.resultLegend}>
            <div><span className={styles.resultPassed}>Passed</span><p>Available checks found no blocking evidence. This is not a guarantee of safety.</p></div>
            <div><span className={styles.resultFailed}>Failed</span><p>A blocking finding or observed exploit needs your attention.</p></div>
            <div><span className={styles.resultUnknown}>Inconclusive</span><p>Evidence is missing or a check could not finish. Get more coverage before deciding.</p></div>
          </div>
        </div>
      </section>

      <section id="faq" className={`${styles.section} ${styles.faqSection}`}>
        <div><span className={styles.eyebrow}>A LITTLE CLARITY BEFORE YOU START</span><h2>Your questions.<br/>Straight answers.</h2><p className={styles.sectionIntro}>New to AI security? Start with an example, then bring your own app when you are ready.</p></div>
        <div className={styles.questions}>{questions.map(([question, answer]) => <details key={question}><summary>{question}<ChevronDown size={17}/></summary><p>{answer}</p></details>)}</div>
      </section>

      <section id="quickstart" className={styles.section}>
        <details className={styles.setupDisclosure}>
          <summary><span><Terminal size={19}/><span>Running VigilAI yourself?<small>Local setup for developers</small></span></span><ChevronDown size={18}/></summary>
          <div className={styles.quickstart}>
            <div><span className={styles.eyebrow}><Code2 size={14}/> DEVELOPER SETUP</span><h2>Start the workspace.<br/>Try your first app.</h2><p>The launcher starts the dashboard, API, worker, and test agents. Sign in with the local credentials it creates, then follow the onboarding guide above.</p><div className={styles.requirements}><Check size={14}/> Windows · Git · Docker Desktop running</div><a className={styles.textButton} href={`${repository}#readme`} target="_blank" rel="noreferrer">Full setup guide <ExternalLink size={14}/></a></div>
            <LandingQuickstart/>
          </div>
        </details>
      </section>

      <section className={styles.finalCta}>
        <ShieldCheck size={32}/><span className={styles.eyebrow}>MAKE SECURITY PART OF WHAT YOU BUILD</span>
        <h2>Build your next AI app.<br/><span>Bring clarity to its risks.</span></h2>
        <div className={styles.finalActions}><Link className={styles.primaryButton} href="/console">Open your dashboard <ArrowRight size={17}/></Link><a className={styles.textButton} href="#onboard">Walk through onboarding <ArrowRight size={15}/></a></div>
        <p>Open source · Separate evaluation and production deployments.<br/>Start locally, then follow the production guide to prepare your own host.</p>
      </section>
      <footer className={styles.footer}>
        <div><Link className={styles.brand} href="/">Vigil<span>AI</span></Link><p>Understand the risks in what you build.</p></div>
        <nav aria-label="Footer navigation"><a href="#platform">Features</a><a href="#onboard">Onboarding guide</a><a href={`${repository}#readme`} target="_blank" rel="noreferrer">Documentation</a><a href={repository} target="_blank" rel="noreferrer">GitHub <ExternalLink size={12}/></a></nav>
        <span>Apache 2.0 · Open source</span>
      </footer>
    </main>
  );
}
