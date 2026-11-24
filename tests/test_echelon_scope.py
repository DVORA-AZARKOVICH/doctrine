"""Echelon hierarchy: "search from echelon X down" and the filters it builds.

Pure logic on the manifest, no API calls, no Chroma, no Neo4j.

Run from the project root:
    venv/Scripts/python.exe -m pytest tests
"""
import json

from config import MANIFEST_PATH, ECHELON_ORDER
from server.rag_agent import DoctrineRetriever


def _retriever():
    # Skip __init__ (it needs API keys and the stores); only the manifest is used.
    r = DoctrineRetriever.__new__(DoctrineRetriever)
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        r.manifest = json.load(f)
    return r


def test_manifest_echelons_are_all_in_the_order():
    echelons = {d["echelon"] for d in _retriever().manifest}
    assert echelons <= set(ECHELON_ORDER), echelons - set(ECHELON_ORDER)


def test_battalion_down_covers_all_three_levels_top_first():
    assert _retriever().echelons_from("battalion") == ["battalion", "company", "platoon"]


def test_company_down_excludes_battalion():
    assert _retriever().echelons_from("company") == ["company", "platoon"]


def test_platoon_down_is_platoon_only():
    """'tank' is in the order but no manual covers it, so it is not listed."""
    assert _retriever().echelons_from("platoon") == ["platoon"]


def test_unknown_echelon_gives_nothing():
    assert _retriever().echelons_from("brigade") == []
    assert _retriever().echelons_from("") == []


def test_list_filter_becomes_in_clause():
    where = DoctrineRetriever._build_where(
        {"echelon": ["company", "platoon"], "content_type": "battle_drill"})
    assert where == {"$and": [{"echelon": {"$in": ["company", "platoon"]}},
                              {"content_type": "battle_drill"}]}


def test_single_filter_unchanged():
    assert DoctrineRetriever._build_where({"echelon": "company", "source_file": None}) \
        == {"echelon": "company"}


def test_battalion_words_are_recognized_in_hebrew_and_english():
    r = _retriever()
    assert r._query_echelons("מה עושה הגדוד בהתקפה?") == {"battalion"}
    assert r._query_echelons("battalion XO duties") == {"battalion"}
