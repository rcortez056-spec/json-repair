"""Pure logic for the Actor: no Apify code, so it can be tested without the SDK."""

from __future__ import annotations

from typing import Any

from .json_repair import repair

MAX_TEXTS = 1000
MAX_CHARS = 1_000_000
MAX_INDENT = 8


def read_options(raw: Any) -> tuple[list, int | None]:
    """Return (texts, indent) from the Actor input, or raise ValueError with a plain message."""
    if not isinstance(raw, dict):
        raise ValueError("The input must be an object with a 'texts' list.")
    texts = raw.get("texts")
    if not isinstance(texts, list) or not texts:
        raise ValueError("'texts' must be a list with at least one item.")
    if len(texts) > MAX_TEXTS:
        raise ValueError("'texts' can hold at most %d items per run." % MAX_TEXTS)
    indent = raw.get("indent", 0)
    if isinstance(indent, bool) or not isinstance(indent, int) or not 0 <= indent <= MAX_INDENT:
        raise ValueError("'indent' must be a whole number from 0 to %d." % MAX_INDENT)
    return texts, (indent or None)


def process(index: int, text: Any, indent: int | None) -> dict:
    """Repair one text. Always returns a record; a text that cannot be repaired has ok = False."""
    if not isinstance(text, str):
        return _record(index, False, "", [], "Item %d is not text." % index)
    if len(text) > MAX_CHARS:
        return _record(index, False, "", [], "Item %d is longer than %d characters." % (index, MAX_CHARS))
    result = repair(text, indent=indent)
    fixes = [{"kind": f.kind, "line": f.line, "col": f.col, "detail": f.detail} for f in result.fixes]
    return _record(index, result.ok, result.text, fixes, result.error)


def _record(index: int, ok: bool, text: str, fixes: list, error: str | None) -> dict:
    return {
        "index": index,
        "ok": ok,
        "changed": bool(fixes),
        "fixCount": len(fixes),
        "repairedText": text,
        "fixes": fixes,
        "error": error,
    }
