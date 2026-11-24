# Stage 3 — Cross-echelon top-down retrieval (design)

Status: proposal · 2026-11-06

## Goal

Answer questions that span echelons by following doctrine's own structure: a
company-team task → the platoon tasks that execute it. Today the two manuals
are linked only by shared concept names (`:Concept`); nothing says *which
platoon section carries out which company section*.

**Hypothesis.** Explicit company→platoon links improve cross-echelon retrieval
(both manuals in the top-k, correct attribution in the answer) without hurting
single-echelon questions.

## Starting point (measured)

- Cross-echelon golden set: recall@5 vector 0.464 → hierarchy 0.581; Claude
  entities add nothing on top. n=6 — too small to prove anything.
- 134 of 415 concepts already appear in both manuals — the raw material for
  candidate links.
- Manifest gives each manual an `echelon` (company, platoon).

## Graph additions

```
(:Document {echelon:'company'})-[:SUBORDINATE_ECHELON]->(:Document {echelon:'platoon'})
(:Section|:Subsection)-[:DECOMPOSES_INTO {confidence, evidence_parent,
                                           evidence_child, method}]->(:Section|:Subsection)
```

1. **SUBORDINATE_ECHELON** — deterministic from the manifest echelon order
   (company > platoon > tank). No API.
2. **DECOMPOSES_INTO** — two steps, so the LLM only verifies, never invents:
   - *Candidates (deterministic, no API):* for each company subsection, rank
     platoon subsections by overlap of the `:Concept`s their chunks mention
     (Jaccard), plus a title-match bonus (ACTIONS ON CONTACT ↔ FIVE STEPS OF
     ACTIONS ON CONTACT). Keep the top 5.
   - *Verification (Claude, structured output):* one call per company
     subsection with its text and the 5 candidates' text; returns which
     candidates the platoon executes as part of it, with a verbatim quote from
     each side and a confidence. Keep ≥ 0.7, same gate as RELATES_TO.
   - Cost bound: ~137 company subsections → ~137 calls. A cheaper model for
     verification is an option; measure agreement with Opus on a 20-link
     sample first.

## Retrieval

- `search_doctrine`: when vector hits land in a company section with
  DECOMPOSES_INTO links and the query is cross-echelon (both echelons named, or
  "compare / how does X carry out"), add the linked platoon chunks. Same
  guardrail as today: never demote a strong vector hit; bounded number of adds.
- New tool `trace_echelon(topic)` → the company section plus its linked platoon
  sections, with pages and the evidence quotes. The agent prompt already asks
  for a per-echelon answer structure; it would call this first for
  cross-echelon questions.

## Evaluation

- **Expand the cross set from 6 to ~20 questions**, gold pages in both manuals,
  tagged from the corpus as before (6 is too small for any claim).
- **New metric — both-manual coverage@k:** the share of cross questions whose
  top-k contains at least one gold page *from each* manual. Recall alone can be
  satisfied by one manual.
- **Ablation:** hierarchy vs hierarchy + DECOMPOSES_INTO on all 3 sets.
- **Judge:** add an "echelon attribution" check for cross questions — no
  company text presented as platoon doctrine or vice versa.
- **Link quality:** hand-check 20 random DECOMPOSES_INTO links (precision) —
  the graph must not invent structure.

## Success criteria

- Cross set: both-manual coverage and recall above the hierarchy baseline.
- Platoon and company sets: no drop in recall/MRR (guardrail).
- Judge: echelon attribution correct on all cross questions; faithfulness not
  below the Stage-2 run.

## Risks

- **Wrong links** — mitigated by candidate generation from shared concepts,
  quote-backed verification, the 0.7 gate and the hand-checked sample.
- **Echelon cue detection** — a missed cue just means no expansion (Stage-2
  behaviour), never a wrong answer.
- **Small eval set** — the expansion to ~20 questions is part of the stage,
  not optional.

## Steps

1. Expand the cross-echelon golden set + add both-manual coverage@k (no API).
2. SUBORDINATE_ECHELON + candidate generation; inspect the candidates (no API).
3. Verification run → DECOMPOSES_INTO; hand-check 20 links.
4. Retrieval routing + `trace_echelon`; graph-integrity tests for the new edges.
5. Golden ablation, then judge on the cross + company sets.

## Result (2026-11-24)

Built and evaluated; see HANDOFF.md "Stage 3 result". 23 verified
DECOMPOSES_INTO edges (hand-checked precision ~0.91-0.96); the retrieval
route is a null result (decompose − hierarchy +0.002, p=0.63, n=221) because
the links reach the top-3 vector hits of only 4/22 cross questions. Success
criteria not met. `trace_echelon` ships as an explainability tool;
`DECOMPOSE_ROUTE` stays False.
