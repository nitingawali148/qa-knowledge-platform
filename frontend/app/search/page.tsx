"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { FileText, Filter, MessageSquareText, Search, ShieldCheck, Sparkles } from "lucide-react";
import { apiGet, apiPost, errorText } from "@/lib/api";
import type { AskResponse, KbDocument, RagCheck, SearchHit, SearchResponse } from "@/lib/types";
import Markdown from "@/components/Markdown";
import RagCheckView from "@/components/RagCheckView";
import { Badge, Button, Card, Empty, ErrorBox, JudgeTag, PageHeader, Segmented, cx } from "@/components/ui";

type Mode = "search" | "ask";

export default function ExplorerPage() {
  return (
    <Suspense>
      <ExplorerFromUrl />
    </Suspense>
  );
}

// Deep links from the command palette (/search?q=...&mode=ask) remount the
// explorer with fresh state, so no state has to be synced inside an effect.
function ExplorerFromUrl() {
  const params = useSearchParams();
  const q = params.get("q") ?? "";
  const mode: Mode = params.get("mode") === "ask" ? "ask" : "search";
  return <Explorer key={`${mode}:${q}`} initialQuery={q} initialMode={mode} />;
}

type Outcome = { kind: "search"; hits: SearchResponse } | { kind: "ask"; answer: AskResponse & { question: string } };

function Explorer({ initialQuery, initialMode }: { initialQuery: string; initialMode: Mode }) {
  const [mode, setMode] = useState<Mode>(initialMode);
  const [query, setQuery] = useState(initialQuery);
  const [showFilters, setShowFilters] = useState(false);
  const [rank, setRank] = useState<"hybrid" | "dense" | "bm25">("hybrid");
  const [topK, setTopK] = useState(8);
  const [docs, setDocs] = useState<KbDocument[]>([]);
  const [docFilter, setDocFilter] = useState<string[]>([]);
  const [busy, setBusy] = useState(Boolean(initialQuery));
  const [error, setError] = useState<string | null>(null);
  const [hits, setHits] = useState<SearchResponse | null>(null);
  const [answer, setAnswer] = useState<(AskResponse & { question: string }) | null>(null);
  const [check, setCheck] = useState<RagCheck | null>(null);
  const [checking, setChecking] = useState(false);

  async function execute(q: string, m: Mode, docIds: string[]): Promise<Outcome> {
    const doc_ids = docIds.length ? docIds : undefined;
    if (m === "search") {
      return { kind: "search", hits: await apiPost<SearchResponse>("/kb/search", { query: q, top_k: topK, mode: rank, doc_ids }) };
    }
    const res = await apiPost<AskResponse>("/kb/ask", { question: q, top_k: Math.min(topK, 10), doc_ids });
    return { kind: "ask", answer: { ...res, question: q } };
  }

  function apply(o: Outcome) {
    if (o.kind === "search") setHits(o.hits);
    else setAnswer(o.answer);
  }

  useEffect(() => {
    apiGet<{ documents: KbDocument[] }>("/kb/documents").then((d) => setDocs(d.documents)).catch(() => {});
    if (initialQuery.trim()) {
      execute(initialQuery, initialMode, [])
        .then(apply, (e) => setError(errorText(e)))
        .finally(() => setBusy(false));
    }
    // Runs once per mount; the URL is the key of this component.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run() {
    if (!query.trim()) return;
    setBusy(true);
    setError(null);
    setCheck(null);
    try {
      apply(await execute(query, mode, docFilter));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function verify() {
    if (!answer) return;
    setChecking(true);
    setError(null);
    try {
      setCheck(await apiPost<RagCheck>("/evaluate/rag", {
        query: answer.question, context: answer.context, actual_output: answer.answer, source: "explorer",
      }));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setChecking(false);
    }
  }

  return (
    <>
      <PageHeader
        title="QA Explorer"
        subtitle="Hybrid search (dense cosine + BM25) ranks chunks from your knowledge base. Ask AI answers only from those chunks, with citations, and can be graded by DeepEval on the spot."
      />

      <Card>
        <div className="flex flex-wrap items-center gap-3">
          <Segmented<Mode> value={mode} onChange={(m) => { setMode(m); setError(null); }} options={[
            { value: "search", label: <span className="flex items-center gap-1.5"><Search className="h-3.5 w-3.5" />Semantic Search</span> },
            { value: "ask", label: <span className="flex items-center gap-1.5"><Sparkles className="h-3.5 w-3.5" />Ask AI (RAG)</span> },
          ]} />
          <Button variant="secondary" onClick={() => setShowFilters((s) => !s)} icon={<Filter className="h-3.5 w-3.5" />}>
            Filters{docFilter.length ? ` (${docFilter.length})` : ""}
          </Button>
        </div>

        {showFilters && (
          <div className="mt-4 grid grid-cols-1 gap-4 rounded-lg border border-line bg-bg p-4 md:grid-cols-3">
            <div>
              <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">Ranking</div>
              <Segmented value={rank} onChange={setRank} options={[
                { value: "hybrid", label: "Hybrid" }, { value: "dense", label: "Dense" }, { value: "bm25", label: "BM25" },
              ]} />
            </div>
            <div>
              <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">Results: {topK}</div>
              <input type="range" min={1} max={20} value={topK} onChange={(e) => setTopK(Number(e.target.value))} className="w-full accent-[var(--accent)]" />
            </div>
            <div>
              <div className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-muted">Documents</div>
              <div className="max-h-28 space-y-1 overflow-y-auto text-sm">
                {docs.length === 0 && <span className="text-muted">No documents</span>}
                {docs.map((d) => (
                  <label key={d.id} className="flex items-center gap-2">
                    <input type="checkbox" checked={docFilter.includes(d.id)}
                      onChange={(e) => setDocFilter((f) => e.target.checked ? [...f, d.id] : f.filter((x) => x !== d.id))} />
                    <span className="truncate">{d.filename}</span>
                  </label>
                ))}
              </div>
            </div>
          </div>
        )}

        <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); run(); }}>
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={mode === "search" ? "e.g. deductible for hitting a deer" : "e.g. How do I enable mTLS for the payments namespace?"}
              className="w-full rounded-lg border border-line bg-bg py-2.5 pl-9 pr-3 text-sm outline-none focus:border-accent"
            />
          </div>
          <Button type="submit" loading={busy} disabled={!query.trim()}>{mode === "search" ? "Search" : "Ask"}</Button>
        </form>
        <div className="mt-3"><ErrorBox error={error} /></div>
      </Card>

      <div className="mt-6">
        {mode === "search" ? (
          hits ? <SearchResults data={hits} /> : (
            <Card><Empty icon={<Search className="h-8 w-8" />} title="Search your test knowledge base">
              Type keywords or a phrase. Results are ranked by a hybrid of dense (embedding) and BM25 (keyword) scores.
            </Empty></Card>
          )
        ) : answer ? (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
            <div className="space-y-6 lg:col-span-3">
              <Card
                title={<span className="flex items-center gap-2"><MessageSquareText className="h-4 w-4 text-accent" /> Answer</span>}
                actions={<JudgeTag judge={answer.provider} label="model" />}
              >
                <Markdown>{answer.answer}</Markdown>
                {answer.sources.length > 0 && (
                  <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-line pt-4">
                    <Button onClick={verify} loading={checking} icon={<ShieldCheck className="h-4 w-4" />}>Verify with DeepEval</Button>
                    <span className="text-xs text-muted">Grades this answer for relevancy and faithfulness to the retrieved sources.</span>
                  </div>
                )}
              </Card>
              {check && <RagCheckView check={check} />}
            </div>
            <div className="lg:col-span-2">
              <Card title={`Sources (${answer.sources.length})`}>
                {answer.degraded && <div className="mb-3"><Badge tone="warn">embeddings unavailable · keyword-only retrieval</Badge></div>}
                <ul className="space-y-3">
                  {answer.sources.map((s) => <SourceItem key={s.chunk_id} hit={s} />)}
                </ul>
              </Card>
            </div>
          </div>
        ) : (
          <Card><Empty icon={<Sparkles className="h-8 w-8" />} title="Ask your knowledge base">
            Answers are generated only from retrieved chunks and cite them like [1]. Then click Verify to see whether DeepEval agrees the answer is faithful.
          </Empty></Card>
        )}
      </div>
    </>
  );
}

function SearchResults({ data }: { data: SearchResponse }) {
  if (data.results.length === 0) {
    return <Card><Empty title="No matching chunks">Try different keywords, or ingest more documents.</Empty></Card>;
  }
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-xs text-muted">
        {data.results.length} results · {data.took_ms} ms · {data.mode}
        {data.degraded && <Badge tone="warn">embeddings unavailable · BM25 only</Badge>}
      </div>
      {data.results.map((r, i) => (
        <Card key={r.chunk_id} className="p-4">
          <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-accent">#{i + 1}</span>
            <FileText className="h-3.5 w-3.5 text-muted" />
            <span className="font-medium">{r.filename}</span>
            <span className="text-muted">chunk {r.chunk_index}</span>
            <span className="ml-auto flex items-center gap-2 font-mono text-muted">
              <span title="Fused hybrid score">score {r.score.toFixed(3)}</span>
              <span title="Dense cosine similarity">dense {r.dense.toFixed(3)}</span>
              <span title="BM25 keyword score">bm25 {r.bm25.toFixed(2)}</span>
            </span>
          </div>
          <ScoreStrip value={r.score} />
          <p className="mt-2 line-clamp-6 whitespace-pre-wrap text-sm text-fg/90">{r.text}</p>
        </Card>
      ))}
    </div>
  );
}

function ScoreStrip({ value }: { value: number }) {
  return (
    <div className="h-1 overflow-hidden rounded-full bg-panel-2">
      <div className="h-full rounded-full bg-accent" style={{ width: `${Math.max(2, value * 100)}%` }} />
    </div>
  );
}

function SourceItem({ hit }: { hit: SearchHit }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-lg border border-line p-3">
      <button className="flex w-full items-center gap-2 text-left text-sm" onClick={() => setOpen((o) => !o)}>
        <span className="rounded bg-accent-soft px-1.5 text-xs font-semibold text-accent">[{hit.n}]</span>
        <span className="flex-1 truncate font-medium">{hit.filename}</span>
        <span className="font-mono text-xs text-muted">{hit.score.toFixed(2)}</span>
      </button>
      <p className={cx("mt-2 whitespace-pre-wrap text-xs text-muted", !open && "line-clamp-3")}>{hit.text}</p>
    </li>
  );
}
