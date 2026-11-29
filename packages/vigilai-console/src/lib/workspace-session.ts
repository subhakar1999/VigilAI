import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { AUTH_COOKIE_NAME, verifySessionToken } from "./auth";

export async function requireWorkspaceSession(path: string) {
  const session = (await cookies()).get(AUTH_COOKIE_NAME)?.value;
  if (!(await verifySessionToken(session))) {
    redirect(`/login?${new URLSearchParams({ from: path })}`);
  }
}
