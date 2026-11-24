"""Read-only integrity checks on the built Neo4j graph. Skipped when Neo4j is
unreachable. They pin the structural invariants the hierarchy relies on."""
import pytest
from dotenv import load_dotenv

load_dotenv()


@pytest.fixture(scope="module")
def graph():
    try:
        from server.graph_store import GraphStore
        g = GraphStore()
    except Exception as e:  # noqa: BLE001 — Neo4j down / no password
        pytest.skip(f"Neo4j unavailable: {e}")
    yield g
    g.close()


def _one(graph, cypher):
    return graph._run(cypher)[0][0]


def test_every_section_has_exactly_one_parent_chapter(graph):
    """Same-titled sections in different chapters (SECTION V – EXECUTE/ASSESS in
    Offense, Defense, Stability) must be separate nodes, not one merged node."""
    assert _one(graph, """
        MATCH (se:Section) WITH se, COUNT { (:Chapter)-[:HAS_SECTION]->(se) } AS n
        WHERE n <> 1 RETURN count(se)""") == 0


def test_every_subsection_has_exactly_one_parent_section(graph):
    assert _one(graph, """
        MATCH (su:Subsection) WITH su, COUNT { (:Section)-[:HAS_SUBSECTION]->(su) } AS n
        WHERE n <> 1 RETURN count(su)""") == 0


def test_hierarchy_never_crosses_documents(graph):
    assert _one(graph, """
        MATCH (d:Document)-[:HAS_CHAPTER]->(:Chapter)-[:HAS_SECTION]->(se:Section)
        WHERE se.source_file <> d.source_file RETURN count(se)""") == 0


def test_entities_are_per_document_and_linked_to_a_concept(graph):
    """An entity belongs to one document; cross-document identity goes through
    a :Concept, never through a shared :Entity node."""
    assert _one(graph, """
        MATCH (c:Chunk)-[:MENTIONS]->(e:Entity)
        WHERE c.source_file <> e.source_file RETURN count(*)""") == 0
    assert _one(graph, """
        MATCH (e:Entity) WHERE NOT (e)-[:INSTANCE_OF]->(:Concept) RETURN count(e)""") == 0


def test_every_chunk_hangs_off_the_hierarchy(graph):
    assert _one(graph, """
        MATCH (c:Chunk) WHERE NOT ()-[:HAS_CHUNK]->(c) RETURN count(c)""") == 0


# --- Stage 3: cross-echelon links ---------------------------------------------

def _echelon_rank():
    import json
    from config import MANIFEST_PATH, ECHELON_ORDER
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        # Manuals above the order (aviation brigade / branch-wide) get no rank;
        # a link touching one of them fails the lookup below, as it should.
        return {d["file"]: ECHELON_ORDER.index(d["echelon"]) for d in json.load(f)
                if d["echelon"] in ECHELON_ORDER}


def test_subordinate_echelon_goes_one_level_down(graph):
    rank = _echelon_rank()
    for r in graph._run("""MATCH (a:Document)-[:SUBORDINATE_ECHELON]->(b:Document)
                           RETURN a.source_file AS a, b.source_file AS b"""):
        assert rank[r["b"]] == rank[r["a"]] + 1, (r["a"], r["b"])


def test_decomposes_into_links_adjacent_echelons_with_evidence(graph):
    """Every DECOMPOSES_INTO edge goes from a heading of one manual to a heading
    of the manual exactly one echelon below, passed the confidence gate, and
    carries a quote from each side (the graph must not invent structure)."""
    from preprocessing.build_echelon_links import DECOMPOSES_MIN_CONFIDENCE
    rank = _echelon_rank()
    rows = graph._run("""MATCH (a)-[r:DECOMPOSES_INTO]->(b)
                         RETURN a.source_file AS a, b.source_file AS b,
                                r.confidence AS c, r.evidence_parent AS ep,
                                r.evidence_child AS ec,
                                (a:Section OR a:Subsection) AND (b:Section OR b:Subsection) AS headings""")
    for r in rows:
        assert r["headings"]
        assert rank[r["b"]] == rank[r["a"]] + 1, (r["a"], r["b"])
        assert r["c"] >= DECOMPOSES_MIN_CONFIDENCE
        assert r["ep"] and r["ec"]
