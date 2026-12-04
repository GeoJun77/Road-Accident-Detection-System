import { Card, PageHeader } from "@/components/ui";

/** Placeholder for the pages still being ported from the Streamlit dashboard. */
export function ComingSoon({ title, what }: { title: string; what: string }) {
  return (
    <>
      <PageHeader title={title} />
      <Card>
        <p className="text-sm text-slate-600">{what}</p>
        <p className="mt-2 text-sm text-slate-500">This page is being ported to the new front end.</p>
      </Card>
    </>
  );
}
