"""Build a structured index of battle drills from the doctrine.

This is an offline extraction step (Stage 1.5). It uses Claude with structured
outputs (the BattleDrill schema in schemas.py) to pull an explicit, queryable
list of battle drills — name, trigger, immediate actions, and source citation —
out of the drill sections of each document. The result is saved to
docs/drills_index.json and served to the agent by the list_battle_drills tool,
so "what battle drills exist?" is answered from a clean structured index rather
than reconstructed from prose chunks.

Run from the project root (needs ANTHROPIC_API_KEY):
    python -m preprocessing.build_drill_index                       # all documents
    python -m preprocessing.build_drill_index --only atp3_90x1.pdf  # one document

Without --only it overwrites docs/drills_index.json; with --only it replaces just
that document's drills and keeps every other document's entries.
"""
import os
import sys
import json
import argparse

from dotenv import load_dotenv
import anthropic

from config import (
    doc_path, MANIFEST_PATH, AGENT_MODEL, DRILLS_INDEX_PATH,
    FRONT_MATTER_TITLES, CHUNK_MAX_TOKENS, CHUNK_OVERLAP,
)
from preprocessing.pdf_processor import PDFProcessor
from preprocessing.schemas import BattleDrillList

load_dotenv()

EXTRACT_SYSTEM = (
    "You are a military doctrine analyst. Extract EVERY battle drill explicitly "
    "described in the provided doctrine text. A battle drill is a rehearsed, "
    "immediate, collective action taken on contact (e.g. React to Contact, "
    "Change Formation, React to Indirect Fire, React to Air Attack). "
    "IMPORTANT: 'Actions on Contact' (the five-step analytical process) is NOT a "
    "battle drill — the doctrine explicitly contrasts the two; do not include it. "
    "The text often gives an explicit list ('Battle drills for <unit> are: "
    "...') — extract every item in that list. For each drill give its exact "
    "name, its trigger (the initiating event), and the mandatory immediate "
    "actions as stated. Do NOT invent drills or steps. If a drill is only named "
    "in the list without steps, include it with an empty immediate_actions list. "
    "Only include drills this document itself describes for its own echelon; a "
    "passing reference to a subordinate unit's drill is not a drill definition. "
    "Return an empty list if the document defines none."
)


def load_manifest():
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)


def drill_source_text(processor: PDFProcessor, doc_meta) -> str:
    """Collect only the chunks classified as battle_drill (plus their immediate
    neighbors' context), so the extractor sees the focused drill material rather
    than whole chapters where the drill list gets drowned out."""
    chunks = list(processor.chunk_document(
        doc_meta, max_tokens=CHUNK_MAX_TOKENS, overlap=CHUNK_OVERLAP,
        exclude_titles=FRONT_MATTER_TITLES,
    ))
    drill_chunks = [
        c["text"] for c in chunks
        if c["metadata"]["content_type"] == "battle_drill"
    ]
    return "\n\n---\n\n".join(drill_chunks)


def extract_drills(client, doc_meta, text):
    if not text.strip():
        return []
    resp = client.messages.parse(
        model=AGENT_MODEL,
        max_tokens=8000,
        thinking={"type": "adaptive"},
        output_config={"effort": "high"},
        system=EXTRACT_SYSTEM,
        messages=[{
            "role": "user",
            "content": (
                f"Document: {doc_meta['title']} ({doc_meta['file']}).\n\n"
                f"Extract all battle drills from this text:\n\n{text[:60000]}"
            ),
        }],
        output_format=BattleDrillList,
    )
    result = resp.parsed_output
    drills = []
    for d in result.drills:
        drills.append({
            "drill_name": d.drill_name,
            "trigger": d.trigger,
            "immediate_actions": d.immediate_actions,
            "source_file": doc_meta["file"],
            "document": doc_meta["title"],
            "branch": doc_meta.get("branch", ""),
            "echelon": doc_meta.get("echelon", ""),
        })
    return drills


def drills_from_file(path, doc_meta):
    """Load a pre-extracted BattleDrillList JSON (same schema and prompt as the
    API path, prepared outside the API) and shape it like extract_drills."""
    with open(path, encoding="utf-8") as f:
        result = BattleDrillList.model_validate(json.load(f))
    return [{
        "drill_name": d.drill_name, "trigger": d.trigger,
        "immediate_actions": d.immediate_actions,
        "source_file": doc_meta["file"], "document": doc_meta["title"],
        "branch": doc_meta.get("branch", ""), "echelon": doc_meta.get("echelon", ""),
    } for d in result.drills]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="re-extract a single document (by file name)")
    parser.add_argument("--from-file", help="with --only: load that document's "
                        "drills from a BattleDrillList JSON instead of calling Claude")
    parser.add_argument("--dump-source", help="with --only: write the drill source "
                        "text the extractor would see to this path, then exit")
    args = parser.parse_args()
    if (args.from_file or args.dump_source) and not args.only:
        sys.exit("ERROR: --from-file / --dump-source need --only")
    if not (args.from_file or args.dump_source) and             not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        sys.exit("ERROR: ANTHROPIC_API_KEY is not set in .env")

    client = None if (args.from_file or args.dump_source) else anthropic.Anthropic()
    manifest = load_manifest()

    all_drills = []
    if args.only:
        if args.only not in {d["file"] for d in manifest}:
            sys.exit(f"ERROR: {args.only} is not in the manifest")
        manifest = [d for d in manifest if d["file"] == args.only]
        if os.path.exists(DRILLS_INDEX_PATH):
            with open(DRILLS_INDEX_PATH, encoding="utf-8") as f:
                all_drills = [d for d in json.load(f)
                              if d.get("source_file") != args.only]
    for doc_meta in manifest:
        pdf_path = doc_path(doc_meta["file"])
        if not os.path.exists(pdf_path):
            print(f"! SKIP (missing): {doc_meta['file']}")
            continue
        print(f"Extracting drills from {doc_meta['file']} ...")
        processor = PDFProcessor(pdf_path)
        text = drill_source_text(processor, doc_meta)
        if args.dump_source:
            with open(args.dump_source, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"  wrote {len(text)} chars of drill source text to {args.dump_source}")
            return
        if args.from_file:
            drills = drills_from_file(args.from_file, doc_meta)
            print(f"  -> {len(drills)} drills loaded from {args.from_file}")
            all_drills.extend(drills)
            continue
        if not text.strip():
            print("  (no drill text found)")
            continue
        drills = extract_drills(client, doc_meta, text)
        print(f"  -> {len(drills)} drills extracted")
        all_drills.extend(drills)

    with open(DRILLS_INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(all_drills, f, ensure_ascii=False, indent=2)

    print("=" * 50)
    print(f"Saved {len(all_drills)} drills to {DRILLS_INDEX_PATH}")
    for d in all_drills:
        print(f"  - {d['drill_name']}  [{d['document']}]")


if __name__ == "__main__":
    main()
