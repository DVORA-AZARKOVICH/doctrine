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
