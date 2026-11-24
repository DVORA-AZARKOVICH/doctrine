# Pilot — contexts written in Claude Code vs the API (pre-registered)

Written 2026-11-24 before any context was written.

## Question

Contextual Retrieval prefixes each chunk with a 1–2 sentence context before
embedding. So far contexts were written through the Anthropic API
(`preprocessing/contextualize.py`, Opus 4.8, one call per chunk with the
chapter as a cached prefix). Can contexts written in a Claude Code session,
with the same instructions and inputs, replace those calls for new manuals
without hurting retrieval? The `cache/contexts/<file>.json` checkpoint lets
`ingest --contextual` consume such contexts with zero API calls.

## Method

- Manual: ATP 3-20.15 (Tank Platoon), all 367 chunks, 9 chapters.
- Authoring is blind: the authors see only the `CONTEXT_SYSTEM` instructions,
  the chapter text, and each chunk's breadcrumb and text. They do not see the
  existing API contexts.
- Two isolated Chroma collections (outside `chroma_db/`), both holding the
  full current corpus:
  - **A**: the existing API embeddings, unchanged.
  - **B**: the same, except that the platoon chunks are re-embedded as
    `context + "\n\n" + text` with the new contexts (same embedding model).
- Metric: vector-only recall@5 (Stage-1 search, no graph), so that only the
  contexts differ. Questions: every golden question with at least one gold
  page in ATP 3-20.15. All splits are used, since nothing is tuned.
- Statistics: paired bootstrap 95% CI and a sign-flip permutation p-value of
  B − A, seed 0, 10 000 resamples (`evaluations/code/significance.py`
  functions).

## Decision rule

- **Adopt** Claude Code-written contexts for new manuals if B − A is not
  significantly negative (no negative Δ with p < 0.05).
- **Reject** (keep the API) otherwise.

A side-by-side sample of 15 contexts is reported too.
