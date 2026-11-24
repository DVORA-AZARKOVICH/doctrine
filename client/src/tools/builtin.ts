import type {
  BattleDrill, CorpusDocument, EchelonGroup, GraphQueryResult, Hit,
} from "@/api/types";
import { echelonLabel } from "@/domain/echelons";
import { registerTool, type ToolResult } from "./registry";

/** The seven tools of server/rag_agent.py (TOOLS). */

const str = (v: unknown) => (typeof v === "string" ? v : "");
const text = (raw: string): ToolResult => ({ kind: "text", text: raw });

registerTool({
  name: "search_doctrine",
  layer: "vector",
  label: "חיפוש סמנטי",
  icon: "search",
  describe: (i) => {
    const filters = [
      i.echelon && `${echelonLabel(str(i.echelon))}${i.include_subordinates ? " ומטה" : ""}`,
      i.content_type && str(i.content_type).replace("_", " "),
      i.source && str(i.source),
    ].filter(Boolean);
    return `“${str(i.query)}”${filters.length ? ` · ${filters.join(" · ")}` : ""}`;
  },
  parse: (data, raw) => (Array.isArray(data) ? { kind: "hits", hits: data as Hit[] } : text(raw)),
});

registerTool({
  name: "search_echelon_hierarchy",
  layer: "hierarchy",
  label: "חיפוש לאורך שרשרת הפיקוד",
  icon: "ladder",
  describe: (i) => `“${str(i.query)}” · מ${echelonLabel(str(i.top_echelon))} ומטה`,
  parse: (data, raw) =>
    Array.isArray(data) ? { kind: "groups", groups: data as EchelonGroup[] } : text(raw),
});

registerTool({
  name: "query_graph",
  layer: "graph",
  label: "שאילתת גרף ידע",
  icon: "graph",
  describe: (i) =>
    i.entity ? `ישות: ${str(i.entity)}`
      : i.section ? `סעיף: ${str(i.section)}`
        : `פרק: ${str(i.chapter)}`,
  parse: (data, raw) =>
    data && typeof data === "object" && !Array.isArray(data)
      ? { kind: "graph", graph: data as GraphQueryResult }
      : text(raw),
});

registerTool({
  name: "browse_hierarchy",
  layer: "hierarchy",
  label: "עיון בתוכן העניינים",
  icon: "tree",
  describe: (i) => [str(i.source), str(i.chapter)].filter(Boolean).join(" › ") || "כל הקורפוס",
  parse: (_d, raw) => text(raw),
});

registerTool({
  name: "get_section",
  layer: "hierarchy",
  label: "שליפת פרק מלא",
  icon: "book",
  describe: (i) => [str(i.source), str(i.chapter), str(i.section)].filter(Boolean).join(" › "),
  parse: (_d, raw) => text(raw),
});

registerTool({
  name: "list_documents",
  layer: "catalog",
  label: "קטלוג המסמכים",
  icon: "shelf",
  describe: () => "המסמכים בקורפוס",
  parse: (data, raw) =>
    Array.isArray(data) ? { kind: "documents", documents: data as CorpusDocument[] } : text(raw),
});

registerTool({
  name: "list_battle_drills",
  layer: "catalog",
  label: "אינדקס תרגולות קרב",
  icon: "drill",
  describe: (i) => str(i.source) || "כל התרגולות",
  parse: (data, raw) =>
    Array.isArray(data) ? { kind: "drills", drills: data as BattleDrill[] } : text(raw),
});
