"use client";

import { FormEvent, useEffect, useState } from "react";

type Identity = { tenant_id: string; role: string; account_id: string };
type Account = { id: string; username: string; role: string; active: boolean };
type ApiKey = { id: string; label: string; role: string; expires_at: string; revoked: boolean };

async function control<T>(path: string, method = "GET", payload?: unknown): Promise<T> {
  const response = await fetch(`/api/control/auth/${path}`, { method, headers: { "Content-Type": "application/json" }, body: payload ? JSON.stringify(payload) : undefined, signal: AbortSignal.timeout(15000), cache: "no-store" });
  if (!response.ok) { const error = await response.json() as { detail?: string }; throw new Error(error.detail ?? "Request failed"); }
  return response.status === 204 ? undefined as T : response.json() as Promise<T>;
}

export function AccessSettings() {
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [secret, setSecret] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const admin = identity?.role === "OWNER" || identity?.role === "ADMIN";
  const input = "mt-2 block w-full rounded-lg border border-white/15 bg-black/30 p-3 text-sm";
  const button = "rounded-lg bg-[#c7f36a] px-4 py-2.5 text-sm font-semibold text-black disabled:opacity-50";
  async function load() {
    const who = await control<Identity>("me");
    setIdentity(who);
    if (["OWNER", "ADMIN"].includes(who.role)) {
      const [users, tokens] = await Promise.all([control<Account[]>("accounts"), control<ApiKey[]>("keys")]);
      setAccounts(users); setKeys(tokens);
    }
  }
  useEffect(() => { void load().catch((error: Error) => setMessage(error.message)); }, []);
  async function action(work: () => Promise<void>) {
    setBusy(true); setMessage("");
    try { await work(); await load(); } catch (error) { setMessage(error instanceof Error ? error.message : "Request failed"); }
    finally { setBusy(false); }
  }
  function createUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = event.currentTarget; const data = new FormData(form);
    void action(async () => { await control("accounts", "POST", { username: data.get("username"), password: data.get("password"), role: data.get("role") }); form.reset(); setMessage("Account created. Share the initial password using a private channel."); });
  }
  function createKey(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const data = new FormData(event.currentTarget);
    void action(async () => { const result = await control<{ token: string }>("keys", "POST", { label: data.get("label"), role: data.get("role"), days: Number(data.get("days")) }); setSecret(result.token); });
  }
  function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const data = new FormData(event.currentTarget);
    void action(async () => { await control("password", "POST", { current_password: data.get("current_password"), new_password: data.get("new_password") }); window.location.assign("/login"); });
  }
  return <div className="mt-6 space-y-6">
    <p className="text-sm text-white/60">{identity ? `Tenant: ${identity.tenant_id} · Role: ${identity.role}` : "Loading account…"}</p>
    <p role="status" className="min-h-5 text-sm text-[#e5c37e]">{message}</p>
    <form onSubmit={changePassword} className="surface space-y-4 rounded-2xl p-5"><h2 className="text-lg">Change your password</h2><p className="text-xs text-white/50">Changing your password revokes all your sessions and requires a new sign-in.</p><label className="block text-sm">Current password<input className={input} name="current_password" type="password" autoComplete="current-password" required maxLength={256}/></label><label className="block text-sm">New password<input className={input} name="new_password" type="password" autoComplete="new-password" minLength={14} maxLength={256} required/></label><button disabled={busy} className={button}>Change password &amp; sign out</button></form>
    {admin && <>
      <section className="surface rounded-2xl p-5"><h2 className="text-lg">Tenant accounts</h2><p className="mt-2 text-xs leading-6 text-white/50">Account roles enforce access. Team membership labels describe responsibility and do not grant permissions.</p><ul className="my-5 divide-y divide-white/10">{accounts.map((account) => <li key={account.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm"><span>{account.username} · {account.role} · {account.active ? "Active" : "Disabled"}</span>{account.active && account.role !== "OWNER" && account.id !== identity?.account_id && <button disabled={busy} className="text-xs text-[#ff9ca0]" onClick={() => { if (confirm(`Disable ${account.username} and invalidate their access?`)) void action(async () => { await control(`accounts/${account.id}`, "DELETE"); }); }}>Disable account</button>}</li>)}</ul>
        <form onSubmit={createUser} className="space-y-4"><h3>Add an account</h3><label className="block text-sm">Username<input className={input} name="username" required minLength={3} maxLength={200} pattern="[a-zA-Z0-9@._+\-]+" autoComplete="off"/></label><label className="block text-sm">Initial password<input className={input} name="password" type="password" minLength={14} maxLength={256} autoComplete="new-password" required/></label><label className="block text-sm">Role<select className={input} name="role">{["VIEWER", "ANALYST", "MAINTAINER", "ADMIN", ...(identity?.role === "OWNER" ? ["OWNER"] : [])].map((role) => <option key={role}>{role}</option>)}</select></label><button className={button} disabled={busy}>Create account</button></form>
      </section>
      <section className="surface rounded-2xl p-5"><h2 className="text-lg">API keys</h2><p className="mt-2 text-xs text-white/50">Keys belong to this tenant and expire in at most 90 days. Rotate them before expiry.</p><ul className="my-5 divide-y divide-white/10">{keys.map((key) => <li key={key.id} className="flex flex-wrap justify-between gap-3 py-3 text-xs"><span>{key.label} · {key.role} · Expires {new Date(key.expires_at).toLocaleDateString()} {key.revoked ? "· Revoked" : ""}</span>{!key.revoked && <button disabled={busy} className="text-[#ff9ca0]" onClick={() => { if (confirm(`Revoke ${key.label}? Clients using this key will stop working.`)) void action(async () => { await control(`keys/${key.id}`, "DELETE"); }); }}>Revoke</button>}</li>)}</ul>
        <form onSubmit={createKey} className="space-y-4"><label className="block text-sm">Key label<input className={input} name="label" required maxLength={200}/></label><label className="block text-sm">Role<select className={input} name="role"><option>ANALYST</option><option>VIEWER</option><option>WORKER</option></select></label><label className="block text-sm">Validity in days<input className={input} name="days" type="number" min={1} max={90} defaultValue={30} required/></label><button className={button} disabled={busy}>Create API key</button></form>
        {secret && <div className="mt-5 rounded-xl border border-[#e5c37e]/30 p-4"><p className="text-sm text-[#e5c37e]">Save this key privately. It is shown only here and cannot be retrieved later.</p><code className="mt-3 block break-all select-all text-xs">{secret}</code><button className="mt-4 text-xs underline" onClick={() => setSecret("")}>I saved it — hide key</button></div>}
      </section>
    </>}
  </div>;
}
