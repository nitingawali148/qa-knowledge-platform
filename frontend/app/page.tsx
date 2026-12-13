"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Bot, CheckCircle2, FileText, FlaskConical, Layers, MessageSquareText, Search, ShieldCheck, Upload, XCircle,
} from "lucide-react";
import { apiGet, errorText } from "@/lib/api";
import type { Dashboard } from "@/lib/types";
import { Badge, Card, ErrorBox, PageHeader, Stat, timeAgo } from "@/components/ui";

const QUICK = [
  { href: "/ingest", icon: Upload, title: "Ingest documents", text: "PDF, Word, Excel, Markdown, code, CSV" },
  { href: "/search", icon: Search, title: "Explore & Ask AI", text: "Hybrid search with cited RAG answers" },
  { href: "/ai", icon: Bot, title: "Run a QA agent", text: "Test cases, Gherkin, bug reports, plans" },
  { href: "/manual", icon: ShieldCheck, title: "Manual QA gate", text: "G-Eval rubric over the golden dataset" },
  { href: "/automation", icon: FlaskConical, title: "Automation / CI gate", text: "Relevancy + faithfulness checks" },
];

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Dashboard>("/dashboard").then(setData).catch((e) => setError(errorText(e)));
  }, []);

  const a = data?.activity;
  return (
    <>
      <PageHeader
        title="Dashboard"
        subtitle="Your QA knowledge base, AI agents and LLM quality gates in one place. Every answer the platform gives can be graded by DeepEval, and the same metrics run in CI."
      />
      <ErrorBox error={error} />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Documents" value={data?.kb.documents ?? "—"} sub={`${data?.kb.chunks ?? 0} chunks · ~${(data?.kb.tokens ?? 0).toLocaleString()} tokens`} icon={<FileText className="h-4 w-4" />} />
        <Stat label="Evaluations" value={a?.evaluations ?? "—"} sub={a?.pass_rate != null ? `${Math.round(a.pass_rate * 100)}% passed` : "no runs yet"} icon={<ShieldCheck className="h-4 w-4" />} />
        <Stat label="Suite runs" value={a?.suite_runs ?? "—"} sub="full regression suites" icon={<Layers className="h-4 w-4" />} />
        <Stat label="AI requests" value={a ? a.asks + a.agent_runs : "—"} sub={a ? `${a.asks} asks · ${a.agent_runs} agent runs` : ""} icon={<MessageSquareText className="h-4 w-4" />} />
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-5">
        <div className="space-y-6 lg:col-span-3">
          <Card title="Quick actions">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {QUICK.map(({ href, icon: Icon, title, text }) => (
                <Link key={href} href={href} className="group flex items-start gap-3 rounded-lg border border-line p-3 transition hover:border-accent">
                  <div className="rounded-lg bg-accent-soft p-2 text-accent"><Icon className="h-4 w-4" /></div>
                  <div>
                    <div className="text-sm font-medium group-hover:text-accent">{title}</div>
                    <div className="text-xs text-muted">{text}</div>
                  </div>
                </Link>
              ))}
            </div>
          </Card>

          <Card title="How it fits together">
            <ol className="space-y-2.5 text-sm">
              <li><b>1. Ingest</b> <span className="text-muted">— documents are parsed, split into overlapping chunks, embedded, and indexed for dense + BM25 search.</span></li>
              <li><b>2. Explore / Ask AI</b> <span className="text-muted">— hybrid retrieval finds the right chunks; the LLM answers only from them, with citations.</span></li>
              <li><b>3. Agents</b> <span className="text-muted">— QA agents (test cases, Gherkin, bug reports...) can ground their output in the same knowledge base.</span></li>
              <li><b>4. Verify</b> <span className="text-muted">— DeepEval grades answers: G-Eval rubrics for chat, relevancy + faithfulness for RAG. Hallucinations fail the gate.</span></li>
              <li><b>5. Gate in CI</b> <span className="text-muted">— the same regression suites run in GitHub Actions on every PR and nightly.</span></li>
            </ol>
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Card title="Recent activity" actions={<Link href="/audit" className="text-xs text-accent hover:underline">View all</Link>}>
            {data && data.recent.length === 0 && <p className="text-sm text-muted">Nothing yet. Ingest a document or run an evaluation.</p>}
            <ul className="space-y-2.5">
              {data?.recent.map((e) => (
                <li key={e.id} className="flex items-start gap-2.5 text-sm">
                  {e.success === true ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-ok" />
                    : e.success === false ? <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-bad" />
                    : <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-accent" />}
                  <div className="min-w-0 flex-1">
                    <div className="truncate">{e.summary}</div>
                    <div className="text-xs text-muted">{e.type} · {timeAgo(e.ts)}</div>
                  </div>
                </li>
              ))}
            </ul>
          </Card>

          <Card title="Judge fallback chain">
            <div className="flex flex-wrap items-center gap-1.5">
              {data?.providers.map((p, i) => (
                <span key={p} className="flex items-center gap-1.5">
                  {i > 0 && <span className="text-muted">→</span>}
                  <Badge tone={i === 0 ? "accent" : "neutral"}>{p.replace(/^[^/]+\//, "")}</Badge>
                </span>
              ))}
              {data && data.providers.length === 0 && <span className="text-sm text-bad">No provider keys configured.</span>}
            </div>
            <p className="mt-3 text-xs text-muted">
              Each metric falls back independently; providers that hit a rate limit are cooled down and skipped. Details in <Link className="text-accent hover:underline" href="/settings">Settings</Link>.
            </p>
          </Card>
        </div>
      </div>
    </>
  );
}
