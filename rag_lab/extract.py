import pymupdf
import re

from captions import describe_figure


LEADER = re.compile(r"(?:\.\s?){8,}") # Matches 8 or more dots, with or 
# without spaces between them. This is done mainly for header and page number
MIN_LEADER_LINES = 5
MIN_TABLE_ROWS = 2
MIN_TABLE_COLS = 2
MIN_IMAGE_PIXELS = 50
MIN_IMAGE_COVERAGES = 0.03
FIGURE_DPI = 170


def is_contents_page(text):
    leader_lines = sum(1 for line in text.splitlines() if LEADER.search(line))
    return leader_lines >= MIN_LEADER_LINES


def clean_cell(cell):
    if cell is None:
        return ""
    return " ".join(cell.replace("\u200b", "").split()).replace("|", "\\|")
    

def table_to_markdown(table):
    rows = table.extract()
    if table.header.external:
        rows = [table.header.names] + rows
    width = max(len(row) for row in rows)
    rows = [[clean_cell(c) for c in row] + [""] * (width - len(row)) for row in rows]
    header, *body = rows
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * width]
    lines += ["| " + " | ".join(row) + " |" for row in body]
    return "\n".join(lines)


def text_outside(page, rects):
    kept = []
    for x0, y0, x1, y1, text, _, block_type in page.get_text("blocks"):
        if block_type != 0:
            return None
        center = pymupdf.Point((x0 + y0)/2, (x1 + y1)/2)
        if not any(center in rect for rect in rects):
            kept.append(text)
    return "\n".join(kept)


def extract_pages(path, captions=True):
    pages = []
    for number, page in enumerate(pymupdf.open(path), 1):
        tables = [
            t for t in page.find_tables().tables
            if t.row_count >= MIN_TABLE_ROWS and t.col_count >= MIN_TABLE_COLS
        ]
        if tables:
            text = text_outside(page, [pymupdf.Rect(t.bbox) for t in tables])
        else:
            text = page.get_text("text")
        text = text.replace("\u200b", "").strip()
        if text and is_contents_page(text):
            continue
        markdown = [table_to_markdown(t) for t in tables]
        figures = []
        if captions:
            for bbox in figure_regions(page):
                png = page.get_pixmap(clip=bbox, dpi=FIGURE_DPI).tobytes("png")
                caption = describe_figure(png, context=text)
                if caption:
                    figures.append(caption)
        if text or markdown or figures:
            pages.append({"page": number, "text": text, "tables": markdown, "figures": figures})
    return pages


def figure_regions(page):
    page_area = page.rect.width * page.rect.height
    regions = []
    for info in page.get_image_info():
        bbox = pymupdf.Rect(info["bbox"]) & page.rect
        if bbox.is_empty or min(info["width"], info["height"]) < MIN_IMAGE_PIXELS:
            continue
        if bbox.width * bbox.height / page_area < MIN_IMAGE_COVERAGES:
            continue
        regions.append(bbox)
    return regions