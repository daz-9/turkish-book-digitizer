"""Convert Dil Encümeni İmlâ Lûgati (1928) to a polished bilingual EPUB and dataset."""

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


DEFAULT_PDF = "İmlâ lûgati - Dil Encümeni 1928.pdf"
CACHE_DIR_NAME = ".vision_cache_imla1928"

SKIP_PAGES = {0, 1, 2, 3, 5, 21, 391, 392, 393, 394, 395}

OTTOMAN_LETTERS = [
    ("ا", "Elif (ا)"),
    ("ب", "Be (ب)"),
    ("پ", "Pe (پ)"),
    ("ت", "Te (ت)"),
    ("ث", "Se (ث)"),
    ("ج", "Cim (ج)"),
    ("چ", "Çim (چ)"),
    ("ح", "Ha (ح)"),
    ("خ", "Hı (خ)"),
    ("د", "Dal (د)"),
    ("ذ", "Zel (ذ)"),
    ("ر", "Re (ر)"),
    ("ز", "Ze (ز)"),
    ("ژ", "Je (ژ)"),
    ("س", "Sin (س)"),
    ("ش", "Şın (ش)"),
    ("ص", "Sad (ص)"),
    ("ض", "Dad (ض)"),
    ("ط", "Tı (ط)"),
    ("ظ", "Zı (ظ)"),
    ("ع", "Ayın (ع)"),
    ("غ", "Gayın (غ)"),
    ("ف", "Fe (ف)"),
    ("ق", "Kaf (ق)"),
    ("ك", "Kef (ك)"),
    ("ل", "Lam (ل)"),
    ("م", "Mim (م)"),
    ("ن", "Nun (ن)"),
    ("و", "Vav (و)"),
    ("ه", "He (ه)"),
    ("ى", "Ye (ى)"),
]
OTTOMAN_LETTER_SET = {ch for ch, _ in OTTOMAN_LETTERS}
OTTOMAN_TITLE_MAP = dict(OTTOMAN_LETTERS)

ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
LATIN_RE = re.compile(r"[A-Za-zÇĞİÖŞÜçğıöşüâîûÂÎÛ]")


def is_table_page(page_idx: int) -> bool:
    return (22 <= page_idx <= 374) or (377 <= page_idx <= 390)


def extract_page_data(annotation: dict, table_mode: bool) -> dict:
    """Extract either prose lines or RTL 2-column bilingual (tr, osm) rows from Cloud Vision."""
    if not annotation.get("pages"):
        return {"lines": [], "rows": []}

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
                x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
                cx = (x0 + x1) / 2.0
                if table_mode and text == "|" and 0.45 * width <= cx <= 0.55 * width:
                    continue
                words.append((x0, x1, y0, y1, text))

    if not words:
        return {"lines": [], "rows": []}

    heights = [y1 - y0 for _, _, y0, y1, _ in words if y1 > y0]
    med_h = statistics.median(heights) if heights else 14.0
    y_tol = max(med_h * 0.55, 6.0)

    if not table_mode:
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
        lines: list[str] = []
        for lw in lines_words:
            lw.sort(key=lambda w: w[0])
            s = " ".join(w[4] for w in lw)
            s = re.sub(r"\s+([,.;:!?\)])", r"\1", s)
            s = re.sub(r"(\()\s+", r"\1", s)
            cy_rel = round(sum((w[2] + w[3]) / 2.0 for w in lw) / (len(lw) * height), 4)
            # Strip bottom page numbers in prose (e.g. "- VII -")
            if cy_rel > 0.90 and re.fullmatch(r"[\-—–\s]*[IVXivx\d]{1,5}[\-—–\s]*", s):
                continue
            lines.append(s.strip())
        return {"lines": lines, "rows": []}

    # Find vertical center gutter separating Right column and Left column
    best_x = width * 0.50
    best_overlap = float("inf")
    for pct in range(47, 54):
        cand_x = width * (pct / 100.0)
        overlap = sum(
            1
            for x0, x1, y0, y1, _ in words
            if 0.08 * height < (y0 + y1) / 2.0 < 0.92 * height and x0 < cand_x < x1
        )
        if overlap < best_overlap:
            best_overlap = overlap
            best_x = cand_x

    # Exclude top running guide-word band (< 7.5% height) and bottom page number (> 93.5% height)
    body_words = [
        w for w in words
        if 0.075 * height <= (w[2] + w[3]) / 2.0 <= 0.935 * height
    ]
    right_words = [w for w in body_words if (w[0] + w[1]) / 2.0 >= best_x]
    left_words = [w for w in body_words if (w[0] + w[1]) / 2.0 < best_x]

    def parse_col_rows(col_words: list[tuple[float, float, float, float, str]]) -> list[dict[str, str]]:
        if not col_words:
            return []
        col_words.sort(key=lambda w: ((w[2] + w[3]) / 2.0, w[0]))
        row_groups: list[list[tuple[float, float, float, float, str]]] = []
        row_cys: list[float] = []
        for w in col_words:
            cy = (w[2] + w[3]) / 2.0
            if not row_groups or abs(cy - row_cys[-1]) > y_tol:
                row_groups.append([w])
                row_cys.append(cy)
            else:
                row_groups[-1].append(w)
                row_cys[-1] = sum((x[2] + x[3]) / 2.0 for x in row_groups[-1]) / len(row_groups[-1])

        col_min_x = min(w[0] for w in col_words)
        col_max_x = max(w[1] for w in col_words)
        col_mid_x = col_min_x + 0.56 * (col_max_x - col_min_x)

        rows_out: list[dict[str, str]] = []
        for rw in row_groups:
            # Skip stray bottom page number if it crept in
            joined_all = " ".join(w[4] for w in sorted(rw, key=lambda x: x[0]))
            if re.fullmatch(r"[\-—–\s]*\d{1,3}[\-—–\s]*", joined_all):
                continue

            lat_tokens: list[tuple[float, str]] = []
            osm_tokens: list[tuple[float, str]] = []
            has_latin = any(LATIN_RE.search(txt) for _, _, _, _, txt in rw)
            has_arabic = any(ARABIC_RE.search(txt) for _, _, _, _, txt in rw)

            for x0, x1, _, _, txt in rw:
                cx = (x0 + x1) / 2.0
                if ARABIC_RE.search(txt) or (has_arabic and not has_latin):
                    osm_tokens.append((cx, txt))
                elif LATIN_RE.search(txt):
                    lat_tokens.append((cx, txt))
                else:
                    if cx >= col_mid_x or (osm_tokens and not lat_tokens):
                        osm_tokens.append((cx, txt))
                    else:
                        lat_tokens.append((cx, txt))

            lat_tokens.sort(key=lambda t: t[0])
            # Ottoman Arabic reads right-to-left visually (largest x first)
            osm_tokens.sort(key=lambda t: -t[0])

            tr_str = " ".join(t[1] for t in lat_tokens)
            tr_str = re.sub(r"\s+([,.;:!?\)\]])", r"\1", tr_str)
            tr_str = re.sub(r"([\(\[])\s+", r"\1", tr_str)
            tr_str = re.sub(r"\(([^()]+)\($", r"(\1)", tr_str)
            tr_str = tr_str.lstrip(".,;:| ").strip()

            osm_str = " ".join(t[1] for t in osm_tokens)
            osm_str = re.sub(r"\s+([،؛:\)\]])", r"\1", osm_str)
            osm_str = re.sub(r"([\(\[])\s+", r"\1", osm_str).strip()

            if tr_str or osm_str:
                rows_out.append({"tr": tr_str, "osm": osm_str})
        return rows_out

    # Ottoman RTL book order: Right column first, then Left column
    return {"lines": [], "rows": parse_col_rows(right_words) + parse_col_rows(left_words)}


def ocr_batch_imla(
    token: str,
    project_id: str,
    batch_items: list[tuple[int, bytes, bool]],
) -> dict[int, dict]:
    """Send up to 16 pages to Cloud Vision and parse structured rows/lines."""
    requests_payload = [
        {
            "image": {"content": base64.b64encode(png_bytes).decode("ascii")},
            "features": [{"type": "DOCUMENT_TEXT_DETECTION"}],
            "imageContext": {"languageHints": ["tr", "ar", "fa"]},
        }
        for _, png_bytes, _ in batch_items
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

    results: dict[int, dict] = {}
    for (page_idx, _, table_mode), item in zip(batch_items, data.get("responses", [])):
        if "error" in item:
            raise RuntimeError(f"Page {page_idx} Vision API error: {item['error']}")
        ann = item.get("fullTextAnnotation", {})
        results[page_idx] = extract_page_data(ann, table_mode=table_mode)
    return results


def reflow_prose(lines: list[str], max_sentences: int = 4) -> list[str]:
    """Merge prose lines into clean paragraphs."""
    joined = ""
    for ln in lines:
        joined = append_dehyphenated(joined, ln)
    joined = re.sub(r"\s+", " ", joined).strip()
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜIVX])", joined)
    paras: list[str] = []
    chunk: list[str] = []
    for s in sentences:
        chunk.append(s.strip())
        if len(chunk) >= max_sentences:
            paras.append(" ".join(chunk))
            chunk = []
    if chunk:
        paras.append(" ".join(chunk))
    return paras


def normalize_ottoman_initial(osm: str) -> str | None:
    """Map an Ottoman word's leading Arabic letter to its canonical Ottoman chapter letter."""
    s = osm.strip()
    if not s:
        return None
    ch = s[0]
    equiv = {"آ": "ا", "أ": "ا", "إ": "ا", "ة": "ه", "ئ": "ى", "ي": "ى"}
    ch = equiv.get(ch, ch)
    return ch if ch in OTTOMAN_LETTER_SET else None


def build_epub_and_export(
    page_data: dict[int, dict],
    cover_png: bytes | None,
    output_epub: Path,
    export_dir: Path | None,
) -> int:
    """Assemble polished bilingual EPUB and optional JSON/CSV dataset."""
    book = epub.EpubBook()
    book.set_identifier("dil-encumeni-imla-lugati-1928")
    book.set_title("İmlâ Lûgati (1928)")
    book.set_language("tr")
    book.add_author("Dil Encümeni")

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
    font-size: 1.5em;
    border-bottom: 1px solid #888;
    padding-bottom: 0.3em;
    margin-bottom: 0.8em;
}
.title-page {
    text-align: center;
    margin-top: 2em;
}
.title-page .subtitle {
    margin-bottom: 1.5em;
    font-style: italic;
}
.title-page .imprint {
    margin-top: 2.5em;
    line-height: 1.6;
}
p.prose {
    text-indent: 1.2em;
    margin: 0.45em 0;
    text-align: justify;
}
p.entry {
    margin: 0.26em 0;
    display: flex;
    justify-content: space-between;
    gap: 1em;
    border-bottom: 1px dotted #e5e5e5;
    padding-bottom: 0.15em;
}
span.tr {
    font-weight: bold;
}
span.osm {
    direction: rtl;
    unicode-bidi: isolate;
    font-size: 1.05em;
}
""".strip().encode("utf-8"),
    )
    book.add_item(css)

    chapters: list[epub.EpubHtml] = []

    title_html = """<div class="title-page">
  <p class="subtitle">Dil Encümeni tarafından tertip edilmiştir</p>
  <h1>İMLÂ LÛGATİ</h1>
  <p class="imprint">İstanbul — Devlet Matbaası<br/>1928</p>
</div>"""
    chapters.append(make_chapter("Kapak / Künye", "00_kunye.xhtml", title_html, css))

    # Front note (p6) + Mukaddime (p7..20)
    intro_lines: list[str] = []
    if 6 in page_data:
        p6_lines = [
            ln for ln in page_data[6].get("lines", [])
            if "Kütüphanesi" not in ln
        ]
        intro_lines.extend(p6_lines)
    for idx in range(7, 21):
        intro_lines.extend(page_data.get(idx, {}).get("lines", []))
    if intro_lines:
        paras = reflow_prose(intro_lines, max_sentences=4)
        body = "<h1>Mukaddime</h1>\n" + "\n".join(f'<p class="prose">{html.escape(p)}</p>' for p in paras)
        chapters.append(make_chapter("Mukaddime", "01_mukaddime.xhtml", body, css))

    # Main dictionary (pages 22..374), grouped monotonically by Ottoman letter
    letter_order = [ch for ch, _ in OTTOMAN_LETTERS]
    cur_letter = "ا"
    dict_records: list[dict[str, str]] = []
    grouped_rows: dict[str, list[dict[str, str]]] = {ch: [] for ch in letter_order}

    raw_dict_rows: list[dict[str, str]] = []
    for idx in range(22, 375):
        for row in page_data.get(idx, {}).get("rows", []):
            tr = row.get("tr", "").strip()
            osm = row.get("osm", "").strip()
            # Skip isolated section-heading letters inside the table
            if not tr and len(osm) <= 2 and normalize_ottoman_initial(osm) in OTTOMAN_LETTER_SET:
                continue
            # Clean stray header words / handwritten stamp noise without Ottoman counterpart
            if not osm and tr in {"I", "1", "a T"}:
                continue
            raw_dict_rows.append({"tr": tr, "osm": osm})

    n_rows = len(raw_dict_rows)
    for i, row in enumerate(raw_dict_rows):
        cand = normalize_ottoman_initial(row["osm"])
        if cand in OTTOMAN_LETTER_SET:
            cur_i = letter_order.index(cur_letter)
            cand_i = letter_order.index(cand)
            if cur_i < cand_i <= cur_i + 3:
                window = raw_dict_rows[i : min(n_rows, i + 3)]
                if len(window) >= 2 and all(
                    normalize_ottoman_initial(w["osm"]) == cand for w in window
                ):
                    cur_letter = cand
        rec = {
            "section": "imla_lugati",
            "ottoman_letter": cur_letter,
            "tr": row["tr"],
            "osm": row["osm"],
        }
        dict_records.append(rec)
        grouped_rows.setdefault(cur_letter, []).append(rec)

    for idx, (ch, ch_title) in enumerate(OTTOMAN_LETTERS, start=1):
        rows = grouped_rows.get(ch, [])
        if not rows:
            continue
        p_htmls = []
        for r in rows:
            tr_h = f'<span class="tr">{html.escape(r["tr"])}</span>' if r["tr"] else '<span class="tr"></span>'
            osm_h = f'<span class="osm" dir="rtl" lang="ota">{html.escape(r["osm"])}</span>' if r["osm"] else ""
            p_htmls.append(f'<p class="entry">{tr_h} {osm_h}</p>')
        body = f'<h1 class="section-heading">{html.escape(ch_title)}</h1>\n' + "\n".join(p_htmls)
        chapters.append(make_chapter(ch_title, f"dict_{idx:02d}.xhtml", body, css))

    # Appendix II: İlâve edilen istisnaî meful lâhikaları (p375..376)
    app2_lines = page_data.get(375, {}).get("lines", []) + page_data.get(376, {}).get("lines", [])
    if app2_lines:
        # Clean heading line
        filtered = [ln for ln in app2_lines if "lâhikaları" not in ln.lower()]
        paras = reflow_prose(filtered, max_sentences=5)
        body = "<h1>II. İlâve Edilen İstisnaî Meful Lâhikaları</h1>\n" + "\n".join(
            f'<p class="prose">{html.escape(p)}</p>' for p in paras
        )
        chapters.append(make_chapter("II. İlâve Edilen Lâhikalar", "90_ilave_lahikalar.xhtml", body, css))

    # Table appendices: III. Tashihler (377..382), Vilâyetler (383..384), Kazalar (385..390)
    appendices = [
        ("tashihler", "III. Tashihler", "91_tashihler.xhtml", 377, 382),
        ("vilayetler", "Vilâyetler", "92_vilayetler.xhtml", 383, 384),
        ("kazalar", "Kazalar", "93_kazalar.xhtml", 385, 390),
    ]
    all_records = list(dict_records)
    for slug, title, fname, sp, ep in appendices:
        p_htmls = []
        for p_idx in range(sp, ep + 1):
            for row in page_data.get(p_idx, {}).get("rows", []):
                tr = row.get("tr", "").strip()
                osm = row.get("osm", "").strip()
                if not tr and len(osm) <= 2:
                    continue
                if tr.lower() in {"iii. tashihler", "vilâyetler", "kazalar"} and not osm:
                    continue
                # Skip handwritten library stamp noise at top of Kazalar (p385)
                if p_idx == 385 and not osm and tr in {"fil", "Excumen", "ninten"}:
                    continue
                all_records.append(
                    {"section": slug, "ottoman_letter": "", "tr": tr, "osm": osm}
                )
                tr_h = f'<span class="tr">{html.escape(tr)}</span>' if tr else '<span class="tr"></span>'
                osm_h = f'<span class="osm" dir="rtl" lang="ota">{html.escape(osm)}</span>' if osm else ""
                p_htmls.append(f'<p class="entry">{tr_h} {osm_h}</p>')
        if p_htmls:
            body = f'<h1 class="section-heading">{html.escape(title)}</h1>\n' + "\n".join(p_htmls)
            chapters.append(make_chapter(title, fname, body, css))

    for chap in chapters:
        book.add_item(chap)

    book.toc = tuple(chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", *chapters]
    epub.write_epub(str(output_epub), book)

    if export_dir:
        export_dir.mkdir(parents=True, exist_ok=True)
        stem = "imla_lugati_dil_encumeni_1928"
        (export_dir / f"{stem}.json").write_text(
            json.dumps(all_records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        with (export_dir / f"{stem}.csv").open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=["section", "ottoman_letter", "tr", "osm"])
            writer.writeheader()
            writer.writerows(all_records)

    return len(all_records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert İmlâ Lûgati (1928) to EPUB via Cloud Vision.")
    parser.add_argument("--pdf", default=DEFAULT_PDF, help="Input PDF path.")
    parser.add_argument("--output", default="İmlâ Lûgati (1928).epub", help="Output EPUB path.")
    parser.add_argument("--project", help="GCP project ID.")
    parser.add_argument("--dpi", type=int, default=200, help="Render DPI (default: 200).")
    parser.add_argument("--batch-size", type=int, default=16, help="Images per Vision API request (max 16).")
    parser.add_argument("--export-dir", help="Optional directory to export JSON/CSV dataset.")
    parser.add_argument("--pages", help="Optional 0-based page selection (e.g. 25,100).")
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
        target_pages = [i for i in range(total_pages) if i not in SKIP_PAGES]

    print(
        f"PDF: {pdf_path.name} ({total_pages} pages). Processing {len(target_pages)} content page(s)...",
        flush=True,
    )
    cover_png = doc[4].get_pixmap(dpi=args.dpi).tobytes("png")

    page_data: dict[int, dict] = {}
    uncached: list[int] = []
    for idx in target_pages:
        cf = cache_dir / f"page_{idx:04d}.json"
        if cf.exists() and not args.no_cache:
            data = json.loads(cf.read_text(encoding="utf-8"))
            if "data" in data:
                page_data[idx] = data["data"]
                continue
        uncached.append(idx)

    if uncached:
        project_id = resolve_project_id(args.project)
        token = get_access_token()
        for start in range(0, len(uncached), args.batch_size):
            batch_indices = uncached[start : start + args.batch_size]
            batch_items = [
                (idx, doc[idx].get_pixmap(dpi=args.dpi).tobytes("jpeg", jpg_quality=92), is_table_page(idx))
                for idx in batch_indices
            ]
            results = ocr_batch_imla(token, project_id, batch_items)
            for idx, parsed in results.items():
                page_data[idx] = parsed
                (cache_dir / f"page_{idx:04d}.json").write_text(
                    json.dumps({"page": idx, "data": parsed}, ensure_ascii=False),
                    encoding="utf-8",
                )
            print(f"Progress: {len(page_data)}/{len(target_pages)} pages", flush=True)
    else:
        print(f"All pages loaded from {CACHE_DIR_NAME} (0 API calls).", flush=True)

    if not args.pages:
        count = build_epub_and_export(
            page_data,
            cover_png,
            output_epub,
            Path(args.export_dir) if args.export_dir else None,
        )
        print(f"Saved EPUB: {output_epub} ({count} entries)", flush=True)
    else:
        for idx in target_pages:
            d = page_data[idx]
            print(f"\n=== Page {idx} (rows={len(d['rows'])}, lines={len(d['lines'])}) ===")
            for r in d["rows"][:25]:
                print(f"  {r['tr']:25s} | {r['osm']}")


if __name__ == "__main__":
    main()
