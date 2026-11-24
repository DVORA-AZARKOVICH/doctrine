"""Regression tests for the hierarchy layer (pdf_processor).

Each test pins a bug that silently corrupted breadcrumbs or labels before it
was fixed. They run on the real manuals in docs/ — deterministic, no API calls,
no database.

Run from the project root:
    venv/Scripts/python.exe -m pytest tests
"""
import os
import re
from collections import defaultdict

import pytest

from config import doc_path, FRONT_MATTER_TITLES, CHUNK_MAX_TOKENS, CHUNK_OVERLAP
from preprocessing.pdf_processor import PDFProcessor, classify_content_type

PLATOON = {"file": "atp3-20-15.pdf", "title": "Tank Platoon",
           "branch": "armor", "echelon": "platoon", "language": "en"}
COMPANY = {"file": "atp3_90x1.pdf", "title": "Armor and Mechanized Infantry Company Team",
           "branch": "armor", "echelon": "company", "language": "en"}
BATTALION = {"file": "atp3_90x5.pdf", "title": "Combined Arms Battalion",
             "branch": "armor", "echelon": "battalion", "language": "en"}


def _processor(meta):
    path = doc_path(meta["file"])
    if not os.path.exists(path):
        pytest.skip(f"{meta['file']} not in docs/")
    return PDFProcessor(path)


def _chunks(meta):
    return list(_processor(meta).chunk_document(
        meta, max_tokens=CHUNK_MAX_TOKENS, overlap=CHUNK_OVERLAP,
        exclude_titles=FRONT_MATTER_TITLES))


@pytest.fixture(scope="module")
def platoon_chunks():
    return _chunks(PLATOON)


@pytest.fixture(scope="module")
def company_chunks():
    return _chunks(COMPANY)


@pytest.fixture(scope="module")
def battalion_chunks():
    return _chunks(BATTALION)


# --- printed-Contents fallback ------------------------------------------------

def test_battalion_without_any_outline_is_rebuilt_from_page_labels():
    """ATP 3-90.5 ships with NO bookmarks. Level-1 parts come from the running
    page labels ("3-1" / "Chapter 3", "A-1" / "Appendix A", "Glossary-1"), then
    the printed Contents gives the 3-level tree (8 chapters / 39 sections /
    163 subsections). The garbled date header must not glue onto titles."""
    p = _processor(BATTALION)
    assert p.doc.get_toc() == []
    toc = p.get_toc()
    levels = defaultdict(int)
    for lvl, _, _ in toc:
        levels[lvl] += 1
    assert levels[1] == 15 and levels[2] == 39 and levels[3] == 163
    assert [1, "Chapter 3: Offense", 101] in toc
    assert [1, "Appendix A: Breaching Operations", 309] in toc
    assert [1, "Glossary", 323] in toc
    assert [3, "COMMAND POST LAYOUT", 57] in toc  # was prefixed by the garbled date
    assert not [t for _, t, _ in toc if re.search(r"[\x00-\x1f]", t)]


def test_battalion_chunk_count_is_stable(battalion_chunks):
    assert len(battalion_chunks) == 674
    assert {c["metadata"]["echelon"] for c in battalion_chunks} == {"battalion"}
    assert not [c for c in battalion_chunks
                if c["metadata"]["chapter"].startswith(("Glossary", "References", "Index"))]


# Aviation manuals: chunk count and a fingerprint of the chunk-id sequence. The
# contexts and entities in cache/ were written for exactly these ids
# (cache/PROVENANCE_<file>.json), so a chunking change must fail here first.
AVIATION_CHUNKS = {
    "fm3-04.pdf": (200, "abc3fc7e961961e950a38f3897c57d7e03342805"),
    "fm3-04-111.pdf": (473, "6f65d1d1bc63d333625228f56821c56e7a3703ad"),
    "fm3-04-126.pdf": (537, "76ef4213eaae079d5de3c6f58fe598706e907f34"),
    "fm3-04-113.pdf": (444, "e5f93e4c1e8106f3c8d49d24b46f30ee36f5e296"),
}


@pytest.mark.parametrize("file", sorted(AVIATION_CHUNKS))
def test_aviation_chunk_ids_are_stable(file):
    import hashlib
    count, sha1 = AVIATION_CHUNKS[file]
    chunks = _chunks({"file": file, "title": file, "branch": "aviation",
                      "echelon": "battalion", "language": "en"})
    ids = [c["metadata"]["chunk_id"] for c in chunks]
    assert len(ids) == count
    assert hashlib.sha1("\n".join(ids).encode()).hexdigest() == sha1
    assert not [c for c in chunks
                if c["metadata"]["chapter"].startswith(("Glossary", "References", "Index"))]


def test_company_flat_outline_is_rebuilt_from_printed_contents():
    """The company PDF has 15 chapter-only bookmarks; the tree must come from
    its printed Contents instead (8 chapters / 39 sections / 137 subsections)."""
    p = _processor(COMPANY)
    assert not any(lvl > 1 for lvl, _, _ in p.doc.get_toc())  # the raw outline is flat
    toc = p.get_toc()
    levels = defaultdict(int)
    for lvl, _, _ in toc:
        levels[lvl] += 1
    assert levels[2] == 39
    assert levels[3] == 137
    assert [3, "ACTIONS ON CONTACT", 41] in toc  # printed 2-13 -> PDF p.41
    assert [1, "Chapter 2: Offense", 29] in toc


def test_figure_captions_never_become_subsections():
    """The Figures list follows the Contents with the same 'c-n' refs."""
    toc = _processor(COMPANY).get_toc()
    assert not [t for _, t, _ in toc if t.startswith("FIGURE")]


def test_contents_page_headers_do_not_leak_into_titles():
    toc = _processor(COMPANY).get_toc()
    assert not [t for _, t, _ in toc if "ATP 3-90.1" in t or "JANUARY" in t]


def test_platoon_keeps_its_own_pdf_outline():
    p = _processor(PLATOON)
    assert p.get_toc() == p.doc.get_toc()


def test_chunk_counts_are_stable(platoon_chunks, company_chunks):
    """chunk_id is the key shared by Chroma and Neo4j; a changed count means
    the stores would silently fall out of sync."""
    assert len(platoon_chunks) == 367
    assert len(company_chunks) == 423


# --- section / subsection assignment ------------------------------------------

def test_subsection_gets_its_toc_parent_not_the_page_section(company_chunks):
    """PROTECTION starts on p.94 before SECTION V begins on the same page; it
    belongs to SECTION IV (and must stay there on continuation pages)."""
    sections = {c["metadata"]["section"] for c in company_chunks
                if c["metadata"]["chapter"] == "Chapter 4: Stability"
                and c["metadata"]["subsection"] == "PROTECTION"}
    assert sections == {"SECTION IV – PLANNING CONSIDERATIONS"}


def test_each_subsection_has_one_parent_section(company_chunks, platoon_chunks):
    """Within a chapter a subsection title maps to one section, except titles the
    doctrine genuinely repeats under two sections."""
    genuinely_repeated = {("Chapter 5: Enabling Tasks and Activities", "PLANNING CONSIDERATIONS")}
    for chunks in (company_chunks, platoon_chunks):
        parents = defaultdict(set)
        for c in chunks:
            md = c["metadata"]
            if md["subsection"]:
                parents[(md["chapter"], md["subsection"])].add(md["section"])
        multi = {k for k, v in parents.items() if len(v) > 1} - genuinely_repeated
        assert not multi, multi


def test_leading_text_continues_previous_subsection():
    """Text above the first heading on a page continues the subsection from the
    previous page (p.44 opens with the tail of FORMS OF CONTACT)."""
    segs = _processor(PLATOON).page_segments(44)
    assert segs[0]["subsection"] == "FORMS OF CONTACT"
    assert any(s["subsection"] == "FIVE STEPS OF ACTIONS ON CONTACT" for s in segs)


# --- content_type ---------------------------------------------------------------

def test_actions_on_contact_is_never_a_battle_drill():
    """The doctrine contrasts the two; drill words in the text must not win
    over an ACTIONS ON CONTACT heading."""
    bc = "Chapter 2: Offense > SECTION I – CHARACTERISTICS OF THE OFFENSE > ACTIONS ON CONTACT"
    text = "elements conduct actions on contact ... react to contact ..."
    assert classify_content_type(bc, text) == "tactical_procedure"


def test_company_actions_on_contact_chunks_are_procedures(company_chunks):
    types = {c["metadata"]["content_type"] for c in company_chunks
             if c["metadata"]["subsection"] == "ACTIONS ON CONTACT"}
    assert types == {"tactical_procedure"}


def test_battle_drill_heading_still_wins():
    bc = "Chapter 3: Offense > SECTION V – EXECUTE/ASSESS > BATTLE DRILLS"
    assert classify_content_type(bc, "") == "battle_drill"
