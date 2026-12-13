import EventTable from "@/components/EventTable";
import { PageHeader } from "@/components/ui";

export default function AuditPage() {
  return (
    <>
      <PageHeader title="Audit Log" subtitle="Everything that happened on the platform: ingests, deletions, questions, agent runs and evaluations." />
      <EventTable path="/activity?limit=500" emptyText="Activity appears here as soon as the platform is used." />
    </>
  );
}
