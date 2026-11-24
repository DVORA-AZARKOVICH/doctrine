"""Neo4j graph store for the doctrine corpus (Stage 2 — Graph RAG).

The graph is the *second* store, combined with ChromaDB, not merged into it:
Chroma stays the vector engine; Neo4j holds the hierarchy and the concept graph.
The two join on ``chunk_id`` — the same stable id Chroma uses for a vector is the
key of the ``:Chunk`` node here, so swapping the vector engine later (Qdrant)
never breaks the graph link.

Graph shape (see build_graph.py for how it is populated):

    (:Document)-[:HAS_CHAPTER]->(:Chapter)-[:HAS_SECTION]->(:Section)
        -[:HAS_SUBSECTION]->(:Subsection)-[:HAS_CHUNK]->(:Chunk)
    (:Section)-[:HAS_CHUNK]->(:Chunk)              # sections with no subsection
    (:Chunk)-[:MENTIONS]->(:Entity)
    (:Entity)-[:INSTANCE_OF]->(:Concept)           # same concept across documents
    (:Chunk)-[:REFERENCES]->(:Chapter|:Section)    # deterministic cross-refs
    (:Entity)-[:RELATES_TO]->(:Entity)             # confidence-gated concept links
    (:Drill)-[:DEFINED_IN]->(:Chunk)

This module has two audiences:
  * build_graph.py (offline) uses the ``write_*`` / schema / wipe methods.
  * DoctrineRetriever (online) uses the ``expand_*`` / ``query_*`` read methods.

The class is intentionally thin — it owns the driver and the Cypher, so the rest
of the code depends on an interface, not on Neo4j details. If the graph is
unreachable the caller is expected to degrade to pure vector search; ``connect``
raises so the caller can decide, and ``DoctrineRetriever`` catches it.
"""
import os

from neo4j import GraphDatabase

from config import (
    NEO4J_URI, NEO4J_USER, NEO4J_DATABASE,
    GRAPH_EXPAND_SIBLINGS, GRAPH_EXPAND_ENTITY,
)


class GraphStore:
    """Thin wrapper over the Neo4j driver: connection + graph reads/writes."""

    def __init__(self, uri=NEO4J_URI, user=NEO4J_USER, database=NEO4J_DATABASE):
        password = os.environ.get("NEO4J_PASSWORD", "").strip()
        if not password:
            raise RuntimeError("NEO4J_PASSWORD is not set in .env")
        self.uri = uri
        self.database = database
        self._driver = GraphDatabase.driver(uri, auth=(user, password))
        # Fail fast: verify_connectivity raises if the DBMS is down/unauthorized,
        # so a bad Neo4j never masquerades as an empty graph.
        self._driver.verify_connectivity()
        # Ablation switch: False skips the Claude entity route in
        # expand_chunk_ids, leaving hierarchy-only expansion (no rebuild needed).
        self.use_entities = True

    def close(self):
        self._driver.close()

    # -- low-level run -------------------------------------------------------

    def _run(self, cypher, **params):
        with self._driver.session(database=self.database) as session:
            return list(session.run(cypher, **params))

    # -- schema / lifecycle (build_graph.py) --------------------------------

    def ensure_constraints(self):
        """Uniqueness constraints = the node keys. Idempotent (IF NOT EXISTS)."""
        stmts = [
            "CREATE CONSTRAINT doc_key IF NOT EXISTS "
            "FOR (d:Document) REQUIRE d.source_file IS UNIQUE",
            "CREATE CONSTRAINT chunk_key IF NOT EXISTS "
            "FOR (c:Chunk) REQUIRE c.chunk_id IS UNIQUE",
            "CREATE CONSTRAINT concept_key IF NOT EXISTS "
            "FOR (k:Concept) REQUIRE k.name IS UNIQUE",
            # Chapter/Section/Subsection/Entity are keyed by (source_file, title)/
            # name; node-key constraints need Enterprise, so we rely on MERGE on
            # those properties in build_graph.py and only enforce the two globally
            # unique keys here.
        ]
        for s in stmts:
            self._run(s)

    def wipe(self):
        """Delete all nodes/relationships (a --rebuild for the graph)."""
        self._run("MATCH (n) DETACH DELETE n")

    def counts(self):
        """Node/edge counts by label/type — for the build summary and /graph."""
        nodes = self._run(
            "MATCH (n) UNWIND labels(n) AS l "
            "RETURN l AS label, count(*) AS n ORDER BY label"
        )
        rels = self._run(
            "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type"
        )
        return (
            {r["label"]: r["n"] for r in nodes},
            {r["type"]: r["n"] for r in rels},
        )

    # -- build-time writes (build_graph.py) ---------------------------------

    def merge_hierarchy_chunk(self, meta):
        """MERGE the Document->Chapter->Section->Subsection->Chunk chain for one
        chunk. ``meta`` is the chunk metadata dict from PDFProcessor.chunk_document
        (source_file/title/branch/echelon/language/page_number/chapter/section/
        subsection/breadcrumb/content_type/chunk_id). Missing levels are skipped,
        and the :Chunk hangs off the deepest present container.

        Idempotent: every node/edge is MERGEd, so re-running never duplicates.
        Sections are keyed by (source_file, chapter, title) and subsections by
        (source_file, chapter, section, title): titles repeat within one manual
        (SECTION V – EXECUTE/ASSESS in Offense, Defense and Stability), and a
        title-only key merged them into one node spanning several chapters.
        """
        self._run(
            """
            MERGE (d:Document {source_file: $source_file})
              SET d.title = $title, d.branch = $branch,
                  d.echelon = $echelon, d.language = $language
            MERGE (c:Chunk {chunk_id: $chunk_id})
              SET c.page_number = $page_number, c.content_type = $content_type,
                  c.breadcrumb = $breadcrumb, c.text_preview = $text_preview,
                  c.source_file = $source_file

            // Chapter (optional)
            FOREACH (_ IN CASE WHEN $chapter <> '' THEN [1] ELSE [] END |
              MERGE (ch:Chapter {source_file: $source_file, title: $chapter})
                ON CREATE SET ch.page_start = $page_number
              MERGE (d)-[:HAS_CHAPTER]->(ch)
            )
            // Section (optional, under Chapter)
            FOREACH (_ IN CASE WHEN $section <> '' THEN [1] ELSE [] END |
              MERGE (ch:Chapter {source_file: $source_file, title: $chapter})
              MERGE (se:Section {source_file: $source_file, chapter: $chapter, title: $section})
                ON CREATE SET se.page_start = $page_number
              MERGE (ch)-[:HAS_SECTION]->(se)
            )
            // Subsection (optional, under Section)
            FOREACH (_ IN CASE WHEN $subsection <> '' THEN [1] ELSE [] END |
              MERGE (se:Section {source_file: $source_file, chapter: $chapter, title: $section})
              MERGE (su:Subsection {source_file: $source_file, chapter: $chapter, section: $section, title: $subsection})
                ON CREATE SET su.page_start = $page_number
              MERGE (se)-[:HAS_SUBSECTION]->(su)
              MERGE (su)-[:HAS_CHUNK]->(c)
            )
            // Chunk hangs off the deepest present container.
            FOREACH (_ IN CASE WHEN $subsection = '' AND $section <> ''
                                 THEN [1] ELSE [] END |
              MERGE (se:Section {source_file: $source_file, chapter: $chapter, title: $section})
              MERGE (se)-[:HAS_CHUNK]->(c)
            )
            FOREACH (_ IN CASE WHEN $subsection = '' AND $section = ''
                                 AND $chapter <> '' THEN [1] ELSE [] END |
              MERGE (ch:Chapter {source_file: $source_file, title: $chapter})
              MERGE (ch)-[:HAS_CHUNK]->(c)
            )
            """,
            source_file=meta["source_file"],
            title=meta.get("title", ""),
            branch=meta.get("branch", ""),
            echelon=meta.get("echelon", ""),
            language=meta.get("language", "en"),
            chunk_id=meta["chunk_id"],
            page_number=meta.get("page_number"),
            content_type=meta.get("content_type", "general"),
            breadcrumb=meta.get("breadcrumb", ""),
            text_preview=(meta.get("text_preview", "") or "")[:240],
            chapter=meta.get("chapter", "") or "",
            section=meta.get("section", "") or "",
            subsection=meta.get("subsection", "") or "",
        )

    def merge_reference(self, source_file, chunk_id, target_label, target_title):
        """Deterministic cross-ref: (:Chunk)-[:REFERENCES]->(:Chapter|:Section).
        target_label is 'Chapter' or 'Section'. Only links if the target node
        already exists (we don't invent structure from a mis-parsed reference)."""
        label = "Chapter" if target_label == "Chapter" else "Section"
        self._run(
            f"""
            MATCH (c:Chunk {{chunk_id: $chunk_id}})
            MATCH (t:{label} {{source_file: $source_file, title: $title}})
            MERGE (c)-[:REFERENCES]->(t)
            """,
            chunk_id=chunk_id, source_file=source_file, title=target_title,
        )

    def merge_drill(self, drill, chunk_ids):
        """MERGE a :Drill and link :DEFINED_IN to its source chunks."""
        self._run(
            """
            MERGE (dr:Drill {source_file: $source_file, drill_name: $drill_name})
              SET dr.trigger = $trigger, dr.immediate_actions = $immediate_actions,
                  dr.document = $document, dr.branch = $branch, dr.echelon = $echelon
            WITH dr
            UNWIND $chunk_ids AS cid
              MATCH (c:Chunk {chunk_id: cid})
              MERGE (dr)-[:DEFINED_IN]->(c)
            """,
            source_file=drill.get("source_file", ""),
            drill_name=drill.get("drill_name", ""),
            trigger=drill.get("trigger", ""),
            immediate_actions=drill.get("immediate_actions", []),
            document=drill.get("document", ""),
            branch=drill.get("branch", ""),
            echelon=drill.get("echelon", ""),
            chunk_ids=chunk_ids,
        )

    def merge_entity_mentions(self, source_file, echelon, name, entity_type,
                              aliases, chunk_ids):
        """MERGE a per-document :Entity (keyed by name + source_file), its
        :MENTIONS edges, and an INSTANCE_OF link to the shared :Concept.

        Entities are per document so the same operation at two echelons (company
        vs platoon 'actions on contact') is never conflated into one node; the
        :Concept {name} node is the explicit bridge between them."""
        self._run(
            """
            MERGE (e:Entity {name: $name, source_file: $source_file})
              SET e.entity_type = $entity_type,
                  e.echelon = $echelon,
                  e.aliases = $aliases
            MERGE (k:Concept {name: $name})
            MERGE (e)-[:INSTANCE_OF]->(k)
            WITH e
            UNWIND $chunk_ids AS cid
              MATCH (c:Chunk {chunk_id: cid})
              MERGE (c)-[m:MENTIONS]->(e)
                SET m.page_number = c.page_number
            """,
            name=name, entity_type=entity_type, source_file=source_file,
            echelon=echelon, aliases=aliases, chunk_ids=chunk_ids,
        )

    def merge_relation(self, source_file, source, target, relation, confidence,
                       evidence, source_chunk_id):
        """MERGE a confidence-gated (:Entity)-[:RELATES_TO]->(:Entity) edge
        between two entities of the same document (relations are extracted per
        chapter). Both endpoints must already exist as entities."""
        self._run(
            """
            MATCH (a:Entity {name: $source, source_file: $source_file})
            MATCH (b:Entity {name: $target, source_file: $source_file})
            MERGE (a)-[r:RELATES_TO {relation: $relation}]->(b)
              SET r.confidence = $confidence, r.evidence = $evidence,
                  r.source_chunk_id = $source_chunk_id
            """,
            source_file=source_file, source=source, target=target,
            relation=relation,
            confidence=confidence, evidence=evidence,
            source_chunk_id=source_chunk_id,
        )

    # -- Stage 3: cross-echelon links ----------------------------------------

    def heading_concepts(self, source_file):
        """Every Section/Subsection of one manual that directly holds chunks,
        with its node key, page span, chunk ids (page order) and the set of
        :Concept names its chunks mention (via Entity-INSTANCE_OF->Concept),
        excluding concepts typed 'echelon' (unit names bridge everything)."""
        rows = self._run(
            """
            MATCH (h)-[:HAS_CHUNK]->(c:Chunk)
            WHERE (h:Section OR h:Subsection) AND h.source_file = $sf
            WITH h, c ORDER BY c.page_number, c.chunk_id
            WITH h, collect(c) AS chunks
            OPTIONAL MATCH (h)-[:HAS_CHUNK]->(:Chunk)-[:MENTIONS]->(e:Entity)-[:INSTANCE_OF]->(k:Concept)
            WHERE e.entity_type <> 'echelon'
            RETURN CASE WHEN h:Subsection THEN 'Subsection' ELSE 'Section' END AS level,
                   h.source_file AS source_file, h.chapter AS chapter,
                   h.section AS section, h.title AS title,
                   [c IN chunks | c.chunk_id] AS chunk_ids,
                   chunks[0].page_number AS page_start,
                   chunks[-1].page_number AS page_end,
                   collect(DISTINCT k.name) AS concepts
            ORDER BY page_start, title
            """,
            sf=source_file,
        )
        return [dict(r) for r in rows]

    def merge_subordinate_echelon(self, upper_file, lower_file):
        """(:Document upper)-[:SUBORDINATE_ECHELON]->(:Document lower)."""
        self._run(
            """
            MATCH (u:Document {source_file: $u}), (l:Document {source_file: $l})
            MERGE (u)-[:SUBORDINATE_ECHELON]->(l)
            """,
            u=upper_file, l=lower_file,
        )

    def merge_decomposes_into(self, upper, lower, props):
        """(:Section|:Subsection upper)-[:DECOMPOSES_INTO {props}]->(lower).
        upper/lower are node keys (level, source_file, chapter, section, title)."""
        self._run(
            """
            MATCH (a {source_file: $u.source_file, chapter: $u.chapter, title: $u.title})
            WHERE (($u.level = 'Subsection' AND a:Subsection AND a.section = $u.section)
                   OR ($u.level = 'Section' AND a:Section))
            MATCH (b {source_file: $l.source_file, chapter: $l.chapter, title: $l.title})
            WHERE (($l.level = 'Subsection' AND b:Subsection AND b.section = $l.section)
                   OR ($l.level = 'Section' AND b:Section))
            MERGE (a)-[r:DECOMPOSES_INTO]->(b)
            SET r += $props
            """,
            u=dict(upper), l=dict(lower), props=dict(props),
        )

    def delete_decomposes_into(self):
        self._run("MATCH ()-[r:DECOMPOSES_INTO]->() DELETE r")

    def decomposed_chunk_ids(self, chunk_ids, allowed_files=None, limit=6):
        """Chunks of the lower-echelon headings that the headings holding
        ``chunk_ids`` decompose into (one hop, best confidence first, then
        page). ``allowed_files`` restricts the lower manuals."""
        rows = self._run(
            """
            MATCH (seed:Chunk) WHERE seed.chunk_id IN $ids
            MATCH (h)-[:HAS_CHUNK]->(seed)
            MATCH (h)-[r:DECOMPOSES_INTO]->(low)-[:HAS_CHUNK]->(c:Chunk)
            WHERE $allowed IS NULL OR c.source_file IN $allowed
            WITH c, max(r.confidence) AS conf
            RETURN c.chunk_id AS cid
            ORDER BY conf DESC, c.page_number
            LIMIT $limit
            """,
            ids=list(chunk_ids),
            allowed=sorted(allowed_files) if allowed_files else None,
            limit=limit,
        )
        return [r["cid"] for r in rows]

    def decomposition_tree(self, chunk_ids, max_depth=2):
        """DECOMPOSES_INTO edges reachable downward (1..max_depth hops) from the
        headings that hold ``chunk_ids``: battalion -> company -> platoon."""
        rows = self._run(
            f"""
            MATCH (seed:Chunk) WHERE seed.chunk_id IN $ids
            MATCH (h)-[:HAS_CHUNK]->(seed)
            WITH DISTINCT h
            MATCH p = (h)-[:DECOMPOSES_INTO*1..{int(max_depth)}]->(:Section|Subsection)
            UNWIND relationships(p) AS r
            WITH DISTINCT r, startNode(r) AS a, endNode(r) AS b
            RETURN a.source_file AS upper_file, a.chapter AS upper_chapter,
                   coalesce(a.section, '') AS upper_section, a.title AS upper_title,
                   b.source_file AS lower_file, b.chapter AS lower_chapter,
                   coalesce(b.section, '') AS lower_section, b.title AS lower_title,
                   r.confidence AS confidence, r.evidence_parent AS evidence_parent,
                   r.evidence_child AS evidence_child,
                   r.upper_pages AS upper_pages, r.lower_pages AS lower_pages
            ORDER BY upper_file, confidence DESC
            """,
            ids=list(chunk_ids),
        )
        return [dict(r) for r in rows]

    def trace_links(self, chunk_ids):
        """For the headings holding ``chunk_ids``: their DECOMPOSES_INTO links
        down (and the links up into them), with evidence — for trace_echelon."""
        rows = self._run(
            """
            MATCH (seed:Chunk) WHERE seed.chunk_id IN $ids
            MATCH (h)-[:HAS_CHUNK]->(seed)
            WITH DISTINCT h
            MATCH (a)-[r:DECOMPOSES_INTO]->(b) WHERE a = h OR b = h
            RETURN a.source_file AS upper_file, a.chapter AS upper_chapter,
                   coalesce(a.section, '') AS upper_section, a.title AS upper_title,
                   b.source_file AS lower_file, b.chapter AS lower_chapter,
                   coalesce(b.section, '') AS lower_section, b.title AS lower_title,
                   r.confidence AS confidence, r.evidence_parent AS evidence_parent,
                   r.evidence_child AS evidence_child,
                   r.upper_pages AS upper_pages, r.lower_pages AS lower_pages
            ORDER BY confidence DESC
            """,
            ids=list(chunk_ids),
        )
        return [dict(r) for r in rows]

    # -- query-time reads (DoctrineRetriever) -------------------------------

    def heading_nodes(self):
        """Every Section/Subsection that directly holds chunks, with its node key
        and the chunk ids on its first page — the input of
        build_heading_index.py, which picks the opening sentence from those."""
        rows = self._run(
            """
            MATCH (h)-[:HAS_CHUNK]->(c:Chunk) WHERE (h:Section OR h:Subsection)
            WITH h, min(c.page_number) AS first_page, collect(c) AS chunks
            RETURN CASE WHEN h:Subsection THEN 'Subsection' ELSE 'Section' END AS level,
                   h.source_file AS source_file, h.chapter AS chapter,
                   h.section AS section, h.title AS title,
                   h.page_start AS page_start,
                   [c IN chunks WHERE c.page_number = first_page | c.chunk_id] AS first_chunk_ids
            ORDER BY source_file, page_start, title
            """
        )
        return [dict(r) for r in rows]

    def chunks_for_headings(self, heading_keys, seeds, limit):
        """Chunk ids under the given Section/Subsection keys (dicts with level,
        source_file, chapter, section, title), heading rank first, then page —
        the semantic counterpart of the lexical heading route."""
        rows = self._run(
            """
            UNWIND range(0, size($keys) - 1) AS rank
            WITH rank, $keys[rank] AS k
            MATCH (h {source_file: k.source_file, chapter: k.chapter, title: k.title})
            WHERE (k.level = 'Subsection' AND h:Subsection AND h.section = k.section)
               OR (k.level = 'Section' AND h:Section)
            MATCH (h)-[:HAS_CHUNK]->(c:Chunk)
            WHERE NOT c.chunk_id IN $seeds
            RETURN c.chunk_id AS cid, min(rank) AS rank, c.page_number AS pg
            ORDER BY rank, pg
            LIMIT $limit
            """,
            keys=list(heading_keys), seeds=list(seeds), limit=limit,
        )
        return [r["cid"] for r in rows]

    def expand_chunk_ids(self, seed_chunk_ids, query_terms,
                         siblings=GRAPH_EXPAND_SIBLINGS,
                         entity_hits=GRAPH_EXPAND_ENTITY,
                         heading_keys=None, heading_route="lexical"):
        """Given the vector top-hits' chunk_ids and the query's salient terms,
        return extra chunk_ids the graph suggests are relevant, in priority order:
          (a) chunks under a Section/Subsection whose TITLE matches the query
              concept — the hierarchy route that fixes g4 ('offensive tasks' ->
              the OFFENSIVE TASKS subsection on the right pages, regardless of
              what the embedding favored),
          (b) chunks that MENTION an :Entity whose name/alias matches a term, and
          (c) sibling chunks under the same container as the TOP seed only.
        Route (a) is lexical by default. With heading_route 'replace' it uses
        ``heading_keys`` (headings the retriever matched by embedding) instead;
        with 'augment' it uses those first, then the lexical matches.
        Returns a de-duplicated list EXCLUDING the seeds."""
        if not seed_chunk_ids and not query_terms and not heading_keys:
            return []
        seeds = list(seed_chunk_ids)
        terms = [t.lower() for t in query_terms if len(t) >= 4]

        semantic_cids, heading_cids, entity_cids, sibling_cids = [], [], [], []

        # (a') SEMANTIC heading route (Stage 2.5) — headings the query embedding
        # matched, so a paraphrase with no title word can still route.
        if heading_keys and heading_route in ("replace", "augment"):
            semantic_cids = self.chunks_for_headings(
                heading_keys, seeds, limit=entity_hits * 3)

        # (a) HEADING route (primary corrective) — a Section/Subsection whose
        # TITLE covers the query terms pulls its chunks. Rank containers by how
        # many distinct query terms their title covers, so 'OFFENSIVE TASKS'
        # (covers both 'offensive' and 'tasks') wins over a section that merely
        # contains one common word. This routes purely on doctrine structure.
        if terms and heading_route != "replace":
            rows = self._run(
                """
                MATCH (h) WHERE (h:Section OR h:Subsection)
                WITH h, [t IN $terms WHERE toLower(h.title) CONTAINS t] AS matched
                WHERE size(matched) > 0
                WITH h, size(matched) AS cover
                ORDER BY cover DESC
                LIMIT $head_limit
                MATCH (h)-[:HAS_CHUNK]->(c:Chunk)
                WHERE NOT c.chunk_id IN $seeds
                RETURN DISTINCT c.chunk_id AS cid, c.page_number AS pg, cover
                ORDER BY cover DESC, pg
                LIMIT $chunk_limit
                """,
                terms=terms, seeds=seeds,
                head_limit=3, chunk_limit=entity_hits * 3,
            )
            heading_cids = [r["cid"] for r in rows]

        # (a) ENTITY route (primary) — an entity whose NAME matches the query
        # concept pulls the chunks that actually mention it, regardless of what
        # the raw embedding favored. This is the route that fixes g4: the entity
        # 'offensive task' -> its real pages. Precision matters, so we score each
        # matched entity by how many query terms its name covers and take the
        # best-covered ones only (an entity matching ALL terms beats one matching
        # a single common word like 'fire').
        if terms and self.use_entities:
            rows = self._run(
                """
                MATCH (e:Entity)
                WITH e, [t IN $terms WHERE
                          toLower(e.name) CONTAINS t
                          OR any(a IN coalesce(e.aliases, []) WHERE toLower(a) CONTAINS t)] AS matched
                WHERE size(matched) > 0
                WITH e, size(matched) AS cover
                ORDER BY cover DESC
                LIMIT $ent_limit
                MATCH (c:Chunk)-[:MENTIONS]->(e)
                WHERE NOT c.chunk_id IN $seeds
                RETURN DISTINCT c.chunk_id AS cid, c.page_number AS pg, cover
                ORDER BY cover DESC, pg
                LIMIT $chunk_limit
                """,
                terms=terms, seeds=seeds,
                ent_limit=max(3, entity_hits),
                chunk_limit=entity_hits * 3,
            )
            entity_cids = [r["cid"] for r in rows]

        # (b) SIBLING route (secondary, conservative) — chunks sharing a
        # Section/Subsection with a seed. Only expand the TOP seed (highest vector
        # rank): expanding weak seeds just amplifies a wrong-chapter match (the g4
        # failure mode). Bounded tightly.
        if seeds:
            rows = self._run(
                """
                MATCH (seed:Chunk {chunk_id: $top_seed})
                MATCH (container)-[:HAS_CHUNK]->(seed)
                MATCH (container)-[:HAS_CHUNK]->(sib:Chunk)
                WHERE NOT sib.chunk_id IN $seeds
                RETURN DISTINCT sib.chunk_id AS cid, sib.page_number AS pg
                ORDER BY pg
                LIMIT $limit
                """,
                top_seed=seeds[0], seeds=seeds, limit=siblings,
            )
            sibling_cids = [r["cid"] for r in rows]

        # Priority: heading route (structural, most precise) -> entity route ->
        # siblings. De-dup against seeds and each other, preserving that order.
        seen, out = set(seeds), []
        for cid in semantic_cids + heading_cids + entity_cids + sibling_cids:
            if cid not in seen:
                seen.add(cid)
                out.append(cid)
        return out

    def entities_in_section(self, section_title):
        """query_graph: entities defined/mentioned under a section (+ pages)."""
        rows = self._run(
            """
            MATCH (se:Section {title: $title})-[:HAS_SUBSECTION|HAS_CHUNK*1..2]->(c:Chunk)
            MATCH (c)-[:MENTIONS]->(e:Entity)
            RETURN e.name AS name, e.entity_type AS type,
                   collect(DISTINCT c.page_number) AS pages
            ORDER BY name
            """,
            title=section_title,
        )
        return [dict(r) for r in rows]

    def entities_in_text(self, text, min_len=5, limit=3):
        """Entity names that occur verbatim in ``text`` (case-insensitive) and
        have at least one RELATES_TO edge, longest first. String-match entity
        linking for the no-LLM retrieval mode; English names only, so a Hebrew
        question usually links nothing."""
        rows = self._run(
            """
            MATCH (e:Entity)
            WHERE size(e.name) >= $minlen
              AND toLower($text) CONTAINS toLower(e.name)
              AND EXISTS { (e)-[:RELATES_TO]-() }
            RETURN DISTINCT e.name AS name
            ORDER BY size(name) DESC
            LIMIT $limit
            """,
            text=text, minlen=min_len, limit=limit,
        )
        return [r["name"] for r in rows]

    def related_entities(self, entity_name, min_confidence=0.0):
        """query_graph: RELATES_TO neighbors of an entity (both directions)."""
        rows = self._run(
            """
            MATCH (e:Entity)
            WHERE toLower(e.name) CONTAINS toLower($name)
            MATCH (e)-[r:RELATES_TO]-(o:Entity)
            WHERE r.confidence >= $minc
            RETURN e.name AS entity, e.source_file AS document,
                   r.relation AS relation, r.confidence AS confidence,
                   o.name AS other, o.entity_type AS other_type, r.evidence AS evidence
            ORDER BY r.confidence DESC
            """,
            name=entity_name, minc=min_confidence,
        )
        return [dict(r) for r in rows]

    def chunks_for_entity(self, entity_name, limit=8):
        """query_graph / expansion helper: chunk_ids + pages that mention an
        entity (fuzzy name match)."""
        rows = self._run(
            """
            MATCH (e:Entity)
            WHERE toLower(e.name) CONTAINS toLower($name)
            MATCH (c:Chunk)-[:MENTIONS]->(e)
            RETURN DISTINCT c.chunk_id AS chunk_id, c.page_number AS page_number,
                   c.breadcrumb AS breadcrumb, e.source_file AS document
            ORDER BY page_number
            LIMIT $limit
            """,
            name=entity_name, limit=limit,
        )
        return [dict(r) for r in rows]

    def references_from_chapter(self, chapter_title):
        """query_graph: what a chapter's chunks cross-reference."""
        rows = self._run(
            """
            MATCH (ch:Chapter {title: $title})-[:HAS_SECTION|HAS_SUBSECTION|HAS_CHUNK*1..3]->(c:Chunk)
            MATCH (c)-[:REFERENCES]->(t)
            RETURN DISTINCT labels(t)[0] AS target_type, t.title AS target
            ORDER BY target
            """,
            title=chapter_title,
        )
        return [dict(r) for r in rows]
