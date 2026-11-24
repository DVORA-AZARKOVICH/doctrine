import { useEffect, useMemo, useRef, useState } from "react";
import ForceGraph3D, { type ForceGraphMethods, type LinkObject, type NodeObject } from "react-force-graph-3d";
import { CanvasTexture, Sprite, SpriteMaterial, SRGBColorSpace } from "three";
import type { CorpusDocument } from "@/api";
import { echelonLabel } from "@/domain/echelons";
import {
  buildKnowledgeGraph, type GraphLink, type GraphLinkKind, type GraphNode, type GraphNodeKind,
} from "@/domain/knowledgeGraph";
import type { ToolStep } from "@/domain/trace";
import { useCssVars, usePrefersReducedMotion } from "@/hooks/useTheme";
import styles from "./KnowledgeGraphView.module.css";

type N = NodeObject<GraphNode>;
type L = LinkObject<GraphNode, GraphLink>;

const COLOR_VARS = [
  "ink", "ink-3", "paper", "card", "brass", "kg-query", "kg-entity", "kg-reference", "kg-link",
  "ech-battalion", "ech-company", "ech-platoon", "ech-tank", "font-body",
] as const;

const SIZE: Record<GraphNodeKind, number> = {
  query: 7, document: 9, section: 3.5, passage: 2.2, entity: 3.2, reference: 2,
};

const KIND_LABEL: Record<GraphNodeKind, string> = {
  query: "שאילתה", document: "מדריך", section: "סעיף", passage: "עמוד", entity: "מושג", reference: "הפניה",
};

const LINK_LABEL: Record<GraphLinkKind, string> = {
  retrieved: "נשלף (וקטורי)", expanded: "נשלף דרך הגרף", part_of: "חלק מ־",
  relation: "יחס", defined_in: "מוגדר ב־", references: "מפנה ל־",
};

/**
 * The run's knowledge graph in 3D: drag to orbit, scroll to zoom, click a node
 * for its details. Positions persist across updates, so new results grow
 * into the existing graph instead of re-shuffling it.
 */
export default function KnowledgeGraphView({ steps, documents }: { steps: ToolStep[]; documents: CorpusDocument[] }) {
  const graph = useMemo(() => buildKnowledgeGraph(steps, documents), [steps, documents]);
  const vars = useCssVars(COLOR_VARS);
  const reduced = usePrefersReducedMotion();
  const fg = useRef<ForceGraphMethods<N, L> | undefined>(undefined);
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 600, h: 460 });
  const [selected, setSelected] = useState<GraphNode | null>(null);

  // Reuse node objects by id so the simulation keeps their positions.
  const nodeCache = useRef(new Map<string, N>());
  const data = useMemo(() => {
    const nodes = graph.nodes.map((n) => {
      const prev = nodeCache.current.get(n.id);
      const next = prev ? Object.assign(prev, n) : ({ ...n } as N);
      nodeCache.current.set(n.id, next);
      return next;
    });
    return { nodes, links: graph.links.map((l) => ({ ...l }) as L) };
  }, [graph]);

  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) =>
      setSize({ w: entry.contentRect.width, h: Math.max(380, Math.min(620, entry.contentRect.width * 0.78)) }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const nodeColor = (n: GraphNode): string => {
    if (n.kind === "query") return vars["kg-query"];
    if (n.kind === "entity") return vars["kg-entity"];
    if (n.kind === "reference") return vars["kg-reference"];
    const key = `ech-${n.echelon}` as (typeof COLOR_VARS)[number];
    return vars[key] || vars["ink-3"];
  };

  const linkColor = (l: GraphLink): string =>
    l.kind === "expanded" || l.kind === "relation" ? vars.brass : vars["kg-link"];

  const label = (n: GraphNode) =>
    n.kind === "query" ? `“${truncate(n.label, 28)}”`
      : n.kind === "document" ? `${echelonLabel(n.echelon ?? "")} · ${n.label}`
        : truncate(n.label, 26);

  return (
    <div className={styles.view}>
      <div ref={box} className={styles.stage}>
        <ForceGraph3D<GraphNode, GraphLink>
          ref={fg}
          graphData={data}
          width={size.w}
          height={size.h}
          backgroundColor="rgba(0,0,0,0)"
          showNavInfo={false}
          nodeRelSize={4}
          nodeVal={(n) => SIZE[n.kind]}
          nodeColor={nodeColor}
          nodeOpacity={0.92}
          nodeResolution={20}
          nodeLabel={(n) => `${KIND_LABEL[n.kind]}: ${n.detail ?? n.label}`}
          nodeThreeObjectExtend
          nodeThreeObject={(n) =>
            n.kind === "passage" ? new Sprite() : makeLabel(label(n), vars.ink, vars["font-body"], n.kind === "document" || n.kind === "query")}
          linkColor={linkColor}
          linkOpacity={0.5}
          linkWidth={(l) => (l.kind === "relation" || l.kind === "expanded" ? 1.1 : 0.4)}
          linkLabel={(l) => [l.label ?? LINK_LABEL[l.kind], l.detail].filter(Boolean).join(" — ")}
          linkDirectionalArrowLength={(l) => (l.kind === "relation" ? 3 : 0)}
          linkDirectionalArrowRelPos={0.92}
          linkDirectionalParticles={(l) => (reduced ? 0 : l.kind === "expanded" || l.kind === "relation" ? 3 : l.kind === "retrieved" ? 1 : 0)}
          linkDirectionalParticleWidth={1.6}
          linkDirectionalParticleColor={linkColor}
          linkDirectionalParticleSpeed={0.006}
          cooldownTicks={120}
          onEngineStop={() => fg.current?.zoomToFit(600, 40)}
          onNodeClick={(n) => {
            setSelected(n);
            const d = 90;
            const r = 1 + d / Math.hypot(n.x ?? 1, n.y ?? 1, n.z ?? 1);
            fg.current?.cameraPosition({ x: (n.x ?? 0) * r, y: (n.y ?? 0) * r, z: (n.z ?? 0) * r }, { x: n.x ?? 0, y: n.y ?? 0, z: n.z ?? 0 }, 900);
          }}
        />
      </div>

      <div className={styles.side}>
        {selected ? (
          <section className={styles.detail} aria-live="polite">
            <p className={styles.kind}>{KIND_LABEL[selected.kind]}</p>
            <h3 dir="auto">{selected.label}</h3>
            {selected.detail && <p dir="auto" className={styles.detailText}>{selected.detail}</p>}
            <RelationsOf node={selected} links={graph.links} nodes={graph.nodes} />
            <button type="button" className={styles.clear} onClick={() => { setSelected(null); fg.current?.zoomToFit(600, 40); }}>
              חזרה לתצוגה המלאה
            </button>
          </section>
        ) : (
          <p className={styles.hint}>גררו לסיבוב, גללו לזום, לחצו על צומת לפרטים.</p>
        )}
        <dl className={styles.legend}>
          <Legend swatch={vars["kg-query"]} label="שאילתת הסוכן" />
          <Legend swatch={vars["ech-battalion"]} label="גדוד" />
          <Legend swatch={vars["ech-company"]} label="פלוגה" />
          <Legend swatch={vars["ech-platoon"]} label="מחלקה" />
          <Legend swatch={vars["kg-entity"]} label="מושג (Entity)" />
          <Legend swatch={vars.brass} label="קשת גרף / הרחבה" line />
        </dl>
        <p className={styles.counts}>
          {graph.nodes.length} צמתים · {graph.links.length} קשתות
        </p>
      </div>
    </div>
  );
}

function RelationsOf({ node, links, nodes }: { node: GraphNode; links: GraphLink[]; nodes: GraphNode[] }) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const id = (end: GraphLink["source"]) => (typeof end === "string" ? end : (end as unknown as GraphNode).id);
  const rows = links
    .filter((l) => l.kind === "relation" && (id(l.source) === node.id || id(l.target) === node.id))
    .slice(0, 8);
  if (!rows.length) return null;
  return (
    <ul className={styles.relations}>
      {rows.map((l, i) => (
        <li key={i}>
          <span className="ltr">{byId.get(id(l.source))?.label}</span>
          <strong className="ltr"> {l.label} </strong>
          <span className="ltr">{byId.get(id(l.target))?.label}</span>
          {l.detail && <q className="ltr" dir="ltr">{truncate(l.detail, 140)}</q>}
        </li>
      ))}
    </ul>
  );
}

function Legend({ swatch, label, line }: { swatch: string; label: string; line?: boolean }) {
  return (
    <div className={styles.legendRow}>
      <dt style={{ background: swatch }} data-line={line || undefined} aria-hidden="true" />
      <dd>{label}</dd>
    </div>
  );
}

function truncate(s: string, n: number) {
  return s.length > n ? `${s.slice(0, n - 1)}…` : s;
}

/** A camera-facing text label, drawn once to a canvas texture. */
function makeLabel(text: string, color: string, font: string, strong: boolean): Sprite {
  const px = 44;
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d")!;
  const family = font || "sans-serif";
  ctx.font = `${strong ? 700 : 500} ${px}px ${family}`;
  canvas.width = Math.ceil(ctx.measureText(text).width) + 24;
  canvas.height = px + 20;
  ctx.font = `${strong ? 700 : 500} ${px}px ${family}`;
  ctx.fillStyle = color;
  ctx.textBaseline = "middle";
  ctx.direction = "auto" as CanvasDirection;
  ctx.fillText(text, 12, canvas.height / 2);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  const sprite = new Sprite(new SpriteMaterial({ map: texture, depthWrite: false, transparent: true }));
  const h = strong ? 6 : 4.2;
  sprite.scale.set((canvas.width / canvas.height) * h, h, 1);
  sprite.position.y = strong ? 11 : 7;
  return sprite;
}
