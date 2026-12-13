"""Recursive text splitter (LangChain-style), sized in approximate tokens.

Token counts are approximated as len(text) / 4, which is close enough for
English prose and code to keep chunks well inside any embedding model's input
limit without a tokenizer dependency.
"""

from __future__ import annotations

CHARS_PER_TOKEN = 4
SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


def approx_tokens(text: str) -> int:
    return max(1, round(len(text) / CHARS_PER_TOKEN))


def _split(text: str, size: int, separators: list[str]) -> list[str]:
    if len(text) <= size:
        return [text]
    sep = separators[0]
    rest = separators[1:]
    if sep == "":
        return [text[i:i + size] for i in range(0, len(text), size)]
    pieces = text.split(sep)
    out: list[str] = []
    for i, piece in enumerate(pieces):
        piece = piece + (sep if i < len(pieces) - 1 else "")
        if len(piece) > size:
            out.extend(_split(piece, size, rest))
        elif piece:
            out.append(piece)
    return out


def chunk_text(text: str, chunk_size_tokens: int = 1000, overlap_tokens: int = 200) -> list[str]:
    """Split text into chunks of ~chunk_size_tokens, each starting with ~overlap_tokens of the previous one."""
    text = text.strip()
    if not text:
        return []
    size = chunk_size_tokens * CHARS_PER_TOKEN
    overlap = min(overlap_tokens * CHARS_PER_TOKEN, size // 2)
    pieces = _split(text, size - overlap, SEPARATORS)

    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + len(piece) > size - overlap:
            chunks.append(current.strip())
            tail = current[-overlap:] if overlap else ""
            # start the overlap at a word boundary so chunks don't open mid-word
            space = tail.find(" ")
            current = (tail[space + 1:] if 0 <= space < len(tail) - 1 else tail) + piece
        else:
            current += piece
    if current.strip():
        chunks.append(current.strip())
    return [c for c in chunks if c]
