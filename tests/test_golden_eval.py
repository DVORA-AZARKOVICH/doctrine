"""Tests for the golden-set metric itself — a metric bug inflates every number
built on it (it did: page-only matching counted the company manual's p.44 as a
hit for a platoon question)."""
from evaluations.code.eval_retrieval_golden import gold_set, evaluate, summarize


class FakeRetriever:
    """Returns a fixed hit list, so the metric is tested without Chroma."""

    def __init__(self, hits):
        self.hits = hits

    def search_doctrine(self, query, n_results=5):
        return [{"source_file": f, "page_number": p} for f, p in self.hits][:n_results]


def test_legacy_gold_pages_default_to_the_platoon_manual():
    q = {"gold_pages": [44, 45]}
    assert gold_set(q) == {("atp3-20-15.pdf", 44), ("atp3-20-15.pdf", 45)}


def test_gold_doc_and_multi_document_formats():
    assert gold_set({"gold_doc": "atp3_90x1.pdf", "gold_pages": [41]}) == {("atp3_90x1.pdf", 41)}
    q = {"gold": [{"file": "atp3_90x1.pdf", "pages": [41]},
                  {"file": "atp3-20-15.pdf", "pages": [44]}]}
    assert gold_set(q) == {("atp3_90x1.pdf", 41), ("atp3-20-15.pdf", 44)}


def test_same_page_in_another_document_is_not_a_hit():
    q = {"id": "t", "language": "en", "question": "?", "gold_pages": [44]}
    rows = evaluate(FakeRetriever([("atp3_90x1.pdf", 44)]), [q], k=5)
    assert rows[0]["recall_at_k"] == 0.0
    assert rows[0]["hit_at_1"] is False


def test_recall_mrr_and_precision():
    q = {"id": "t", "language": "en", "question": "?", "set": "cross",
         "gold": [{"file": "a.pdf", "pages": [1, 2]}, {"file": "b.pdf", "pages": [3]}]}
    hits = [("x.pdf", 9), ("a.pdf", 1), ("a.pdf", 1), ("b.pdf", 3)]
    row = evaluate(FakeRetriever(hits), [q], k=5)[0]
    assert row["recall_at_k"] == round(2 / 3, 3)    # a:1 and b:3 of {a:1, a:2, b:3}
    assert row["reciprocal_rank"] == 0.5            # first relevant hit at rank 2
    assert row["precision_at_k"] == 0.75            # 3 of 4 hits relevant
    assert row["set"] == "cross"
    assert summarize([row])["n"] == 1
