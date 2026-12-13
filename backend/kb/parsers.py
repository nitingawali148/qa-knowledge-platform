"""Turn an uploaded file into plain text, by extension."""

from __future__ import annotations

import csv
import io
import json

TEXT_EXTENSIONS = {
    ".md", ".markdown", ".txt", ".json", ".yaml", ".yml", ".ts", ".tsx", ".js", ".jsx",
    ".py", ".java", ".cs", ".feature", ".robot", ".xml", ".html", ".sql",
}
SUPPORTED_EXTENSIONS = sorted(TEXT_EXTENSIONS | {".pdf", ".docx", ".xlsx", ".csv"})


class UnsupportedFile(ValueError):
    pass


def extension_of(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(f"[Page {i}]\n{text}")
    return "\n\n".join(pages)


def _docx(data: bytes) -> str:
    import docx

    document = docx.Document(io.BytesIO(data))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _xlsx(data: bytes) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    parts = []
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            cells = ["" if v is None else str(v) for v in row]
            if any(c.strip() for c in cells):
                rows.append(" | ".join(cells))
        if rows:
            parts.append(f"[Sheet: {ws.title}]\n" + "\n".join(rows))
    return "\n\n".join(parts)


def _csv(data: bytes) -> str:
    reader = csv.reader(io.StringIO(_decode(data)))
    return "\n".join(" | ".join(row) for row in reader if any(c.strip() for c in row))


def _json(data: bytes) -> str:
    text = _decode(data)
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        return text


def extract_text(filename: str, data: bytes) -> str:
    ext = extension_of(filename)
    if ext == ".pdf":
        return _pdf(data)
    if ext == ".docx":
        return _docx(data)
    if ext == ".xlsx":
        return _xlsx(data)
    if ext == ".csv":
        return _csv(data)
    if ext == ".json":
        return _json(data)
    if ext in TEXT_EXTENSIONS:
        return _decode(data)
    raise UnsupportedFile(f"Unsupported file type '{ext or filename}'. Supported: {', '.join(SUPPORTED_EXTENSIONS)}")
