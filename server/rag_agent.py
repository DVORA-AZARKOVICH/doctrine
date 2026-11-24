"""The agentic RAG core: a Claude Opus 4.8 agent over the doctrine store.

Two layers:
  1. DoctrineRetriever  -- pure retrieval over ChromaDB + the PDF TOC. No LLM.
     Usable directly (eval.py tests it in isolation).
  2. DoctrineAgent      -- wraps Claude with four tools that call the retriever.
     Claude *decides* when to search semantically, when to browse the TOC tree,
     when to pull a whole section, and when to say "not in the corpus".

The agent uses the beta tool_runner to drive the tool-call loop automatically.
"""
import os
import json
from typing import Optional, List, Dict, Iterator, Union

from dotenv import load_dotenv
from openai import OpenAI
import chromadb
import anthropic
from anthropic import beta_tool

from config import (
    doc_path, MANIFEST_PATH, DRILLS_INDEX_PATH, CHROMA_DIR, COLLECTION_NAME,
    EMBED_MODEL, AGENT_MODEL,
    RELATES_TO_MIN_CONFIDENCE, GRAPH_EXPAND_MAX_ADD,
    HEADINGS_COLLECTION, HEADING_ROUTE, HEADING_TOP_M, HEADING_MIN_SIM,
    ECHELON_ORDER, DECOMPOSE_ROUTE, DECOMPOSE_SEEDS,
)
from preprocessing.pdf_processor import PDFProcessor

load_dotenv()

SYSTEM_PROMPT = """You are an expert assistant for military doctrine. You answer \
questions strictly from a corpus of doctrine documents, using the provided tools.

Rules:
- Answer ONLY from the corpus. Never invent doctrine, steps, or figures. If the \
information is not in the corpus, say so plainly.
- Always cite your sources with the full hierarchy: document title > chapter > \
section > page. The tools return a "breadcrumb" and "page_number" for every result \
— use them verbatim in citations.
- The same operation (e.g. "actions on contact") can appear in several documents or \
under different chapters. Use the breadcrumb to tell these apart and be explicit \
about which context you are drawing from.
- The corpus has two branches: "armor" (tank platoon, company team, combined \
arms battalion — one echelon per manual) and "aviation" (FM 3-04 Army \
Aviation, branch-wide; FM 3-04.111 aviation brigades; FM 3-04.126 attack \
reconnaissance and FM 3-04.113 utility/cargo helicopters, the last two each \
covering battalion, company and platoon in one manual). When a question is \
scoped to a branch (helicopters / aviation / air -> "aviation"; tanks / armor \
-> "armor") or an echelon (platoon, company, battalion), pass those filters to \
search_doctrine.
- CROSS-ECHELON questions (comparing the same operation, role or drill at two \
echelons, e.g. company team vs tank platoon): search EACH echelon separately \
(source or echelon filter) so both documents are actually retrieved, then answer \
in this structure — (1) a section per echelon, each citing only its own \
document; (2) "Common to both" — what the doctrine states identically; \
(3) "Key differences" — who executes, who reports to whom, scale, and \
echelon-specific steps. Never attribute one echelon's text to the other; if \
the corpus covers only one echelon for that topic, say so explicitly.
- TOP-DOWN (HIERARCHICAL) questions: when the user names a starting echelon and wants it AND the echelons under it ("from the battalion down", "what does each level do", or a message prefixed [Search scope: from <echelon> down]), call search_echelon_hierarchy with that top_echelon. The corpus echelons, highest first, are battalion > company > platoon; pass branch="armor" or "aviation" when the question names one. An aviation manual covers several echelons at once, so for aviation say which levels its text addresses instead of assuming one manual per level. Answer top-down: one section per echelon, highest first, each citing only its own document; then "How the levels connect" — call trace_echelon for verified links; state a link between levels (the company executes X as part of the battalion's Y) ONLY where the retrieved text itself says so, and say plainly when the doctrine does not spell out the link. If an echelon returned nothing relevant, say that echelon's manual does not cover the topic.
- IMPORTANT — battle drills vs. tactical procedures: the doctrine distinguishes \
BATTLE DRILLS (rehearsed, immediate, reflexive reactions on contact — e.g. \
"React to Contact", "Change Formation") from TACTICAL PROCEDURES (deliberate, \
analyzed decisions — e.g. the five-step "Actions on Contact", "Troop-Leading \
Procedures"). These are NOT the same; do not conflate them. When the user asks \
about drills specifically, use list_battle_drills for the exact indexed list, \
or pass content_type="battle_drill" to search_doctrine. For deliberate \
procedures pass content_type="tactical_procedure".
- Use browse_hierarchy to understand what a document/chapter contains before \
answering broad "what's covered in X" questions.
- Use get_section to pull a full branch of the tree when the question needs the \
complete procedure, not just top matches.
- Use query_graph for STRUCTURAL / relational questions the knowledge graph \
answers directly: what concepts a section defines, what a chapter cross-\
references, or how two doctrinal concepts relate ("what connects X to Y", \
"what is X a type of"). For ordinary "explain / what is" questions prefer \
search_doctrine; reach for query_graph when the question is about links between \
things rather than the content of one passage.
- Reply in the SAME LANGUAGE the user asked in (Hebrew or English)."""


class DoctrineRetriever:
    """Pure retrieval over ChromaDB and the document TOC trees. No LLM calls."""

    def __init__(self):
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set in .env")
        self.openai = OpenAI(api_key=api_key)
        self.chroma = chromadb.PersistentClient(path=CHROMA_DIR)
        self.collection = self.chroma.get_collection(COLLECTION_NAME)
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            self.manifest = json.load(f)
        # Structured battle-drill index (built offline by build_drill_index.py).
        if os.path.exists(DRILLS_INDEX_PATH):
            with open(DRILLS_INDEX_PATH, encoding="utf-8") as f:
                self.drills_index = json.load(f)
        else:
            self.drills_index = []
        self._processors: Dict[str, PDFProcessor] = {}

        # Stage 2 — Neo4j graph store, combined with Chroma. Fail SOFT: if the
        # graph is unreachable (Neo4j down, no password), degrade to pure Stage-1
        # vector search rather than crashing the whole retriever.
        self.graph = None
        try:
            from server.graph_store import GraphStore
            self.graph = GraphStore()
        except Exception as e:  # noqa: BLE001 — any graph failure -> degrade
            print(f"[graph] Neo4j unavailable, using vector-only search: {e}")

        # Stage 2.5 — heading route mode and the heading index it needs. A
        # missing index falls back to the lexical route rather than failing.
        self.heading_route = HEADING_ROUTE
        self.heading_top_m = HEADING_TOP_M
        self.heading_min_sim = HEADING_MIN_SIM
        # Stage 3 — DECOMPOSES_INTO expansion for cross-echelon queries.
        self.decompose_route = DECOMPOSE_ROUTE
        self.headings = None
        try:
            self.headings = self.chroma.get_collection(HEADINGS_COLLECTION)
        except Exception:  # noqa: BLE001 — index not built yet
            if self.heading_route != "lexical":
                print("[graph] heading index missing, using the lexical heading route "
                      "(run preprocessing.build_heading_index)")
                self.heading_route = "lexical"

    # -- helpers -------------------------------------------------------------

    def _processor(self, source_file: str) -> PDFProcessor:
        if source_file not in self._processors:
            self._processors[source_file] = PDFProcessor(doc_path(source_file))
        return self._processors[source_file]

    def _embed(self, text: str) -> list:
        resp = self.openai.embeddings.create(model=EMBED_MODEL, input=[text])
        return resp.data[0].embedding

    @staticmethod
    def _build_where(filters: Dict[str, Optional[str]]) -> Optional[dict]:
        # A list value (several echelons: "this one and below") becomes $in.
        clauses = [{k: ({"$in": list(v)} if isinstance(v, (list, tuple, set)) else v)}
                   for k, v in filters.items() if v]
        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    # -- retrieval operations (also exposed as agent tools) ------------------

    @staticmethod
    def _hit_from_meta(doc: str, meta: dict, score) -> Dict:
        """Build the standard hit dict — the retrieval contract every code path
        (tools, eval, judge) depends on. Used for both vector and graph hits."""
        return {
            "text": doc,
            "breadcrumb": meta.get("breadcrumb", ""),
            "document": meta.get("title", ""),
            "source_file": meta.get("source_file", ""),
            "page_number": meta.get("page_number"),
            "branch": meta.get("branch", ""),
            "echelon": meta.get("echelon", ""),
            "content_type": meta.get("content_type", "general"),
            "score": score,
        }

    def _vector_search(self, query, where, n_results, embedding=None):
        """Raw Chroma semantic search -> list of hit dicts (with chunk_id)."""
        if embedding is None:
            embedding = self._embed(query)
        res = self.collection.query(
            query_embeddings=[embedding],
            n_results=n_results,
            where=where,
        )
        hits = []
        docs = res["documents"][0] if res["documents"] else []
        metas = res["metadatas"][0] if res["metadatas"] else []
        dists = res["distances"][0] if res.get("distances") else [None] * len(docs)
        for doc, meta, dist in zip(docs, metas, dists):
            hit = self._hit_from_meta(
                doc, meta, round(1 - dist, 3) if dist is not None else None
            )
            hit["chunk_id"] = meta.get("chunk_id", "")
            hits.append(hit)
        return hits

    def _fetch_chunks_by_id(self, chunk_ids: List[str]) -> List[Dict]:
        """Pull chunks from Chroma by id so graph-added hits carry the FULL hit
        dict (text/breadcrumb/page/...), keeping the retrieval contract intact.
        These hits get score=None (they came from the graph, not a vector match)."""
        if not chunk_ids:
            return []
        res = self.collection.get(ids=chunk_ids, include=["documents", "metadatas"])
        # Chroma.get() returns rows in ITS OWN order, not the requested id order,
        # so index by chunk_id and re-emit in the caller's priority order — the
        # graph ranked these (heading route first), and that ranking must survive.
        by_id = {}
        for doc, meta in zip(res.get("documents", []), res.get("metadatas", [])):
            cid = meta.get("chunk_id", "")
            hit = self._hit_from_meta(doc, meta, None)
            hit["chunk_id"] = cid
            hit["graph_added"] = True
            by_id[cid] = hit
        return [by_id[cid] for cid in chunk_ids if cid in by_id]

    @staticmethod
    def _query_terms(query: str) -> List[str]:
        """Salient content words from the query for entity matching (drop stop
        words / short tokens). Unit / echelon words are stop words too: they
        name WHO, not WHAT, and as heading terms they pull unrelated sections
        ('company team' -> ROLE OF THE COMPANY TEAM IN CAB). Echelon intent is
        handled separately by _query_echelons."""
        stop = {"what", "which", "does", "can", "the", "are", "and", "for",
                "with", "how", "list", "conduct", "tank", "tanks", "platoon",
                "platoons", "company", "companies", "team", "teams"}
        import re
        toks = re.findall(r"[a-zA-Z]+", query.lower())
        return [t for t in toks if len(t) >= 4 and t not in stop]

    # Echelon words in a query (English + Hebrew) -> manifest echelon.
    _ECHELON_WORDS = {
        "battalion": ("battalion", "battalions", "גדוד", "גדודי", "גדודים"),
        "company": ("company", "companies", "פלוגה", "פלוגתי", "פלוגות"),
        "platoon": ("platoon", "platoons", "מחלקה", "מחלקת", "מחלקות"),
    }

    def _query_echelons(self, query: str) -> set:
        q = query.lower()
        return {ech for ech, words in self._ECHELON_WORDS.items()
                if any(w in q for w in words)}

    # Words that make a query cross-echelon even when it names one echelon.
    _CROSS_CUES = ("compare", "comparison", "differ", "difference", "versus", " vs",
                   "both", "each echelon", "each level", "carry out", "carries out",
                   "השווה", "השוואה", "הבדל", "שונה", "לעומת", "כל דרג")

    def _is_cross_echelon(self, query: str) -> bool:
        """Two or more echelons named, or one named with a comparison cue."""
        q = query.lower()
        n = len(self._query_echelons(query))
        return n >= 2 or (n >= 1 and any(c in q for c in self._CROSS_CUES))

    def trace_echelon(self, topic: str, top_echelon: Optional[str] = None,
                      n_seed: int = 3) -> Dict:
        """Top-down trace of one topic through the DECOMPOSES_INTO links: the
        best-matching heading(s) in the top echelon's manual, then the lower-
        echelon headings that carry it out (up to two hops), with evidence."""
        top = (top_echelon or "").strip().lower() or next(
            (e for e in ECHELON_ORDER if e in {d.get("echelon") for d in self.manifest}), "")
        seeds = self.search_doctrine(topic, echelon=top, n_results=n_seed)
        if self.graph is None:
            return {"top_echelon": top, "start": seeds, "links": [],
                    "note": "knowledge graph unavailable"}
        ids = self._chunk_ids_for(seeds)
        links = self.graph.decomposition_tree(ids, max_depth=2) if ids else []
        titles = {d["file"]: f"{d['title']} ({d.get('echelon')})" for d in self.manifest}
        for l in links:
            l["upper_document"] = titles.get(l["upper_file"], l["upper_file"])
            l["lower_document"] = titles.get(l["lower_file"], l["lower_file"])
        return {"top_echelon": top,
                "start": [{k: h.get(k) for k in ("document", "breadcrumb", "page_number")}
                          for h in seeds],
                "links": links}

    def _chunk_ids_for(self, hits: List[Dict]) -> List[str]:
        """chunk ids of returned hits (search_doctrine strips them), looked up
        by (source_file, page, text)."""
        ids = []
        for h in hits:
            got = self.collection.get(
                where={"$and": [{"source_file": h["source_file"]},
                                {"page_number": h["page_number"]}]},
                include=["documents"])
            for cid, doc in zip(got["ids"], got["documents"]):
                if doc == h["text"]:
                    ids.append(cid)
        return ids

    def _files_for(self, branch=None, echelon=None, source=None) -> Optional[set]:
        """Manifest files that a branch / echelon / source filter selects; None
        when no such filter is given. ``echelon`` and ``source`` may be lists. A
        manual matches an echelon by its own ``echelon`` or by any entry in its
        ``echelons_covered`` (the aviation manuals cover battalion, company and
        platoon in one book). For the armor manuals (one echelon each) this is
        exactly the old per-chunk echelon filter."""
        if not (branch or echelon or source):
            return None

        def as_set(v):
            return set(v) if isinstance(v, (list, tuple, set)) else ({v} if v else None)

        echs, srcs = as_set(echelon), as_set(source)
        branch = (branch or "").strip().lower()
        return {d["file"] for d in self.manifest
                if (not branch or d.get("branch", "").lower() == branch)
                and (not echs or echs & ({d.get("echelon")} | set(d.get("echelons_covered", []))))
                and (not srcs or d["file"] in srcs)}

    def echelons_from(self, top: str, branch: Optional[str] = None) -> List[str]:
        """``top`` and every echelon below it that the corpus covers, highest
        first, following config.ECHELON_ORDER (battalion > company > platoon).
        'company' -> ['company', 'platoon']; 'battalion' -> all three. Only a
        manual's own (primary) echelon counts here; ``branch`` limits it to the
        manuals of one branch."""
        top = (top or "").strip().lower()
        present = {d.get("echelon") for d in self.manifest
                   if not branch or d.get("branch") == branch}
        if top not in ECHELON_ORDER:
            return [top] if top in present else []
        return [e for e in ECHELON_ORDER[ECHELON_ORDER.index(top):] if e in present]

    def search_echelon_hierarchy(self, query: str, top_echelon: str,
                                 n_per_echelon: int = 4,
                                 content_type: Optional[str] = None,
                                 branch: Optional[str] = None) -> List[Dict]:
        """Top-down search: the same query run separately at ``top_echelon`` and
        at every echelon below it, so each level's own manual is retrieved (a
        single unfiltered search lets one manual crowd out the others). Each
        group searches the manuals whose PRIMARY echelon is that level, so a
        multi-echelon manual is searched once, at its highest level. Returns
        one group per echelon, highest first:
            [{"echelon", "documents", "hits": [...]}, ...]"""
        branch = (branch or "").strip().lower() or None
        groups = []
        for ech in self.echelons_from(top_echelon, branch):
            docs = [d for d in self.manifest if d.get("echelon") == ech
                    and (not branch or d.get("branch") == branch)]
            groups.append({
                "echelon": ech,
                "documents": [d["title"] for d in docs],
                "hits": self.search_doctrine(query, source=[d["file"] for d in docs],
                                             content_type=content_type,
                                             n_results=n_per_echelon),
            })
        return groups

    def _match_headings(self, embedding, allowed_files=None) -> List[Dict]:
        """Semantic heading route (Stage 2.5): the top-m Section/Subsection
        headings whose embedded path + opening sentence is close to the query
        (cosine >= heading_min_sim), best first. ``allowed_files`` restricts the
        match to one echelon's manual so the m slots aren't spent on the other."""
        where = None
        if allowed_files:
            where = {"source_file": {"$in": sorted(allowed_files)}}
        res = self.headings.query(query_embeddings=[embedding],
                                  n_results=self.heading_top_m, where=where)
        metas = res["metadatas"][0] if res["metadatas"] else []
        dists = res["distances"][0] if res.get("distances") else []
        return [m for m, d in zip(metas, dists) if 1 - d >= self.heading_min_sim]

    def search_doctrine(
        self,
        query: str,
        branch: Optional[str] = None,
        echelon: Optional[Union[str, List[str]]] = None,
        chapter: Optional[str] = None,
        source: Optional[Union[str, List[str]]] = None,
        content_type: Optional[str] = None,
        n_results: int = 5,
    ) -> List[Dict]:
        """Graph-augmented semantic search. Vector search runs first; if the graph
        is available, it expands the top hits with hierarchy siblings and entity-
        matched chunks, then the union is re-ranked and capped at n_results. Vector
        hits keep their rank ordering; graph-added chunks fill remaining slots
        (they never demote a strong vector hit — a baseline guardrail). Returns
        hits with text + breadcrumb + page + content_type for citation."""
        # branch / echelon / source pick WHICH manuals count; they become one
        # source_file filter (see _files_for: a manual matches an echelon it
        # covers, not only its own).
        scope_files = self._files_for(branch, echelon, source)
        if scope_files is not None and not scope_files:
            return []
        where = self._build_where({
            "source_file": sorted(scope_files) if scope_files else None,
            "chapter": chapter, "content_type": content_type,
        })
        embedding = self._embed(query)
        vector_hits = self._vector_search(query, where, n_results, embedding)

        # Pure Stage-1 path when the graph is down, or when filters other than
        # branch / echelon / source are in play (chapter or content_type
        # expansion could leak past the filter). A manual-scope filter only
        # scopes WHICH manuals count, so the graph still runs, restricted to them.
        scope_filter = scope_files is not None and not (chapter or content_type)
        if self.graph is None or (where is not None and not scope_filter):
            for h in vector_hits:
                h.pop("chunk_id", None)
            return vector_hits[:n_results]

        # Echelon scoping: a query that names exactly ONE echelon ("how does a
        # company team...") must not get graph adds from the other echelon's
        # manual — the heading route matches titles in every manual (ACTIONS ON
        # CONTACT exists in both), which re-created the very echelon confusion
        # the hierarchy exists to prevent. Two echelons named (a comparison) or
        # none: no scoping. An explicit echelon/source filter wins over the
        # words in the query.
        allowed = None
        if scope_filter:
            allowed = scope_files
        else:
            echelons = self._query_echelons(query)
            if len(echelons) == 1:
                allowed = self._files_for(echelon=echelons.pop())

        # Graph expansion: heading route (lexical and/or semantic) + entity-
        # matched chunks + siblings of the top vector hit.
        seed_ids = [h["chunk_id"] for h in vector_hits if h.get("chunk_id")]
        try:
            heading_keys = None
            if self.heading_route != "lexical" and self.headings is not None:
                heading_keys = self._match_headings(embedding, allowed)
            add_ids = self.graph.expand_chunk_ids(
                seed_ids, self._query_terms(query),
                heading_keys=heading_keys, heading_route=self.heading_route,
            )
            # Stage 3: a cross-echelon query also gets the chunks of the
            # lower-echelon headings that the top vector hits' headings
            # DECOMPOSE_INTO — ranked first among the graph adds, same caps.
            if self.decompose_route and allowed is None and self._is_cross_echelon(query):
                dec = self.graph.decomposed_chunk_ids(
                    seed_ids[:DECOMPOSE_SEEDS], limit=GRAPH_EXPAND_MAX_ADD)
                add_ids = dec + [c for c in add_ids if c not in dec]
            add_ids = add_ids[:GRAPH_EXPAND_MAX_ADD]
            graph_hits = self._fetch_chunks_by_id(add_ids)
        except Exception as e:  # noqa: BLE001 — never let the graph break search
            print(f"[graph] expansion failed, vector-only: {e}")
            graph_hits = []

        if allowed is not None:
            graph_hits = [h for h in graph_hits if h.get("source_file") in allowed]

        # Diversify graph adds by PAGE — the graph often returns several chunks on
        # the same page (c56,c57 both on p.38); keeping only the first per page
        # spends the scarce graph slots on distinct pages (p.38 AND p.39), which
        # is what recall@page rewards. Order (heading route first) is preserved.
        # Pages the kept vector hits already cover are skipped too: a second
        # chunk of a page already shown adds no new evidence but would push out
        # a vector hit on a new page.
        reserve_max = 2
        seen_pages = {(h.get("source_file"), h.get("page_number"))
                      for h in vector_hits[:max(1, n_results - reserve_max)]}
        diversified = []
        for h in graph_hits:
            pg = (h.get("source_file"), h.get("page_number"))
            if pg in seen_pages:
                continue
            seen_pages.add(pg)
            diversified.append(h)
        graph_hits = diversified

        # Merge policy (baseline guardrail): the vector ranking is TRUSTED and
        # kept intact at the top — the graph never reorders or demotes a vector
        # hit. Graph adds only fill slots the vector didn't already claim: we keep
        # the top (n_results - reserve) vector hits, then let graph adds compete
        # for the remaining `reserve` slots, then backfill any leftover with the
        # remaining vector hits. When the vector is already right (g6, g13) it
        # fills all slots and the graph is a no-op; when the vector is weak/short
        # the graph gets room to correct it (g4). reserve scales with how much
        # doubt there is — if the top vector hit is strong, reserve less.
        reserve = 0 if not graph_hits else (
            1 if (vector_hits and (vector_hits[0].get("score") or 0) >= 0.75) else 2
        )
        keep_vec = max(1, n_results - reserve)

        merged, seen = [], set()
        ordered = vector_hits[:keep_vec] + graph_hits + vector_hits[keep_vec:]
        for h in ordered:
            cid = h.get("chunk_id", "")
            if cid and cid in seen:
                continue
            seen.add(cid)
            h.pop("chunk_id", None)
            merged.append(h)
            if len(merged) >= n_results:
                break
        return merged

    def list_battle_drills(self, source: Optional[str] = None) -> List[Dict]:
        """Return the structured battle-drill index (name, trigger, immediate
        actions, source). Battle drills are rehearsed immediate reactions —
        distinct from the deliberate 'actions on contact' analytical process."""
        if source:
            return [d for d in self.drills_index if d.get("source_file") == source]
        return self.drills_index

    def browse_hierarchy(
        self, source: Optional[str] = None, chapter: Optional[str] = None
    ) -> str:
        """Return the TOC outline (tree of chapters/sections) so the model can see
        what a document or chapter contains."""
        sources = [source] if source else [d["file"] for d in self.manifest]
        blocks = []
        for src in sources:
            title = next(
                (d["title"] for d in self.manifest if d["file"] == src), src
            )
            outline = self._processor(src).get_toc_outline(chapter)
            blocks.append(f"### {title} ({src})\n{outline}")
        return "\n\n".join(blocks)

    def get_section(
        self, source: str, chapter: str, section: Optional[str] = None
    ) -> str:
        """Return the full text of a chapter (optionally narrowed by section title)
        from a specific document."""
        proc = self._processor(source)
        chapters = proc.get_chapters()
        match = next(
            (c for c in chapters if chapter.lower() in c["title"].lower()), None
        )
        if not match:
            return f"No chapter matching '{chapter}' found in {source}."
        text = match["text"]
        if section:
            # crude narrowing: from the section heading to the next SECTION marker
            import re
            up = text.upper()
            idx = up.find(section.upper())
            if idx != -1:
                nxt = re.search(r"\nSECTION [IVX]+", up[idx + len(section):])
                end = idx + len(section) + nxt.start() if nxt else len(text)
                text = text[idx:end]
        # keep it bounded so we don't blow the context on huge chapters
        return text[:12000]

    def list_documents(self) -> List[Dict]:
        """Return the manifest: which documents/branches/echelons are in the corpus."""
        return self.manifest


# --- Agent layer -----------------------------------------------------------
# A module-level retriever the tool functions close over. Instantiated lazily so
# importing this module (e.g. from eval.py) doesn't require a ChromaDB yet.
_retriever: Optional[DoctrineRetriever] = None


def _get_retriever() -> DoctrineRetriever:
    global _retriever
    if _retriever is None:
        _retriever = DoctrineRetriever()
    return _retriever


@beta_tool
def search_doctrine(
    query: str,
    branch: str = "",
    echelon: str = "",
    chapter: str = "",
    source: str = "",
    content_type: str = "",
    n_results: int = 5,
    include_subordinates: bool = False,
) -> str:
    """Semantic search over the doctrine corpus. Returns the most relevant passages
    with their full hierarchical breadcrumb, page number, and content_type.

    Call this when the user asks about a concept, procedure, or term. Pass filters
    to narrow the search:

    Args:
        query: What to search for, e.g. "actions on contact" or "resupply methods".
        branch: Optional. Restrict to a military branch: "armor" or "aviation".
        echelon: Optional. Restrict to an echelon: "battalion", "company" or
            "platoon" (order, highest first: battalion > company > platoon);
            "brigade" selects the aviation brigade manual. A manual that covers
            several echelons (aviation) matches each of them.
        chapter: Optional. Restrict to a chapter title substring, e.g. "Chapter 3".
        source: Optional. Restrict to one source file, e.g. "atp3-20-15.pdf".
        content_type: Optional. Restrict by doctrinal type — "battle_drill"
            (rehearsed immediate reactions), "tactical_procedure" (deliberate
            analyzed decisions like actions on contact / troop-leading), or
            "general". Use this when the user specifically asks about drills vs
            procedures.
        n_results: How many passages to return (default 5).
        include_subordinates: With echelon, also search every echelon below it
            in ONE ranked list (company -> company + platoon). For a per-echelon
            answer use search_echelon_hierarchy instead.
    """
    retriever = _get_retriever()
    ech = echelon or None
    if ech and include_subordinates:
        ech = retriever.echelons_from(ech) or ech
    hits = retriever.search_doctrine(
        query,
        branch=branch or None,
        echelon=ech,
        chapter=chapter or None,
        source=source or None,
        content_type=content_type or None,
        n_results=n_results,
    )
    if not hits:
        return "No matching passages found in the corpus for that query/filters."
    return json.dumps(hits, ensure_ascii=False, indent=2)


@beta_tool
def search_echelon_hierarchy(query: str, top_echelon: str, n_per_echelon: int = 4,
                             content_type: str = "", branch: str = "") -> str:
    """Top-down search through the command hierarchy: runs the query
    separately at top_echelon and at every echelon below it, and returns the
    passages grouped by echelon, highest first. Use this when the user picks a
    starting echelon and wants that level and the levels under it ("from the
    battalion down": battalion, company, platoon; "from the company down":
    company, platoon), or asks what each level does in an operation.

    Args:
        query: What to search for, e.g. "conduct a hasty attack".
        top_echelon: The highest echelon to include: "battalion", "company" or
            "platoon".
        n_per_echelon: Passages per echelon (default 4).
        content_type: Optional. "battle_drill", "tactical_procedure" or "general".
        branch: Optional. "armor" or "aviation": only that branch's manuals.
    """
    groups = _get_retriever().search_echelon_hierarchy(
        query, top_echelon, n_per_echelon=n_per_echelon,
        content_type=content_type or None, branch=branch or None,
    )
    if not groups:
        return (f"Unknown echelon '{top_echelon}'. Corpus echelons, highest first: "
                + ", ".join(_get_retriever().echelons_from(ECHELON_ORDER[0])))
    return json.dumps(groups, ensure_ascii=False, indent=2)


@beta_tool
def trace_echelon(topic: str, top_echelon: str = "") -> str:
    """Trace one operation or task DOWN the command hierarchy through the
    knowledge graph's verified DECOMPOSES_INTO links: the matching heading in
    the top echelon's manual, then the headings of the echelons below that
    carry it out (battalion -> company team -> tank platoon), each link with a
    verbatim quote from both manuals and its pages. Use it first for "how does
    the company/platoon carry out the battalion's X" or "how do the levels
    connect" questions, then read the linked sections with search_doctrine or
    get_section. Only the links returned are doctrine-backed; do not infer others.

    Args:
        topic: The operation or task, e.g. "movement to contact".
        top_echelon: Optional. Where to start: "battalion", "company" or
            "platoon". Default: the highest echelon in the corpus.
    """
    result = _get_retriever().trace_echelon(topic, top_echelon or None)
    if not result.get("links"):
        result["note"] = ("No verified cross-echelon links for this topic; the "
                          "doctrine does not state how the levels connect here, "
                          "or the link was not verified. Use search_echelon_hierarchy.")
    return json.dumps(result, ensure_ascii=False, indent=2)


@beta_tool
def list_battle_drills(source: str = "") -> str:
    """Return the structured index of battle drills (name, trigger, immediate
    actions, source). Use this to answer "what battle drills exist?" precisely.

    Battle drills are rehearsed, immediate, reflexive reactions on contact — the
    doctrine explicitly distinguishes them from 'actions on contact', which is a
    deliberate five-step analytical process (a tactical procedure, not a drill).

    Args:
        source: Optional. Restrict to one source file, e.g. "atp3-20-15.pdf".
    """
    drills = _get_retriever().list_battle_drills(source or None)
    if not drills:
        return "No battle drills are indexed in the corpus."
    return json.dumps(drills, ensure_ascii=False, indent=2)


@beta_tool
def browse_hierarchy(source: str = "", chapter: str = "") -> str:
    """Show the table-of-contents tree (chapters -> sections -> subsections) of the
    corpus, so you can see what topics are covered where before answering.

    Args:
        source: Optional. One source file to outline, e.g. "atp3-20-15.pdf".
                Omit to outline every document.
        chapter: Optional. A chapter title substring to zoom into, e.g. "Chapter 4".
    """
    return _get_retriever().browse_hierarchy(source or None, chapter or None)


@beta_tool
def get_section(source: str, chapter: str, section: str = "") -> str:
    """Return the full text of a chapter (optionally a single section) from one
    document. Use this when the user needs a complete procedure, not just top hits.

    Args:
        source: The source file, e.g. "atp3-20-15.pdf".
        chapter: Chapter title substring, e.g. "Chapter 3" or "Offense".
        section: Optional. A section heading substring to narrow to.
    """
    return _get_retriever().get_section(source, chapter, section or None)


@beta_tool
def list_documents() -> str:
    """List the documents currently in the corpus, with their branch, echelon, and
    language. Use this to answer 'what do you have?' and to pick filter values."""
    return json.dumps(_get_retriever().list_documents(), ensure_ascii=False, indent=2)


@beta_tool
def query_graph(entity: str = "", section: str = "", chapter: str = "") -> str:
    """Query the doctrine knowledge graph for STRUCTURAL / relational answers that
    semantic search can't give directly. Provide exactly ONE of the arguments:

    Args:
        entity: A doctrinal concept name, e.g. "offensive task", "wedge formation".
            Returns how it relates to other concepts (RELATES_TO edges, with the
            supporting evidence) and the pages/chunks that define it.
        section: A section title substring, e.g. "OFFENSIVE TASKS". Returns the
            entities that section defines and the pages they appear on.
        chapter: A chapter title substring, e.g. "Chapter 3". Returns what that
            chapter cross-references (see-also links to other chapters/sections).

    Use this for "what connects X to Y", "what is X a type of", or "what does
    section/chapter Z cover structurally". For ordinary content questions use
    search_doctrine instead.
    """
    retriever = _get_retriever()
    if retriever.graph is None:
        return "The knowledge graph is not available; use search_doctrine instead."
    result = {}
    try:
        if entity:
            result["entity"] = entity
            result["related"] = retriever.graph.related_entities(
                entity, min_confidence=RELATES_TO_MIN_CONFIDENCE
            )
            result["defined_in"] = retriever.graph.chunks_for_entity(entity)
        elif section:
            result["section"] = section
            result["entities"] = retriever.graph.entities_in_section(section)
        elif chapter:
            result["chapter"] = chapter
            result["references"] = retriever.graph.references_from_chapter(chapter)
        else:
            return "Provide one of: entity, section, or chapter."
    except Exception as e:  # noqa: BLE001
        return f"Graph query failed: {e}"
    if not any(v for k, v in result.items() if k not in ("entity", "section", "chapter")):
        return "No graph results for that query."
    return json.dumps(result, ensure_ascii=False, indent=2)


TOOLS = [search_doctrine, search_echelon_hierarchy, trace_echelon, browse_hierarchy, get_section,
         list_documents, list_battle_drills, query_graph]


class DoctrineAgent:
    """Claude Opus 4.8 agent that answers doctrine questions over the corpus."""

    def __init__(self):
        # Anthropic() resolves ANTHROPIC_API_KEY from the environment/.env.
        self.client = anthropic.Anthropic()
        self.last_sources: List[Dict] = []
        self.last_retrieved: List[str] = []

    def ask_stream(self, question: str) -> Iterator[str]:
        """Run the agent on a question, yielding answer text as it streams.

        Uses the beta tool_runner to drive the tool-call loop. We stream each
        assistant turn; tool-call turns produce no user-visible text, the final
        turn produces the answer.
        """
        for event in self.ask_events(question):
            if event["type"] == "token":
                yield event["text"]

    def ask_events(self, question: str) -> Iterator[Dict]:
        """Same run as ask_stream, as structured events for the HTTP client:
            {"type": "token", "text"}
            {"type": "tool_call", "id", "tool", "input"}
            {"type": "tool_result", "id", "content"}   (raw tool output text)
        A tool_call is emitted when its assistant turn ends (its input is
        complete then); its tool_result follows once the tool has run."""
        self.last_sources = []
        self.last_retrieved = []
        runner = self.client.beta.messages.tool_runner(
            model=AGENT_MODEL,
            max_tokens=8000,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=[{"role": "user", "content": question}],
            stream=True,
        )
        for stream in runner:
            for event in stream:
                if event.type == "content_block_delta" and event.delta.type == "text_delta":
                    yield {"type": "token", "text": event.delta.text}
            message = stream.get_final_message()
            for block in message.content:
                if block.type != "tool_use":
                    continue
                yield {"type": "tool_call", "id": block.id, "tool": block.name,
                       "input": dict(block.input)}
                if block.name in (
                    "search_doctrine", "search_echelon_hierarchy", "query_graph"
                ):
                    self.last_sources.append({
                        "tool": block.name,
                        "query": block.input.get("query", "")
                                 or block.input.get("entity", "")
                                 or block.input.get("section", "")
                                 or block.input.get("chapter", ""),
                    })
            # Capture the actual tool results (retrieved chunks) so the judge can
            # check faithfulness against what the agent really saw.
            tool_response = runner.generate_tool_call_response()
            if tool_response is not None:
                for item in tool_response.get("content", []):
                    if isinstance(item, dict) and item.get("type") == "tool_result":
                        content = item.get("content", "")
                        text = content if isinstance(content, str) else json.dumps(content)
                        self.last_retrieved.append(text)
                        yield {"type": "tool_result", "id": item.get("tool_use_id", ""),
                               "content": text}

    def ask(self, question: str) -> str:
        """Non-streaming convenience wrapper (used by eval.py)."""
        return "".join(self.ask_stream(question))

    def ask_with_sources(self, question: str) -> Dict:
        """Answer + the raw retrieved tool results, for the LLM judge."""
        answer = self.ask(question)
        return {
            "answer": answer,
            "queries": list(self.last_sources),
            "retrieved": list(self.last_retrieved),
        }
