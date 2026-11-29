import { AccessSettings } from "@/components/AccessSettings";
import { requireWorkspaceSession } from "@/lib/workspace-session";

export default async function SettingsPage() {
  await requireWorkspaceSession("/settings");
  return <main className="mx-auto max-w-5xl p-5 sm:p-8"><h1 className="text-3xl font-semibold tracking-tight">Access &amp; API keys</h1>{process.env.VIGILAI_MODE === "production" ? <AccessSettings/> : <p className="mt-5 rounded-xl border border-white/10 p-5 text-sm leading-7 text-white/60">Local evaluation uses the shared credentials in your private .env file. Individual accounts, tenant roles and revocable keys are available in the separate production deployment. See PRODUCTION.md for setup commands.</p>}</main>;
}
