import type { Metadata } from "next";

import { DemoView } from "@/components/demo-view";
import recording from "@/data/demo-run.json";
import type { DemoBundle } from "@/lib/demo";

export const metadata: Metadata = { title: "Demo · Sarathi" };

/**
 * Rendered at build time from the recording that ships with the site, so the demo opens at once
 * and works even while the free API server is asleep. lib/tour.test.ts checks that this copy is
 * identical to the one the API serves.
 */
export default function DemoPage() {
  return <DemoView data={recording as unknown as DemoBundle} />;
}
