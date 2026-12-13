"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Bot, CornerDownLeft, Database, Menu, Search, Sparkles, X } from "lucide-react";
import { apiGet } from "@/lib/api";
import { NAV, RECENT_AGENTS_EVENT, readRecentAgents, type RecentAgent } from "@/lib/nav";
import type { PlatformConfig } from "@/lib/types";
import { cx } from "./ui";

export const OPEN_PALETTE_EVENT = "qa:open-palette";

export default function Shell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((o) => !o);
      }
    };
    const onOpen = () => setPaletteOpen(true);
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_PALETTE_EVENT, onOpen);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_PALETTE_EVENT, onOpen);
    };
  }, []);

  return (
    <div className="flex min-h-screen">
      <aside
        className={cx(
          "fixed inset-y-0 left-0 z-40 w-64 shrink-0 border-r border-line bg-panel transition-transform md:sticky md:top-0 md:h-screen md:translate-x-0",
          mobileOpen ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <Sidebar onSearch={() => setPaletteOpen(true)} onClose={() => setMobileOpen(false)} />
      </aside>
      {mobileOpen && <div className="fixed inset-0 z-30 bg-black/40 md:hidden" onClick={() => setMobileOpen(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-line bg-bg/80 px-4 py-2.5 backdrop-blur md:hidden">
          <button onClick={() => setMobileOpen(true)} aria-label="Open navigation" className="rounded-md p-1.5 hover:bg-panel-2">
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-semibold">QA Knowledge Platform</span>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 md:px-8 md:py-8">{children}</main>
      </div>

      {paletteOpen && <CommandPalette onClose={() => setPaletteOpen(false)} />}
    </div>
  );
}

function Sidebar({ onSearch, onClose }: { onSearch: () => void; onClose: () => void }) {
  const pathname = usePathname();
  const [config, setConfig] = useState<PlatformConfig | null>(null);
  const [online, setOnline] = useState<boolean | null>(null);
  const [recent, setRecent] = useState<RecentAgent[]>([]);

  useEffect(() => {
    apiGet<PlatformConfig>("/config")
      .then((c) => { setConfig(c); setOnline(true); })
      .catch(() => setOnline(false));
    const sync = () => setRecent(readRecentAgents());
    sync();
    window.addEventListener(RECENT_AGENTS_EVENT, sync);
    return () => window.removeEventListener(RECENT_AGENTS_EVENT, sync);
  }, []);

  const activeJudge = config?.providers.find((p) => p.configured);

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 px-4 pb-3 pt-4">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-sm font-bold text-accent-fg">QA</div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold">QA Knowledge Platform</div>
          <div className="text-[11px] text-muted">RAG · Agents · DeepEval</div>
        </div>
        <button onClick={onClose} className="rounded p-1 text-muted hover:bg-panel-2 md:hidden" aria-label="Close navigation">
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="px-3">
        <button
          onClick={onSearch}
          className="flex w-full items-center gap-2 rounded-lg border border-line bg-bg px-3 py-2 text-sm text-muted hover:border-accent"
        >
          <Search className="h-4 w-4" />
          <span className="flex-1 text-left">Search...</span>
          <kbd className="rounded border border-line px-1.5 text-[10px]">Ctrl K</kbd>
        </button>
      </div>

      <nav className="mt-3 flex-1 overflow-y-auto px-3 pb-3">
        {NAV.map((section) => (
          <div key={section.group} className="mt-3">
            <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted">{section.group}</div>
            {section.items.map((item) => {
              const active = item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onClose}
                  className={cx(
                    "flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-sm transition",
                    active ? "bg-accent-soft font-medium text-accent" : "text-fg/80 hover:bg-panel-2",
                  )}
                >
                  <Icon className="h-4 w-4" />
                  {item.label}
                </Link>
              );
            })}
          </div>
        ))}

        <div className="mt-4">
          <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted">Recent</div>
          {recent.length === 0 ? (
            <div className="px-2 text-xs text-muted">No agents used yet</div>
          ) : (
            recent.map((a) => (
              <Link key={a.id} href={`/ai?agent=${a.id}`} onClick={onClose} className="flex items-center gap-2 rounded-lg px-2 py-1 text-xs text-fg/80 hover:bg-panel-2">
                <Bot className="h-3.5 w-3.5 text-muted" /> {a.name}
              </Link>
            ))
          )}
        </div>
      </nav>

      <div className="space-y-1.5 border-t border-line px-4 py-3 text-[11px] text-muted">
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5"><Sparkles className="h-3 w-3" /> Judge</span>
          <span className="truncate text-fg/80" title={activeJudge?.model}>{activeJudge ? activeJudge.model.split("/").pop() : "—"}</span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span className="flex items-center gap-1.5"><Database className="h-3 w-3" /> Embeddings</span>
          <span className="truncate text-fg/80">{config?.embeddings.label ?? "—"}</span>
        </div>
        <div className="flex items-center justify-between gap-2">
          <span>Vector DB</span>
          <span className="text-fg/80">Local hybrid</span>
        </div>
        <div className="flex items-center gap-1.5 pt-1">
          <span className={cx("h-2 w-2 rounded-full", online == null ? "bg-muted" : online ? "bg-ok" : "bg-bad")} />
          {online == null ? "Connecting..." : online ? "Backend online" : "Backend offline"}
        </div>
      </div>
    </div>
  );
}

function CommandPalette({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [index, setIndex] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => inputRef.current?.focus(), []);

  const items = useMemo(() => {
    const pages = NAV.flatMap((s) => s.items).filter(
      (i) => !q || `${i.label} ${i.hint}`.toLowerCase().includes(q.toLowerCase()),
    ).map((i) => ({ key: i.href, label: i.label, hint: i.hint, href: i.href }));
    const actions = q.trim()
      ? [
          { key: "search", label: `Search knowledge base for "${q.trim()}"`, hint: "Explorer · hybrid search", href: `/search?q=${encodeURIComponent(q.trim())}` },
          { key: "ask", label: `Ask AI: "${q.trim()}"`, hint: "Explorer · RAG answer with citations", href: `/search?mode=ask&q=${encodeURIComponent(q.trim())}` },
        ]
      : [];
    return [...actions, ...pages];
  }, [q]);

  const go = useCallback((href: string) => {
    onClose();
    router.push(href);
  }, [onClose, router]);

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center bg-black/40 p-4 pt-[12vh]" onClick={onClose}>
      <div className="w-full max-w-xl overflow-hidden rounded-xl border border-line bg-panel shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 border-b border-line px-4">
          <Search className="h-4 w-4 text-muted" />
          <input
            ref={inputRef}
            value={q}
            onChange={(e) => { setQ(e.target.value); setIndex(0); }}
            onKeyDown={(e) => {
              if (e.key === "Escape") onClose();
              if (e.key === "ArrowDown") { e.preventDefault(); setIndex((i) => Math.min(i + 1, items.length - 1)); }
              if (e.key === "ArrowUp") { e.preventDefault(); setIndex((i) => Math.max(i - 1, 0)); }
              if (e.key === "Enter" && items[index]) go(items[index].href);
            }}
            placeholder="Jump to a page, or type a question..."
            className="flex-1 bg-transparent py-3.5 text-sm outline-none"
          />
          <kbd className="rounded border border-line px-1.5 text-[10px] text-muted">Esc</kbd>
        </div>
        <ul className="max-h-80 overflow-y-auto p-1.5">
          {items.map((item, i) => (
            <li key={item.key}>
              <button
                onMouseEnter={() => setIndex(i)}
                onClick={() => go(item.href)}
                className={cx("flex w-full items-center gap-3 rounded-lg px-3 py-2 text-left", i === index && "bg-accent-soft")}
              >
                <div className="min-w-0 flex-1">
                  <div className={cx("truncate text-sm", i === index && "text-accent")}>{item.label}</div>
                  <div className="truncate text-xs text-muted">{item.hint}</div>
                </div>
                {i === index && <CornerDownLeft className="h-3.5 w-3.5 text-muted" />}
              </button>
            </li>
          ))}
          {items.length === 0 && <li className="px-3 py-6 text-center text-sm text-muted">No matches</li>}
        </ul>
      </div>
    </div>
  );
}
