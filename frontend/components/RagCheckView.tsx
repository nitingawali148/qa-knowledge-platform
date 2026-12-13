"use client";

import type { MetricResult, RagCheck } from "@/lib/types";
import { Card, JudgeTag, ScoreBar, Verdict } from "./ui";

function MetricRow({ name, help, m }: { name: string; help: string; m: MetricResult }) {
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-sm font-semibold">{name}</div>
          <div className="text-xs text-muted">{help}</div>
        </div>
        <div className="flex items-center gap-3">
          <JudgeTag judge={m.judge} />
          <Verdict success={m.success} />
        </div>
      </div>
      <ScoreBar score={m.score} threshold={m.threshold} />
      {m.error ? <p className="text-sm text-bad">{m.error}</p> : <p className="text-sm text-fg/90">{m.reason}</p>}
    </div>
  );
}

export default function RagCheckView({ check, title = "DeepEval verdict" }: { check: RagCheck; title?: string }) {
  return (
    <Card title={title} actions={<Verdict success={check.success} />}>
      <div className="space-y-5">
        <MetricRow name="Answer Relevancy" help="Did the answer address the question?" m={check.relevancy} />
        <MetricRow name="Faithfulness" help="Is every claim backed by the retrieved context?" m={check.faithfulness} />
      </div>
    </Card>
  );
}
