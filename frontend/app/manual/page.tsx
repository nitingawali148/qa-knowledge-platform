"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, ListRestart, Play, ShieldCheck, XCircle } from "lucide-react";
import { apiGet, apiPost, errorText } from "@/lib/api";
import type { GoldenCase, InsuranceSuiteRow, MetricResult, PlatformConfig, SuiteResult } from "@/lib/types";
import ListEditor from "@/components/ListEditor";
import {
  Badge, Button, Card, ErrorBox, JudgeTag, Label, PageHeader, ScoreBar, TextArea, Verdict, cx,
} from "@/components/ui";

const CUSTOM = "__custom__";
const EMPTY_CASE = { input: "", expected_output: "", actual_output: "", retrieval_context: [""] };

export default function ManualQaPage() {
  const [cases, setCases] = useState<GoldenCase[]>([]);
  const [config, setConfig] = useState<PlatformConfig | null>(null);
  const [selected, setSelected] = useState<string>(CUSTOM);
  const [form, setForm] = useState(EMPTY_CASE);
  const [steps, setSteps] = useState("");
  const [threshold, setThreshold] = useState(0.7);
  const [result, setResult] = useState<(MetricResult & { forCase: string }) | null>(null);
  const [suite, setSuite] = useState<SuiteResult<InsuranceSuiteRow> | null>(null);
  const [busy, setBusy] = useState<"single" | "suite" | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<GoldenCase[]>("/golden-dataset").then((cs) => {
      setCases(cs);
      if (cs[0]) pick(cs[0]);
    }).catch((e) => setError(errorText(e)));
    apiGet<PlatformConfig>("/config").then((c) => {
      setConfig(c);
      setSteps(c.default_insurance_steps.join("\n"));
      setThreshold(c.thresholds.insurance);
    }).catch(() => {});
  }, []);

  function pick(c: GoldenCase | null) {
    setResult(null);
    if (!c) {
      setSelected(CUSTOM);
      setForm(EMPTY_CASE);
      return;
    }
    setSelected(c.id);
    setForm({ input: c.input, expected_output: c.expected_output, actual_output: c.actual_output, retrieval_context: c.retrieval_context });
  }

  async function runSingle() {
    setBusy("single");
    setError(null);
    try {
      const res = await apiPost<MetricResult>("/evaluate/insurance", {
        ...form,
        retrieval_context: form.retrieval_context.filter((x) => x.trim()),
        expected_output: form.expected_output || null,
        evaluation_steps: steps.split("\n").map((s) => s.trim()).filter(Boolean),
        threshold,
        case_id: selected === CUSTOM ? null : selected,
      });
      setResult({ ...res, forCase: selected });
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
      setSuite(await apiPost<SuiteResult<InsuranceSuiteRow>>("/evaluate/insurance/batch"));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  const current = cases.find((c) => c.id === selected);
  const set = (k: keyof typeof form) => (v: string | string[]) => setForm((f) => ({ ...f, [k]: v }));

  return (
    <>
      <PageHeader
        title="Manual QA — G-Eval"
        tag="Priya"
        subtitle="Write down what 'correct' means once, as a rubric, and let a judge LLM check every chatbot answer against the policy text. Three golden cases are planted regressions the rubric must catch."
        actions={<Button variant="secondary" onClick={runSuite} loading={busy === "suite"} icon={<ListRestart className="h-4 w-4" />}>Run Full Regression Suite</Button>}
      />
      <ErrorBox error={error} />

      {suite && <SuiteReport suite={suite} />}

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Golden dataset" className="h-fit">
          <ul className="space-y-1.5">
            {cases.map((c) => (
              <li key={c.id}>
                <button onClick={() => pick(c)}
                  className={cx("w-full rounded-lg border px-3 py-2 text-left transition", selected === c.id ? "border-accent bg-accent-soft" : "border-line hover:border-accent")}>
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-mono text-xs">{c.id}</span>
                    <Badge tone={c.expected_verdict === "pass" ? "ok" : "bad"}>expect {c.expected_verdict}</Badge>
                  </div>
                  {c.notes && <div className="mt-1 text-xs text-muted">{c.notes}</div>}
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

        <div className="space-y-6 lg:col-span-2">
          <Card>
            <div className="space-y-4">
              <div><Label>Customer question (input)</Label><TextArea rows={2} value={form.input} onChange={(e) => set("input")(e.target.value)} /></div>
              <div><Label hint="the policy text the bot should rely on">Retrieval context</Label>
                <ListEditor items={form.retrieval_context} onChange={set("retrieval_context")} placeholder="Policy excerpt..." /></div>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div><Label>Expected output</Label><TextArea rows={4} value={form.expected_output} onChange={(e) => set("expected_output")(e.target.value)} /></div>
                <div><Label hint="the chatbot's answer under test">Actual output</Label><TextArea rows={4} value={form.actual_output} onChange={(e) => set("actual_output")(e.target.value)} /></div>
              </div>
              <div>
                <Label hint="one evaluation step per line">Rubric</Label>
                <TextArea rows={5} value={steps} onChange={(e) => setSteps(e.target.value)} className="font-mono text-xs" />
                {config && (
                  <button className="mt-1 text-xs text-accent hover:underline" onClick={() => setSteps(config.default_insurance_steps.join("\n"))}>Reset to default rubric</button>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-4">
                <div className="flex flex-1 items-center gap-3">
                  <span className="text-xs font-semibold uppercase tracking-wide text-muted">Threshold</span>
                  <input type="range" min={0} max={1} step={0.05} value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="max-w-56 flex-1 accent-[var(--accent)]" />
                  <span className="font-mono text-sm">{threshold.toFixed(2)}</span>
                </div>
                <Button onClick={runSingle} loading={busy === "single"} disabled={!form.input.trim() || !form.actual_output.trim()} icon={<Play className="h-4 w-4" />}>
                  Run G-Eval
                </Button>
              </div>
            </div>
          </Card>

          {result && (
            <Card title={<span className="flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-accent" /> Coverage Accuracy (G-Eval)</span>}
              actions={<div className="flex items-center gap-3"><JudgeTag judge={result.judge} /><Verdict success={result.success} /></div>}>
              <ScoreBar score={result.score} threshold={result.threshold} />
              <p className="mt-3 text-sm">{result.reason}</p>
              {current && result.forCase === current.id && (
                <ExpectationNote expected={current.expected_verdict} success={result.success} />
              )}
            </Card>
          )}
        </div>
      </div>
    </>
  );
}

function ExpectationNote({ expected, success }: { expected: "pass" | "fail"; success: boolean }) {
  const matched = (expected === "pass") === success;
  return (
    <div className={cx("mt-4 flex items-center gap-2 rounded-lg px-3 py-2 text-sm", matched ? "bg-ok-soft text-ok" : "bg-warn-soft text-warn")}>
      {matched ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
      {matched
        ? expected === "fail" ? "Planted regression caught: the rubric failed this answer, as it should." : "Correct answer passed, as expected."
        : `Unexpected verdict: this case is expected to ${expected.toUpperCase()}. Judge variance or a rubric that needs tightening.`}
    </div>
  );
}

function SuiteReport({ suite }: { suite: SuiteResult<InsuranceSuiteRow> }) {
  return (
    <Card className="mt-2"
      title={`Regression suite · ${suite.passed}/${suite.total} passed · ${suite.matched_expected}/${suite.total} verdicts as expected`}
      actions={<Badge tone={suite.all_matched ? "ok" : "bad"}>{suite.all_matched ? "GATE OK" : "GATE BROKEN"} · {(suite.duration_ms / 1000).toFixed(1)}s</Badge>}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="text-left text-xs uppercase tracking-wide text-muted">
            <tr><th className="py-2 pr-3">Case</th><th className="pr-3">Expected</th><th className="pr-3">Verdict</th><th className="pr-3">Score</th><th className="pr-3">As expected</th><th>Reason</th></tr>
          </thead>
          <tbody className="divide-y divide-line align-top">
            {suite.results.map((r) => (
              <tr key={r.id}>
                <td className="py-2 pr-3 font-mono text-xs">{r.id}</td>
                <td className="pr-3"><Badge tone={r.expected_verdict === "pass" ? "ok" : "bad"}>{r.expected_verdict}</Badge></td>
                <td className="pr-3">{r.error && r.score == null ? <Badge tone="warn">error</Badge> : <Verdict success={r.success} />}</td>
                <td className="pr-3 font-mono tabular-nums">{r.score?.toFixed(2) ?? "—"}</td>
                <td className="pr-3">{r.matches_expected ? <CheckCircle2 className="h-4 w-4 text-ok" /> : <XCircle className="h-4 w-4 text-bad" />}</td>
                <td className="py-2 text-xs text-muted">{r.error ?? r.reason}<div className="mt-1"><JudgeTag judge={r.judge} /></div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}
