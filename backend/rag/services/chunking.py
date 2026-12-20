from functools import lru_cache

from langchain_text_splitters import RecursiveCharacterTextSplitter
from tokenizers import Tokenizer

TOKENIZER_NAME = "BAAI/bge-m3"
CHUNK_SIZE = 400
CHUNK_OVERLAP = 50
SEPARATORS = ["\n\n", "\n", "। ", ". ", " ", ""]
FIGURE_LABEL = "[Figure description, automatically generated]"


@lru_cache(maxsize=1)
def _tokenizer():
    return Tokenizer.from_pretrained(TOKENIZER_NAME).compile()


def count_tokens(text):
    """Return the number of bge-m3 tokens in the text."""
    return len(_tokenizer().encode(text, add_special_tokens=False).ids)


@lru_cache(maxsize=1)
def _splitter():
    return RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        length_function=count_tokens,
        separators=SEPARATORS,
    )


def split_table(markdown, max_tokens=CHUNK_SIZE):
    """Split a markdown table by rows, repeating the header ine very piece."""
    lines = markdown.splitlines()
    header, rows = lines[:2], lines[2:]
    pieces, current = [], []
    for row in rows:
        if current and count_tokens("\n".join(header + current + [row])) > max_tokens:
            pieces.append("\n".join(header + current))
            current = []
        current.append(row)
    if current:
        pieces.append("\n".join(header + current))
    return pieces


def chunk_pages(pages, title):
    """Turn extracted pages into chunks with the text to store and the text to embed."""
    chunks = []
    for page in pages:
        pieces = [("text", p) for p in _splitter().split_text(page["text"])] if page["text"] else []
        for table in page["tables"]:
            pieces += [("table", p) for p in split_table(table)]
        for figure in page["figures"]:
            pieces.append(("figure", f"{FIGURE_LABEL}\n{figure}"))

        for kind, piece in pieces:
            chunks.append({
                "text": piece,
                "embed_text": f"{title}\n\n{piece}",
                "page": page["page"],
                "type": kind,
            })
            
    return chunks