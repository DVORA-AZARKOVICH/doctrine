"""Stage 3 — cross-echelon links (design/stage3_cross_echelon.md).

Adds to the graph:
    (:Document upper)-[:SUBORDINATE_ECHELON]->(:Document lower)
    (:Section|:Subsection)-[:DECOMPOSES_INTO {confidence, evidence_parent,
        evidence_child, method, upper_pages, lower_pages}]->(:Section|:Subsection)
for each adjacent echelon pair in config.ECHELON_ORDER that the manifest
covers (battalion -> company, company -> platoon).

Two steps, so the LLM only verifies and never invents structure:

1. --candidates (deterministic, no API). For every higher-echelon heading that
   holds chunks, rank the next-echelon-down headings by IDF-weighted Jaccard
   overlap of the :Concepts their chunks mention (concepts typed 'echelon'
   excluded), plus a title-match bonus. Keep the top CANDIDATES_K with a
   score > 0. Written to cache/echelon_links/candidates.json with the texts.
2. Verification -> cache/echelon_links/verified.json {item_id: DecompositionVerdict}.
   --verify-api runs Claude (structured output) for the items not yet in the
   file; the file can also be filled outside the API with the same prompt
   (VERIFY_SYSTEM) and schema (schemas.DecompositionVerdict).
3. --write: replaces all DECOMPOSES_INTO edges with the verified links that
   have executes=true and confidence >= DECOMPOSES_MIN_CONFIDENCE.

Run from the project root (Neo4j up; OPENAI not needed):
    venv/Scripts/python.exe -m preprocessing.build_echelon_links --candidates
    venv/Scripts/python.exe -m preprocessing.build_echelon_links --verify-api   # API cost
    venv/Scripts/python.exe -m preprocessing.build_echelon_links --write
"""
import argparse
import json
import math
import os
import re
import sys

import chromadb
from dotenv import load_dotenv

from config import (
    MANIFEST_PATH, CHROMA_DIR, COLLECTION_NAME, AGENT_MODEL, ECHELON_ORDER, ROOT,
)
from preprocessing.schemas import DecompositionVerdict
from server.graph_store import GraphStore

load_dotenv()

LINK_DIR = os.path.join(ROOT, "cache", "echelon_links")
CANDIDATES_PATH = os.path.join(LINK_DIR, "candidates.json")
VERIFIED_PATH = os.path.join(LINK_DIR, "verified.json")
CANDIDATES_K = 5
TITLE_BONUS = 0.15
DECOMPOSES_MIN_CONFIDENCE = 0.7
UPPER_TEXT_CHARS = 2500
LOWER_TEXT_CHARS = 1500

VERIFY_SYSTEM = (
    "You are a military doctrine analyst linking two echelons of US Army "
    "doctrine. You get ONE heading from a higher-echelon manual (its text) and "
    "up to five candidate headings from the manual of the next echelon down. "
    "For each candidate decide whether the lower echelon carries out (part of) "
    "the higher-echelon task described — i.e. the subordinate unit executes it "
    "as its part of the higher unit's operation (e.g. the battalion's movement "
    "to contact -> the company team's actions as advance guard). Sharing a "
    "topic or a term is NOT enough; the same procedure described at two "
    "echelons is a link only if the lower text describes the subordinate's own "
    "execution within the higher operation. Give a short verbatim quote from "
    "each side and a strict confidence. Do not invent links; executes=false is "
    "the default. Return one verdict per candidate."
)

_STOP = {"the", "and", "of", "in", "to", "a", "for", "on", "with", "section",
         "operations", "operation", "considerations", "planning"}


def load_manifest():
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)


def echelon_pairs(manifest):
    """Adjacent (upper_doc, lower_doc) pairs by ECHELON_ORDER."""
    by_ech = {}
    for d in manifest:
        by_ech.setdefault(d.get("echelon"), []).append(d)
    present = [e for e in ECHELON_ORDER if e in by_ech]
    pairs = []
    for up, low in zip(present, present[1:]):
        for u in by_ech[up]:
            for l in by_ech[low]:
                if u.get("branch") == l.get("branch"):
                    pairs.append((u, l))
    return pairs


def node_key(n):
    return {"level": n["level"], "source_file": n["source_file"],
            "chapter": n["chapter"], "section": n.get("section"), "title": n["title"]}


def key_id(k):
    return "|".join(str(k.get(f) or "") for f in ("source_file", "chapter", "section", "title"))


def title_tokens(t):
    return {w for w in re.findall(r"[a-z]+", (t or "").lower()) if w not in _STOP and len(w) > 2}


def title_bonus(a, b):
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    if ta <= tb or tb <= ta:
        return TITLE_BONUS
    return TITLE_BONUS if len(ta & tb) / len(ta | tb) >= 0.5 else 0.0


def node_text(collection, chunk_ids, limit):
    if not chunk_ids:
        return ""
    got = collection.get(ids=list(chunk_ids), include=["documents"])
    by_id = dict(zip(got["ids"], got["documents"]))
    text = "\n".join(by_id[c] for c in chunk_ids if c in by_id)
    return re.sub(r"\s+", " ", text)[:limit]


def build_candidates(graph, collection):
    items = []
    for upper_doc, lower_doc in echelon_pairs(load_manifest()):
        ups = graph.heading_concepts(upper_doc["file"])
        lows = graph.heading_concepts(lower_doc["file"])
        nodes = ups + lows
        df = {}
        for n in nodes:
            for k in set(n["concepts"]):
                df[k] = df.get(k, 0) + 1
        N = len(nodes)
        w = {k: math.log(N / d) for k, d in df.items()}
        n_with = 0
        for u in ups:
            cu = set(u["concepts"])
            scored = []
            for l in lows:
                cl = set(l["concepts"])
                union = sum(w[k] for k in cu | cl)
                jac = (sum(w[k] for k in cu & cl) / union) if union else 0.0
                # The title bonus needs SOME other agreement (shared concepts or a
                # shared chapter word): otherwise ORGANIZATION OF FORCES in Offense
                # would match ORGANIZATION OF FORCES in Defense on the title alone.
                same_area = bool(jac > 0 or title_tokens(u["chapter"]) & title_tokens(l["chapter"]))
                s = jac + (title_bonus(u["title"], l["title"]) if same_area else 0.0)
                if s > 0:
                    scored.append((s, jac, l))
            scored.sort(key=lambda x: -x[0])
            top = scored[:CANDIDATES_K]
            if not top:
                continue
            n_with += 1
            uk = node_key(u)
            items.append({
                "item_id": f"{upper_doc['echelon']}>{lower_doc['echelon']}::{key_id(uk)}",
                "upper": {**uk, "pages": [u["page_start"], u["page_end"]],
                          "echelon": upper_doc["echelon"], "document": upper_doc["title"],
                          "text": node_text(collection, u["chunk_ids"], UPPER_TEXT_CHARS)},
                "candidates": [{**node_key(l), "pages": [l["page_start"], l["page_end"]],
                                "score": round(s, 3), "concept_jaccard": round(j, 3),
                                "shared_concepts": sorted(set(u["concepts"]) & set(l["concepts"]))[:12],
                                "echelon": lower_doc["echelon"], "document": lower_doc["title"],
                                "text": node_text(collection, l["chunk_ids"], LOWER_TEXT_CHARS)}
                               for s, j, l in top],
            })
        print(f"{upper_doc['file']} -> {lower_doc['file']}: {len(ups)} upper headings, "
              f"{len(lows)} lower, {n_with} with candidates")
    os.makedirs(LINK_DIR, exist_ok=True)
    with open(CANDIDATES_PATH, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    print(f"{len(items)} items -> {CANDIDATES_PATH}")


def verify_user_message(item):
    u = item["upper"]
    parts = [f"HIGHER ECHELON ({u['echelon']}, {u['document']}): "
             f"{u['chapter']} > {u.get('section') or ''} > {u['title']} "
             f"(pages {u['pages'][0]}-{u['pages'][1]})\nTEXT:\n{u['text']}\n"]
    for i, c in enumerate(item["candidates"]):
        parts.append(f"CANDIDATE {i} ({c['echelon']}, {c['document']}): "
                     f"{c['chapter']} > {c.get('section') or ''} > {c['title']} "
                     f"(pages {c['pages'][0]}-{c['pages'][1]})\nTEXT:\n{c['text']}\n")
    return "\n".join(parts)


def load_verified():
    if os.path.exists(VERIFIED_PATH):
        with open(VERIFIED_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {}


def verify_api():
    import anthropic
    client = anthropic.Anthropic()
    items = json.load(open(CANDIDATES_PATH, encoding="utf-8"))
    verified = load_verified()
    todo = [it for it in items if it["item_id"] not in verified]
    print(f"{len(todo)} items to verify ({len(verified)} already done)")
    for i, it in enumerate(todo, 1):
        resp = client.messages.parse(
            model=AGENT_MODEL, max_tokens=4000,
            system=VERIFY_SYSTEM,
            messages=[{"role": "user", "content": verify_user_message(it)}],
            output_format=DecompositionVerdict,
        )
        verified[it["item_id"]] = resp.parsed_output.model_dump()
        with open(VERIFIED_PATH, "w", encoding="utf-8") as f:
            json.dump(verified, f, ensure_ascii=False, indent=1)
        print(f"  {i}/{len(todo)}")


def write_links(graph):
    items = {it["item_id"]: it for it in json.load(open(CANDIDATES_PATH, encoding="utf-8"))}
    verified = load_verified()
    method = "concept-overlap candidates + LLM verification"
    graph.delete_decomposes_into()
    for u, l in echelon_pairs(load_manifest()):
        graph.merge_subordinate_echelon(u["file"], l["file"])
    n = 0
    for item_id, v in verified.items():
        it = items.get(item_id)
        if it is None:
            continue
        verdict = DecompositionVerdict.model_validate(v)
        for cv in verdict.verdicts:
            if not (cv.executes and cv.confidence >= DECOMPOSES_MIN_CONFIDENCE):
                continue
            if not 0 <= cv.candidate < len(it["candidates"]):
                continue
            c = it["candidates"][cv.candidate]
            upper = {k: it["upper"][k] for k in ("level", "source_file", "chapter", "section", "title")}
            lower = {k: c[k] for k in ("level", "source_file", "chapter", "section", "title")}
            graph.merge_decomposes_into(upper, lower, {
                "confidence": cv.confidence, "evidence_parent": cv.evidence_parent,
                "evidence_child": cv.evidence_child, "method": method,
                "candidate_score": c["score"],
                "upper_pages": it["upper"]["pages"], "lower_pages": c["pages"],
            })
            n += 1
    print(f"wrote {n} DECOMPOSES_INTO edges (executes and confidence >= "
          f"{DECOMPOSES_MIN_CONFIDENCE}) from {len(verified)} verified items")


def main():
    parser = argparse.ArgumentParser()
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--candidates", action="store_true")
    g.add_argument("--verify-api", action="store_true")
    g.add_argument("--write", action="store_true")
    args = parser.parse_args()
    if args.verify_api:
        if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
            sys.exit("ERROR: ANTHROPIC_API_KEY is not set")
        verify_api()
        return
    graph = GraphStore()
    try:
        if args.candidates:
            collection = chromadb.PersistentClient(path=CHROMA_DIR).get_collection(COLLECTION_NAME)
            build_candidates(graph, collection)
        else:
            write_links(graph)
    finally:
        graph.close()


if __name__ == "__main__":
    main()
