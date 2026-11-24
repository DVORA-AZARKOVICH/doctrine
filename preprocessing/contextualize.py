"""Contextual Retrieval (Anthropic's technique) for the doctrine corpus.

Before embedding, each chunk is prefixed with a short, LLM-written context that
situates it within its chapter — so a chunk that reads "3-39. Actions on contact
are..." also carries "This chunk is from Chapter 3 (Offense), Section V, and
describes the five-step actions-on-contact process." The contextualized text is
what gets embedded, which sharply improves retrieval on passages that are
ambiguous in isolation.

Cost control — the key to making 367 LLM calls affordable:
  * The CHAPTER text is sent as a cached prefix (prompt caching). Every chunk in
    the same chapter reuses that cached prefix at ~10% of the input price, so we
    pay full price for the chapter once per chapter, not once per chunk.
  * Only the small per-chunk instruction varies after the cache breakpoint.

This module exposes contextualize_chunks(); ingest.py calls it when run with
--contextual. The raw chunk text is preserved in metadata so citations still
quote the document verbatim.
"""
import json
import os

import anthropic
from dotenv import load_dotenv

from config import AGENT_MODEL

load_dotenv()

# Model for writing the short context. Opus 4.8 (same as the agent) for quality.
CONTEXT_MODEL = AGENT_MODEL

CONTEXT_SYSTEM = (
    "You situate a text chunk within its parent doctrine chapter for search "
    "indexing. Given the whole chapter and one chunk from it, write 1-2 short "
    "sentences (max ~50 words) stating what the chunk is about and where it sits "
    "(which section/procedure/drill), so the chunk can be found even when read "
    "out of context. Output ONLY the context sentences — no preamble, no quotes."
)


def _context_for_chunk(client, chapter_text: str, chunk_text: str,
                       breadcrumb: str) -> str:
    """Ask Claude for a one-liner situating this chunk. The chapter is a cached
    prefix; only the chunk instruction varies, so repeated calls in the same
    chapter hit the cache."""
    resp = client.messages.create(
        model=CONTEXT_MODEL,
        max_tokens=150,
        system=CONTEXT_SYSTEM,
        messages=[{
            "role": "user",
            "content": [
                {
                    # Cached prefix: the full chapter. Stable across all chunks of
                    # this chapter, so it is written to cache once and read cheaply.
                    "type": "text",
                    "text": f"CHAPTER TEXT (for context only):\n{chapter_text}",
                    "cache_control": {"type": "ephemeral"},
                },
                {
                    # Volatile suffix: this specific chunk. Differs every call.
                    "type": "text",
                    "text": (
                        f"Breadcrumb: {breadcrumb}\n\n"
                        f"CHUNK to contextualize:\n{chunk_text}\n\n"
                        "Write the 1-2 sentence search context for this chunk."
                    ),
                },
            ],
        }],
    )
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def _load_cache(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_cache(path, cache):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    os.replace(tmp, path)


def contextualize_chunks(chunks, chapter_texts, verbose=True, cache_path=None):
    """Yield chunks with an added 'context' field and a 'contextual_text' field
    (context + '\\n\\n' + original text) — the latter is what should be embedded.

    chunks: list of {"text", "metadata"} from PDFProcessor.chunk_document.
    chapter_texts: dict mapping chapter title -> full chapter text (the cached
        context source). Chunks whose chapter isn't found fall back to no context.
    cache_path: optional JSON checkpoint {chunk_id: context}. Every new context
        is written to it immediately, so a run that stops (API credit ran out)
        resumes without re-paying for the chunks already done.
    """
    client = anthropic.Anthropic()
    cache = _load_cache(cache_path)
    if cache and verbose:
        print(f"    resuming: {len(cache)} contexts already in {cache_path}")
    total = len(chunks)
    for i, chunk in enumerate(chunks, 1):
        meta = chunk["metadata"]
        chapter = meta.get("chapter", "")
        chapter_text = chapter_texts.get(chapter, "")
        cid = meta.get("chunk_id")
        if cid in cache:
            context = cache[cid]
        elif chapter_text:
            context = _context_for_chunk(
                client, chapter_text, chunk["text"], meta.get("breadcrumb", "")
            )
            if cache_path:
                cache[cid] = context
                _save_cache(cache_path, cache)
        else:
            context = ""
        contextual_text = (
            f"{context}\n\n{chunk['text']}" if context else chunk["text"]
        )
        chunk = dict(chunk)
        chunk["context"] = context
        chunk["contextual_text"] = contextual_text
        if verbose and (i % 25 == 0 or i == total):
            print(f"    contextualized {i}/{total} chunks")
        yield chunk
