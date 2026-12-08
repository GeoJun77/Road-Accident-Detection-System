import { Suspense } from "react";
import { HotspotsView } from "@/components/hotspots/HotspotsView";
import { Spinner } from "@/components/ui";

// HotspotsView reads ?hotspot= from the URL, which only exists at request time: Suspense lets
// Next.js prerender the page shell around it.
export default function Page() {
  return (
    <Suspense fallback={<Spinner />}>
      <HotspotsView />
    </Suspense>
  );
}
