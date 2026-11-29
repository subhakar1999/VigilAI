import { NextRequest, NextResponse } from "next/server";

import { AUTH_COOKIE_NAME, controlPlaneUrl, isProductionMode, sessionCookieOptions } from "@/lib/auth";
import { isAllowedOrigin } from "@/lib/origin";

export async function POST(request: NextRequest) {
  if (isProductionMode()) {
    if (!isAllowedOrigin(request.headers.get("origin"), request.headers.get("host"), process.env.VIGILAI_PUBLIC_ORIGIN)) return NextResponse.json({ detail: "Invalid request origin" }, { status: 403 });
    try {
      const upstream = await fetch(`${controlPlaneUrl()}/api/v1/auth/logout`, { method: "POST", headers: { Authorization: `Bearer ${request.cookies.get(AUTH_COOKIE_NAME)?.value ?? ""}` }, signal: AbortSignal.timeout(8000), redirect: "error" });
      if (!upstream.ok && upstream.status !== 401) return NextResponse.json({ detail: "Logout could not revoke the session. Retry." }, { status: 502 });
    } catch { return NextResponse.json({ detail: "Logout could not revoke the session. Retry." }, { status: 502 }); }
  }
  const response = NextResponse.json({ authenticated: false });
  response.cookies.set(AUTH_COOKIE_NAME, "", { ...sessionCookieOptions(), maxAge: 0 });
  return response;
}
