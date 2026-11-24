"""Bilingual CLI chat over the doctrine corpus.

Run from the project root:
    python -m server.chat

Commands:
    /help     show this help
    /docs     list documents in the corpus
    /tree     show the table-of-contents tree
    /graph    show knowledge-graph status (node/edge counts)
    /sources  show what the last answer searched for
    /scope    /scope battalion | company | platoon -> search from that echelon
              down (that level and every level below it); /scope off to clear
    /exit     quit
"""
import os
import sys

# Make sure UTF-8 output works on Windows terminals (Hebrew + en-dashes).
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

from config import CHROMA_DIR

HELP = """\
Commands:
  /help     show this help
  /docs     list documents in the corpus
  /tree     show the table-of-contents tree
  /graph    show knowledge-graph status (node/edge counts)
  /sources  show what the last answer searched for
  /scope X  search from echelon X down (battalion | company | platoon);
            /scope off clears it. Answers come back per echelon, top-down.
  /exit     quit
Ask any question in Hebrew or English. The assistant answers only from the
corpus and cites document > chapter > section > page."""


def preflight():
    if not os.path.isdir(CHROMA_DIR):
        print("No vector store found (./chroma_db).")
        print("Run ingestion first:\n    python -m preprocessing.ingest")
        sys.exit(1)
    from dotenv import load_dotenv
    load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        sys.exit("ERROR: ANTHROPIC_API_KEY is not set in .env")
    if not os.environ.get("OPENAI_API_KEY", "").strip():
        sys.exit("ERROR: OPENAI_API_KEY is not set in .env")
    # Neo4j is optional at chat time — the retriever degrades to vector-only if
    # it's unreachable — so only note its status, never block startup.
    if not os.environ.get("NEO4J_PASSWORD", "").strip():
        print("[graph] NEO4J_PASSWORD not set — running vector-only "
              "(Stage-1 behavior).")


def main():
    preflight()
    # Imported after preflight so config errors surface with clean messages.
    from server.rag_agent import DoctrineAgent, DoctrineRetriever

    agent = DoctrineAgent()
    retriever = DoctrineRetriever()

    print("=" * 60)
    print("  Doctrine RAG — ask about the corpus (Hebrew / English)")
    print("  Type /help for commands, /exit to quit.")
    print("=" * 60)
    scope = None  # /scope <echelon>: top-down search from that echelon

    while True:
        try:
            user = input("\n\033[1myou>\033[0m ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nbye.")
            break

        if not user:
            continue

        if user in ("/exit", "/quit"):
            print("bye.")
            break
        if user == "/help":
            print(HELP)
            continue
        if user == "/docs":
            for d in retriever.list_documents():
                print(f"  - {d['title']} [{d['branch']}/{d['echelon']}, "
                      f"{d['language']}]  ({d['file']})")
            continue
        if user == "/tree":
            print(retriever.browse_hierarchy())
            continue
        if user == "/graph":
            if retriever.graph is None:
                print("  graph: OFFLINE (vector-only search).")
            else:
                try:
                    nodes, rels = retriever.graph.counts()
                    print("  graph: ONLINE")
                    print("    nodes:", ", ".join(f"{k}={v}" for k, v in nodes.items())
                          or "(none)")
                    print("    edges:", ", ".join(f"{k}={v}" for k, v in rels.items())
                          or "(none)")
                except Exception as e:
                    print(f"  graph: error reading counts: {e}")
            continue
        if user.startswith("/scope"):
            arg = user[len("/scope"):].strip().lower()
            if arg in ("", "off", "none"):
                scope = None
                print("  scope: off (the assistant decides which echelons to search)")
            elif retriever.echelons_from(arg):
                scope = arg
                print("  scope: " + " > ".join(retriever.echelons_from(arg)))
            else:
                print("  unknown echelon. Use one of: "
                      + ", ".join(retriever.echelons_from("battalion")))
            continue
        if user == "/sources":
            if not agent.last_sources:
                print("  (no searches recorded yet)")
            else:
                for s in agent.last_sources:
                    tool = s.get("tool", "search_doctrine")
                    print(f"  - [{tool}] {s.get('query', '')}")
            continue

        # Normal question -> stream the agent's answer.
        print("\n\033[1massistant>\033[0m ", end="", flush=True)
        try:
            question = (f"[Search scope: from {scope} down]\n{user}" if scope else user)
            for token in agent.ask_stream(question):
                print(token, end="", flush=True)
            print()
        except Exception as e:
            print(f"\n[error: {e}]")


if __name__ == "__main__":
    main()
