"use client";

import { useEffect, useMemo, useState } from "react";
import { Check, CheckCircle2, Copy, ListRestart, Play, Terminal, XCircle } from "lucide-react";
import { apiGet, apiPost, errorText } from "@/lib/api";
import type { PlatformConfig, RagCase, RagCheck, RagSuiteRow, SuiteResult } from "@/lib/types";
import ListEditor from "@/components/ListEditor";
import RagCheckView from "@/components/RagCheckView";
import { Badge, Button, Card, ErrorBox, JudgeTag, Label, PageHeader, TextArea, TextInput, Verdict, cx } from "@/components/ui";

const CUSTOM = "__custom__";

export default function AutomationPage() {
  const [cases, setCases] = useState<RagCase[]>([]);
  const [selected, setSelected] = useState(CUSTOM);
  const [query, setQuery] = useState("");
  const [context, setContext] = useState<string[]>([""]);
  const [answer, setAnswer] = useState("");
  const [phrase, setPhrase] = useState("mTLS");
  const [relThr, setRelThr] = useState(0.8);
  const [faithThr, setFaithThr] = useState(0.85);
  const [check, setCheck] = useState<RagCheck | null>(null);
  const [suite, setSuite] = useState<SuiteResult<RagSuiteRow> | null>(null);
  const [busy, setBusy] = useState<"single" | "suite" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<RagCase[]>("/rag-dataset").then((cs) => {
      setCases(cs);
      if (cs[1]) pick(cs[1]);
    }).catch((e) => setError(errorText(e)));
    apiGet<PlatformConfig>("/config").then((c) => {
      setRelThr(c.thresholds.relevancy);
      setFaithThr(c.thresholds.faithfulness);
    }).catch(() => {});
  }, []);

  function pick(c: RagCase | null) {
    setCheck(null);
    setSelected(c ? c.id : CUSTOM);
    setQuery(c?.query ?? "");
    setContext(c?.context ?? [""]);
    setAnswer(c?.actual_output ?? "");
  }

  const body = useMemo(() => ({
    query, context: context.filter((x) => x.trim()), actual_output: answer,
    relevancy_threshold: relThr, faithfulness_threshold: faithThr,
    case_id: selected === CUSTOM ? null : selected, source: "automation",
  }), [query, context, answer, relThr, faithThr, selected]);

  async function runSingle() {
    setBusy("single");
    setError(null);
    try {
      setCheck(await apiPost<RagCheck>("/evaluate/rag", body));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  async function runSuite() {
    setBusy("suite");
    setError(null);
    try {
      setSuite(await apiPost<SuiteResult<RagSuiteRow>>("/evaluate/rag/batch"));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  const naive = phrase.trim() ? answer.toLowerCase().includes(phrase.trim().toLowerCase()) : null;
  const current = cases.find((c) => c.id === selected);

  return (
    <>
      <PageHeader
        title="Automation / CI — RAG Gate"
        tag="Rahul"
        subtitle="Replace brittle string-matching with semantic, threshold-based checks: Answer Relevancy (did it answer?) and Faithfulness (is every claim backed by the docs?). The same check gates every PR in GitHub Actions."
        actions={<Button variant="secondary" onClick={runSuite} loading={busy === "suite"} icon={<ListRestart className="h-4 w-4" />}>Run Full Regression Suite</Button>}
      />
      <ErrorBox error={error} />
      {suite && <SuiteReport suite={suite} />}

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card title="Presets" className="h-fit">
            <ul className="space-y-1.5">
              {cases.map((c) => (
                <li key={c.id}>
                  <button onClick={() => pick(c)}
                    className={cx("w-full rounded-lg border px-3 py-2 text-left", selected === c.id ? "border-accent bg-accent-soft" : "border-line hover:border-accent")}>
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-mono text-xs">{c.id}</span>
                      <Badge tone={c.expected_verdict === "pass" ? "ok" : "bad"}>expect {c.expected_verdict}</Badge>
                    </div>
                  </button>
                </li>
              ))}
              <li>
                <button onClick={() => pick(null)}
                  className={cx("w-full rounded-lg border border-dashed px-3 py-2 text-left text-sm", selected === CUSTOM ? "border-accent bg-accent-soft" : "border-line hover:border-accent")}>
                  + Custom case
                </button>
              </li>
            </ul>
          </Card>

          <Card title="String-match test (for comparison)">
            <Label hint="assert phrase in response">Expected phrase</Label>
            <TextInput value={phrase} onChange={(e) => setPhrase(e.target.value)} />
            {naive !== null && (
              <div className="mt-3 flex items-center gap-2 text-sm">
                <Verdict success={naive} />
                <span className="text-muted">
                  <code>assert &quot;{phrase}&quot; in response</code>
                </span>
              </div>
            )}
            <p className="mt-2 text-xs text-muted">
              A string-match test happily passes the hallucinated preset (it mentions mTLS) and fails a correct answer that is phrased differently. Compare with the DeepEval verdict.
            </p>
          </Card>
        </div>

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <div className="space-y-4">
              <div><Label>Query</Label><TextArea rows={2} value={query} onChange={(e) => setQuery(e.target.value)} /></div>
              <div><Label hint="chunks the RAG system retrieved">Retrieved context</Label>
                <ListEditor items={context} onChange={setContext} placeholder="Documentation chunk..." addLabel="Add chunk" /></div>
              <div><Label hint="the RAG system's answer under test">Answer</Label><TextArea rows={4} value={answer} onChange={(e) => setAnswer(e.target.value)} /></div>
              <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
                <Threshold label="Relevancy" value={relThr} onChange={setRelThr} />
                <Threshold label="Faithfulness" value={faithThr} onChange={setFaithThr} />
                <Button className="ml-auto" onClick={runSingle} loading={busy === "single"}
                  disabled={!query.trim() || !answer.trim() || !context.some((c) => c.trim())} icon={<Play className="h-4 w-4" />}>
                  Run as CI check
                </Button>
              </div>
            </div>
          </Card>

          {check && (
            <>
              <RagCheckView check={check} title="CI check result" />
              {current && (
                <div className={cx("flex items-center gap-2 rounded-lg px-3 py-2 text-sm",
                  (current.expected_verdict === "pass") === check.success ? "bg-ok-soft text-ok" : "bg-warn-soft text-warn")}>
                  {(current.expected_verdict === "pass") === check.success ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
                  {(current.expected_verdict === "pass") === check.success
                    ? check.success ? "Faithful, on-topic answer passed the gate." : "Gate caught it: this answer would block the merge."
                    : `Unexpected: this preset should ${current.expected_verdict.toUpperCase()}.`}
                </div>
              )}
              <CiPanel body={body} check={check} />
            </>
          )}
        </div>
      </div>
    </>
  );
}

function Threshold({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div className="flex items-center gap-2">
      <span className="text-xs font-semibold uppercase tracking-wide text-muted">{label}</span>
      <input type="range" min={0} max={1} step={0.05} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-28 accent-[var(--accent)]" />
      <span className="font-mono text-sm">{value.toFixed(2)}</span>
    </div>
  );
}

function CiPanel({ body, check }: { body: object; check: RagCheck }) {
  const [copied, setCopied] = useState(false);
  const json = JSON.stringify(body);
  const curl = `curl -X POST "$BACKEND_URL/api/evaluate/rag" \\\n  -H "Content-Type: application/json" \\\n  -H "X-Internal-Api-Key: $INTERNAL_API_SECRET" \\\n  -d '${json.replace(/'/g, "'\\''")}'`;
  const ci = {
    status: check.success ? "passed" : "failed",
    exit_code: check.success ? 0 : 1,
    metrics: {
      answer_relevancy: { score: check.relevancy.score, threshold: check.relevancy.threshold, passed: check.relevancy.success, judge: check.relevancy.judge },
      faithfulness: { score: check.faithfulness.score, threshold: check.faithfulness.threshold, passed: check.faithfulness.success, judge: check.faithfulness.judge },
    },
  };
  return (
    <Card title={<span className="flex items-center gap-2"><Terminal className="h-4 w-4 text-accent" /> CI output</span>}
      actions={<Button variant="secondary" className="px-2.5 py-1" onClick={() => { navigator.clipboard.writeText(curl); setCopied(true); setTimeout(() => setCopied(false), 1500); }}
        icon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}>{copied ? "Copied" : "Copy curl"}</Button>}>
      <pre className="overflow-x-auto rounded-lg border border-line bg-bg p-3 font-mono text-xs">{JSON.stringify(ci, null, 2)}</pre>
      <pre className="mt-3 overflow-x-auto whitespace-pre rounded-lg border border-line bg-bg p-3 font-mono text-xs text-muted">{curl}</pre>
    </Card>
  );
}

function SuiteReport({ suite }: { suite: SuiteResult<RagSuiteRow> }) {
  return (
    <Card className="mt-2"
      title={`RAG regression suite · ${suite.passed}/${suite.total} passed · ${suite.matched_expected}/${suite.total} verdicts as expected`}
      actions={<Badge tone={suite.all_matched ? "ok" : "bad"}>{suite.all_matched ? "CI GREEN" : "CI RED"} · {(suite.duration_ms / 1000).toFixed(1)}s</Badge>}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-muted">
            <tr><th className="py-2 pr-3">Case</th><th className="pr-3">Expected</th><th className="pr-3">Verdict</th><th className="pr-3">Relevancy</th><th className="pr-3">Faithfulness</th><th className="pr-3">As expected</th><th>Faithfulness reason</th></tr>
          </thead>
          <tbody className="divide-y divide-line align-top">
            {suite.results.map((r) => (
              <tr key={r.id}>
                <td className="py-2 pr-3 font-mono text-xs">{r.id}</td>
                <td className="pr-3"><Badge tone={r.expected_verdict === "pass" ? "ok" : "bad"}>{r.expected_verdict}</Badge></td>
                <td className="pr-3">{r.error ? <Badge tone="warn">error</Badge> : <Verdict success={r.success} />}</td>
                <td className="pr-3 font-mono tabular-nums">{r.relevancy?.score?.toFixed(2) ?? "—"}</td>
                <td className="pr-3 font-mono tabular-nums">{r.faithfulness?.score?.toFixed(2) ?? "—"}</td>
                <td className="pr-3">{r.matches_expected ? <CheckCircle2 className="h-4 w-4 text-ok" /> : <XCircle className="h-4 w-4 text-bad" />}</td>
                <td className="py-2 text-xs text-muted">{r.error ?? r.faithfulness?.reason}<div className="mt-1"><JudgeTag judge={r.faithfulness?.judge} /></div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
