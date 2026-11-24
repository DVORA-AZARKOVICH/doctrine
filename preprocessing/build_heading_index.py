"""Build the heading index for semantic routing (Stage 2.5).

One vector per :Section / :Subsection node that directly holds chunks — the
same nodes the lexical heading route can return chunks from. The embedded text
is the node's path in the TOC tree plus the opening sentence of its first chunk:

    "Chapter 4: Defense > SECTION II – ... > BATTLE POSITIONS. A battle
     position is a defensive location oriented on a likely enemy avenue ..."

so a paraphrased query ("defensive locations oriented on an avenue of
approach") can match a heading whose title shares no word with it. Vectors go
to a separate Chroma collection (HEADINGS_COLLECTION); metadata carries the
node key (source_file, chapter[, section], title) so search can pull the
node's chunks back out of the graph. Reads Neo4j, OpenAI embeddings only.

Run from the project root (needs Neo4j up and OPENAI_API_KEY):
    venv/Scripts/python.exe -m preprocessing.build_heading_index
"""
import os
import re

import chromadb
from dotenv import load_dotenv
from openai import OpenAI

from config import (
    CHROMA_DIR, COLLECTION_NAME, EMBED_MODEL, EMBED_BATCH, HEADINGS_COLLECTION,
)
from server.graph_store import GraphStore

load_dotenv()


def opening_sentence(title: str, texts) -> str:
    """First sentence after the heading. Of the chunks on the node's first page,
    use the one that prints the title (a page can hold the end of the previous
    subsection too); skip the title itself and the paragraph number ("4-16.")."""
    flat = [re.sub(r"\s+", " ", t or "").strip() for t in texts]
    key = re.sub(r"\s+", " ", title).strip().upper()
    text = next((t[t.upper().find(key) + len(key):] for t in flat if key in t.upper()),
                flat[0] if flat else "")
    text = re.sub(r"^[\s.:–-]*(\d+-\d+\.)?\s*", "", text)
    m = re.search(r"(.+?[.!?])(\s|$)", text)
    return (m.group(1) if m else text)[:300]


def main():
    graph = GraphStore()
    nodes = graph.heading_nodes()
    graph.close()
    print(f"{len(nodes)} Section/Subsection nodes with chunks")

    chroma = chromadb.PersistentClient(path=CHROMA_DIR)
    chunks = chroma.get_collection(COLLECTION_NAME)
    docs, metas, ids = [], [], []
    for i, n in enumerate(nodes):
        got = chunks.get(ids=n["first_chunk_ids"], include=["documents"])
        by_id = dict(zip(got["ids"], got["documents"]))
        texts = [by_id[c] for c in sorted(n["first_chunk_ids"]) if c in by_id]
        path = " > ".join(p for p in (n["chapter"], n["section"], n["title"]) if p)
        docs.append(f"{path}. {opening_sentence(n['title'], texts)}")
        metas.append({
            "level": n["level"], "source_file": n["source_file"],
            "chapter": n["chapter"], "section": n["section"] or "",
            "title": n["title"], "page_start": n["page_start"] or 0,
        })
        ids.append(f"h{i}")

    openai = OpenAI(api_key=os.environ["OPENAI_API_KEY"].strip())
    embeddings = []
    for b in range(0, len(docs), EMBED_BATCH):
        resp = openai.embeddings.create(model=EMBED_MODEL, input=docs[b:b + EMBED_BATCH])
        embeddings += [d.embedding for d in resp.data]

    try:
        chroma.delete_collection(HEADINGS_COLLECTION)
    except Exception:  # noqa: BLE001 — first build, nothing to delete
        pass
    col = chroma.create_collection(HEADINGS_COLLECTION, metadata={"hnsw:space": "cosine"})
    col.add(ids=ids, documents=docs, metadatas=metas, embeddings=embeddings)
    print(f"Indexed {col.count()} headings into '{HEADINGS_COLLECTION}'")


if __name__ == "__main__":
    main()
