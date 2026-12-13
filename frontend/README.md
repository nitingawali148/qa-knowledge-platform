# Frontend (Next.js)

The UI for the QA Knowledge Platform: Next.js 16 (App Router), React 19 and Tailwind 4. It holds no secrets and makes no direct calls to the backend. Everything goes through the same-origin proxy at `app/api/[...path]/route.ts`.

## Run

```bash
cp .env.example .env.local     # BACKEND_URL + INTERNAL_API_SECRET (must equal the backend's)
npm install
npm run dev                    # http://localhost:3000 (start the backend first; see ../README.md)
npm run lint
npm run build
```

On load, the sidebar footer fetches `/api/config` and shows whether the backend is online, the first configured judge model, and the embedder.

## Structure

| Path | What |
|---|---|
| `app/api/[...path]/route.ts` | Proxy to `BACKEND_URL`. Adds `X-Internal-Api-Key` and `X-Client-IP`, passes through `Retry-After`, returns 502 when the backend is down. `/api/health` maps to the backend's `/health` |
| `app/page.tsx` | Dashboard |
| `app/ingest`, `app/documents` | Upload files; browse documents and their chunks |
| `app/search` | Explorer: hybrid search, Ask AI, Verify with DeepEval |
| `app/ai` | AI agents (the catalog comes from `GET /api/agents`) |
| `app/manual`, `app/automation` | G-Eval rubric checks and the RAG gate, single case or the whole suite |
| `app/history`, `app/audit`, `app/settings` | Run history, activity log, provider chain and quotas |
| `components/Shell.tsx` | Sidebar, mobile drawer, Ctrl/⌘K command palette, status footer |
| `components/ui.tsx` | Shared primitives (Card, Button, Verdict, ScoreBar, JudgeTag, …) |
| `components/Markdown.tsx` | Renders model output: GFM tables, raw HTML disabled, `<br>` in tables handled, odd citation formats normalized to `[n]` |
| `lib/api.ts`, `lib/types.ts`, `lib/nav.ts` | Fetch helpers and `ApiError`, response types, nav and recent agents (stored in localStorage) |

Theme colors are CSS variables in `app/globals.css`, with light and dark sets, mapped into Tailwind through `@theme inline`. Use `bg-panel`, `text-muted`, `text-accent`, `bg-ok-soft`, etc. rather than raw colors.

## Things that bite in this Next.js version

Read [`AGENTS.md`](AGENTS.md) first: this Next.js version differs from older ones, and its docs ship in `node_modules/next/dist/docs/`.

- **`cacheComponents` is on.** A component that calls `useSearchParams()` must sit inside `<Suspense>`, otherwise the build fails. Visited routes stay mounted (hidden under `<Activity>`), so a page's state survives navigation.
- **Lint forbids `setState` inside `useEffect`** (`react-hooks/set-state-in-effect`). To reset state when a URL param changes, remount with a `key`, the way `app/search` (`key={mode:q}`) and `app/ai` (`key={agent}`) do. Otherwise derive the value during render.
- **Route types are generated.** `RouteContext<"/api/[...path]">` and `LayoutProps` come from `next typegen`, which runs automatically on `dev`/`build`. Run `npx next typegen` if the editor reports them as missing.
- Responsive grids need an explicit `grid-cols-1` base. Without it, wide content can force a mobile layout to overflow sideways.
