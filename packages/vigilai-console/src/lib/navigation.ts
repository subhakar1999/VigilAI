/** Keep post-login navigation on this application's origin. */
export function safeReturnPath(value: string): string {
  if (!value.startsWith("/") || value.startsWith("//") || /[\\\x00-\x1f]/.test(value)) return "/console";
  const url = new URL(value, "https://vigilai.invalid");
  return url.origin === "https://vigilai.invalid" ? url.pathname + url.search + url.hash : "/console";
}
