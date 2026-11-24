"""Shared configuration for the doctrine RAG project.

Both the preprocessing (offline) and server (online) stages import paths and
model names from here, so nothing is duplicated and the two stages always agree
on where the corpus and vector store live. All data paths are resolved relative
to the project root, so commands work regardless of the current directory.
"""
import os

# Project root = the directory that contains this file.
ROOT = os.path.dirname(os.path.abspath(__file__))

# Shared data locations (at the project root, shared by both stages).
DOCS_DIR = os.path.join(ROOT, "docs")
MANIFEST_PATH = os.path.join(DOCS_DIR, "manifest.json")
# Structured battle-drill index built offline by build_drill_index.py, served by
# the list_battle_drills tool and linked into the graph by build_graph.py.
DRILLS_INDEX_PATH = os.path.join(DOCS_DIR, "drills_index.json")


def doc_path(file_name: str) -> str:
    """Absolute path of a manifest PDF. PDFs live in per-branch subfolders of
    docs/ (armored/, aviation/), but the manifest and every index key them by
    bare file name, so look the name up in docs/ and then each subfolder."""
    direct = os.path.join(DOCS_DIR, file_name)
    if os.path.exists(direct):
        return direct
    for entry in sorted(os.listdir(DOCS_DIR)):
        candidate = os.path.join(DOCS_DIR, entry, file_name)
        if os.path.exists(candidate):
            return candidate
    return direct
CHROMA_DIR = os.path.join(ROOT, "chroma_db")
# Contextual-retrieval checkpoint ({chunk_id: context} per manual), so an
# interrupted --contextual ingest resumes without re-paying for done chunks.
CONTEXT_CACHE_DIR = os.path.join(ROOT, "cache", "contexts")
# Entity-extraction checkpoint ({chapter_title: GraphExtraction} per manual).
ENTITY_CACHE_DIR = os.path.join(ROOT, "cache", "entities")

# Vector store.
COLLECTION_NAME = "doctrine"

# Graph store (Stage 2 — Neo4j, combined with Chroma, not merged). Chroma stays
# the vector engine; Neo4j holds the hierarchy/entity/relation graph. chunk_id
# is the stable join key between a Chroma vector and its :Chunk node. The URI/
# user/db live here; the password comes from .env (NEO4J_PASSWORD), git-ignored
# like the API keys. Engine: local Neo4j Desktop DBMS on the default bolt port.
# Single local instance -> use bolt:// (direct connection). neo4j:// adds cluster
# routing, which fails against a standalone Desktop DBMS ("Unable to retrieve
# routing information").
NEO4J_URI = "bolt://127.0.0.1:7687"
NEO4J_USER = "neo4j"
NEO4J_DATABASE = "neo4j"

# Models.
EMBED_MODEL = "text-embedding-3-large"
AGENT_MODEL = "claude-opus-4-8"

# Ingestion knobs.
EMBED_BATCH = 100      # OpenAI embeddings per request
CHUNK_MAX_TOKENS = 500
CHUNK_OVERLAP = 50

# Front/back-matter chapter titles to exclude from ingestion (not doctrine
# content — cover, TOC, glossary, index, etc.). Matched case-insensitively as a
# prefix of the chapter title. A page whose chapter title starts with any of
# these, OR that has no chapter context at all, is skipped. Real doctrine
# content lives under "Chapter N" and "Appendix X" headings, which are kept.
FRONT_MATTER_TITLES = [
    "cover",
    "contents",
    "preface",
    "glossary",
    "index",
    "references",
    "authentication",
    "pin",
]

# Echelon order, highest first. "Search from echelon X" means X and every
# echelon below it that the manifest covers (battalion > company > platoon).
ECHELON_ORDER = ["battalion", "company", "platoon", "tank"]
# Stage 3 (design/stage3_cross_echelon.md): add the chunks of the lower-echelon
# headings that the top vector hits DECOMPOSE_INTO, for cross-echelon queries
# only. Off by default until the golden ablation says otherwise.
DECOMPOSE_ROUTE = False
DECOMPOSE_SEEDS = 3          # top vector hits whose headings are followed down

# Graph extraction / expansion knobs (Stage 2).
# RELATES_TO edges (Claude-extracted concept links) are only written when the
# extractor's confidence meets this threshold — the guardrail that keeps
# concept-linking noise out of the clean Stage-1 baseline.
RELATES_TO_MIN_CONFIDENCE = 0.7
# search_doctrine graph-augmentation: how many extra chunks the graph may add on
# top of the vector hits, and how far each seed hit expands. Kept small so the
# graph broadens recall without swamping strong vector hits.
GRAPH_EXPAND_SIBLINGS = 3     # sibling chunks pulled per top vector hit's section
GRAPH_EXPAND_ENTITY = 3       # chunks pulled per query-matched entity
GRAPH_EXPAND_MAX_ADD = 6      # hard cap on graph-added chunks per query

# Heading route (Stage 2.5 — design/stage2_5_semantic_routing.md). "lexical" =
# Stage-2 title substring match; "replace" = embedding match of the query
# against Section/Subsection headings instead; "augment" = semantic matches
# first, then lexical. The heading index is a separate Chroma collection built
# by preprocessing/build_heading_index.py. TOP_M / MIN_SIM: dev-tuned (augment,
# m=1, tau=0.50; evaluations/code/tune_heading_route.py). The route stays
# lexical by default until the test split shows a gain.
HEADINGS_COLLECTION = "doctrine_headings"
HEADING_ROUTE = "lexical"
HEADING_TOP_M = 1
HEADING_MIN_SIM = 0.50

# Eval.
EVAL_RESULTS_DIR = os.path.join(ROOT, "evaluations", "results")
