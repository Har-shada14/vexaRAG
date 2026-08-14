"""Format-specific text extraction. Each parser returns a list of (location_label, text)
sections — kept SEPARATE rather than concatenated, so each becomes its own LlamaIndex
Document (vector_store.build_documents) and its "rough location" (page/slide/sheet) rides
through chunking onto every derived chunk's metadata, for citations."""
from typing import List, Tuple

Section = Tuple[str, str]  # (location_label, text)


class UnsupportedFileType(Exception):
    pass


class NoExtractableText(Exception):
    pass


def parse_pdf(path: str) -> List[Section]:
    import pdfplumber

    sections: List[Section] = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                sections.append((f"page {i}", text))
    return sections


def parse_docx(path: str) -> List[Section]:
    import docx

    d = docx.Document(path)
    text = "\n".join(p.text for p in d.paragraphs if p.text.strip())
    return [("document", text)] if text.strip() else []


def parse_pptx(path: str) -> List[Section]:
    from pptx import Presentation

    prs = Presentation(path)
    sections: List[Section] = []
    for i, slide in enumerate(prs.slides, start=1):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                t = shape.text_frame.text.strip()
                if t:
                    texts.append(t)
        joined = "\n".join(texts).strip()
        if joined:
            sections.append((f"slide {i}", joined))
    return sections


def parse_xlsx(path: str) -> List[Section]:
    import pandas as pd

    sections: List[Section] = []
    sheets = pd.read_excel(path, sheet_name=None, dtype=str)
    for name, df in sheets.items():
        df = df.fillna("")
        text = df.to_csv(index=False)
        if text.strip():
            sections.append((f"sheet {name}", text))
    return sections


def parse_txt(path: str) -> List[Section]:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    return [("document", text)] if text.strip() else []


PARSERS = {
    "pdf": parse_pdf,
    "docx": parse_docx,
    "pptx": parse_pptx,
    "xlsx": parse_xlsx,
    "txt": parse_txt,
}


def parse_file(path: str, file_type: str) -> List[Section]:
    parser = PARSERS.get(file_type)
    if parser is None:
        raise UnsupportedFileType(f"unsupported file type: {file_type}")
    sections = parser(path)
    if not sections:
        raise NoExtractableText(f"no extractable text found in this {file_type} file")
    return sections
