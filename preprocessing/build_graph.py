"""Build the Neo4j knowledge graph for the doctrine corpus (Stage 2).

This is the offline graph-population step, the graph counterpart of ingest.py.
It reads the SAME chunks ingest.py produces (so vector and graph share chunk_id)
and populates Neo4j in four layers, cheapest first:

  1. Hierarchy + chunks  — deterministic, no Claude. MERGE the
     Document->Chapter->Section->Subsection->Chunk containment straight from the
     breadcrumbs PDFProcessor already computes. This alone fixes hierarchy-blind
     vector misses (g4: 'offensive tasks' -> Ch3 Section II pages 38-40).
  2. Cross-references    — deterministic, regex. Mine 'see Chapter N' /
     'Section III' / 'Appendix X' out of chunk text and link
     (:Chunk)-[:REFERENCES]->(:Chapter|:Section) when the target exists.
  3. Drills              — load docs/drills_index.json, MERGE :Drill, link
     :DEFINED_IN to the battle_drill chunks on the matching page.
  4. Entities/relations  — Claude structured outputs (GraphExtraction), one call
     per chapter with the chapter text as a cached prefix (the contextualize.py
     pattern). MERGE :Entity + :MENTIONS; write :RELATES_TO only when the
     extractor's confidence >= RELATES_TO_MIN_CONFIDENCE (the concept-linking
     guardrail).

Run from the project root (needs NEO4J_PASSWORD; step 4 needs ANTHROPIC_API_KEY):
    venv/Scripts/python.exe -m preprocessing.build_graph --rebuild
    venv/Scripts/python.exe -m preprocessing.build_graph --rebuild --no-entities

--rebuild wipes the graph first (otherwise MERGE makes it idempotent/additive).
--no-entities skips the Claude layer (steps 1-3 only) for a fast, free build and
for the ablation (hierarchy-only vs full) described in the plan.
"""
import os
import re
import sys
import json
import argparse
from collections import defaultdict

from dotenv import load_dotenv

from config import (
    doc_path, MANIFEST_PATH, DRILLS_INDEX_PATH, AGENT_MODEL,
    FRONT_MATTER_TITLES, CHUNK_MAX_TOKENS, CHUNK_OVERLAP,
    RELATES_TO_MIN_CONFIDENCE, ENTITY_CACHE_DIR,
)
from preprocessing.pdf_processor import PDFProcessor
from preprocessing.schemas import GraphExtraction
from server.graph_store import GraphStore

load_dotenv()

# --- cross-reference mining (deterministic) --------------------------------
# Matches "Chapter 4", "chapter 4", "Section III", "Appendix B" possibly after a
# referring verb. Roman numerals for sections (as the doctrine numbers them),
# arabic for chapters. Captured group 1 = kind, group 2 = the identifier.
_REF_RE = re.compile(
    r"\b(Chapter|Section|Appendix)\s+"
    r"([0-9]+|[IVXLC]+|[A-Z])\b",
    re.IGNORECASE,
)


def _resolve_reference(kind, ident, titles_by_kind):
    """Map a mined 'Chapter 4'/'Section III' to an actual node title, if one
    exists. Doctrine chapter titles look like 'Chapter 3: Offense' and section
    titles like 'SECTION V ...', so we match a node whose title starts with the
    referenced label. Returns (label, title) or None."""
    kind_l = kind.lower()
    if kind_l == "appendix":
        # Appendices are modeled as Chapters in the TOC (kept alongside chapters).
        prefix = f"appendix {ident}".lower()
        pool = titles_by_kind["Chapter"]
        target_label = "Chapter"
    elif kind_l == "chapter":
        prefix = f"chapter {ident}".lower()
        pool = titles_by_kind["Chapter"]
        target_label = "Chapter"
    else:  # section
        prefix = f"section {ident}".lower()
        pool = titles_by_kind["Section"]
        target_label = "Section"
    for title in pool:
        if title.lower().startswith(prefix):
            return target_label, title
    return None


# --- entity/relation extraction (Claude) -----------------------------------

EXTRACT_SYSTEM = (
    "You are a military doctrine analyst building a concept graph. From ONE "
    "chapter of doctrine, extract the doctrinal ENTITIES it names (operations, "
    "tactical tasks, formations, weapon systems, echelons, terrain types) and the "
    "RELATIONS the text asserts between them. Rules: (1) Use canonical, "
    "lowercased entity names so the same concept has one node ('offensive task', "
    "'wedge formation', 'movement to contact'). (2) Only assert a relation the "
    "chapter text actually supports; give a short verbatim 'evidence' quote and a "
    "strict 'confidence'. (3) Do NOT invent entities or relations not in the "
    "text. (4) Prefer a smaller set of high-signal entities over exhaustively "
    "tagging every noun."
)


def extract_graph(client, doc_meta, chapter_title, chapter_text):
    """One Claude call per chapter, chapter text as a cached prefix (the
    contextualize.py pattern) but with a structured GraphExtraction output."""
    if not chapter_text.strip():
        return GraphExtraction(entities=[], relations=[])
    resp = client.messages.parse(
        model=AGENT_MODEL,
        max_tokens=8000,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        system=EXTRACT_SYSTEM,
        messages=[{
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": (
                        f"Document: {doc_meta['title']} ({doc_meta['file']}).\n"
                        f"CHAPTER: {chapter_title}\n\n"
                        f"CHAPTER TEXT:\n{chapter_text[:60000]}"
                    ),
                    "cache_control": {"type": "ephemeral"},
                },
                {
                    "type": "text",
                    "text": "Extract the entities and relations for this chapter.",
                },
            ],
        }],
        output_format=GraphExtraction,
    )
    return resp.parsed_output


# --- build ------------------------------------------------------------------

def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def build_document(graph, client, doc_meta, with_entities):
    pdf_path = doc_path(doc_meta["file"])
    if not os.path.exists(pdf_path):
        print(f"  ! SKIP (missing): {doc_meta['file']}")
        return

    processor = PDFProcessor(pdf_path)
    chunks = list(processor.chunk_document(
        doc_meta, max_tokens=CHUNK_MAX_TOKENS, overlap=CHUNK_OVERLAP,
        exclude_titles=FRONT_MATTER_TITLES,
    ))
    print(f"  {len(chunks)} chunks")

    # -- layer 1: hierarchy + chunks --------------------------------------
    # carry a short text preview onto the node for /graph and debugging.
    chunks_by_page = defaultdict(list)          # page -> [chunk_id]
    drill_chunks_by_page = defaultdict(list)    # page -> [chunk_id] (battle_drill)
    entity_chunk_ids = []                        # (chunk_id, text) for entity linking
    titles_by_kind = {"Chapter": set(), "Section": set(), "Subsection": set()}

    for c in chunks:
        meta = dict(c["metadata"])
        meta["text_preview"] = c["text"][:240]
        graph.merge_hierarchy_chunk(meta)
        cid, page = meta["chunk_id"], meta["page_number"]
        chunks_by_page[page].append(cid)
        entity_chunk_ids.append((cid, c["text"]))
        if meta.get("chapter"):
            titles_by_kind["Chapter"].add(meta["chapter"])
        if meta.get("section"):
            titles_by_kind["Section"].add(meta["section"])
        if meta.get("subsection"):
            titles_by_kind["Subsection"].add(meta["subsection"])
        if meta.get("content_type") == "battle_drill":
            drill_chunks_by_page[page].append(cid)
    print("  [1/4] hierarchy + chunks merged")

    # -- layer 2: cross-references (deterministic regex) -------------------
    ref_count = 0
    for cid, text in entity_chunk_ids:
        for kind, ident in _REF_RE.findall(text):
            resolved = _resolve_reference(kind, ident, titles_by_kind)
            if resolved:
                label, title = resolved
                graph.merge_reference(doc_meta["file"], cid, label, title)
                ref_count += 1
    print(f"  [2/4] {ref_count} cross-references linked")

    # -- layer 3: drills ---------------------------------------------------
    drills = [d for d in load_json(DRILLS_INDEX_PATH, [])
              if d.get("source_file") == doc_meta["file"]]
    text_by_cid = dict(entity_chunk_ids)
    all_drill_cids = [cid for cid_list in drill_chunks_by_page.values()
                      for cid in cid_list]
    for d in drills:
        # Link a drill to the battle_drill chunks whose text names it; only if
        # none does, fall back to all battle_drill chunks (drills_index has no
        # page). Otherwise a doc with one drill (company: React to Air Attack)
        # would point it at unrelated rehearsal/formation chunks.
        name = d["drill_name"].lower()
        cids = [cid for cid in all_drill_cids
                if name in text_by_cid.get(cid, "").lower()] or all_drill_cids
        graph.merge_drill(d, cids)
    print(f"  [3/4] {len(drills)} drills linked")

    # -- layer 4: entities/relations (Claude) ------------------------------
    if not with_entities:
        print("  [4/4] entities/relations SKIPPED (--no-entities)")
        return

    # page -> chunk_ids, to attach entity mentions to the chunks on that page.
    chapter_texts = {c["title"]: c["text"] for c in processor.get_chapters()}
    # which chapters actually have kept chunks (skip front matter chapters).
    kept_chapters = titles_by_kind["Chapter"]
    # Per-document checkpoint {chapter_title: GraphExtraction}: a chapter
    # already in it is not sent to Claude again (resume after a credit stop, or
    # extractions prepared outside the API — see HANDOFF).
    cache_path = os.path.join(ENTITY_CACHE_DIR, doc_meta["file"] + ".json")
    cache = load_json(cache_path, {})
    n_ent = n_rel = 0
    for chapter_title in sorted(kept_chapters):
        chapter_text = chapter_texts.get(chapter_title, "")
        if not chapter_text.strip():
            continue
        if chapter_title in cache:
            result = GraphExtraction.model_validate(cache[chapter_title])
        else:
            if client is None:
                import anthropic
                client = anthropic.Anthropic()
            result = extract_graph(client, doc_meta, chapter_title, chapter_text)
            cache[chapter_title] = result.model_dump()
            os.makedirs(ENTITY_CACHE_DIR, exist_ok=True)
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(cache, f, ensure_ascii=False, indent=1)
        # (chunk_id, lowercased text) for this chapter's chunks — MENTIONS are
        # attached at CHUNK granularity: an entity links only to the chunks whose
        # text actually contains its name/alias, not to the whole chapter. Chapter-
        # level linking (the earlier bug) made MENTIONS pure noise and useless for
        # routing (every entity pointed at all of Ch1 overview, not its real pages).
        chapter_chunks = [
            (c["metadata"]["chunk_id"], c["text"].lower())
            for c in chunks
            if c["metadata"].get("chapter") == chapter_title
        ]
        chapter_cids = [cid for cid, _ in chapter_chunks]
        for e in result.entities:
            name = e.name.strip().lower()
            surfaces = [name] + [a.strip().lower() for a in e.aliases if a.strip()]
            # chunks whose text contains the entity name or an alias.
            hit_cids = [
                cid for cid, txt in chapter_chunks
                if any(s and s in txt for s in surfaces)
            ]
            # Fall back to the chapter's first chunk only if the surface never
            # appears verbatim (rare — keeps the :Entity node reachable).
            link_cids = hit_cids or chapter_cids[:1]
            graph.merge_entity_mentions(
                doc_meta["file"], doc_meta.get("echelon", ""), name, e.entity_type,
                [a.strip() for a in e.aliases], link_cids,
            )
            n_ent += 1
        for r in result.relations:
            if r.confidence >= RELATES_TO_MIN_CONFIDENCE:
                graph.merge_relation(
                    doc_meta["file"],
                    r.source_entity.strip().lower(),
                    r.target_entity.strip().lower(),
                    r.relation, r.confidence, r.evidence,
                    chapter_cids[0] if chapter_cids else "",
                )
                n_rel += 1
        print(f"    {chapter_title}: +{len(result.entities)} entities, "
              f"{sum(1 for r in result.relations if r.confidence >= RELATES_TO_MIN_CONFIDENCE)}"
              f"/{len(result.relations)} relations kept")
    print(f"  [4/4] {n_ent} entity-merges, {n_rel} relations "
          f"(>= conf {RELATES_TO_MIN_CONFIDENCE})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rebuild", action="store_true",
                        help="wipe the graph before building")
    parser.add_argument("--no-entities", action="store_true",
                        help="skip the Claude entity/relation layer (ablation)")
    parser.add_argument("--only", help="build a single manifest document (by file "
                        "name); MERGE keeps the other documents' nodes as they are")
    args = parser.parse_args()

    if not os.environ.get("NEO4J_PASSWORD", "").strip():
        sys.exit("ERROR: NEO4J_PASSWORD is not set in .env")
    with_entities = not args.no_entities
    # The Claude client is created lazily, only for a chapter that is not in the
    # entity checkpoint (cache/entities/<file>.json); a fully cached document
    # builds with no API key and no API calls.
    client = None

    with open(MANIFEST_PATH, encoding="utf-8") as f:
        manifest = json.load(f)

    graph = GraphStore()
    try:
        graph.ensure_constraints()
        if args.rebuild:
            print("Wiping graph (--rebuild) ...")
            graph.wipe()
            graph.ensure_constraints()
        if args.only:
            manifest = [d for d in manifest if d["file"] == args.only]
            if not manifest:
                sys.exit(f"ERROR: {args.only} is not in the manifest")
        for doc_meta in manifest:
            print(f"\nBuilding graph for {doc_meta['file']} ...")
            build_document(graph, client, doc_meta, with_entities)

        nodes, rels = graph.counts()
        print("\n" + "=" * 50)
        print("Graph build complete.")
        print("  Nodes:", ", ".join(f"{k}={v}" for k, v in nodes.items()) or "(none)")
        print("  Edges:", ", ".join(f"{k}={v}" for k, v in rels.items()) or "(none)")
    finally:
        graph.close()


if __name__ == "__main__":
    main()
