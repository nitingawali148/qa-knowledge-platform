"use client";

import Link from "next/link";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { FileText, Upload } from "lucide-react";
import { apiGet, errorText } from "@/lib/api";
import type { KbDocument } from "@/lib/types";
import { Badge, Card, Empty, ErrorBox, PageHeader, cx, formatBytes, timeAgo } from "@/components/ui";

type Chunk = { id: string; index: number; text: string; tokens: number };

export default function DocumentsPage() {
  return (
    <Suspense>
      <Documents />
    </Suspense>
  );
}

function Documents() {
  const params = useSearchParams();
  const [docs, setDocs] = useState<KbDocument[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [loaded, setLoaded] = useState<{ doc: string; chunks: Chunk[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<{ documents: KbDocument[] }>("/kb/documents")
      .then((d) => {
        setDocs(d.documents);
        setSelected((s) => s ?? params.get("doc") ?? d.documents[0]?.id ?? null);
      })
      .catch((e) => setError(errorText(e)));
  }, [params]);

  useEffect(() => {
    if (!selected) return;
    apiGet<{ chunks: Chunk[] }>(`/kb/documents/${selected}/chunks`)
      .then((d) => setLoaded({ doc: selected, chunks: d.chunks }))
      .catch((e) => setError(errorText(e)));
  }, [selected]);

  const doc = docs.find((d) => d.id === selected);
  const chunks = loaded && loaded.doc === selected ? loaded.chunks : null;

  return (
    <>
      <PageHeader title="Documents" subtitle="Everything in the knowledge base, and exactly how each document was chunked for retrieval." />
      <ErrorBox error={error} />
      {docs.length === 0 ? (
        <Card>
          <Empty icon={<FileText className="h-8 w-8" />} title="The knowledge base is empty">
            <Link href="/ingest" className="inline-flex items-center gap-1 text-accent hover:underline"><Upload className="h-3.5 w-3.5" /> Ingest documents</Link> to get started.
          </Empty>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card className="p-2 lg:col-span-1">
            <ul>
              {docs.map((d) => (
                <li key={d.id}>
                  <button onClick={() => setSelected(d.id)}
                    className={cx("flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left", selected === d.id ? "bg-accent-soft" : "hover:bg-panel-2")}>
                    <FileText className={cx("h-4 w-4 shrink-0", selected === d.id ? "text-accent" : "text-muted")} />
                    <div className="min-w-0 flex-1">
                      <div className="truncate text-sm font-medium">{d.filename}</div>
                      <div className="text-xs text-muted">{d.n_chunks} chunks · {formatBytes(d.size_bytes)} · {timeAgo(d.created_at)}</div>
                    </div>
                    <Badge>{d.ext}</Badge>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
          <div className="space-y-3 lg:col-span-2">
            {doc && (
              <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
                <span className="font-semibold text-fg">{doc.filename}</span>
                <span>· ~{doc.n_tokens.toLocaleString()} tokens · {doc.n_chunks} chunks</span>
              </div>
            )}
            {chunks === null && selected && <p className="text-sm text-muted">Loading chunks...</p>}
            {chunks?.map((c) => (
              <Card key={c.id} className="p-4">
                <div className="mb-2 flex items-center gap-2 text-xs text-muted">
                  <Badge tone="accent">chunk {c.index}</Badge> ~{c.tokens} tokens
                </div>
                <p className="whitespace-pre-wrap font-mono text-xs leading-relaxed text-fg/90">{c.text}</p>
              </Card>
            ))}
          </div>
        </div>
      )}
    </>
  );
}
