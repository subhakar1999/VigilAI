import { NextRequest, NextResponse } from "next/server";

import { AUTH_COOKIE_NAME, controlPlaneUrl, createSessionToken, isProductionMode, sessionCookieOptions, verifyCredentials } from "@/lib/auth";
import { isAllowedOrigin } from "@/lib/origin";

export async function POST(request: NextRequest) {
  try {
    if (isProductionMode() && !isAllowedOrigin(request.headers.get("origin"), request.headers.get("host"), process.env.VIGILAI_PUBLIC_ORIGIN)) return NextResponse.json({ detail: "Invalid request origin" }, { status: 403 });
    const body = await request.json() as { username?: unknown; password?: unknown };
    if (typeof body.username !== "string" || typeof body.password !== "string") {
      return NextResponse.json({ detail: "Username and password are required" }, { status: 400 });
    }
    if (body.username.length > 200 || body.password.length > 256) return NextResponse.json({ detail: "Invalid credentials" }, { status: 400 });
    if (isProductionMode()) {
      const upstream = await fetch(`${controlPlaneUrl()}/api/v1/auth/login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), cache: "no-store", redirect: "error", signal: AbortSignal.timeout(10000) });
      const payload = await upstream.json() as { token?: string; detail?: string };
      if (!upstream.ok || !payload.token) return NextResponse.json({ detail: payload.detail ?? "Sign in failed" }, { status: upstream.ok ? 502 : upstream.status });
      const response = NextResponse.json({ authenticated: true }, { headers: { "Cache-Control": "no-store" } });
      response.cookies.set(AUTH_COOKIE_NAME, payload.token, sessionCookieOptions());
      return response;
    }
    if (!await verifyCredentials(body.username, body.password)) {
      return NextResponse.json({ detail: "Invalid username or password" }, { status: 401 });
    }
    const response = NextResponse.json({ authenticated: true });
    response.cookies.set(AUTH_COOKIE_NAME, await createSessionToken(body.username), sessionCookieOptions());
    return response;
  } catch (error) {
    const message = error instanceof Error && error.message.includes("environment variables")
      ? "VigilAI authentication is not configured"
      : "The login request could not be processed";
    return NextResponse.json({ detail: message }, { status: 500 });
  }
}
