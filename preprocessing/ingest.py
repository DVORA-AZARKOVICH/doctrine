"""Ingestion pipeline: PDF doctrine documents -> OpenAI embeddings -> ChromaDB.

Run once per document (idempotent), from the project root:
    python -m preprocessing.ingest            # ingest new manifest docs
    python -m preprocessing.ingest --rebuild  # wipe and re-ingest everything

Every chunk is stored with full hierarchical metadata (chapter / section /
subsection / breadcrumb / branch / echelon), so retrieval can filter and cite
precisely, and the same operation appearing in multiple documents is never
conflated.
"""
import os
import sys
import json
import argparse

from dotenv import load_dotenv
from openai import OpenAI
import chromadb

from config import (
    doc_path, MANIFEST_PATH, CHROMA_DIR, COLLECTION_NAME,
    EMBED_MODEL, EMBED_BATCH, CHUNK_MAX_TOKENS, CHUNK_OVERLAP,
    FRONT_MATTER_TITLES, CONTEXT_CACHE_DIR,
)
from preprocessing.pdf_processor import PDFProcessor

load_dotenv()

# text-embedding-3-large price (USD per 1M tokens), for a rough cost estimate.
_PRICE_PER_1M = 0.13


def load_manifest() -> list:
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)


def get_clients():
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        sys.exit("ERROR: OPENAI_API_KEY is not set in .env")
    openai_client = OpenAI(api_key=api_key)
    chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
    return openai_client, chroma_client


def embed_batch(openai_client: OpenAI, texts: list) -> list:
    """Embed a list of strings with OpenAI, preserving order."""
    resp = openai_client.embeddings.create(model=EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]


def already_ingested(collection, source_file: str) -> bool:
    """True if any chunk from this source_file is already in the collection."""
    existing = collection.get(where={"source_file": source_file}, limit=1)
    return len(existing["ids"]) > 0


def ingest_document(openai_client, collection, doc_meta: dict,
                    contextual: bool = False) -> dict:
    pdf_path = doc_path(doc_meta["file"])
    if not os.path.exists(pdf_path):
        print(f"  ! SKIP: file not found: {pdf_path}")
        return {"chunks": 0, "tokens": 0}

    processor = PDFProcessor(pdf_path)
    chunks = list(processor.chunk_document(
        doc_meta, max_tokens=CHUNK_MAX_TOKENS, overlap=CHUNK_OVERLAP,
        exclude_titles=FRONT_MATTER_TITLES,
    ))
    if not chunks:
        print(f"  ! No chunks produced for {doc_meta['file']}")
        return {"chunks": 0, "tokens": 0}

    # Contextual Retrieval: prepend an LLM-written context to each chunk before
    # embedding. The ORIGINAL chunk text is still stored as the document, so
    # citations quote the source verbatim; only the embedded vector changes.
    if contextual:
        from preprocessing.contextualize import contextualize_chunks
        chapter_texts = {c["title"]: c["text"] for c in processor.get_chapters()}
        print("  contextualizing chunks with Claude (cached chapter prefix)...")
        cache_path = os.path.join(CONTEXT_CACHE_DIR, doc_meta["file"] + ".json")
        chunks = list(contextualize_chunks(chunks, chapter_texts,
                                           cache_path=cache_path))

    total_tokens = 0
    for start in range(0, len(chunks), EMBED_BATCH):
        batch = chunks[start:start + EMBED_BATCH]
        # Embed the contextual text when available; store the raw text as the doc.
        embed_texts = [c.get("contextual_text", c["text"]) for c in batch]
        raw_texts = [c["text"] for c in batch]
        embeddings = embed_batch(openai_client, embed_texts)
        total_tokens += sum(len(t) for t in embed_texts) // 4

        metadatas = []
        for c in batch:
            md = dict(c["metadata"])
            if contextual:
                md["context"] = c.get("context", "")
                md["contextual"] = True
            metadatas.append(md)

        collection.add(
            ids=[c["metadata"]["chunk_id"] for c in batch],
            documents=raw_texts,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        print(f"    embedded {min(start + EMBED_BATCH, len(chunks))}/{len(chunks)} chunks")

    return {"chunks": len(chunks), "tokens": total_tokens}


def main():
    parser = argparse.ArgumentParser(description="Ingest doctrine PDFs into ChromaDB.")
    parser.add_argument("--rebuild", action="store_true",
                        help="Delete the collection and re-ingest everything.")
    parser.add_argument("--contextual", action="store_true",
                        help="Contextual Retrieval: prepend an LLM-written context "
                             "to each chunk before embedding (needs ANTHROPIC_API_KEY).")
    args = parser.parse_args()

    if args.contextual and not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        sys.exit("ERROR: --contextual needs ANTHROPIC_API_KEY in .env")

    openai_client, chroma_client = get_clients()

    if args.rebuild:
        try:
            chroma_client.delete_collection(COLLECTION_NAME)
            print("Rebuild: existing collection deleted.")
        except Exception:
            pass

    collection = chroma_client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )

    manifest = load_manifest()
    print(f"Manifest: {len(manifest)} document(s).\n")

    grand_chunks = 0
    grand_tokens = 0
    for doc_meta in manifest:
        name = doc_meta["file"]
        print(f"Document: {name}  [{doc_meta.get('branch')}/{doc_meta.get('echelon')}]")
        if not args.rebuild and already_ingested(collection, name):
            print("  = already ingested, skipping (use --rebuild to force)\n")
            continue
        stats = ingest_document(openai_client, collection, doc_meta,
                                contextual=args.contextual)
        grand_chunks += stats["chunks"]
        grand_tokens += stats["tokens"]
        print(f"  -> {stats['chunks']} chunks ingested\n")

    est_cost = grand_tokens / 1_000_000 * _PRICE_PER_1M
    print("=" * 50)
    print(f"Done. Total new chunks: {grand_chunks}")
    print(f"Collection now holds: {collection.count()} chunks")
    print(f"Estimated embedding cost this run: ${est_cost:.4f}")


if __name__ == "__main__":
    main()
