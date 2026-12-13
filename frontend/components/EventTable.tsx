"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { apiGet, errorText } from "@/lib/api";
import type { ActivityEvent } from "@/lib/types";
import { Badge, Button, Card, Empty, ErrorBox, timeAgo } from "./ui";

const TYPE_LABEL: Record<string, string> = {
  "eval.insurance": "G-Eval", "eval.rag": "RAG check", "batch.insurance": "Insurance suite", "batch.rag": "RAG suite",
  ask: "Ask AI", agent: "Agent", ingest: "Ingest", delete: "Delete",
};

export default function EventTable({ path, emptyText }: { path: string; emptyText: string }) {
  const [events, setEvents] = useState<ActivityEvent[] | null>(null);
  const [filter, setFilter] = useState("all");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    apiGet<ActivityEvent[]>(path).then(setEvents).catch((e) => setError(errorText(e)));
  }, [path]);
  useEffect(load, [load]);

  const types = Array.from(new Set((events ?? []).map((e) => e.type)));
  const shown = (events ?? []).filter((e) => filter === "all" || e.type === filter);

  return (
    <Card
      title={
        <select value={filter} onChange={(e) => setFilter(e.target.value)} className="rounded-lg border border-line bg-bg px-2 py-1 text-sm font-normal">
          <option value="all">All types ({events?.length ?? 0})</option>
          {types.map((t) => <option key={t} value={t}>{TYPE_LABEL[t] ?? t}</option>)}
        </select>
      }
      actions={<Button variant="secondary" onClick={load} icon={<RefreshCw className="h-3.5 w-3.5" />}>Refresh</Button>}
    >
      <ErrorBox error={error} />
      {events && shown.length === 0 ? <Empty title="Nothing here yet">{emptyText}</Empty> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-muted">
              <tr><th className="py-2 pr-3">When</th><th className="pr-3">Type</th><th className="pr-3">Result</th><th className="pr-3">Summary</th><th>Judge / provider</th></tr>
            </thead>
            <tbody className="divide-y divide-line">
              {shown.map((e) => (
                <tr key={e.id}>
                  <td className="whitespace-nowrap py-2 pr-3 text-muted" title={new Date(e.ts * 1000).toLocaleString()}>{timeAgo(e.ts)}</td>
                  <td className="pr-3"><Badge tone="accent">{TYPE_LABEL[e.type] ?? e.type}</Badge></td>
                  <td className="pr-3">{e.success === undefined ? <span className="text-muted">—</span> : <Badge tone={e.success ? "ok" : "bad"}>{e.success ? "pass" : "fail"}</Badge>}</td>
                  <td className="pr-3">{e.summary}</td>
                  <td className="font-mono text-xs text-muted">{String(e.judge ?? e.provider ?? "")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
