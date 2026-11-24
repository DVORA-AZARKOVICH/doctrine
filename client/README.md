# Doctrine Library — web client

React + TypeScript (Vite) UI for the doctrine agent. It streams one agent run
and shows the answer next to how it was retrieved: the agent's tool calls, the
passages placed in each manual's table of contents (animated, top-down by
echelon), and the run as a 3D knowledge graph when the graph layer was used.

## Run

```bash
# 1. API (project root)
./venv/Scripts/python.exe -m uvicorn server.api:app --port 8000

# 2. client
cd client
npm install
npm run dev          # http://localhost:5173, /api proxied to :8000
npm run dev:mock     # no server, no API credit: replays a demo run
```

The composer has two run modes (remembered per browser, default retrieval):

- **שליפה בלבד / retrieval** — `POST /api/retrieve`, no Claude. Fixed rules
  instead of the agent: with a scope, `search_echelon_hierarchy` from that
  echelon down, else `search_doctrine`; then `query_graph` on the longest
  graph concept named verbatim in the question (English names only, so a
  Hebrew question usually gets no graph step, though graph-expanded hits
  still show). Cost: one OpenAI embedding per search. No written answer: the
  reading page lists the passages per echelon.
- **Claude Code · שיחה / session** — `POST /api/session-ask`, no API credit.
  The question is queued in `bridge/inbox/`; an open Claude Code session
  that watches the queue answers it with `python -m server.bridge`
  (search / graph / answer), and the server streams `bridge/outbox/<id>.jsonl`
  back. Works only while such a session is listening; not the measured
  research agent, so not for evaluation.
- **סוכן מלא / agent** — `POST /api/ask`, a full agent run (several Claude
  calls per question, the same cost as one CLI question).

Mock mode costs nothing: its passages and graph
rows are real corpus data exported from Chroma / Neo4j, but its vector scores
and its answer text are illustrative, and the UI labels it "מצב דמו".

`npm test` runs the domain tests; `npm run typecheck`; `npm run build`.

## Layers

```
src/api/         wire contract + transports            (no React)
  types.ts         mirrors server/api.py and the retriever's hit dict
  DoctrineClient   the one interface the UI depends on
  httpClient.ts    fetch + SSE (POST /api/ask)
  mockClient.ts    replays fixtures/demo-data.json
src/tools/       what each agent tool means            (no React)
  registry.ts      ToolDescriptor: layer, label, icon, describe(input), parse(output)
  builtin.ts       the seven tools of server/rag_agent.py
src/domain/      pure state and derived models          (unit-tested)
  trace.ts         event stream -> RunState reducer, selectors
  hierarchy.ts     hits -> document > chapter > section > subsection > page tree
  knowledgeGraph.ts steps -> nodes/links (query, passage, section, manual, entity)
src/hooks/       React glue: useAsk, useCorpus, client context, theme vars
src/components/  views; styles are CSS modules over styles/tokens.css
```

Dependencies only point down the list: components use hooks and domain, the
domain uses the tool registry and API types, nothing below knows about React.

## Extending

- **New agent tool**: `registerTool({...})` in `tools/builtin.ts`. Without it
  the tool still appears in the trail (fallback descriptor, raw text).
  A tool that returns hits (`kind: "hits"`) shows up in the hierarchy,
  the graph and the sources with no other change.
- **New view**: derive what it needs from `RunState` in `domain/`, add a
  component, and add a tab in `TracePanel` gated on `layersUsed()`.
- **New backend / transport**: implement `DoctrineClient` and return it from
  `createClient()` in `api/index.ts`.
- **New echelon**: add it to `domain/echelons.ts` and a `--ech-<id>` colour in
  `styles/tokens.css` (light and both dark blocks).
- **Theme**: all colours, fonts and radii are CSS variables in `tokens.css`.

## Server contract

`server/api.py` streams `DoctrineAgent.ask_events()` as SSE:
`tool_call {id, tool, input}`, `tool_result {id, content, data}`,
`token {text}`, then `done` or `error {message}`. `data` is the tool's JSON
output parsed server-side (null for text tools like `browse_hierarchy`).
