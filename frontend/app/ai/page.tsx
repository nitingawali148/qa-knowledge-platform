"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  ArrowLeft, Bot, Bug, ClipboardList, Copy, Database, FileCode, ListChecks, Play, Plug, ScanSearch, SearchCheck, Check,
  type LucideIcon,
} from "lucide-react";
import { apiGet, apiPost, errorText } from "@/lib/api";
import { pushRecentAgent } from "@/lib/nav";
import type { Agent, AgentRun } from "@/lib/types";
import Markdown from "@/components/Markdown";
import { Badge, Button, Card, Empty, ErrorBox, JudgeTag, PageHeader, TextArea, cx } from "@/components/ui";

const ICONS: Record<string, LucideIcon> = {
  "list-checks": ListChecks, "file-code": FileCode, bug: Bug, "clipboard-list": ClipboardList, plug: Plug,
  "scan-search": ScanSearch, database: Database, "search-check": SearchCheck,
};

export default function AgentsPage() {
  return (
    <Suspense>
      <AgentsFromUrl />
    </Suspense>
  );
}

// /ai?agent=<id> (the sidebar's "Recent" links) remounts with that agent open.
function AgentsFromUrl() {
  const agent = useSearchParams().get("agent");
  return <Agents key={agent ?? ""} initialAgent={agent} />;
}

function Agents({ initialAgent }: { initialAgent: string | null }) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(initialAgent);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<Agent[]>("/agents").then(setAgents).catch((e) => setError(errorText(e)));
  }, []);

  const selected = agents.find((a) => a.id === selectedId) ?? null;
  const categories = useMemo(() => Array.from(new Set(agents.map((a) => a.category))), [agents]);

  return (
    <>
      <PageHeader
        title="AI Agents"
        subtitle={`${agents.length} specialized QA agents. Agents marked "grounded" pull relevant chunks from your knowledge base and cite them, so their output reflects your real requirements and standards.`}
      />
      <ErrorBox error={error} />
      {selected ? (
        <AgentRunner agent={selected} onBack={() => setSelectedId(null)} />
      ) : (
        <div className="space-y-6">
          {categories.map((cat) => (
            <div key={cat}>
              <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted">{cat}</h2>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {agents.filter((a) => a.category === cat).map((a) => {
                  const Icon = ICONS[a.icon] ?? Bot;
                  return (
                    <button key={a.id} onClick={() => setSelectedId(a.id)}
                      className="group flex flex-col items-start gap-3 rounded-xl border border-line bg-panel p-4 text-left transition hover:border-accent">
                      <div className="flex w-full items-center justify-between">
                        <div className="rounded-lg bg-accent-soft p-2 text-accent"><Icon className="h-5 w-5" /></div>
                        {a.use_kb && <Badge tone="accent">grounded</Badge>}
                      </div>
                      <div>
                        <div className="font-medium group-hover:text-accent">{a.name}</div>
                        <div className="mt-1 text-sm text-muted">{a.description}</div>
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}

function AgentRunner({ agent, onBack }: { agent: Agent; onBack: () => void }) {
  const [input, setInput] = useState("");
  const [useKb, setUseKb] = useState(agent.use_kb);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [run, setRun] = useState<AgentRun | null>(null);
  const [copied, setCopied] = useState(false);
  const Icon = ICONS[agent.icon] ?? Bot;

  async function go() {
    setBusy(true);
    setError(null);
    try {
      const res = await apiPost<AgentRun>(`/agents/${agent.id}/run`, { input, use_kb: useKb });
      setRun(res);
      pushRecentAgent({ id: agent.id, name: agent.name });
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Button variant="ghost" onClick={onBack} icon={<ArrowLeft className="h-4 w-4" />}>All agents</Button>
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center gap-3">
            <div className="rounded-lg bg-accent-soft p-2 text-accent"><Icon className="h-5 w-5" /></div>
            <div>
              <div className="font-semibold">{agent.name}</div>
              <div className="text-xs text-muted">{agent.description}</div>
            </div>
          </div>
          <TextArea rows={12} value={input} onChange={(e) => setInput(e.target.value)} placeholder={agent.placeholder} />
          <label className="mt-3 flex items-center gap-2 text-sm">
            <input type="checkbox" checked={useKb} onChange={(e) => setUseKb(e.target.checked)} />
            Ground in knowledge base <span className="text-xs text-muted">(retrieves relevant chunks and cites them)</span>
          </label>
          <div className="mt-4 flex justify-end">
            <Button onClick={go} loading={busy} disabled={!input.trim()} icon={<Play className="h-4 w-4" />}>Run agent</Button>
          </div>
          <div className="mt-3"><ErrorBox error={error} /></div>
        </Card>

        <div className="space-y-6 lg:col-span-3">
          <Card
            title="Output"
            actions={run && (
              <div className="flex items-center gap-3">
                <JudgeTag judge={run.provider} label="model" />
                <span className="text-xs text-muted">{(run.latency_ms / 1000).toFixed(1)}s</span>
                <Button variant="secondary" className="px-2.5 py-1"
                  onClick={() => { navigator.clipboard.writeText(run.output); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
                  icon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}>
                  {copied ? "Copied" : "Copy"}
                </Button>
              </div>
            )}
          >
            {busy && !run && <p className="text-sm text-muted">Working...</p>}
            {run ? <Markdown>{run.output}</Markdown> : !busy && (
              <Empty icon={<Bot className="h-8 w-8" />} title="No output yet">Describe the requirement, code or notes on the left and run the agent.</Empty>
            )}
          </Card>
          {run && run.sources.length > 0 && (
            <Card title={`Knowledge-base sources (${run.sources.length})`}>
              <ul className="space-y-2">
                {run.sources.map((s) => (
                  <li key={s.chunk_id} className={cx("rounded-lg border border-line p-3 text-sm")}>
                    <div className="flex items-center gap-2">
                      <span className="rounded bg-accent-soft px-1.5 text-xs font-semibold text-accent">[{s.n}]</span>
                      <span className="font-medium">{s.filename}</span>
                      <span className="text-xs text-muted">chunk {s.chunk_index}</span>
                    </div>
                    <p className="mt-1.5 line-clamp-3 whitespace-pre-wrap text-xs text-muted">{s.text}</p>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
