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
    """Armor manuals are one echelon each, all in the order. Aviation manuals
    may sit above it (brigade, branch-wide) but what they cover below brigade
    is in the order."""
    m = _retriever().manifest
    armor = {d["echelon"] for d in m if d["branch"] == "armor"}
    assert armor <= set(ECHELON_ORDER), armor - set(ECHELON_ORDER)
    covered = {e for d in m for e in d.get("echelons_covered", [])} - {"brigade"}
    assert covered <= set(ECHELON_ORDER), covered - set(ECHELON_ORDER)


def test_battalion_down_covers_all_three_levels_top_first():
    assert _retriever().echelons_from("battalion") == ["battalion", "company", "platoon"]


def test_company_down_excludes_battalion():
    assert _retriever().echelons_from("company") == ["company", "platoon"]


def test_platoon_down_is_platoon_only():
    """'tank' is in the order but no manual covers it, so it is not listed."""
    assert _retriever().echelons_from("platoon") == ["platoon"]


def test_unknown_echelon_gives_nothing():
    assert _retriever().echelons_from("division") == []
    assert _retriever().echelons_from("") == []


def test_brigade_is_not_in_the_top_down_order():
    """brigade is only the aviation brigade manual's own level; it is not in
    ECHELON_ORDER, so 'from the brigade down' does not pull in the armor manuals."""
    assert _retriever().echelons_from("brigade") == ["brigade"]


def test_branch_limits_the_top_down_levels():
    r = _retriever()
    assert r.echelons_from("battalion", "armor") == ["battalion", "company", "platoon"]
    assert r.echelons_from("battalion", "aviation") == ["battalion"]


def test_echelon_filter_matches_armor_manual_exactly():
    """For the one-echelon armor manuals the file scope is the old echelon filter."""
    r = _retriever()
    assert r._files_for(echelon="company", branch="armor") == {"atp3_90x1.pdf"}
    assert r._files_for(echelon="platoon", branch="armor") == {"atp3-20-15.pdf"}


def test_multi_echelon_aviation_manuals_match_each_level_they_cover():
    r = _retriever()
    company = r._files_for(echelon="company")
    assert {"atp3_90x1.pdf", "fm3-04-126.pdf", "fm3-04-113.pdf"} <= company
    assert "fm3-04-111.pdf" not in company
    assert r._files_for(echelon="brigade") == {"fm3-04.pdf", "fm3-04-111.pdf"}


def test_branch_and_source_scopes():
    r = _retriever()
    assert r._files_for(branch="aviation") == {
        "fm3-04.pdf", "fm3-04-111.pdf", "fm3-04-126.pdf", "fm3-04-113.pdf"}
    assert r._files_for(branch="Armor") == {"atp3-20-15.pdf", "atp3_90x1.pdf", "atp3_90x5.pdf"}
    assert r._files_for(source=["fm3-04.pdf"]) == {"fm3-04.pdf"}
    assert r._files_for() is None
    assert r._files_for(branch="armor", source="fm3-04.pdf") == set()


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
