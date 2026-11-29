"use client";

import { Check, Download, FlaskConical, LoaderCircle, TriangleAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { PentestRequestStatus } from "@/lib/types";

const API_URL = "/api/control";

export function ArtifactActions({
  workloadId,
  workloadName,
  aibom,
  canPentest,
  latestRequest,
  showAssessmentControls = true,
}: {
  workloadId: string;
  workloadName: string;
  aibom: Record<string, unknown>;
  canPentest: boolean;
  latestRequest?: PentestRequestStatus | null;
  showAssessmentControls?: boolean;
}) {
  const router = useRouter();
  const [request, setRequest] = useState<PentestRequestStatus | null>(latestRequest ?? null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [pollError, setPollError] = useState(false);

  useEffect(() => {
    if (!showAssessmentControls || !request || !["PENDING", "LEASED"].includes(request.status)) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try {
        const response = await fetch(`${API_URL}/pentest/requests/${encodeURIComponent(request.request_id)}`, { cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error("Could not check assessment status");
        const updated = await response.json() as PentestRequestStatus;
        if (controller.signal.aborted) return;
        setPollError(false);
        if (updated.status === "COMPLETED" || updated.status === "FAILED") {
          setRequest(updated);
          router.refresh();
          return;
        }
        setRequest((current) => current?.status === updated.status ? current : updated);
      } catch {
        if (controller.signal.aborted) return;
        setPollError(true);
      }
      timer = setTimeout(poll, 5000);
    };
    void poll();
    return () => { controller.abort(); if (timer) clearTimeout(timer); };
  }, [request?.request_id, request?.status, router, showAssessmentControls]);

  function downloadAibom() {
    const blob = new Blob([`${JSON.stringify(aibom, null, 2)}\n`], { type: "application/vnd.cyclonedx+json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${workloadName.toLowerCase().replace(/[^a-z0-9]+/g, "-") || "workload"}.cdx.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  async function triggerPentest() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_URL}/pentest/trigger`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workload_id: workloadId }),
      });
      const payload = await response.json() as { request_id?: string; status?: PentestRequestStatus["status"]; detail?: string };
      if (!response.ok || !payload.request_id || !payload.status) throw new Error(payload.detail ?? `Request failed (${response.status})`);
      setRequest({ request_id: payload.request_id, workload_id: workloadId, status: payload.status });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Unable to queue the assessment.");
    } finally {
      setLoading(false);
    }
  }

  const pending = request?.status === "PENDING" || request?.status === "LEASED";
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button onClick={downloadAibom} className="inline-flex items-center gap-2 rounded-lg border border-white/[.08] bg-white/[.025] px-3 py-2.5 text-xs text-white/55 transition hover:bg-white/[.05] hover:text-white">
        <Download size={14} /> Export AIBOM
      </button>
      {showAssessmentControls && <><button
        onClick={triggerPentest}
        disabled={!canPentest || loading || pending}
        title={canPentest ? "Queue a dynamic assessment" : "Onboard this workload with --endpoint to enable dynamic testing"}
        className="inline-flex items-center gap-2 rounded-lg bg-[#c7f36a] px-3 py-2.5 text-xs font-semibold text-[#10140d] transition hover:bg-[#d3fa82] disabled:cursor-not-allowed disabled:opacity-40"
      >
        {loading || pending ? <LoaderCircle size={14} className="animate-spin" /> : request?.status === "COMPLETED" ? <Check size={14} /> : error || request?.status === "FAILED" ? <TriangleAlert size={14} /> : <FlaskConical size={14} />}
        {loading ? "Starting..." : request?.status === "PENDING" ? "Queued" : request?.status === "LEASED" ? "Testing..." : request?.status === "FAILED" ? "Retry pentest" : "Run pentest"}
      </button>
      <div role="status" aria-live="polite" className="basis-full text-xs leading-5 text-white/55">
        {error || (pollError ? "Could not check progress; retrying automatically." : request?.status === "PENDING" ? "Waiting for a red-team worker. If this takes a while, check that the worker is running." : request?.status === "LEASED" ? "Assessment in progress. Results will update automatically." : request?.status === "COMPLETED" ? "Assessment complete. Review the updated results below." : request?.status === "FAILED" ? `Assessment could not run: ${request.error || "Unknown error"}. Check the endpoint URL and try again.` : "")}
      </div></>}
    </div>
  );
}
