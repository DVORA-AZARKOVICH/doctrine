import re
import fitz  # PyMuPDF
import tiktoken
from typing import List, Dict, Optional, Iterator

# Tokenizer used only for sizing chunks. cl100k is a reasonable, fast proxy for
# chunk-length control; exact token accounting for the LLM is not needed here.
_TOKENIZER = tiktoken.get_encoding("cl100k_base")


def _clean_text(text: str) -> str:
    """Fix common PyMuPDF encoding artifacts in this document family.

    The scanned/exported fonts render the em-dash separator and the curly
    apostrophe as the Unicode replacement char (�). Restore readable text
    so breadcrumbs and chunks are clean for both retrieval and citation.
    """
    # "SECTION I <?> TEXT REFERENCES" -> em dash;  "platoon<?>s" -> apostrophe
    text = text.replace("�", "’")  # default: treat as apostrophe
    # But a replacement char surrounded by spaces is a dash separator, not an apostrophe
    text = re.sub(r"\s’\s", " – ", text)
    return text


# Text-content markers that signal a chunk is describing a battle drill, even
# when its TOC heading (e.g. MOVEMENT) does not say "battle drill". The doctrine
# organizes drill descriptions under movement/formation headings, so we detect
# them by content.
_DRILL_TEXT_MARKERS = (
    "battle drill", "immediate action", "react to", "change formation",
    "actions on contact",  # the drill list references these
    "crew drill", "reaction drill",
)


def classify_content_type(breadcrumb: str, text: str = "") -> str:
    """Classify a chunk by its doctrinal nature (hybrid: heading + content).

    The doctrine distinguishes battle drills (immediate, rehearsed, reflexive
    reactions) from tactical procedures / actions on contact (which require
    analysis and a deliberate decision). Because drill *descriptions* in this
    document live under movement/formation headings rather than a "BATTLE DRILLS"
    heading, we look at both the breadcrumb AND the chunk text.

    Returns one of: "battle_drill", "tactical_procedure", "general".
    """
    b = (breadcrumb or "").lower()
    t = (text or "").lower()

    # 1. Heading says battle drills / combat formations.
    if "battle drill" in b or "combat formation" in b:
        return "battle_drill"

    # 2. Tactical procedures — deliberate, analyzed decisions. Checked BEFORE
    #    the text markers: a chunk under an ACTIONS ON CONTACT heading is a
    #    procedure even when its text says "actions on contact" + "react to"
    #    (the doctrine contrasts the two; tagging it a drill contradicts that).
    procedure_markers = (
        "actions on contact", "troop-leading", "troop leading",
        "procedure", "passage of lines", "sequence of",
    )
    if any(m in b for m in procedure_markers):
        return "tactical_procedure"

    # 3. Content markers — drill descriptions under other headings.
    #    Require a strong signal to avoid over-tagging passing mentions.
    drill_hits = sum(1 for m in _DRILL_TEXT_MARKERS if m in t)
    if "battle drill" in t or drill_hits >= 2:
        return "battle_drill"

    return "general"


# --- Printed-Contents fallback ------------------------------------------------
# Some manuals ship with a FLAT PDF outline (e.g. ATP 3-90.1: 15 chapter-only
# bookmarks titled just "Chapter 1"), which would leave every chunk with a bare
# "Chapter 1" breadcrumb and no Section/Subsection nodes in the graph. Their
# printed Contents pages still carry the full 3-level tree with "c-n" page
# refs, so we rebuild the outline from those.

_PAGE_REF = re.compile(r"[.\s]*\b(\d{1,2})-(\d{1,3})\s*$")
_SMALL_WORDS = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on",
                "or", "the", "to", "with"}


def _title_case(upper: str) -> str:
    """'ORGANIZATION AND CAPABILITIES' -> 'Organization and Capabilities'."""
    words = upper.lower().split()
    return " ".join(w if (i and w in _SMALL_WORDS) else w[:1].upper() + w[1:]
                    for i, w in enumerate(words))


def _norm_heading(text: str) -> str:
    """Normalize a heading for comparison/storage: single spaces, uppercase."""
    return re.sub(r"\s+", " ", text).strip().upper()


def toc_from_printed_contents(doc, outline) -> Optional[List[list]]:
    """Rebuild a 3-level [lvl, title, pdf_page] TOC from the printed Contents.

    `outline` is the PDF's own (flat) outline; its "Chapter N" bookmarks give
    each chapter's first PDF page, so printed page "c-n" maps to
    chapter_start[c] + n - 1. Non-chapter level-1 bookmarks (Cover, Preface,
    Glossary, ...) are kept as-is. Returns None if no usable Contents is found.
    """
    chapter_start = {}
    for lvl, title, page in outline:
        m = re.match(r"\s*Chapter\s+(\d+)\b", title)
        if lvl == 1 and m:
            chapter_start[int(m.group(1))] = page
    if not chapter_start:
        return None

    lines, done = [], False
    for i in range(min(12, doc.page_count)):
        text = _clean_text(doc.load_page(i).get_text("text"))
        if done or "Contents" not in text:
            continue
        for line in text.split("\n"):
            # The Figures/Tables lists follow the Contents and use the same
            # "c-n" refs — stop for good so captions never become subsections.
            if re.match(r"\s*(Figures|Tables)\s*$", line):
                done = True
                break
            lines.append(line.strip())

    # Running page headers/footers on the Contents pages ("Contents", "ii",
    # "ATP 3-90.1", "27 January 2016", "Page") must not glue onto titles.
    header = re.compile(r"(Contents|Page|[ivxl]+|ATP\s+\S+.*|\d{1,2}\s+\w+\s+\d{4})",
                        re.IGNORECASE)
    entries, pending, chap_no = [], "", None
    for line in lines:
        if not line or header.fullmatch(line):
            continue
        m = re.fullmatch(r"Chapter\s+(\d+)", line)
        if m:
            chap_no, pending = int(m.group(1)), ""
            continue
        if not re.search(r"\.{3,}|\s\d{1,2}-\d{1,3}\s*$", line):
            # A wrapped title line (no dot leader / page ref yet) — carry over.
            if pending or line.isupper():
                pending = f"{pending} {line}".strip()
            continue
        ref = _PAGE_REF.search(line)
        title = re.sub(r"\.{2,}.*$", "", f"{pending} {line}").strip()
        pending = ""
        if not ref or chap_no is None:
            continue  # PREFACE/GLOSSARY/... (roman or "Glossary-1" refs)
        c, n = int(ref.group(1)), int(ref.group(2))
        if c not in chapter_start:
            continue
        page = chapter_start[c] + n - 1
        title = _norm_heading(title)
        if c == chap_no and not any(e[0] == 1 and e[3] == c for e in entries):
            entries.append([1, f"Chapter {c}: {_title_case(title)}", page, c])
        elif title.startswith("SECTION"):
            entries.append([2, re.sub(r"^SECTION\s+([IVXL]+)\s*[–-]\s*",
                                      r"SECTION \1 – ", title), page, c])
        else:
            entries.append([3, title, page, c])

    if sum(1 for e in entries if e[0] > 1) < 5:
        return None
    toc = [[lvl, t, pg] for lvl, t, pg, _ in entries]
    # Keep the outline's non-chapter level-1 entries (front/back matter).
    toc += [list(e) for e in outline
            if e[0] == 1 and not re.match(r"\s*Chapter\s+\d", e[1])]
    toc.sort(key=lambda e: e[2])  # stable: same-page entries keep Contents order
    return toc


class PDFProcessor:
    """Reads a doctrine PDF and exposes its text and TOC hierarchy.

    Original helpers (extract_text_by_pages, get_chapters) are preserved. The
    hierarchy layer (build_toc_tree, chunk_document, get_toc_outline) is what the
    RAG pipeline relies on so every chunk knows where it sits in the Chapter ->
    Section -> Subsection tree.
    """

    def __init__(self, pdf_path: str):
        self.pdf_path = pdf_path
        self.doc = fitz.open(pdf_path)
        self._page_context: Optional[List[Dict[str, Optional[str]]]] = None
        self._toc: Optional[List[list]] = None
        self._parents: Optional[Dict[tuple, list]] = None

    def get_toc(self) -> List[list]:
        """The document's 3-level TOC. Uses the PDF outline, unless it is flat
        (no level-2/3 bookmarks), in which case the tree is rebuilt from the
        printed Contents pages (see toc_from_printed_contents)."""
        if self._toc is None:
            outline = self.doc.get_toc()
            toc = outline
            if not any(lvl > 1 for lvl, _, _ in outline):
                toc = toc_from_printed_contents(self.doc, outline) or outline
            self._toc = toc
        return self._toc

    # ---- Original helpers (kept) -------------------------------------------

    def extract_text_by_pages(self, start_page: int, end_page: int) -> str:
        extracted_text = ""
        for page_num in range(start_page - 1, end_page):
            if page_num < len(self.doc):
                page = self.doc.load_page(page_num)
                text = _clean_text(page.get_text("text"))
                extracted_text += f"\n--- PAGE {page_num + 1} ---\n{text}\n"
        return extracted_text

    def get_chapters(self) -> List[Dict[str, str]]:
        toc = self.get_toc()
        major_sections = [
            entry for entry in toc
            if entry[0] == 1 and ("Chapter" in entry[1] or "Appendix" in entry[1])
        ]
        chapters = []
        for i, (lvl, title, start_page) in enumerate(major_sections):
            end_page = (
                major_sections[i + 1][2] - 1
                if i + 1 < len(major_sections)
                else self.doc.page_count
            )
            if start_page <= end_page:
                text = self.extract_text_by_pages(start_page, end_page)
                chapters.append({"title": title, "text": text})
        return chapters

    # ---- Hierarchy layer ----------------------------------------------------

    def build_page_context(self) -> List[Dict[str, Optional[str]]]:
        """Map every physical page (1-based) to its position in the TOC tree.

        Returns a list indexed by (page_number - 1), each entry:
            {chapter, section, subsection, breadcrumb}
        A page inherits the most recent chapter/section/subsection heading that
        started on or before it. This is what lets a chunk on page 44 carry the
        breadcrumb "Chapter 3: Offense > SECTION V ... > FIVE STEPS OF ACTIONS
        ON CONTACT", so the same operation appearing under different chapters is
        never conflated.
        """
        if self._page_context is not None:
            return self._page_context

        toc = self.get_toc()
        # Clean titles once.
        entries = [(lvl, _clean_text(title).strip(), page) for lvl, title, page in toc]

        # For each level, record (page, title) transitions.
        current = {1: None, 2: None, 3: None}
        # Build per-page context by sweeping the TOC in order and filling pages.
        n_pages = self.doc.page_count
        page_ctx: List[Dict[str, Optional[str]]] = [
            {"chapter": None, "section": None, "subsection": None, "breadcrumb": None}
            for _ in range(n_pages)
        ]

        # Sort TOC by page then level so headings apply from their start page.
        events = sorted(entries, key=lambda e: (e[2], e[0]))
        ev_idx = 0
        for page in range(1, n_pages + 1):
            # Apply all TOC events that start on this page.
            while ev_idx < len(events) and events[ev_idx][2] == page:
                lvl, title, _ = events[ev_idx]
                if lvl in (1, 2, 3):
                    current[lvl] = title
                    # Starting a higher level resets deeper levels.
                    for deeper in range(lvl + 1, 4):
                        current[deeper] = None
                ev_idx += 1
            breadcrumb = " > ".join(
                [current[l] for l in (1, 2, 3) if current[l]]
            ) or None
            page_ctx[page - 1] = {
                "chapter": current[1],
                "section": current[2],
                "subsection": current[3],
                "breadcrumb": breadcrumb,
            }

        self._page_context = page_ctx
        return page_ctx

    def _page_subsection_starts(self):
        """Map each page (1-based) -> ordered list of L3 subsection titles that
        the TOC says start on that page. Used to split a page whose text contains
        several subsection headings (e.g. BATTLE DRILLS and MOVEMENT both begin
        on p.47) so each segment carries its own subsection, not just the last."""
        starts: Dict[int, List[str]] = {}
        for lvl, title, page in self.get_toc():
            if lvl == 3:
                starts.setdefault(page, []).append(_clean_text(title).strip())
        return starts

    def _section_for(self, chapter, subsection, page_num, fallback):
        """The SECTION a subsection sits under, from TOC order: the latest TOC
        occurrence of that subsection (same chapter) starting on or before
        page_num. Page context holds only the section in effect at the END of a
        page, so a subsection that starts (or continues) on a page where a later
        SECTION heading also starts (e.g. PROTECTION before SECTION V on p.94)
        would otherwise be filed under the wrong section."""
        if not subsection:
            return fallback
        if self._parents is None:
            self._parents, cur_ch, sec = {}, None, None
            for lvl, title, page in self.get_toc():
                title = _clean_text(title).strip()
                if lvl == 1:
                    cur_ch, sec = title, None
                elif lvl == 2:
                    sec = title
                elif lvl == 3:
                    self._parents.setdefault((cur_ch, title), []).append((page, sec))
        best = None
        for page, sec in self._parents.get((chapter, subsection), []):
            if page <= page_num and (best is None or page >= best[0]):
                best = (page, sec)
        return best[1] if best else fallback

    def page_segments(self, page_num: int) -> List[Dict[str, Optional[str]]]:
        """Split one page into subsection-labeled segments.

        Returns a list of {chapter, section, subsection, breadcrumb, text}. If the
        page contains in-text headings for the subsections the TOC says start
        there, the text is split at those headings so each segment gets its
        correct subsection. Otherwise the whole page is one segment carrying the
        inherited page context. This fixes the case where two subsections share a
        start page and the later one would otherwise overwrite the earlier.
        """
        page_ctx = self.build_page_context()
        ctx = page_ctx[page_num - 1]
        raw = _clean_text(self.doc.load_page(page_num - 1).get_text("text"))

        starts = self._page_subsection_starts().get(page_num, [])
        # Find the byte offset of each subsection heading line within this page.
        lines = raw.split("\n")
        # Build (offset, title) for headings that actually appear as a line here.
        heading_positions = []
        cursor = 0
        for line in lines:
            stripped = line.strip()
            for title in starts:
                if stripped == title:
                    heading_positions.append((cursor, title))
            cursor += len(line) + 1  # +1 for the newline
        # De-dup + sort by position.
        heading_positions = sorted(set(heading_positions))

        if not heading_positions:
            return [self._segment(ctx, ctx["subsection"], raw, page_num)]

        segments = []
        # Leading text before the first heading continues whatever subsection
        # was in effect at the START of this page, i.e. the previous page's
        # end state (this page's ctx already reflects headings further down).
        first_off = heading_positions[0][0]
        if raw[:first_off].strip():
            prev = page_ctx[page_num - 2] if page_num > 1 else ctx
            lead_ctx = prev if prev["chapter"] == ctx["chapter"] else ctx
            segments.append(self._segment(lead_ctx, lead_ctx["subsection"],
                                          raw[:first_off], page_num))
        # Each heading starts a new segment with its own subsection.
        for i, (off, title) in enumerate(heading_positions):
            end = (heading_positions[i + 1][0]
                   if i + 1 < len(heading_positions) else len(raw))
            segments.append(self._segment(ctx, title, raw[off:end], page_num))
        return [s for s in segments if s["text"]]

    def _segment(self, ctx, subsection, text, page_num):
        section = self._section_for(ctx["chapter"], subsection, page_num,
                                    ctx["section"])
        ctx = dict(ctx, section=section)
        parts = [ctx["chapter"], ctx["section"], subsection]
        breadcrumb = " > ".join(p for p in parts if p) or None
        return {
            "chapter": ctx["chapter"], "section": ctx["section"],
            "subsection": subsection, "breadcrumb": breadcrumb,
            "text": text.strip(),
        }

    def get_toc_outline(self, chapter_filter: Optional[str] = None) -> str:
        """Human-readable outline of the TOC tree (for the browse_hierarchy tool).

        If chapter_filter is given, only that chapter's subtree is returned.
        """
        toc = self.get_toc()
        lines: List[str] = []
        in_target = chapter_filter is None
        for lvl, title, page in toc:
            title = _clean_text(title).strip()
            if lvl == 1:
                if chapter_filter is not None:
                    in_target = chapter_filter.lower() in title.lower()
                if in_target:
                    lines.append(f"{title}  (p.{page})")
            elif in_target and lvl == 2:
                lines.append(f"  - {title}  (p.{page})")
            elif in_target and lvl == 3:
                lines.append(f"      * {title}  (p.{page})")
        return "\n".join(lines) if lines else "(no matching section found)"

    def chunk_document(
        self,
        doc_meta: Dict[str, str],
        max_tokens: int = 500,
        overlap: int = 50,
        exclude_titles: Optional[List[str]] = None,
    ) -> Iterator[Dict]:
        """Yield token-sized chunks, each carrying full hierarchical metadata.

        doc_meta comes from the manifest (source_file, title, branch, echelon,
        language). Each yielded chunk is:
            {"text": str, "metadata": {...}}
        where metadata merges doc_meta with the chunk's page + TOC breadcrumb +
        content_type. Chunking is segment-scoped: each page is first split into
        subsection-labeled segments (see page_segments), so a chunk carries the
        correct subsection even when several subsections share a start page (e.g.
        BATTLE DRILLS vs MOVEMENT on p.47), and its page citation stays exact.

        Each chunk's metadata includes content_type: "battle_drill",
        "tactical_procedure", or "general" (see classify_content_type), so the
        agent can filter to and reason about the doctrinal distinction.

        exclude_titles: chapter-title prefixes (case-insensitive) whose pages are
        front/back matter and should be skipped (cover, TOC, glossary, index,
        references, ...). Pages with no chapter context at all are also skipped,
        since real doctrine content always sits under a "Chapter"/"Appendix"
        heading. Pass None to keep everything.
        """
        page_ctx = self.build_page_context()
        exclude = [t.lower() for t in (exclude_titles or [])]
        step = max_tokens - overlap
        chunk_counter = 0

        for page_num in range(1, self.doc.page_count + 1):
            ctx = page_ctx[page_num - 1]

            # Front/back-matter filter: skip pages whose chapter title matches an
            # excluded prefix, and pages with no chapter context (cover/blank).
            chapter = (ctx["chapter"] or "").strip()
            if exclude:
                if not chapter:
                    continue
                if any(chapter.lower().startswith(pref) for pref in exclude):
                    continue

            for seg in self.page_segments(page_num):
                seg_text = seg["text"]
                if not seg_text:
                    continue
                breadcrumb = seg["breadcrumb"] or doc_meta.get("title", "")

                token_ids = _TOKENIZER.encode(seg_text)
                for start in range(0, len(token_ids), step):
                    window = token_ids[start:start + max_tokens]
                    if not window:
                        continue
                    chunk_text = _TOKENIZER.decode(window).strip()
                    if len(chunk_text) < 20:  # drop tiny fragments
                        continue

                    # Hybrid classification: heading + this chunk's own text.
                    content_type = classify_content_type(breadcrumb, chunk_text)

                    metadata = {
                        "source_file": doc_meta["file"],
                        "title": doc_meta.get("title", ""),
                        "branch": doc_meta.get("branch", ""),
                        "echelon": doc_meta.get("echelon", ""),
                        "language": doc_meta.get("language", "en"),
                        "page_number": page_num,
                        "chapter": seg["chapter"] or "",
                        "section": seg["section"] or "",
                        "subsection": seg["subsection"] or "",
                        "breadcrumb": breadcrumb,
                        "content_type": content_type,
                        "chunk_id": f"{doc_meta['file']}::p{page_num}::c{chunk_counter}",
                    }
                    chunk_counter += 1
                    yield {"text": chunk_text, "metadata": metadata}
