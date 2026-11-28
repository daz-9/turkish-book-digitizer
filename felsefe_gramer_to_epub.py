"""Convert T.D.K. Felsefe ve Gramer Terimleri (1942) to a polished EPUB and dataset."""

from __future__ import annotations

import argparse
import base64
import csv
import html
import json
import re
import statistics
import urllib.error
import urllib.request
from pathlib import Path

import pymupdf
from ebooklib import epub

from vision_to_epub import (
    VISION_ENDPOINT,
    append_dehyphenated,
    get_access_token,
    make_chapter,
    resolve_project_id,
)


DEFAULT_PDF = "Felsefe ve Gramer Terimleri (Unknown) (Z-Library).pdf"
CACHE_DIR_NAME = ".vision_cache_fgt"

BLANK_PAGES = {100, 178, 260, 278, 280, 298, 311}

SECTIONS = [
    # (slug, title, start_page, end_page, lang_order)
    ("felsefe_tr_osm_fr", "Felsefe Terimleri: Türkçe – Osmanlıca – Fransızca", 7, 98, ("tr", "osm", "fr")),
    ("felsefe_osm_fr_tr", "Felsefe Terimleri: Osmanlıca – Fransızca – Türkçe", 101, 176, ("osm", "fr", "tr")),
    ("felsefe_fr_osm_tr", "Felsefe Terimleri: Fransızca – Osmanlıca – Türkçe", 179, 258, ("fr", "osm", "tr")),
    ("gramer_tr_osm_fr", "Gramer Terimleri: Türkçe – Osmanlıca – Fransızca", 261, 277, ("tr", "osm", "fr")),
    ("gramer_osm_tr_fr", "Gramer Terimleri: Osmanlıca – Türkçe – Fransızca", 281, 296, ("osm", "tr", "fr")),
    ("gramer_fr_osm_tr", "Gramer Terimleri: Fransızca – Osmanlıca – Türkçe", 299, 310, ("fr", "osm", "tr")),
]


def extract_positioned_lines(annotation: dict) -> list[dict]:
    """Extract sorted lines with relative x0 indentation from Cloud Vision bounding boxes."""
    if not annotation.get("pages"):
        return []

    page = annotation["pages"][0]
    width = float(page.get("width") or 1)
    height = float(page.get("height") or 1)

    words: list[tuple[float, float, float, float, str]] = []
    for block in page.get("blocks", []):
        for para in block.get("paragraphs", []):
            for word in para.get("words", []):
                text = "".join(s.get("text", "") for s in word.get("symbols", [])).strip()
                if not text:
                    continue
                verts = word.get("boundingBox", {}).get("vertices", [])
                if not verts:
                    continue
                xs = [float(v.get("x", 0)) for v in verts]
                ys = [float(v.get("y", 0)) for v in verts]
                words.append((min(xs), max(xs), min(ys), max(ys), text))

    if not words:
        return []

    heights = [y1 - y0 for _, _, y0, y1, _ in words if y1 > y0]
    med_h = statistics.median(heights) if heights else 14.0
    y_tol = max(med_h * 0.55, 6.0)

    words.sort(key=lambda w: ((w[2] + w[3]) / 2.0, w[0]))
    lines_words: list[list[tuple[float, float, float, float, str]]] = []
    line_cys: list[float] = []

    for w in words:
        cy = (w[2] + w[3]) / 2.0
        if not lines_words or abs(cy - line_cys[-1]) > y_tol:
            lines_words.append([w])
            line_cys.append(cy)
        else:
            lines_words[-1].append(w)
            line_cys[-1] = sum((x[2] + x[3]) / 2.0 for x in lines_words[-1]) / len(lines_words[-1])

    out: list[dict] = []
    for lw in lines_words:
        lw.sort(key=lambda w: w[0])
        line_str = " ".join(w[4] for w in lw)
        line_str = re.sub(r"\s+([,.;:!?\]*])", r"\1", line_str)
        line_str = re.sub(r"([\[])\s+", r"\1", line_str)
        x0_rel = round(lw[0][0] / width, 4)
        cy_rel = round(sum((w[2] + w[3]) / 2.0 for w in lw) / (len(lw) * height), 4)
        out.append({"x0": x0_rel, "cy": cy_rel, "text": line_str.strip()})
    return out


def ocr_batch_positioned(
    token: str,
    project_id: str,
    batch_items: list[tuple[int, bytes]],
) -> dict[int, list[dict]]:
    """Send up to 16 pages to Cloud Vision and return positioned lines per page."""
    requests_payload = [
        {
            "image": {"content": base64.b64encode(png_bytes).decode("ascii")},
            "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
            "imageContext": {"languageHints": ["tr", "fr"]},
        }
        for _, png_bytes in batch_items
    ]
    body = json.dumps({"requests": requests_payload}).encode("utf-8")
    req = urllib.request.Request(
        VISION_ENDPOINT,
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "x-goog-user-project": project_id,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Vision API HTTP {exc.code}: {err_body[:500]}") from exc

    results: dict[int, list[dict]] = {}
    for (page_idx, _), item in zip(batch_items, data.get("responses", [])):
        if "error" in item:
            raise RuntimeError(f"Page {page_idx} Vision API error: {item['error']}")
        ann = item.get("fullTextAnnotation", {})
        results[page_idx] = extract_positioned_lines(ann)
    return results


def clean_onsoz_pages(page_lines: dict[int, list[dict]]) -> tuple[list[str], str]:
    """Merge pages 1–4 (Önsöz) into clean paragraphs and signature."""
    lines: list[str] = []
    for idx in range(1, 5):
        for item in page_lines.get(idx, []):
            t = item["text"].strip()
            if not t:
                continue
            if idx == 1 and t.upper() in {"ÖNSÖZ", "ONSOZ"}:
                continue
            if item["cy"] < 0.09 and re.fullmatch(r"\d{1,2}", t):
                continue
            if re.fullmatch(r"[.\-_,;:|]+", t):
                continue
            lines.append(t)

    sig = ""
    if lines and "Türk Dil Kurumu" in lines[-1]:
        sig = lines.pop()

    joined = ""
    for ln in lines:
        joined = append_dehyphenated(joined, ln)
    joined = re.sub(r"^ÖNSÖZ\s+", "", joined)
    joined = re.sub(r"<<\s*", "«", joined)
    joined = re.sub(r"\s*>>", "»", joined)
    joined = re.sub(r"\(\s+", "(", joined)
    joined = re.sub(r"\s+\)", ")", joined)
    joined = re.sub(r"\s+", " ", joined).strip()
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ«])", joined)
    paras: list[str] = []
    chunk: list[str] = []
    for s in sentences:
        chunk.append(s.strip())
        if len(chunk) >= 4:
            paras.append(" ".join(chunk))
            chunk = []
    if chunk:
        paras.append(" ".join(chunk))
    return paras, sig


def clean_notes_pages(page_lines: dict[int, list[dict]]) -> list[str]:
    """Merge pages 5–6 (editorial footnote and asterisk legend)."""
    lines: list[str] = []
    for idx in (5, 6):
        for item in page_lines.get(idx, []):
            t = item["text"].strip()
            if not t:
                continue
            up = t.upper()
            if idx == 5 and (
                "FELSEFE TERİMLERİ" in up
                or ("TÜRKÇE" in up and "OSMANLICA" in up and "FRANSIZCA" in up)
            ):
                continue
            if re.fullmatch(r"[_\-—–.]{2,}", t):
                continue
            lines.append(t)

    items: list[str] = []
    for ln in lines:
        if re.match(r"^(\[\*\]|\(\s*\*+\s*\)|Listede geçen)", ln):
            items.append(ln)
        elif items:
            items[-1] = append_dehyphenated(items[-1], ln)
        else:
            items.append(ln)

    cleaned: list[str] = []
    for it in items:
        s = re.sub(r"\s+", " ", it).strip()
        s = re.sub(r"«\s*<\s*", "«", s)
        s = re.sub(r"\(\s*(\*+)\s*\)", r"(\1)", s)
        if s and not re.fullmatch(r"[.\-_,;:|]+", s):
            cleaned.append(s)
    return cleaned


def extract_section_entries(
    slug: str,
    title: str,
    start_page: int,
    end_page: int,
    lang_order: tuple[str, str, str],
    page_lines: dict[int, list[dict]],
) -> list[dict[str, str]]:
    """Reconstruct hanging-indent dictionary entries across a section's pages."""
    raw_entries: list[str] = []

    for page_idx in range(start_page, end_page + 1):
        items = page_lines.get(page_idx, [])
        if not items:
            continue

        # Filter out top page numbers, stray punctuation, and single-letter section headings
        body_items: list[dict] = []
        for item in items:
            t = item["text"].strip()
            if not t:
                continue
            if item["cy"] < 0.095 and re.fullmatch(r"[\dIVXivx]{1,4}", t):
                continue
            if re.fullmatch(r"\d{1,3}", t) and (item["cy"] < 0.11 or item["cy"] > 0.90):
                continue
            if re.fullmatch(r"[A-ZÇĞİÖŞÜ]", t):
                continue
            if re.fullmatch(r"[.\-_,;:|']+", t):
                continue
            body_items.append(item)

        if not body_items:
            continue

        # Estimate this page's flush-left margin (20th percentile of x0)
        x0s = sorted(it["x0"] for it in body_items)
        left_margin = x0s[max(0, len(x0s) // 5)]

        for item in body_items:
            t = item["text"].strip()
            is_indented = (item["x0"] - left_margin) > 0.032

            # Cross-page continuation: indented line, or starts lowercase, or prev ends with '-'
            prev = raw_entries[-1] if raw_entries else ""
            if raw_entries and (
                is_indented
                or t[0].islower()
                or (prev.endswith("-") and not prev.endswith((" —", " -")))
                or prev.endswith(("—", ","))
            ):
                raw_entries[-1] = append_dehyphenated(prev, t)
            else:
                raw_entries.append(t)

    col_split_pat = re.compile(r"(?<=[a-zçğıöşüâîû*\)])\s+(?=[A-ZÇĞİÖŞÜÂÎÛ])")
    records: list[dict[str, str]] = []
    for entry in raw_entries:
        # Normalize separators while preserving '...' placeholders and '1 - sense' markers
        text = re.sub(r"\s+", " ", entry).strip()
        text = re.sub(r"[\s'·]+$", "", text)
        text = re.sub(r"\s*[-—–_·]*\.{3,}[-—–_·]*\s*", " — ... — ", text)
        text = re.sub(r"\s*[—–_·]+\s*", " — ", text)
        text = re.sub(r"\s*-{2,}\s*", " — ", text)
        text = re.sub(r"(?<!\d)\s+-\s+", " — ", text)
        text = re.sub(r"(?:\s*—\s*){2,}", " — ", text)
        text = text.strip(" —-")

        parts = [re.sub(r"^-\s+", "", p.strip()) for p in text.split(" — ") if p.strip()]

        # Recover missed em-dash between columns using lowercase -> Uppercase boundary
        if len(parts) == 2 and "Bak" not in text:
            p0, p1 = parts
            if col_split_pat.search(p1):
                a, b = col_split_pat.split(p1, maxsplit=1)
                parts = [p0, a.strip(), b.strip()]
            elif col_split_pat.search(p0):
                a, b = col_split_pat.split(p0, maxsplit=1)
                parts = [a.strip(), b.strip(), p1]
            text = " — ".join(parts)

        col_map = {"tr": "", "osm": "", "fr": ""}
        for i, lang in enumerate(lang_order):
            if i < len(parts):
                col_map[lang] = parts[i]
        # If there were extra '—' inside definitions, keep remaining parts joined in the last column
        if len(parts) > 3:
            col_map[lang_order[2]] = " — ".join(parts[2:])

        records.append(
            {
                "section": slug,
                "headword": parts[0] if parts else text,
                "tr": col_map["tr"],
                "osm": col_map["osm"],
                "fr": col_map["fr"],
                "raw_entry": text,
            }
        )
    return records


def format_entry_html(rec: dict[str, str], lang_order: tuple[str, str, str]) -> str:
    """Format a 3-language terminology entry cleanly for EPUB."""
    has_all_three = all(rec.get(k) for k in lang_order)
    parts: list[str] = []
    for i, lang in enumerate(lang_order):
        val = rec.get(lang, "")
        if not val:
            continue
        esc = html.escape(val)
        if i == 0:
            parts.append(f"<strong>{esc}</strong>")
        elif lang == "fr" and has_all_three:
            parts.append(f"<em>{esc}</em>")
        else:
            parts.append(esc)

    if not parts:
        return f'<p class="entry">{html.escape(rec["raw_entry"])}</p>'
    return f'<p class="entry">{" — ".join(parts)}</p>'


def build_epub_and_export(
    page_lines: dict[int, list[dict]],
    cover_png: bytes | None,
    output_epub: Path,
    export_dir: Path | None,
) -> int:
    """Assemble the polished EPUB and optionally export JSON/CSV datasets."""
    book = epub.EpubBook()
    book.set_identifier("tdk-felsefe-ve-gramer-terimleri-1942")
    book.set_title("Felsefe ve Gramer Terimleri")
    book.set_language("tr")
    book.add_author("Türk Dil Kurumu (T.D.K.)")

    if cover_png:
        book.set_cover("cover.png", cover_png)

    css = epub.EpubItem(
        uid="style_default",
        file_name="style/default.css",
        media_type="text/css",
        content="""
body {
    font-family: Georgia, "Times New Roman", serif;
    line-height: 1.5;
    margin: 1.2em;
}
h1, h2 {
    text-align: center;
    margin-top: 0.8em;
    margin-bottom: 0.8em;
}
h1.section-heading {
    font-size: 1.45em;
    border-bottom: 1px solid #888;
    padding-bottom: 0.35em;
    margin-bottom: 0.9em;
}
.title-page {
    text-align: center;
    margin-top: 2em;
}
.title-page .org {
    letter-spacing: 0.15em;
    font-weight: bold;
    margin-bottom: 1.5em;
}
.title-page .subjects {
    margin: 1.5em auto;
    line-height: 1.6;
}
.title-page .imprint {
    margin-top: 2em;
    line-height: 1.6;
}
p.prose {
    text-indent: 1.2em;
    margin: 0.45em 0;
    text-align: justify;
}
p.signature {
    text-align: right;
    font-style: italic;
    margin-top: 1.2em;
}
p.note {
    margin: 0.5em 0;
}
p.entry {
    margin: 0.28em 0;
    padding-left: 1.4em;
    text-indent: -1.4em;
}
""".strip().encode("utf-8"),
    )
    book.add_item(css)

    chapters: list[epub.EpubHtml] = []

    title_html = """<div class="title-page">
  <p class="org">T. D. K.</p>
  <h1>FELSEFE ve GRAMER TERİMLERİ</h1>
  <p class="subjects">Ahlâk · Eğitbilim · Estetik · Fizikötesi<br/>Gramer · Mantık · Ruhbilim · Toplumbilim</p>
  <p class="imprint">İstanbul — Cumhuriyet Basımevi<br/>1942</p>
</div>"""
    chapters.append(make_chapter("Kapak / Künye", "00_kunye.xhtml", title_html, css))

    paras, sig = clean_onsoz_pages(page_lines)
    if paras:
        body = "<h1>Önsöz</h1>\n" + "\n".join(f'<p class="prose">{html.escape(p)}</p>' for p in paras)
        if sig:
            body += f'\n<p class="signature">{html.escape(sig)}</p>'
        chapters.append(make_chapter("Önsöz", "01_onsoz.xhtml", body, css))

    notes = clean_notes_pages(page_lines)
    if notes:
        body = "<h1>Açıklamalar ve İmler</h1>\n" + "\n".join(
            f'<p class="note">{html.escape(n)}</p>' for n in notes
        )
        chapters.append(make_chapter("Açıklamalar ve İmler", "02_aciklamalar.xhtml", body, css))

    all_records: list[dict[str, str]] = []
    for idx, (slug, title, start_p, end_p, lang_order) in enumerate(SECTIONS, start=1):
        recs = extract_section_entries(slug, title, start_p, end_p, lang_order, page_lines)
        all_records.extend(recs)
        entry_htmls = [format_entry_html(r, lang_order) for r in recs]
        body = f'<h1 class="section-heading">{html.escape(title)}</h1>\n' + "\n".join(entry_htmls)
        chapters.append(make_chapter(title, f"sec_{idx:02d}_{slug}.xhtml", body, css))

    for chap in chapters:
        book.add_item(chap)

    book.toc = tuple(chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", *chapters]
    epub.write_epub(str(output_epub), book)

    if export_dir:
        export_dir.mkdir(parents=True, exist_ok=True)
        stem = "felsefe_ve_gramer_terimleri_1942"
        (export_dir / f"{stem}.json").write_text(
            json.dumps(all_records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        fieldnames = ["section", "headword", "tr", "osm", "fr", "raw_entry"]
        with (export_dir / f"{stem}.csv").open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_records)

    return len(all_records)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Convert Felsefe ve Gramer Terimleri (1942) to EPUB via Cloud Vision."
    )
    parser.add_argument("--pdf", default=DEFAULT_PDF, help="Input PDF path.")
    parser.add_argument("--output", default="Felsefe ve Gramer Terimleri.epub", help="Output EPUB path.")
    parser.add_argument("--project", help="GCP project ID.")
    parser.add_argument("--dpi", type=int, default=200, help="Render DPI (default: 200).")
    parser.add_argument("--batch-size", type=int, default=16, help="Images per Vision API request (max 16).")
    parser.add_argument("--export-dir", help="Optional directory to export JSON/CSV dataset.")
    parser.add_argument("--pages", help="Optional 0-based page selection (e.g. 20,150).")
    parser.add_argument("--no-cache", action="store_true", help="Ignore existing cache files for selected pages.")
    args = parser.parse_args()

    pdf_path = Path(args.pdf)
    output_epub = Path(args.output)
    cache_dir = Path(CACHE_DIR_NAME)
    cache_dir.mkdir(exist_ok=True)

    doc = pymupdf.open(pdf_path)
    total_pages = len(doc)
    if args.pages:
        target_pages = [int(p.strip()) for p in args.pages.split(",")]
    else:
        target_pages = [i for i in range(total_pages) if i not in BLANK_PAGES]

    print(
        f"PDF: {pdf_path.name} ({total_pages} pages). Processing {len(target_pages)} non-blank page(s)...",
        flush=True,
    )
    cover_png = doc[0].get_pixmap(dpi=args.dpi).tobytes("png")

    page_lines: dict[int, list[dict]] = {}
    uncached: list[int] = []
    for idx in target_pages:
        cf = cache_dir / f"page_{idx:04d}.json"
        if cf.exists() and not args.no_cache:
            data = json.loads(cf.read_text(encoding="utf-8"))
            if "lines" in data:
                page_lines[idx] = data["lines"]
                continue
        uncached.append(idx)

    if uncached:
        project_id = resolve_project_id(args.project)
        token = get_access_token()
        for start in range(0, len(uncached), args.batch_size):
            batch_indices = uncached[start : start + args.batch_size]
            batch_items = [
                (idx, doc[idx].get_pixmap(dpi=args.dpi).tobytes("png"))
                for idx in batch_indices
            ]
            results = ocr_batch_positioned(token, project_id, batch_items)
            for idx, lines in results.items():
                page_lines[idx] = lines
                (cache_dir / f"page_{idx:04d}.json").write_text(
                    json.dumps({"page": idx, "lines": lines}, ensure_ascii=False),
                    encoding="utf-8",
                )
            print(f"Progress: {len(page_lines)}/{len(target_pages)} pages", flush=True)
    else:
        print(f"All pages loaded from {CACHE_DIR_NAME} (0 API calls).", flush=True)

    if not args.pages:
        count = build_epub_and_export(
            page_lines,
            cover_png,
            output_epub,
            Path(args.export_dir) if args.export_dir else None,
        )
        print(f"Saved EPUB: {output_epub} ({count} dictionary entries)", flush=True)
    else:
        for idx in target_pages:
            print(f"\n=== Page {idx} ({len(page_lines[idx])} lines) ===")
            for item in page_lines[idx]:
                print(f"  [{item['x0']:.3f}, {item['cy']:.3f}] {item['text']}")


if __name__ == "__main__":
    main()
