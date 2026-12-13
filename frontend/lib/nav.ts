import {
  Bot, FileText, FlaskConical, History, LayoutDashboard, ScrollText, Search, Settings, ShieldCheck, Upload,
  type LucideIcon,
} from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon; hint: string };

export const NAV: { group: string; items: NavItem[] }[] = [
  {
    group: "Main",
    items: [
      { href: "/", label: "Dashboard", icon: LayoutDashboard, hint: "Overview and recent activity" },
      { href: "/ingest", label: "Ingest", icon: Upload, hint: "Upload documents into the knowledge base" },
      { href: "/search", label: "Explorer", icon: Search, hint: "Hybrid search and Ask AI (RAG)" },
      { href: "/ai", label: "AI Agents", icon: Bot, hint: "Specialized QA agents" },
      { href: "/documents", label: "Documents", icon: FileText, hint: "Browse ingested documents and chunks" },
    ],
  },
  {
    group: "Evaluation",
    items: [
      { href: "/manual", label: "Manual QA", icon: ShieldCheck, hint: "G-Eval rubric over the golden dataset" },
      { href: "/automation", label: "Automation / CI", icon: FlaskConical, hint: "RAG relevancy + faithfulness gate" },
      { href: "/history", label: "Run History", icon: History, hint: "Every evaluation and suite run" },
    ],
  },
  {
    group: "Platform",
    items: [
      { href: "/audit", label: "Audit Log", icon: ScrollText, hint: "Everything that happened on the platform" },
      { href: "/settings", label: "Settings", icon: Settings, hint: "Judge chain, embeddings, limits" },
    ],
  },
];

export const RECENT_AGENTS_KEY = "qa.recentAgents";
export const RECENT_AGENTS_EVENT = "qa:recent-agents";

export type RecentAgent = { id: string; name: string };

export function readRecentAgents(): RecentAgent[] {
  try {
    return JSON.parse(localStorage.getItem(RECENT_AGENTS_KEY) || "[]");
  } catch {
    return [];
  }
}

export function pushRecentAgent(agent: RecentAgent) {
  const next = [agent, ...readRecentAgents().filter((a) => a.id !== agent.id)].slice(0, 4);
  localStorage.setItem(RECENT_AGENTS_KEY, JSON.stringify(next));
  window.dispatchEvent(new Event(RECENT_AGENTS_EVENT));
}
