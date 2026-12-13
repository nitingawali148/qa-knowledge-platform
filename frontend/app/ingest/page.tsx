"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { CheckCircle2, FileUp, RefreshCw, Trash2, UploadCloud, XCircle } from "lucide-react";
import { apiDelete, apiGet, apiUpload, errorText } from "@/lib/api";
import type { KbDocument, KbStats, PlatformConfig } from "@/lib/types";
import { Badge, Button, Card, Empty, ErrorBox, PageHeader, cx, formatBytes, timeAgo } from "@/components/ui";

type UploadResult = { filename: string; ok: boolean; error?: string; document?: KbDocument & { duration_ms: number } };

export default function IngestPage() {
  const [config, setConfig] = useState<PlatformConfig | null>(null);
  const [docs, setDocs] = useState<KbDocument[]>([]);
  const [stats, setStats] = useState<KbStats | null>(null);
  const [queued, setQueued] = useState<File[]>([]);
  const [results, setResults] = useState<UploadResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(() => {
    apiGet<{ documents: KbDocument[]; stats: KbStats }>("/kb/documents")
      .then((d) => { setDocs(d.documents); setStats(d.stats); })
      .catch((e) => setError(errorText(e)));
  }, []);

  useEffect(() => {
    refresh();
    apiGet<PlatformConfig>("/config").then(setConfig).catch(() => {});
  }, [refresh]);

  const addFiles = (list: FileList | null) => {
    if (!list) return;
    setQueued((q) => [...q, ...Array.from(list)].slice(0, 20));
    setResults([]);
  };

  const upload = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await apiUpload<{ results: UploadResult[] }>("/kb/ingest", queued);
      setResults(res.results);
      setQueued([]);
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (doc: KbDocument) => {
    if (!confirm(`Delete "${doc.filename}" and its ${doc.n_chunks} chunks from the knowledge base?`)) return;
    try {
      await apiDelete(`/kb/documents/${doc.id}`);
      refresh();
    } catch (e) {
      setError(errorText(e));
    }
  };

  const types = config?.supported_extensions.map((e) => e.slice(1).toUpperCase()) ?? [];

  return (
    <>
      <PageHeader
        title="Knowledge Base Ingest"
        subtitle="Upload documents to build your QA knowledge base: requirements, test plans, manuals, policies, test code, test-case spreadsheets."
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <div
              onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
              onDragLeave={() => setDragging(false)}
              onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
              onClick={() => inputRef.current?.click()}
              className={cx(
                "flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-6 py-12 text-center transition",
                dragging ? "border-accent bg-accent-soft" : "border-line hover:border-accent",
              )}
            >
              <UploadCloud className="h-9 w-9 text-accent" />
              <div className="font-medium">Drag &amp; drop files here</div>
              <div className="text-sm text-muted">or click to browse · multiple files · up to {config?.max_upload_mb ?? 10} MB each</div>
              <input ref={inputRef} type="file" multiple hidden onChange={(e) => { addFiles(e.target.files); e.target.value = ""; }}
                accept={config?.supported_extensions.join(",")} />
            </div>

            <div className="mt-3 flex flex-wrap gap-1.5">
              {types.map((t) => <Badge key={t}>{t}</Badge>)}
            </div>

            {queued.length > 0 && (
              <div className="mt-4">
                <ul className="divide-y divide-line rounded-lg border border-line">
                  {queued.map((f, i) => (
                    <li key={`${f.name}-${i}`} className="flex items-center gap-3 px-3 py-2 text-sm">
                      <FileUp className="h-4 w-4 text-muted" />
                      <span className="flex-1 truncate">{f.name}</span>
                      <span className="text-xs text-muted">{formatBytes(f.size)}</span>
                      <button className="text-muted hover:text-bad" onClick={() => setQueued((q) => q.filter((_, j) => j !== i))} aria-label="Remove">
                        <XCircle className="h-4 w-4" />
                      </button>
                    </li>
                  ))}
                </ul>
                <div className="mt-3 flex justify-end gap-2">
                  <Button variant="ghost" onClick={() => setQueued([])} disabled={busy}>Clear</Button>
                  <Button onClick={upload} loading={busy} icon={<UploadCloud className="h-4 w-4" />}>
                    Ingest {queued.length} file{queued.length > 1 ? "s" : ""}
                  </Button>
                </div>
              </div>
            )}

            {results.length > 0 && (
              <ul className="mt-4 space-y-1.5">
                {results.map((r, i) => (
                  <li key={i} className="flex items-start gap-2 text-sm">
                    {r.ok ? <CheckCircle2 className="mt-0.5 h-4 w-4 text-ok" /> : <XCircle className="mt-0.5 h-4 w-4 text-bad" />}
                    <span className="font-medium">{r.filename}</span>
                    <span className="text-muted">
                      {r.ok ? `${r.document?.n_chunks} chunks · ${r.document?.duration_ms} ms` : r.error}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <div className="mt-3"><ErrorBox error={error} /></div>
          </Card>

          <Card
            title={`Ingested documents (${docs.length})`}
            actions={<Button variant="secondary" onClick={refresh} icon={<RefreshCw className="h-3.5 w-3.5" />}>Refresh</Button>}
          >
            {docs.length === 0 ? (
              <Empty title="No documents ingested yet">Upload files above to populate the knowledge base. Sample docs live in the repo&apos;s <code>samples/</code> folder.</Empty>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="text-left text-xs uppercase tracking-wide text-muted">
                    <tr><th className="py-2 pr-3">File</th><th className="pr-3">Type</th><th className="pr-3">Chunks</th><th className="pr-3">Size</th><th className="pr-3">Added</th><th /></tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {docs.map((d) => (
                      <tr key={d.id}>
                        <td className="py-2 pr-3"><Link href={`/documents?doc=${d.id}`} className="hover:text-accent">{d.filename}</Link></td>
                        <td className="pr-3"><Badge>{d.ext}</Badge></td>
                        <td className="pr-3 tabular-nums">{d.n_chunks}</td>
                        <td className="pr-3 text-muted">{formatBytes(d.size_bytes)}</td>
                        <td className="pr-3 text-muted">{timeAgo(d.created_at)}</td>
                        <td className="text-right">
                          <Button variant="danger" className="px-2 py-1" onClick={() => remove(d)} aria-label={`Delete ${d.filename}`}>
                            <Trash2 className="h-4 w-4" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>

        <div className="space-y-6">
          <Card title="Chunking settings">
            <div className="text-sm">
              <div className="font-mono">
                {config ? `${config.chunking.size_tokens} tokens · ${config.chunking.overlap_tokens} overlap · ${config.chunking.strategy}` : "—"}
              </div>
              <p className="mt-2 text-xs text-muted">
                Text is split on paragraphs, then lines, sentences and words until each chunk fits; each chunk repeats the tail of the previous one so facts that span a boundary stay retrievable. Set <code>CHUNK_SIZE_TOKENS</code> / <code>CHUNK_OVERLAP_TOKENS</code> on the backend to change.
              </p>
            </div>
          </Card>
          <Card title="Index">
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-muted">Embeddings</dt><dd>{stats?.embedder ?? "—"}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Vector store</dt><dd>Local · dense + BM25</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Chunks</dt><dd className="tabular-nums">{stats?.chunks ?? 0}</dd></div>
              <div className="flex justify-between"><dt className="text-muted">Dense index</dt>
                <dd>{stats ? (stats.dense_ready ? <Badge tone="ok">ready</Badge> : <Badge tone="warn">re-embedding</Badge>) : "—"}</dd></div>
            </dl>
          </Card>
        </div>
      </div>
    </>
  );
}
