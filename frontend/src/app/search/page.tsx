import { Suspense } from "react";
import { SearchView } from "@/components/search/SearchView";
import { Spinner } from "@/components/ui";

// SearchView reads the URL (?lat=&lon=&radius=), which only exists at request time: Suspense lets
// Next.js prerender the page shell around it.
export default function Page() {
  return (
    <Suspense fallback={<Spinner />}>
      <SearchView />
    </Suspense>
  );
}
