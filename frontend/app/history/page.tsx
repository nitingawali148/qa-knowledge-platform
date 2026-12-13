import EventTable from "@/components/EventTable";
import { PageHeader } from "@/components/ui";

export default function HistoryPage() {
  return (
    <>
      <PageHeader
        title="Run History"
        subtitle="Every G-Eval, RAG check and regression-suite run, newest first, including checks triggered from Ask AI's Verify button."
      />
      <EventTable path="/history?limit=200" emptyText="Run an evaluation from Manual QA, Automation / CI, or the Explorer." />
    </>
  );
}
