"use client";

import { Plus, X } from "lucide-react";
import { TextArea } from "./ui";

export default function ListEditor({ items, onChange, placeholder, addLabel = "Add passage" }: {
  items: string[]; onChange: (items: string[]) => void; placeholder?: string; addLabel?: string;
}) {
  return (
    <div className="space-y-2">
      {items.map((item, i) => (
        <div key={i} className="flex gap-2">
          <span className="mt-2 w-5 shrink-0 text-right font-mono text-xs text-muted">{i + 1}</span>
          <TextArea rows={2} value={item} placeholder={placeholder}
            onChange={(e) => onChange(items.map((x, j) => (j === i ? e.target.value : x)))} />
          <button onClick={() => onChange(items.filter((_, j) => j !== i))} className="mt-2 h-fit rounded p-1 text-muted hover:bg-bad-soft hover:text-bad" aria-label="Remove">
            <X className="h-4 w-4" />
          </button>
        </div>
      ))}
      <button onClick={() => onChange([...items, ""])} className="ml-7 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
        <Plus className="h-3.5 w-3.5" /> {addLabel}
      </button>
    </div>
  );
}
