# Doctrine RAG — Hierarchical Agentic Graph RAG for Military Doctrine

An agentic Retrieval-Augmented Generation system over military doctrine PDFs.
It answers questions from a corpus of doctrine manuals, cites its sources down
to the page, keeps the **same operation at different echelons** apart (company
team vs tank platoon "actions on contact"), distinguishes battle drills from
tactical procedures, and works in **Hebrew and English**. Adding a manual is a
config change, not a code change.

Corpus (2 manuals, 790 chunks):

| Manual | Echelon | Chunks |
|---|---|---|
| ATP 3-20.15, *Tank Platoon* | platoon | 367 |
| ATP 3-90.1, *Armor and Mechanized Infantry Company Team* | company | 423 |

---

## The problem this solves

The two manuals describe the same operations in nearly identical words. ATP
3-90.1 p.42 and ATP 3-20.15 p.44 give the same five steps of actions on contact
and differ only in the echelon: *"the loss of a **platoon or team** is usually
more costly…"* vs *"the loss of a **section or vehicle**…"*. To a flat
chunk-and-embed RAG these passages are near-duplicates, so it can answer a
platoon question with company text. This system keeps every chunk tied to its
manual and its place in that manual's hierarchy, and uses that structure at
retrieval time.

---

## What makes it "agentic", "hierarchical" and "graph"

- **Agentic** — a Claude Opus 4.8 agent decides how to answer: semantic search,
  browsing the table-of-contents tree, pulling a whole section, filtering by
  branch / echelon / source / content type, querying the graph, or saying "not
  in the corpus". For cross-echelon questions it searches each echelon
  separately and answers per echelon, then "common to both" and "key
  differences".
- **Hierarchical** — every chunk carries a breadcrumb from its manual's TOC tree
  (`Chapter 2: Offense > SECTION I – CHARACTERISTICS OF THE OFFENSE > ACTIONS ON CONTACT`).
- **Graph** — a Neo4j knowledge graph holds the hierarchy, cross-references,
  drills, per-manual entities and shared concepts. It augments vector search
  automatically and is queryable as a tool.

### Techniques

| Technique | How |
|---|---|
| **Hierarchical chunking** | Chunks tagged with chapter / section / subsection + breadcrumb from the TOC. |
| **Printed-Contents fallback** | ATP 3-90.1's PDF outline is flat (15 chapter-only bookmarks). When a PDF has no level-2/3 bookmarks, the 3-level tree is parsed from the printed Contents pages (`c-n` page refs mapped to PDF pages via the chapter bookmarks): 8 chapters / 39 sections / 137 subsections. |
| **Subsection-aware splitting** | A page where several subsections start is split at the in-text headings; each segment's section comes from TOC order, and text above a page's first heading continues the previous page's subsection. |
| **Content-type tagging** | `battle_drill` / `tactical_procedure` / `general` (heading first, then text markers — so ACTIONS ON CONTACT is never tagged a drill). |
| **Structured extraction** | Battle-drill index (name, trigger, immediate actions) via Claude structured outputs — 6 platoon drills, 1 company drill (React to Air Attack). |
| **Contextual Retrieval** (Anthropic) | Claude writes a 1–2 sentence context per chunk (chapter as a cached prefix); the context is embedded, the raw text is stored for verbatim citation. |
| **Graph RAG** | Neo4j graph (below). Vector-first, then graph expansion: heading route, entity route, siblings of the top hit; a guardrail never demotes a strong vector hit. Fails soft to pure vector search if Neo4j is down. |
| **Metadata filtering** | ChromaDB `where` filters on branch, echelon, chapter, source, content_type. |
| **LLM-as-a-judge** | Opus 4.8 scores each answer for faithfulness / completeness / grounding against the agent's *actual* retrieved chunks. |

---

## Architecture

```
                       ┌──────────────────── OFFLINE (preprocessing/) ─────────────────────┐
 docs/*.pdf ───────────┤ pdf_processor.py   TOC tree (PDF outline or printed Contents),      │
 docs/manifest.json    │                    breadcrumbs, subsection splitting, content_type   │
                       │ contextualize.py   Claude writes per-chunk context                    │
                       │ ingest.py          OpenAI text-embedding-3-large → ChromaDB           │
                       │ build_drill_index  Claude structured extraction → drills_index.json   │
                       │ build_graph.py     hierarchy · cross-refs · drills · entities → Neo4j │
                       └────────────────────────────────────────────────────────────────────┘
                                        │  chroma_db/  +  Neo4j  (joined on chunk_id)
                       ┌──────────────────── ONLINE (server/) ──────────────────────────────┐
   user question ──────┤ rag_agent.py   Claude Opus 4.8 agent + 6 tools:                     │
   (He / En)           │   search_doctrine (graph-augmented) · browse_hierarchy · get_section│
                       │   list_documents · list_battle_drills · query_graph                 │
                       │ graph_store.py thin Neo4j wrapper (build writes + query reads)      │
                       │ chat.py        bilingual CLI                                         │
                       └────────────────────────────────────────────────────────────────────┘
                                        │
                answer + citation (manual > chapter > section > page)
```

**Two stores, not one.** ChromaDB is the vector engine, Neo4j the graph; they
join on the stable `chunk_id` (e.g. `atp3-20-15.pdf::p44::c75`). The vector
engine is the swappable part (ChromaDB → Qdrant when scale justifies it); the
graph is fixed.

### Graph schema

```
(:Document)-[:HAS_CHAPTER]->(:Chapter)-[:HAS_SECTION]->(:Section)
    -[:HAS_SUBSECTION]->(:Subsection)-[:HAS_CHUNK]->(:Chunk)
(:Chunk)-[:REFERENCES]->(:Chapter|:Section)        # deterministic cross-refs
(:Drill)-[:DEFINED_IN]->(:Chunk)
(:Chunk)-[:MENTIONS]->(:Entity {name, source_file})  # per manual
(:Entity)-[:INSTANCE_OF]->(:Concept {name})          # same concept across manuals
(:Entity)-[:RELATES_TO {confidence, evidence}]->(:Entity)   # gated at 0.7
```

- Sections are keyed by *(manual, chapter, title)* and subsections by *(manual,
  chapter, section, title)*: titles repeat within a manual (SECTION V –
  EXECUTE/ASSESS in Offense, Defense and Stability).
- Entities are per manual, so company and platoon "actions on contact" are two
  nodes; the shared `:Concept` is the explicit bridge between them.

Current graph: 790 chunks · 79 sections · 261 subsections · 7 drills · 549
entities · 415 concepts (134 present in both manuals) · 623 RELATES_TO.

- **LLM:** Claude Opus 4.8 (`claude-opus-4-8`). **Embeddings:** OpenAI
  `text-embedding-3-large`. **Vector store:** ChromaDB (`doctrine`
  collection). **Graph:** Neo4j 2026.06 (Desktop).

---

## Project layout

```
doctrine/
├── config.py                 # shared paths, model names, graph knobs
├── requirements.txt          # requirements-dev.txt adds pytest
├── .env                      # ANTHROPIC_API_KEY, OPENAI_API_KEY, NEO4J_PASSWORD (git-ignored)
├── docs/                     # manuals + manifest.json + drills_index.json
├── preprocessing/            # OFFLINE: pdf_processor, contextualize, ingest,
│                             #          build_drill_index, build_graph, build_heading_index, schemas
├── server/                   # ONLINE: rag_agent, graph_store, chat
├── evaluations/
│   ├── code/                 # eval_retrieval_golden, eval_answer_quality,
│   │                         # answer_quality_judge, eval_retrieval_baseline,
│   │                         # significance, tune_heading_route
│   ├── data/                 # INPUT: eval_golden.json (193 Qs: dev+heldout+test), eval_questions.json (56 Qs)
│   └── results/              # OUTPUT: result JSON (git-ignored)
├── tests/                    # pytest regression + graph-integrity tests
└── chroma_db/                # vector store (generated, git-ignored)
```

---

## Setup

1. Dependencies (into the project `venv`):
   ```bash
   ./venv/Scripts/python.exe -m pip install -r requirements-dev.txt
   ```
2. Keys in `.env`: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `NEO4J_PASSWORD`.
3. Neo4j Desktop: start the `doctrine` instance. Connect with
   `bolt://127.0.0.1:7687` — the `neo4j://` URI the Desktop UI shows triggers
   cluster routing and fails on a standalone instance.

---

## Usage

Run everything **from the project root, with the venv python, as a module**
(`venv/Scripts/python.exe -m …`) — the packages import each other by path.

### Build (offline)

```bash
python -m preprocessing.ingest --rebuild --contextual       # chunks + contextual embeddings (API cost)
python -m preprocessing.build_drill_index                   # all manuals
python -m preprocessing.build_drill_index --only atp3_90x1.pdf   # one manual, keeps the others
python -m preprocessing.build_graph --rebuild               # full graph incl. Claude entities (API cost)
python -m preprocessing.build_graph --no-entities           # deterministic layers only (no API)
```

### Chat

```bash
python -m server.chat        # /docs, /tree, /sources, /graph, /help, /exit
```

### Evaluate

```bash
python -m evaluations.code.eval_retrieval_golden --mode vector      # Stage 1: vectors only
python -m evaluations.code.eval_retrieval_golden --mode hierarchy   # graph without the entity route
python -m evaluations.code.eval_retrieval_golden --mode full        # full graph
python -m evaluations.code.eval_retrieval_golden --mode semantic --route augment   # Stage 2.5 heading route
python -m preprocessing.build_heading_index                         # heading index for semantic mode (OpenAI only)
python -m evaluations.code.tune_heading_route                       # Stage 2.5 dev-only tuning grid
python -m evaluations.code.eval_answer_quality --mode full          # LLM judge (API cost)
python -m evaluations.code.eval_answer_quality --mode vector --set company --set cross
python -m evaluations.code.significance --split heldout|test        # paired bootstrap + permutation test
python -m pytest tests                                              # regression + graph integrity
```

The judge checkpoints every answered question to
`evaluations/results/judge_<mode>_checkpoint.jsonl` and resumes from it, so a
run that stops (e.g. API credit runs out) does not re-pay for finished questions.

---

## Evaluation

**Golden retrieval set — 193 questions, three splits** (29 in Hebrew). Gold pages
are tagged from the corpus (company pages from the printed Contents, verified
against the text). Relevance is **document-aware**: a hit counts only if
*(manual, page)* is gold.

- **dev — 61 questions** (34 platoon, 21 company, 6 cross-echelon). Used to find
  and fix bugs and to tune graph search.
- **heldout — 102 questions** (41 platoon, 53 company, 8 cross-echelon), written
  *after* the search fixes, one per subsection no dev question covers, phrased
  freely rather than copying heading words. Used only to test generalization.
- **test — 30 questions** (12 platoon, 14 company, 4 cross-echelon, 4 Hebrew),
  written 2026-11-24 for Stage 2.5 and committed *before* any Stage 2.5 code:
  one per subsection no earlier question covers, gold = printed-TOC span, no
  heading word of the gold subsection in the question (substring-checked).

**Judge set — 56 questions:** 34 platoon, 10 company, 5 cross-echelon, 7
out-of-corpus (incl. a battalion-XO question the agent must not answer with
company-XO duties).

**Significance:** `python -m evaluations.code.significance [--split heldout|test]` —
paired bootstrap 95% CIs and a paired sign-flip permutation test per comparison.

### Results — golden retrieval (k=5, contextual store)

| recall@5 | Vector (Stage 1) | Graph: hierarchy | Graph: full | hierarchy − vector |
|---|---|---|---|---|
| **dev (61)** | 0.630 | **0.763** | 0.748 | +0.133, 95% CI [+0.075, +0.193], p = 0.0002 |
| **heldout (102)** | 0.761 | **0.770** | 0.764 | +0.008, 95% CI [−0.010, +0.027], p = 0.49 |
| ↳ heldout company (53) | | | | +0.033, p = 0.06 |
| ↳ heldout platoon (41) | | | | −0.016, p = 0.50 |
| ↳ heldout cross (8) | | | | −0.031, p = 1.0 |

MRR and hit@1 barely move (dev hit@1 0.721 in all configurations): the top
result is the vector hit.

- **The graph's gain on dev does not generalize.** On heldout it changes
  nothing for 94 of 102 questions. Two reasons:
  1. *The heading route is lexical.* It fires when query words appear in a
     section title. Many dev questions reuse heading words ("offensive tasks",
     "breaching tenets"); the heldout questions were deliberately paraphrased,
     so the route rarely fires.
  2. *Heldout is easier for vectors* (1.75 gold pages per question vs 4.33 on
     dev; vectors alone are perfect on 65/102), leaving little to fix.
  The dev gain also partly reflects fixes derived from dev itself.
- **Claude-extracted entities add nothing** (full ≤ hierarchy on both splits).
  Their value is the cross-manual `:Concept` bridge for Stage 3.
- **Case study (dev) — "What offensive tasks can a tank platoon conduct?":**
  recall 0.00 → 0.67. The embedding is pulled to "tank platoon" (Ch2,
  organization); the heading route sends it to OFFENSIVE TASKS in Ch3.

### Results — Stage 2.5 semantic heading route (k=5)

Protocol pre-registered in `design/stage2_5_semantic_routing.md`. Headings
(TOC path + opening sentence, 281 Section/Subsection nodes) are embedded; the
query embedding picks the top-m headings above a cosine threshold, which feed
the same heading route with the same guardrails (hierarchy mode, no entities).
Tuned on **dev only** over a fixed 30-point grid; the pre-registered rule chose
`augment` (semantic first, then lexical), m = 1, tau = 0.50. On dev every
semantic configuration was slightly *below* lexical (best 0.755 vs 0.763).

| recall@5 | Vector | Hierarchy (lexical) | Semantic | semantic − vector |
|---|---|---|---|---|
| dev (61) — tuning split | 0.630 | 0.763 | 0.755 | +0.125, CI [+0.069, +0.186], p = 0.0002 |
| **test (30) — primary** | 0.687 | 0.691 | **0.775** | +0.088, 95% CI [−0.011, +0.204], p = 0.14 (6 better / 2 worse) |
| heldout (102) — secondary | 0.761 | 0.770 | **0.810** | +0.048, 95% CI [+0.016, +0.086], p = 0.007 (12 / 2) |
| ↳ heldout platoon (41) | | | | +0.061, p = 0.10 |
| ↳ heldout company (53) | | | | +0.039, p = 0.11 |
| ↳ heldout cross (8) | | | | +0.042, p = 1.0 |

semantic − hierarchy: test +0.085, CI [+0.010, +0.170], p = 0.08; heldout
+0.040, CI [+0.007, +0.077], p = 0.03.

- **Pre-registered success criterion not met.** On test the gain is positive
  but its CI includes 0 (n = 30 has little power). No set got significantly
  worse (no negative delta on any test or heldout set).
- **Heldout supports the hypothesis** (+0.048, CI excludes 0): the route now
  fires on paraphrased questions. Caveat: heldout's aggregate had been seen
  once in Stage 2, although nothing in Stage 2.5 was tuned on it.
- **Possible optimistic bias on test:** several test questions paraphrase a
  subsection's opening sentence, which is exactly what the heading index
  embeds.
- `HEADING_ROUTE` stays `"lexical"` in `config.py`. Switching the default to
  `"augment"` is the owner's call given the result above.

### Results — answer quality (LLM judge)

| | Faithfulness (1–5) | Completeness (1–5) | Grounding |
|---|---|---|---|
| Full graph, 56 Qs (search code *before* the fixes below) | 4.96 | 5.0 | 56/56 |
| ↳ company 10 / cross 5 / platoon 34 | 5.0 / 4.8 / 4.97 | 5.0 | |
| ↳ out-of-corpus 7 | | | 7/7 declined |
| Vector only — company + cross + out-of-corpus, 22 Qs | 4.93 | 5.0 | 22/22 |
| Stage 1, 40 platoon-only Qs (2026-07-30) | 4.88 | 5.0 | 40/40 |

- **Ceiling effect:** answers score ~5/5 with or without the graph, so this
  judge cannot separate configurations. The agent makes several searches per
  question and compensates for weaker retrieval.
- All three sub-5 faithfulness scores are the same pattern: the agent adds the
  "actions on contact is a five-step procedure, not a drill" note, which comes
  from its system prompt rather than the retrieved chunks.
- Answers are long — median ~525 words (94–1,148).

### What we learned (and corrected)

1. **The metric was inflated.** Golden relevance originally matched page numbers
   only. Once the company manual entered the corpus, its p.44 counted as a hit
   for platoon questions. Fixed (document-aware matching); all baselines
   re-measured. Pre-fix golden numbers (e.g. recall 0.691 / hit@1 0.941 on 34
   questions) are superseded.
2. **The graph first hurt the company manual** (recall 0.686 → 0.604): with a
   flat outline it had no sections, so the heading route always pointed at the
   platoon manual. Building its tree from the printed Contents fixed this.
3. **Same-titled sections were merged** across chapters in the graph. An early
   result suggested entities help cross-echelon questions (0.614); it vanished
   once sections were keyed by their chapter — it was an artifact of the bug.
4. **The graph itself caused echelon confusion.** Error analysis of the dev
   questions the graph hurt showed it adding pages from the *other* manual
   (shared headings like ACTIONS ON CONTACT), matching unit words ("company
   team" → ROLE OF THE COMPANY TEAM) and re-adding pages already shown. Fixes:
   echelon scoping when a query names one echelon (English and Hebrew), unit
   words excluded from heading/entity matching, page de-duplication. Dev: 15
   better / 11 worse (p = 0.12) → 27 better / 3 worse (p = 0.0002).
5. **…and the heldout split showed that gain does not generalize** (above).
   Stage 2.5 replaced word matching with embedding matching over headings:
   significant on heldout, positive but not significant on the fresh test split.
6. Fixing the hierarchy also corrected breadcrumbs in the platoon manual (a
   subsection starting on the same page as a new section was filed under the
   wrong one). Text, chunk ids and vectors were unchanged.

### Earlier Stage-1 results (historical)

Contextual vs plain embeddings on the original 10-question golden set (k=5):
recall 0.564 → 0.631, MRR 0.853 → 0.900, hit@1 0.80 → 0.90. Measured on the
single-manual corpus, where page-only matching was still correct.

---

## Adding a manual

1. Put the PDF in `docs/` and add a row to `docs/manifest.json`:
   ```json
   { "file": "new-doc.pdf", "title": "Rifle Company", "branch": "infantry",
     "echelon": "company", "language": "en" }
   ```
2. `python -m preprocessing.ingest --contextual`, `build_drill_index --only new-doc.pdf`,
   `build_graph`.
3. `python -m pytest tests`, then add golden questions for it.

A flat PDF outline is handled by the printed-Contents fallback. Front/back
matter is filtered via `FRONT_MATTER_TITLES` in `config.py`.

---

## Roadmap

- **Stage 1 (done):** hierarchical agentic RAG with a measured baseline.
- **Stage 2 (done):** Graph RAG over Neo4j with a vector / hierarchy / full
  ablation. Significant on dev, not on heldout — see Evaluation.
- **Stage 2.5 (done):** semantic routing over the hierarchy (embedded
  section titles + openings). Heldout +0.048 (p = 0.007); fresh test +0.088,
  CI includes 0 — see Evaluation.
- **Stage 3 (next):** cross-echelon top-down retrieval — company tasks linked
  to the platoon tasks that execute them (`DECOMPOSES_INTO`, built on the
  `:Concept` bridge), measured on the cross-echelon set.
