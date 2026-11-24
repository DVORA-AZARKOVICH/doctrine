# HANDOFF — Doctrine RAG project

Written 2026-11-24 for the next AI agent (or person) continuing this project.
Updated 2026-11-24 (later session): git initialised, Stage 2.5 done — see
"Stage 2.5 result" below.
Read this first, then `README.md` (full architecture + measured results) and
`design/stage3_cross_echelon.md`.

**Verified state, 2026-11-24 afternoon (independent re-check):**
- git: 4 commits (last `8be68ee` Stage 2.5 results). **Battalion work is
  UNCOMMITTED**: 13 modified files + untracked `tests/test_echelon_scope.py`.
  Commit it before anything else (`git add -A && git commit`); `cache/` is
  git-ignored on purpose.
- **Superseded later the same day: the battalion build is DONE** (see
  "Battalion manual addition"). Now: ChromaDB `doctrine` 1464 chunks
  (platoon 367, company 423, battalion 674); `doctrine_headings` 451;
  Neo4j Document=3, Chunk=1464, Section=118, Subsection=423, Entity=940,
  Concept=643, Drill=20. pytest 30/30.
- README covers Stages 1–2.5 but **not** the battalion manual; its judge-set
  paragraph still says the battalion-XO question is out-of-corpus (it is now
  in-corpus, set `battalion`). Update README only after the battalion build
  and re-eval.

**Aviation branch added, 2026-11-24 evening (UNCOMMITTED — see "Aviation
manuals addition").** Corpus is now 7 manuals / 2 branches: ChromaDB
`doctrine` 3118 chunks, `doctrine_headings` 780; Neo4j Document=7,
Chunk=3118, Entity=1709, Concept=1052. pytest 41/41. PDFs now live in
`docs/armored/` and `docs/aviation/` (found via `config.doc_path`).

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
| 2.6 — third manual: battalion (ATP 3-90.5) + top-down echelon search | BUILD DONE + golden re-run; no battalion golden Qs yet (see next section) |
| 3 — cross-echelon `DECOMPOSES_INTO` | BUILT + evaluated: 23 verified links, retrieval effect NULL (see "Stage 3 result") |

Decision still owed by the owner: `HEADING_ROUTE` in `config.py` is `"lexical"`;
Stage 2.5 showed `"augment"` is better on heldout (p=0.007) but missed the
pre-registered test criterion. Ask her before switching the default.

## Battalion manual addition (2026-11-24, BUILD DONE)

**Corpus becomes 3 echelons.** `docs/atp3_90x5.pdf` = ATP 3-90.5 *Combined
Arms Battalion*, July 2021, 348 pp. armypubs.army.mil does not resolve from
here; the file came from the Wayback Machine snapshot (2026-07-29) of the
official URL `armypubs.army.mil/epubs/DR_pubs/DR_a/ARN32974-ATP_3-90.5-000-WEB-1.pdf`.
Manifest entry: `echelon: "battalion"`.

**Done (no API cost):**
- `pdf_processor.py`: this PDF has **no outline at all**. New
  `outline_from_page_labels` builds level-1 parts from the running page labels
  ("3-1" next to "Chapter 3", "A-1" / "Appendix A", "Glossary-1"); then the
  printed-Contents fallback gives the tree: 15 parts / 39 sections / 163
  subsections, **674 chunks**. Contents lines with control characters (a
  symbol-font date header) are dropped. Platoon/company output unchanged
  (367 / 423 chunks, pinned by tests).
- `contextualize.py`: checkpoint `cache/contexts/<file>.json` {chunk_id:
  context}; a rerun resumes and does not re-pay. **28/674 done** when credit ran out.
- `build_graph.py --only <file>`: build one manual (entities are per chapter,
  ~10 Claude calls for the battalion).
- `config.ECHELON_ORDER = [battalion, company, platoon, tank]`.
- `rag_agent.py`: `echelons_from(top)` and `search_echelon_hierarchy(query,
  top_echelon)` (same query run per echelon, grouped top-down) exposed as a 7th
  agent tool; `search_doctrine(include_subordinates=True)` = `$in` filter. An
  echelon/source-only filter now keeps graph expansion, restricted to those
  manuals (before: any filter = vector only). Eval scripts pass no filters, so
  measured numbers are unaffected. Prompt rule for top-down answers: per
  echelon, highest first, links between levels only where the text states them.
- `chat.py`: `/scope battalion|company|platoon|off`.
- "battalion"/"גדוד" added to the echelon word map.
- Judge set: `q56_out_of_corpus_battalion` (should_answer=false) became
  `q56_battalion_xo_duties` (should_answer=true, ATP 3-90.5 p.39-40, set
  `battalion`). It no longer tests refusal.
- Tests: 30 pass (new `tests/test_echelon_scope.py`, battalion TOC/chunk tests).

**Build, done with ZERO Anthropic API calls (credit was empty).** The paid
LLM steps were done by Claude Code subagents (Opus 5.5) instead, using the
exact same system prompts, inputs and schemas as the API code, and written
into the pipeline's own checkpoints, so the standard scripts ran from cache:

| Step | Who wrote it | Then ran |
|---|---|---|
| Contexts, 671 chunks (3 Introduction chunks get none, as in the API path) | 28 API (Opus 4.8) + 643 subagents | `ingest --contextual` (0 Claude calls, OpenAI ~$0.04) |
| Drills, 13 battalion CP battle drills (Ch 2, p.2-16, names only, no steps in the text) | subagent | `build_drill_index --only atp3_90x5.pdf --from-file ...` |
| Entities/relations, 10 chapters, chapter text cut at 60000 chars as in the API | subagents | `build_graph --only atp3_90x5.pdf` (reads `cache/entities/`) |
| Heading index | OpenAI | `build_heading_index` (451 headings) |

- **Methodology caveat, must be stated in any write-up:** platoon/company
  contexts and entities are API Opus 4.8; battalion ones are mostly Claude
  Code Opus 5.5 subagents. Record: `cache/PROVENANCE_atp3_90x5.json` (lists
  the 28 API chunk ids). Subagent relations all came back with confidence
  >= 0.7 (533/533 kept), i.e. less strict than the 0.7 gate is meant to be.
- Code added for this: `build_graph` entity checkpoint
  `cache/entities/<file>.json` {chapter: GraphExtraction} with a lazy
  Anthropic client; `build_drill_index --from-file / --dump-source`.
  Merge/validation script used: scratchpad `merge_outputs.py` (not in repo).
- Bridge for Stage 3: of the 505 battalion entities, 277 attach to an
  existing `:Concept` (Concept 415 -> 643).
- Known TOC limits seen by the subagents: subsections not listed in the
  printed Contents (HHC, scout/mortar/medical platoon under ARMOR COMPANY,
  p.32-37) inherit the previous heading; a chunk that crosses a heading keeps
  its start breadcrumb.

**Golden re-run on the 3-manual corpus (k=5, 193 Qs, all four modes run
together; semantic = frozen Stage 2.5 config augment / m=1 / tau=0.50).**
New baseline, NOT comparable to the 2-manual tables below. Nothing re-tuned.

| recall@5 | vector | hierarchy | full | semantic | semantic − vector |
|---|---|---|---|---|---|
| test (30) | 0.676 | 0.663 | 0.663 | 0.737 | +0.060, CI [−0.050, +0.178], p=0.35 |
| heldout (102) | 0.721 | 0.717 | 0.713 | 0.775 | +0.054, CI [+0.014, +0.098], p=0.016 |
| dev (61) | 0.595 | 0.704 | 0.688 | 0.710 | +0.115, CI [+0.050, +0.181], p=0.0009 |

- The third manual lowers vector recall everywhere (heldout 0.761 -> 0.721,
  dev 0.630 -> 0.595): more competing pages. Semantic routing keeps its
  heldout gain (p=0.016; semantic − hierarchy +0.058, p=0.005); test still
  n.s. Hierarchy (lexical) ≈ vector on heldout/test.
- `t8_drones_he` (names battalion, now unscoped): recall 0.5 in every mode.
  `h28`: 0.0 in every mode.
- Logs: `golden_ctx_vector_2026-11-24T11-30-11.json`, `golden_ctx_hierarchy_2026-11-24T11-31-31.json`, `golden_ctx_full_2026-11-24T11-32-46.json`, `golden_ctx_semantic_2026-11-24T11-35-01.json`,
  `significance_recall_at_k_{dev,heldout,test}.json` (overwritten).
- Battalion golden questions now exist (`bat` split, see "Stage 3 result").
  Judge not re-run: the agent itself needs Anthropic API credit.

## Aviation manuals addition (2026-11-24, BUILD DONE + golden run)

**Manuals** (`docs/aviation/`, all Distribution A; armypubs does not resolve
from here, FAS is bot-walled): FM 3-04 *Army Aviation* (Jul 2015, 200
chunks), FM 3-04.111 *Aviation Brigades* (Dec 2007, archive.org, 473),
FM 3-04.126 *Attack Reconnaissance Helicopter Operations* (Feb 2007, 537),
FM 3-04.113 *Utility and Cargo Helicopter Operations* (Dec 2007, 444); the
three from globalsecurity.org. Current ATP 3-04.1 could not be fetched.

**Echelon model.** One manual ≠ one echelon here. Manifest: `echelon` =
primary level (`branch` for FM 3-04, `brigade` for 3-04.111, `battalion` for
3-04.126/.113) plus a new `echelons_covered` list. `rag_agent._files_for`
turns branch/echelon/source filters into one `source_file $in` filter; a
manual matches every echelon it covers. For the armor manuals this equals
the old per-chunk echelon filter (tested). A `branch` filter now keeps graph
expansion (before: vector only). `search_echelon_hierarchy` / `echelons_from`
take `branch`; each level searches only manuals whose PRIMARY echelon it is.
Deliberately NOT changed: `brigade` is not in `ECHELON_ORDER` (would move
`trace_echelon`'s default top and Stage-3 pairs) and not in the query
echelon-word map ("brigade combat team" is common in armor questions).

**Build, zero Anthropic API calls** (same method as the battalion; record in
`cache/PROVENANCE_<file>.json`): 1642 contexts by 23 Claude Code subagents
(Opus 5.5, exact `CONTEXT_SYSTEM`; 12 chunks with no chapter text get none);
entities for 36 chapters by 10 subagents (exact `EXTRACT_SYSTEM`, 60000-char
cut, plus an instruction to score confidence strictly: 96% of 1015 relations
>= 0.7, vs 100% for the battalion); drills: none (all battle_drill chunks
are keyword false positives). Then `build_drill_index --from-file` (no
change), `ingest --contextual`, `build_graph --only <file>` x4,
`build_heading_index`. Chunk ids pinned by `test_aviation_chunk_ids_are_stable`.
Concept bridge: 96 concepts shared by armor and aviation (close air support,
screen, movement to contact, battle position, ...).

**Methodology caveat:** the context pilot (`design/context_authoring_pilot.md`)
found Claude Code contexts −0.031 recall@5 vs API (p=0.058). All aviation
contexts are Claude Code-written, so aviation recall may be slightly
understated relative to an API build.

**Golden set:** new split `avn` (30 Qs: 24 set `aviation`, 6 set `cross_avn`
needing one aviation + one armor page; 6 Hebrew), written before any
retrieval on the aviation manuals; gold = physical pages of the heading span.
All 6 modes re-run together on 251 Qs (k=5; semantic = frozen augment/m=1/τ=0.50):

| recall@5 | vector | hierarchy | full | semantic | decompose | sem_dec |
|---|---|---|---|---|---|---|
| dev (61) | 0.547 | 0.673 | 0.665 | 0.658 | 0.670 | 0.652 |
| heldout (102) | 0.680 | 0.632 | 0.627 | 0.688 | 0.638 | 0.690 |
| test (30) | 0.648 | 0.663 | 0.663 | 0.731 | 0.663 | 0.731 |
| bat (28) | 0.523 | 0.516 | 0.516 | 0.667 | 0.516 | 0.667 |
| avn (30) | 0.725 | 0.629 | 0.612 | 0.662 | 0.629 | 0.662 |
| all (251) | 0.632 | 0.632 | 0.626 | 0.680 | 0.634 | 0.680 |

- **Adding aviation hurts the armor questions** (same 221 ids, unfiltered
  search as in the eval): vector 0.665 → 0.619, Δ −0.046, CI [−0.070, −0.025],
  p<0.001 (23 worse / 1 better); semantic 0.746 → 0.683, Δ −0.063,
  CI [−0.095, −0.035], p<0.001. Cause: ~15% of top-5 slots for armor
  questions are now aviation pages. The eval passes no branch filter, so this
  is the worst case; the agent is told to pass `branch`.
- avn: vector best (0.725); hierarchy −0.096 (p=0.10), full −0.113
  (p=0.038), semantic −0.063 (p=0.30). The graph routes (tuned on armor)
  do not help on aviation. n=30, so treat as indicative.
- Overall: semantic − vector +0.048, CI [+0.011, +0.086], p=0.016;
  semantic − hierarchy +0.048, p=0.001. decompose ≈ hierarchy (no aviation
  DECOMPOSES_INTO links were built — that needs paid verification).
- Logs: `golden_ctx_{vector,hierarchy,full}_2026-11-24T1[23]-*.json`,
  `golden_ctx_{decompose,semantic,semantic_decompose}_2026-11-24T21-5*.json`
  (two batches 9 h apart because of a network outage; stores and code
  verified identical), `significance_recall_at_k[_<split>].json` (overwritten).

## Stage 3 result (2026-11-24)

Followed `design/stage3_cross_echelon.md` steps 1-4 and the golden part of 5.

**`bat` split (28 Qs, written after the build, before any retrieval on it):**
24 `battalion` (4 HE) + 4 `cross_bat` (2 of them span all three manuals).
Same method as `test`: one question per uncovered subsection, gold =
printed-TOC span, no heading word of the gold subsection in the question
(checked in the generator, scratchpad `add_battalion_golden.py`; backup
`eval_golden.before_bat.json`). Golden set now 221.

| recall@5, bat | vector | hierarchy | semantic | semantic − vector | semantic − hierarchy |
|---|---|---|---|---|---|
| battalion (24) | 0.640 | 0.585 | 0.782 | +0.142, CI [+0.014, +0.292], p=0.060 | +0.197, p=0.035 |
| all bat (28) | 0.607 | 0.559 | 0.728 | +0.121, CI [+0.012, +0.252], p=0.061 | +0.169, p=0.033 |

**Links built (no API; verification by Claude Code subagents with
`VERIFY_SYSTEM` + `schemas.DecompositionVerdict`, same as `--verify-api`).**
- `preprocessing/build_echelon_links.py --candidates | --verify-api | --write`;
  caches `cache/echelon_links/candidates.json`, `verified.json`.
- Candidates: IDF-weighted Jaccard of `:Concept`s per heading (echelon-type
  concepts dropped) + title bonus only with topical agreement; top 5.
  280 upper headings (149 battalion->company, 131 company->platoon).
- Verification: 104/1240 candidate verdicts executes=true, only 23 at
  confidence >= 0.7 -> **23 `DECOMPOSES_INTO` edges** (12 company->platoon,
  11 battalion->company) + 2 `SUBORDINATE_ECHELON`. Most "same procedure at
  both echelons" pairs were judged NOT a decomposition, per the prompt.
- **Hand-check of all 23:** 21 correct, 1 borderline (company CONSOLIDATION ->
  platoon TRANSITION, parallel task lists), 1 wrong (COORDINATE AIR AND
  MISSILE DEFENSE -> platoon ACTIVE AMD, same procedure, no execution link).
  Precision ~0.91-0.96.
- `trace_echelon(topic, top_echelon)` agent tool (8th tool) walks the links
  down 2 hops with quotes and pages; e.g. battalion LINKUP -> company PHASES
  OF LINKUP -> platoon CONDUCT LINKUP.
- Retrieval: `config.DECOMPOSE_ROUTE` (default **False**): for a
  cross-echelon query (2+ echelons named, or one + a comparison cue) the
  chunks of headings the top-3 vector hits DECOMPOSE_INTO are ranked first
  among the graph adds; same caps/guardrails.
- New metric `evaluations/code/coverage.py`: all-manual coverage@k (top-k has
  a gold page from EVERY gold manual).

**Ablation (221 Qs; decompose = hierarchy + route, semantic_decompose =
semantic + route):** decompose − hierarchy +0.002 (p=0.63; 2 better / 2 worse
/ 217 tied); semantic_decompose − semantic −0.000 (p=1.0). cross (18):
+0.026 / −0.005, n.s. cross_bat (4): no change. Coverage, cross+cross_bat
(22): vector 0.591, hierarchy 0.455, semantic 0.545, decompose 0.545,
semantic_decompose 0.545; cross_bat 0.25 in every mode.

**Verdict: the Stage 3 success criteria are NOT met (null result).** Why,
measured: the cross cue fires on 22/22 cross questions, but the top-3 vector
hits sit in a linked heading for only 4/22 — 23 edges are too sparse.
Candidate fixes (follow links in BOTH directions; gate at 0.5 instead of 0.7,
which gives 104 edges at lower precision) were NOT tried: they would be
chosen after seeing these questions. Pre-register one and evaluate it on new
cross questions. The links are still useful as an explainable top-down trace
(`trace_echelon`), which is what the agent prompt uses them for.

## Judge result — FIXED judge, 3-manual corpus (2026-11-24)

The judge was fixed first (HANDOFF item B): `JUDGE_SYSTEM` now penalizes
true-but-unretrieved facts and adds an echelon-attribution check;
`JudgeVerdict` gained `echelon_attribution_correct`. Then one `--mode full`
run over the 56-question judge set. **The run used no Anthropic API credit:
the answering agent and the judge were Claude Code Opus 4.8 subagents** (model
set with `/model claude-opus-4-8`), driven by `evaluations/code/judge_offline.py`
with the SAME system prompts (`rag_agent.SYSTEM_PROMPT`, `JUDGE_SYSTEM`) and
schema and a no-API retrieval helper, writing `judge_full_checkpoint.jsonl` so
the normal runner emitted the summary. Caveat for the thesis: the original
judge ran through the API with adaptive thinking + effort=high; this run is
the Claude Code variant.

| set | n | faithfulness | completeness | grounding | echelon-attrib |
|---|---|---|---|---|---|
| all in-corpus | 50 | 4.16 | 5.0 | 56/56 | 5/5 cross |
| platoon | 34 | 4.26 | 5.0 | — | — |
| company | 10 | 3.90 | 5.0 | — | — |
| cross | 5 | 3.80 | 5.0 | — | 5/5 |
| battalion | 1 | 5.0 | 5.0 | — | — |
| out-of-corpus | 6 | n/a | 0 | 6/6 declined | — |

- **The ceiling effect is gone.** Faithfulness now spreads 2-5 (dist: 5×23,
  4×13, 3×13, 2×1) instead of pinning at 4.96, so the judge separates answers.
  The fix worked: the sub-5 scores are all answers that add correct doctrine
  NOT in their retrieved chunks (e.g. q50 cordon-search +detainee/damage
  handling = 2; the "actions on contact is a procedure not a drill" note again
  costs a point where the chunks don't say it).
- **Grounding 56/56 and echelon-attribution 5/5** — every out-of-corpus
  question was declined, no cross-echelon answer mis-attributed an echelon
  (incl. q56 battalion XO answered from ATP 3-90.5, not company text).
- Median answer 436 words (max 1131); cross answers longest (911).
- Result file `judge_ctx_full_2026-11-24T21-54-14.json`; per-answer reasons in
  its `rows`. Not comparable to the old 4.96 run (fixed judge + 3 manuals +
  Claude Code variant). The retrieval mode judged was `full`.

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
- LLM judge (OLD, superseded by "Judge result" above): faithfulness 4.96,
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

0. **Commit the uncommitted battalion work** (see verified state above).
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
server/rag_agent.py             DoctrineRetriever (search_doctrine = vector + graph expansion + heading route) + DoctrineAgent + 7 tools (incl. search_echelon_hierarchy)
server/graph_store.py           GraphStore (writes for build, reads for search; use_entities switch)
evaluations/code/               eval_retrieval_golden, significance, eval_answer_quality, answer_quality_judge
evaluations/data/               eval_golden.json (193, split dev/heldout/test, set platoon/company/cross), eval_questions.json (56)
tests/                          30 pytest: TOC fallback (3 manuals), breadcrumbs, content_type, doc-aware metric, echelon scope, Neo4j integrity (read-only)
cache/contexts/<file>.json      paid contextual-retrieval checkpoints (git-ignored, resumable)
evaluations/code/tune_heading_route.py  Stage 2.5 dev-only tuning grid
design/stage3_cross_echelon.md  Stage 3 proposal
design/stage2_5_semantic_routing.md  Stage 2.5 pre-registered protocol
preprocessing/build_heading_index.py  heading embeddings for the semantic route
```
