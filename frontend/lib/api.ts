// Browser-side API client. Everything goes to the same-origin Next.js proxy
// (app/api/[...path]/route.ts), never to the FastAPI backend directly.

export class ApiError extends Error {
  constructor(message: string, public status: number, public details?: unknown) {
    super(message);
  }
}

async function parse(res: Response) {
  const text = await res.text();
  let data: unknown = text;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    /* plain-text error */
  }
  if (!res.ok) {
    const d = data as { detail?: unknown; errors?: string[] } | string | null;
    let msg = `Request failed (${res.status})`;
    if (d && typeof d === "object" && "detail" in d) {
      msg = typeof d.detail === "string" ? d.detail : formatValidation(d.detail);
    } else if (typeof d === "string" && d) {
      msg = d.slice(0, 300);
    }
    throw new ApiError(msg, res.status, d);
  }
  return data;
}

function formatValidation(detail: unknown): string {
  if (Array.isArray(detail)) {
    return detail
      .map((e: { loc?: unknown[]; msg?: string }) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`)
      .join("; ");
  }
  return JSON.stringify(detail);
}

export async function apiGet<T>(path: string): Promise<T> {
  return (await parse(await fetch(`/api${path}`, { cache: "no-store" }))) as T;
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: "POST",
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return (await parse(res)) as T;
}

export async function apiUpload<T>(path: string, files: File[]): Promise<T> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f, f.name));
  return (await parse(await fetch(`/api${path}`, { method: "POST", body: form }))) as T;
}

export async function apiDelete<T>(path: string): Promise<T> {
  return (await parse(await fetch(`/api${path}`, { method: "DELETE" }))) as T;
}

export function errorText(e: unknown): string {
  if (e instanceof ApiError) {
    const errors = (e.details as { errors?: string[] } | undefined)?.errors;
    return errors?.length ? `${e.message}\n\n${errors.join("\n")}` : e.message;
  }
  return e instanceof Error ? e.message : String(e);
}
