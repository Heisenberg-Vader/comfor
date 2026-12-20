import re
import pymupdf

LEADER = re.compile(r"(?:\.\s?){8,}")
MIN_LEADER_LINES = 5
MIN_TABLE_ROWS = 2
MIN_TABLE_COLS = 2
MIN_IMAGE_PIXELS = 50
MIN_IMAGE_COVERAGE = 0.03
FIGURE_DPI = 200


def open_pdf(data):
    return pymupdf.open(stream=data, filetype="pdf")


def is_contents_page(text):
    """Return true for table-of-contents page, identified by dot leader lines."""
    leader_lines = sum(1 for line in text.splitlines() if LEADER.search(line))
    return leader_lines >= MIN_LEADER_LINES


def clean_cell(cell):
    if cell is None:
        return ""
    return " ".join(cell.replace("\u200b", "").split()).replace("|", "\\|")


def table_to_markdown(table):
    """Render a detected table a markdown table with its header row first."""
    rows = table.extract()
    if table.header.external:
        rows = [table.header.names] + rows
    width = max(len(rows) for row in rows)
    rows = [[clean_cell(c) for c in row] + [""] * (width - len(row)) for row in rows]
    header, *body = rows
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join(lines)


def text_outside(page, rects):
    """Return the page text whose blocks lie outside the given table areas."""
    kept = []
    for x0, y0, x1, y1, text, _, block_type in page.get_text("blocks"):
        if block_type != 0:
            continue
        centre = pymupdf.Point((x0 + x1)/2, (y0 + y1)/2)
        if not any(centre in rect for rect in rects):
            kept.append(text)
    return "\n".join(kept)


def figure_regions(page):
    """Return the areas of images large enough to descrbe."""
    page_area = page.rect.width * page.rect.height
    regions = []
    for info in page.get_image_info():
        bbox = pymupdf.Rect(info["bbox"]) & page.rect
        if bbox.is_empty() or min(info["width"], info["height"]) < MIN_IMAGE_PIXELS:
            continue
        if (bbox.width * bbox.height) / page_area < MIN_IMAGE_COVERAGE:
            continue
        regions.append(bbox)
    return regions


def extract_pages(doc, describe_figure=None):
    """Return the text, tables, and figure descriptions for each page that has content."""
    pages = []
    for number, page in enumerate(doc, 1):
        full_text = page.get_text("text").replace("\u200b", "").strip()
        if full_text and is_contents_page(full_text):
            continue

        tables = [
            t for t in page.find_tables().tables
            if t.row_count >= MIN_TABLE_ROWS and t.col_count >= MIN_TABLE_COLS
        ]
        if tables:
            text = text_outside(page, [pymupdf.Rect(t.bbox) for t in tables])
            text = text.replace("\u200b", "").strip()
        else:
            text = full_text

        markdown = [table_to_markdown(t) for t in tables]
        figures = []
        if describe_figure is not None:
            for bbox in figure_regions(page):
                png = page.get_pixmap(clip=bbox, dpi=FIGURE_DPI).tobytes("png")
                caption = describe_figure(png, context=text)
                if caption:
                    figures.append(caption)
    
        if text or markdown or figures:
            pages.append({"page": number, "text": text, "tables": markdown, "figures": figures})

    return pages