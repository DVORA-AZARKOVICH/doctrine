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

## Result (2026-11-24)

Corpus snapshot: 1,464 chunks (platoon, company and battalion manuals).
Contexts: 367/367 written by 5 parallel Claude Code subagents, one or two
chapters each, blind to the API contexts. Saved locally to
`evaluations/results/pilot_cc_contexts_atp3-20-15.json` (git-ignored).

| vector recall@5 | n | A (API) | B (Claude Code) | B − A |
|---|---|---|---|---|
| **all (primary)** | 107 | 0.656 | 0.625 | **−0.031, 95% CI [−0.065, −0.000], p = 0.058** (8 better / 15 worse) |
| platoon set | 87 | 0.692 | 0.657 | −0.035, p = 0.08 |
| cross set | 18 | 0.523 | 0.503 | −0.019, p = 0.62 |
| English | 90 | 0.712 | 0.685 | −0.027, p = 0.16 |
| Hebrew | 17 | 0.360 | 0.305 | −0.054, p = 0.13 |
| dev / heldout / test | 40 / 49 / 16 | | | −0.026 / −0.020 / −0.083 |

- **Formally, the decision rule says "adopt"** (p = 0.058, not below 0.05).
- **But the evidence leans toward a small loss.** The CI's upper bound is 0,
  every subset has a negative or zero delta, and B is worse on 15 questions
  against better on 8. The rule tested for a significant drop. It did not
  test for equivalence, so "not significantly worse" is not the same as
  "as good". In hindsight a non-inferiority margin (e.g. CI lower bound
  > −0.03) should have been pre-registered. Under that margin this result
  would fail.
- Style difference: the Claude Code contexts are shorter (median 29 vs 42
  words) and more keyword-like. For a content-free chunk (e.g. a figure
  caption) they say "contains no substantive text" where the API context
  describes what the figure shows.
- Any second attempt (e.g. longer, more descriptive contexts) would be
  evaluated on the same questions. That makes it exploratory, unless fresh
  questions are written first.
