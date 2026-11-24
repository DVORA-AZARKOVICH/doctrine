# Stage 2.5 — semantic heading routing (pre-registered protocol)

Written 2026-11-24, committed together with the `test` split and BEFORE any
Stage 2.5 code. Nothing below may change after the test split is evaluated.

## Hypothesis

The hierarchy route gains +0.133 recall@5 on dev but only +0.008 on heldout
(p = 0.49). The heading route is lexical: a query term must be a substring of
a Section/Subsection title, and paraphrased questions rarely contain one.
Matching the query embedding against embedded headings (title path + opening
sentence) should let the route fire on paraphrases.

## Method

- **Heading index.** One entry per `:Section` / `:Subsection` node (keys kept:
  source_file, chapter[, section], title). Text = `chapter > section >
  subsection` path + the first sentence of the node's first chunk
  (`text_preview`, lowest page). Embedded with `text-embedding-3-large` into a
  separate Chroma collection `doctrine_headings`. OpenAI cost only.
- **Query time.** Reuse the query embedding from the vector search. Take the
  top-`m` headings with cosine similarity ≥ `tau`; when the query names
  exactly one echelon, only that echelon's manual is searched. Chunks come
  from the graph exactly as the lexical route returns them (`HAS_CHUNK`
  children, page order, seeds excluded).
- **Unchanged guardrails.** Vector hits are never demoted, at most
  `GRAPH_EXPAND_MAX_ADD` graph adds, at most 2 reserved slots, echelon scoping,
  unit stop words, page de-dup. Entities stay off (hierarchy mode).
- **Variants.** `replace` (the semantic route replaces the lexical one) and
  `augment` (semantic matches first, then lexical matches, de-duplicated).

## Tuning (dev split only)

Grid, fixed in advance: variant ∈ {replace, augment} × m ∈ {1, 2, 3} ×
tau ∈ {0.30, 0.35, 0.40, 0.45, 0.50}, 30 configurations. The configuration with
the highest dev mean recall@5 wins. Ties go to the higher tau, then the smaller
m, then `replace`. Only dev questions are retrieved while tuning.

## Evaluation (once)

1. **Primary: `test` split** (30 questions, 12 platoon / 14 company / 4 cross,
   4 in Hebrew). It was written for this stage: one question per subsection
   not covered by any earlier golden question, gold = printed-TOC span, no
   heading word of the gold subsection in the question (checked as a
   substring). It has never been retrieved by any configuration.
2. **Secondary: `heldout` split.** Its aggregate was seen once for Stage 2.
   It is reported, with that caveat, but it was not used for any decision.

Statistics: `significance.py --split test` and `--split heldout`, i.e. a paired
bootstrap 95% CI and a sign-flip permutation p-value, seed 0, 10 000
resamples.

**Success:** on `test`, semantic − vector recall@5 > 0 with a 95% CI that
excludes 0, and no set (platoon / company / cross) where semantic − vector
is negative with p < 0.05. With n = 30 the test has limited power. A null
result is reported as a null result.
