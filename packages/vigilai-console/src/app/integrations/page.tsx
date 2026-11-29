import type { Metadata } from "next";
import { CicdWebhookGenerator } from "@/components/CicdWebhookGenerator";

export const metadata: Metadata = {
  title: "Source scan CI templates — VigilAI",
  description: "Generate source-scanning CI configurations and review an illustrative webhook payload.",
};

export default function IntegrationsPage() {
  return (
    <main className="mx-auto max-w-[1600px] px-4 py-7 sm:px-6 lg:px-8 lg:py-9">
      <CicdWebhookGenerator />
    </main>
  );
}
