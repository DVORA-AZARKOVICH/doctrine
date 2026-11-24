import type { DoctrineClient } from "./DoctrineClient";
import demoData from "./fixtures/demo-data.json";
import type {
  AgentEvent, AskRequest, CorpusDocument, EchelonGroup, GraphQueryResult, GraphStatus, Health,
} from "./types";

/**
 * Replays one recorded-shape run so the UI can be developed and demoed with no
 * server or API credit. The passages and graph rows in demo-data.json are real
 * corpus data (exported from Chroma / Neo4j); the vector scores and the answer
 * text are illustrative, and the answer says so.
 */

const DOCUMENTS: CorpusDocument[] = [
  { file: "atp3_90x5.pdf", title: "Combined Arms Battalion", branch: "armor", echelon: "battalion", language: "en" },
  { file: "atp3_90x1.pdf", title: "Armor and Mechanized Infantry Company Team", branch: "armor", echelon: "company", language: "en" },
  { file: "atp3-20-15.pdf", title: "Tank Platoon", branch: "armor", echelon: "platoon", language: "en" },
];

const GRAPH_STATUS: GraphStatus = {
  online: true,
  nodes: { Document: 2, Chunk: 790, Section: 79, Subsection: 261, Entity: 549, Concept: 415, Drill: 7 },
  edges: {},
};

const NARRATION = "אחפש את הנושא מהפלוגה ומטה, ואבדוק בגרף הידע את סוגי המשימות ההתקפיות.\n";

const ANSWER = `> **מצב דמו** — הקטעים והקשרים בגרף אמיתיים מהקורפוס; ניסוח התשובה הוא דוגמה.

## פלוגה — Company Team
משימות התקפיות נועדו להשמיד או להביס את האויב, ומאפשרות לצוות הפלוגתי ליצור ולשמר יוזמה ולבחור זמן ומקום שהאויב אינו מצפה להם.
*Armor and Mechanized Infantry Company Team › Chapter 2: Offense › Section I › עמ' 29*

תצורות ה־coil וה־herringbone הן תצורות ברמת המחלקה, לכוח נייח שצריך אבטחה של 360 מעלות.
*› Common Planning Considerations › עמ' 39*

## מחלקה — Tank Platoon
המדריך מציג את ביצוע כל המשימות ההתקפיות ברצף של חמישה שלבים, ומדגיש שהרצף נועד לדיון בלבד ושהשלבים חופפים.
*Tank Platoon › Chapter 3: Offense › Section II › Sequence of the Offense › עמ' 40*

## איך הרמות מתחברות
מפקד המחלקה מפתח את תוכנית התמרון כך שתתאים לכוונת המפקד **ותתמוך בתמרון הפלוגה** — זה הקשר היחיד בין הרמות שהטקסט עצמו מציין.
*Tank Platoon › Chapter 3 › Section III › Movement and Maneuver › עמ' 41*

בגרף הידע, *offensive task* מתפצל לארבעה סוגים: movement to contact, attack, exploitation, pursuit.`;

const wait = (ms: number, signal?: AbortSignal) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms);
    signal?.addEventListener("abort", () => {
      clearTimeout(t);
      reject(new DOMException("aborted", "AbortError"));
    }, { once: true });
  });

/** Splits text into streaming-sized pieces (a few words each). */
function tokens(text: string): string[] {
  return text.match(/\S+\s*|\s+/g) ?? [text];
}

export class MockDoctrineClient implements DoctrineClient {
  constructor(private readonly speed = 1) {}

  async health(): Promise<Health> {
    return { graph: true, heading_route: "lexical" };
  }

  async documents() {
    return DOCUMENTS;
  }

  async echelons() {
    return ["battalion", "company", "platoon"];
  }

  async graphStatus() {
    return GRAPH_STATUS;
  }

  async *ask(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    const ms = (n: number) => wait(n / this.speed, signal);
    for (const t of tokens(NARRATION)) {
      await ms(28);
      yield { type: "token", text: t };
    }
    yield* this.searches(request, signal);
    await ms(500);
    for (const t of tokens(ANSWER)) {
      await ms(22);
      yield { type: "token", text: t };
    }
    yield { type: "done" };
  }

  async *askSession(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    yield { type: "queued", id: "demo" };
    yield* this.ask(request, signal);
  }

  async *retrieve(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    yield* this.searches(request, signal);
    yield { type: "done" };
  }

  private async *searches(request: AskRequest, signal?: AbortSignal): AsyncIterable<AgentEvent> {
    const ms = (n: number) => wait(n / this.speed, signal);
    const top = request.scope ?? "company";

    const groups = (demoData.groups as EchelonGroup[]).filter(
      (g) => DOCUMENTS.findIndex((d) => d.echelon === g.echelon) >=
        DOCUMENTS.findIndex((d) => d.echelon === top),
    );
    const search = { query: "offense sequence and maneuver planning", top_echelon: top };
    yield { type: "tool_call", id: "demo_1", tool: "search_echelon_hierarchy", input: search };
    await ms(1400);
    yield { type: "tool_result", id: "demo_1", content: JSON.stringify(groups), data: groups };

    const graph = demoData.graph as GraphQueryResult;
    yield { type: "tool_call", id: "demo_2", tool: "query_graph", input: { entity: "offensive task" } };
    await ms(1100);
    yield { type: "tool_result", id: "demo_2", content: JSON.stringify(graph), data: graph };
  }
}
