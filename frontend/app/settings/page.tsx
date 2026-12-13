"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Circle, Clock } from "lucide-react";
import { apiGet, errorText } from "@/lib/api";
import type { PlatformConfig } from "@/lib/types";
import { Badge, Card, ErrorBox, PageHeader } from "@/components/ui";

export default function SettingsPage() {
  const [config, setConfig] = useState<PlatformConfig | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<PlatformConfig>("/config").then(setConfig).catch((e) => setError(errorText(e)));
  }, []);

  const configured = config?.providers.filter((p) => p.configured) ?? [];

  return (
    <>
      <PageHeader
        title="Settings"
        subtitle="Read-only view of the backend configuration. Everything here is set with environment variables on the backend (see .env.example); no key ever reaches the browser."
      />
      <ErrorBox error={error} />
      {config && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <Card title="Judge & generation fallback chain" className="lg:col-span-2">
            <p className="mb-4 text-sm text-muted">
              Tried in order until one answers. Each DeepEval metric falls back independently. A provider that returns a rate-limit or overload error is cooled down (for the time it reports, when it reports one) and moved to the end of the chain.
            </p>
            <ol className="space-y-2">
              {config.providers.map((p) => {
                const pos = configured.findIndex((c) => c.key === p.key);
                return (
                  <li key={p.key} className="flex flex-wrap items-center gap-3 rounded-lg border border-line px-3 py-2.5">
                    {p.configured ? <CheckCircle2 className="h-4 w-4 text-ok" /> : <Circle className="h-4 w-4 text-muted" />}
                    <span className="w-44 text-sm font-medium">{p.label}</span>
                    <code className="flex-1 text-xs text-muted">{p.model}</code>
                    {p.cooling_down_s > 0 && <Badge tone="warn"><Clock className="h-3 w-3" /> cooling down {Math.ceil(p.cooling_down_s / 60)}m</Badge>}
                    {p.configured ? <Badge tone={pos === 0 ? "accent" : "neutral"}>{pos === 0 ? "primary" : `fallback #${pos}`}</Badge>
                      : <Badge>no key</Badge>}
                  </li>
                );
              })}
            </ol>
          </Card>

          <Card title="Knowledge base">
            <Row k="Embeddings" v={config.embeddings.label} />
            <Row k="Embedder id" v={<code className="text-xs">{config.embeddings.id}</code>} />
            <Row k="Vector store" v={config.vector_db} />
            <Row k="Chunking" v={`${config.chunking.size_tokens} tokens · ${config.chunking.overlap_tokens} overlap · ${config.chunking.strategy}`} />
            <Row k="Hybrid weight" v={`${Math.round(config.hybrid_alpha * 100)}% dense · ${Math.round((1 - config.hybrid_alpha) * 100)}% BM25`} />
            <Row k="Max upload" v={`${config.max_upload_mb} MB per file`} />
          </Card>

          <Card title="Quality gates & limits">
            <Row k="G-Eval threshold" v={config.thresholds.insurance} />
            <Row k="Relevancy threshold" v={config.thresholds.relevancy} />
            <Row k="Faithfulness threshold" v={config.thresholds.faithfulness} />
            <Row k="Your quota (this hour)" v={`${config.rate_limit.client_remaining} / ${config.rate_limit.client_limit_per_hour}`} />
            <Row k="Global quota (today)" v={`${config.rate_limit.global_remaining} / ${config.rate_limit.global_limit_per_day}`} />
            <Row k="Internal API key" v={config.auth_enabled ? <Badge tone="ok">enforced</Badge> : <Badge tone="warn">disabled (dev)</Badge>} />
          </Card>
        </div>
      )}
    </>
  );
}

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-line py-2 text-sm last:border-0">
      <span className="text-muted">{k}</span>
      <span className="text-right">{v}</span>
    </div>
  );
}
