# HANDOFF — Doctrine RAG project

Written 2026-11-24 for the next AI agent (or person) continuing this project.
Updated 2026-11-24 (later session): git initialised, Stage 2.5 done — see
"Stage 2.5 result" below.
Read this first, then `README.md` (full architecture + measured results) and
`design/stage3_cross_echelon.md`. Everything below was verified against the
repo on 2026-11-24: 20/20 pytest pass, Neo4j `doctrine` instance was running.

## Who you are working for

- Owner: Dvora Rosenfeld (דבורה רוזנפלד), MSc research project; advisor Avigail
  Shtekel (אביגיל שטקל). **Reply to her in Hebrew.** Code, comments, commits and
  docs stay in English.
- She cares about scientific honesty: corrected metrics, held-out validation,
  significance tests. Never report a gain without the CI / p-value, and never
  tune on a split you then report as held-out.
- **API credit is a real constraint.** Anthropic credit ran out mid-run twice.
  Before any run that calls Claude (contextual ingest, `build_graph` with
  entities, the judge, Stage-3 verification) state the expected cost and ask.
  OpenAI embedding calls are cheap and fine.

## Project in one paragraph

Hierarchical Agentic Graph RAG over 2 US Army doctrine PDFs (ATP 3-20.15 Tank
Platoon, ATP 3-90.1 Company Team; 790 chunks). Claude Opus 4.8 agent with 6
tools, ChromaDB vectors (OpenAI text-embedding-3-large, contextual retrieval)
+ Neo4j graph (hierarchy, cross-refs, drills, per-manual entities, shared
`:Concept` bridge), joined on stable `chunk_id`. Bilingual He/En. Goal: keep the
same operation at different echelons apart and cite to the page.

## Status by stage

| Stage | Status |
|---|---|
| 1 — Hierarchical agentic RAG + baseline | DONE |
| 1.5 — contextual retrieval, content_type, drill index, golden eval, judge | DONE |
| 2 — Graph RAG (Neo4j), vector/hierarchy/full ablation, significance | DONE, result below |
| 2.5 — semantic routing over the hierarchy | DONE, result below (primary criterion not met) |
| 3 — cross-echelon `DECOMPOSES_INTO` | DESIGNED, not started |

## Key measured results (k=5, doc-aware golden set, 163 Qs)

| recall@5 | vector | hierarchy graph | full graph | hier − vec |
|---|---|---|---|---|
| dev (61) | 0.630 | 0.763 | 0.748 | +0.133, CI [+.075,+.193], p=0.0002 |
| heldout (102) | 0.761 | 0.770 | 0.764 | +0.008, CI [−.010,+.027], p=0.49 |

- **The graph gain does not generalize to heldout.** Cause: the heading route
  is lexical (query words must appear in a section title); heldout questions
  were paraphrased, so it rarely fires. Heldout is also easier (1.75 gold pages
  vs 4.33). Dev fixes were derived from dev itself.
- Claude-extracted entities add nothing to retrieval (full ≤ hierarchy
  everywhere). Their only value is the `:Concept` bridge for Stage 3.
- LLM judge (56 Qs, full graph, run on PRE-fix search code): faithfulness 4.96,
  completeness 5.0, grounding 56/56. Vector-only subset 4.93/5.0/22/22.
  **Ceiling effect** — the judge cannot separate configs. Do NOT re-run it as is.
- Historical numbers before 2026-11-06 (recall 0.691, hit@1 0.941, etc.) are
  INFLATED by a page-only matching bug and superseded. Do not quote them.

## Stage 2.5 result (2026-11-24)

Protocol: `design/stage2_5_semantic_routing.md`, committed with a fresh
`test` split (30 Qs) before any code. Tuned on dev only; the rule picked
`augment`, m=1, tau=0.50. Results, recall@5:

| | vector | hierarchy | semantic | semantic − vector |
|---|---|---|---|---|
| test (30, primary) | 0.687 | 0.691 | 0.775 | +0.088, CI [−0.011, +0.204], p=0.14 |
| heldout (102, secondary) | 0.761 | 0.770 | 0.810 | +0.048, CI [+0.016, +0.086], p=0.007 |
| dev (61, tuning) | 0.630 | 0.763 | 0.755 | +0.125 |

- Primary criterion (test CI excludes 0) NOT met; no set got worse.
- `HEADING_ROUTE` is still `"lexical"` in `config.py`; switching to
  `"augment"` is the owner's decision. The `test` split has now been seen —
  do not tune on it.
- The heading index (`doctrine_headings` Chroma collection) must be rebuilt
  with `python -m preprocessing.build_heading_index` after any graph rebuild.
- Golden eval of all 4 modes must be re-run together: `significance.py`
  intersects question ids and skips split-only runs.

## Open items (do these first, no API cost)

1. ~~No git repository~~ — done 2026-11-24 (`.pytest_cache/`,
   `.claude/settings.local.json` added to `.gitignore`).
2. `Doctrine-RAG-Progress-Report.pdf` (Aug 2026) has the inflated numbers.
   Regenerate / mark superseded using the README tables.
3. Presentation deck 4/13 slides done
   (https://claude.ai/artifact/8GpmKk5uqEY4YLNt4G3tn6; company=blue,
   platoon=amber). Slide 11 needs the judge numbers above.
4. `ANTHROPIC_API_KEY` / `OPENAI_API_KEY` were once exposed in chat — remind
   the owner to rotate them.

## Recommended next work, in order

### A. Stage 2.5 — DONE (see result above). Original plan kept for reference:

Hypothesis stated in README: replacing lexical heading matching with embedding
similarity between the query and section/subsection titles (+ opening
sentence) will make the graph route fire on paraphrased questions.

- Embed ~330 Section/Subsection titles (+ first chunk's first sentence) with
  `text-embedding-3-large`; store in a small Chroma collection or in Neo4j
  node properties. OpenAI cost only.
- In `server/rag_agent.py` `search_doctrine`, replace/augment the lexical
  heading route with top-m semantic section matches (threshold + echelon
  scoping already in place). Keep all current guardrails: never demote a
  strong vector hit, `GRAPH_EXPAND_MAX_ADD`, echelon scoping, unit stop words,
  page de-dup.
- **Evaluation protocol (decide before coding):** tune threshold/m on `dev`
  only. Heldout has been seen in aggregate once, so either (a) write ~30 fresh
  paraphrased questions as a clean test set (same method as the heldout
  expansion: one per uncovered subsection, gold = printed-TOC spans, no heading
  words), or (b) evaluate on heldout once and state the limitation. Report
  with `significance.py --split heldout`.
- Success: heldout hierarchy − vector becomes positive with CI excluding 0,
  without any drop on platoon/company sets.

### B. Fix the judge before spending credit on it

- Add an **echelon-attribution** check for cross questions (no company text
  presented as platoon doctrine or vice versa).
- Penalize facts not in retrieved chunks (the 3 sub-5 scores were system-prompt
  knowledge leaking: "actions on contact is a procedure, not a drill").
- Record answer length; median is ~525 words, consider a conciseness score.
- Then one run: `--mode full` on the new search code. ~56 Opus calls + judge
  calls; quote cost first. Checkpointing/resume already exists.

### C. Stage 3 — cross-echelon `DECOMPOSES_INTO`

Follow `design/stage3_cross_echelon.md` exactly. Order: expand cross golden
set 14 → ~20 and add both-manual coverage@k (no API) → SUBORDINATE_ECHELON +
concept-overlap candidates (no API) → Claude verification (~137 calls; ask
first) → `trace_echelon` tool + routing → golden ablation → judge on cross +
company sets. Hand-check 20 links for precision.

## How to run (all three conditions required)

From the project root, with the venv python, as a module:

```bash
./venv/Scripts/python.exe -m pytest tests
./venv/Scripts/python.exe -m server.chat
./venv/Scripts/python.exe -m evaluations.code.eval_retrieval_golden --mode vector|hierarchy|full
./venv/Scripts/python.exe -m evaluations.code.eval_retrieval_golden --mode semantic --route augment
./venv/Scripts/python.exe -m evaluations.code.significance [--split dev|heldout|test]
./venv/Scripts/python.exe -m preprocessing.build_heading_index            # OpenAI only
./venv/Scripts/python.exe -m evaluations.code.eval_answer_quality --mode full [--set company --set cross] [--limit N]   # API cost
./venv/Scripts/python.exe -m preprocessing.build_graph --no-entities      # deterministic layers, no API
./venv/Scripts/python.exe -m preprocessing.build_graph --rebuild          # full, API cost
./venv/Scripts/python.exe -m preprocessing.ingest --rebuild --contextual  # API cost, rebuilds chroma_db
```

Pitfalls already hit once:
- Global python lacks deps (`ModuleNotFoundError: tiktoken`); plain-script
  runs break cross-package imports. Always `-m` from root with venv.
- Neo4j: connect with `bolt://127.0.0.1:7687`, not `neo4j://` (routing error
  on a standalone Desktop instance). Password = `NEO4J_PASSWORD` in `.env`.
  If Neo4j is down, `DoctrineRetriever.graph=None` and search degrades to
  vector-only silently — check `/graph` in chat or the pytest graph tests.
- Section/Subsection nodes are keyed (source_file, chapter[, section], title).
  Same-titled sections across chapters were once merged into one node — this
  produced a fake "entities help cross" result. Keep the keys.
- `evaluations/results/` is OUTPUT only; `evaluations/data/` is INPUT only.
  Never recreate `evaluations/data/results/`.
- Golden questions must carry `gold_doc` / `gold:[{file,pages}]`; page-only
  gold is the inflated-metric bug.

## Where things live

```
config.py                       paths, models, graph knobs, Neo4j URI
preprocessing/pdf_processor.py  TOC tree (outline or printed-Contents fallback), breadcrumbs, chunking
preprocessing/ingest.py         embeddings → ChromaDB (--contextual uses contextualize.py)
preprocessing/build_graph.py    4-layer Neo4j builder (--no-entities / --rebuild)
server/rag_agent.py             DoctrineRetriever (search_doctrine = vector + graph expansion) + DoctrineAgent + 6 tools
server/graph_store.py           GraphStore (writes for build, reads for search; use_entities switch)
evaluations/code/               eval_retrieval_golden, significance, eval_answer_quality, answer_quality_judge
evaluations/data/               eval_golden.json (193, split dev/heldout/test, set platoon/company/cross), eval_questions.json (56)
tests/                          20 pytest: TOC fallback, breadcrumbs, content_type, doc-aware metric, Neo4j integrity (read-only)
design/stage3_cross_echelon.md  Stage 3 proposal
design/stage2_5_semantic_routing.md  Stage 2.5 pre-registered protocol
preprocessing/build_heading_index.py  heading embeddings for the semantic route
```
