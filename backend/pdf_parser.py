# -*- coding: utf-8 -*-
import os
import zipfile
import xml.etree.ElementTree as ET
import pdfplumber

WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _sanitize_cell(cell):
    """Normalizes table cell whitespace and escapes pipe characters for Markdown."""
    text = str(cell or "").replace("\r", " ").replace("\n", " ").strip()
    return text.replace("|", "\\|")


def table_to_markdown(table):
    """
    Converts a raw table list-of-lists into a clean Markdown table.
    Ensures empty cells do not break column alignment and escapes pipe characters.
    """
    if not table:
        return ""

    clean_rows = []
    for row in table:
        if not row:
            continue
        cleaned_row = [_sanitize_cell(cell) for cell in row]
        if any(cleaned_row):
            clean_rows.append(cleaned_row)

    if not clean_rows:
        return ""

    col_count = max(len(r) for r in clean_rows)
    if col_count == 0:
        return ""

    header = clean_rows[0] + [""] * (col_count - len(clean_rows[0]))
    lines = [
        "| " + " | ".join(header[:col_count]) + " |",
        "| " + " | ".join(["---"] * col_count) + " |",
    ]

    for row in clean_rows[1:]:
        padded = row + [""] * (col_count - len(row))
        lines.append("| " + " | ".join(padded[:col_count]) + " |")

    return "\n" + "\n".join(lines) + "\n"


def _extract_non_table_text(page, table_bboxes):
    """
    Extracts page text excluding words inside detected table bounding boxes
    so tabular content is not duplicated between prose and Markdown tables.
    """
    if not table_bboxes:
        return (page.extract_text() or "").strip()

    def not_inside_tables(obj):
        if "x0" not in obj or "top" not in obj or "x1" not in obj or "bottom" not in obj:
            return True
        cx = (obj["x0"] + obj["x1"]) / 2
        cy = (obj["top"] + obj["bottom"]) / 2
        for (x0, top, x1, bottom) in table_bboxes:
            if (x0 - 2) <= cx <= (x1 + 2) and (top - 2) <= cy <= (bottom + 2):
                return False
        return True

    filtered_page = page.filter(not_inside_tables)
    return (filtered_page.extract_text() or "").strip()


def parse_financial_pdf(pdf_path):
    """
    Parses a PDF page-by-page, separating prose from tables and converting
    tabular grids (with fallback to whitespace-aligned tables) into Markdown.
    """
    parsed_pages = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            found_tables = page.find_tables() or []
            if not found_tables:
                found_tables = page.find_tables(
                    table_settings={
                        "vertical_strategy": "text",
                        "horizontal_strategy": "text",
                        "min_words_vertical": 3,
                        "min_words_horizontal": 2,
                    }
                ) or []

            table_bboxes = [t.bbox for t in found_tables if getattr(t, "bbox", None)]
            prose_text = _extract_non_table_text(page, table_bboxes)

            table_texts = []
            for tbl in found_tables:
                raw_rows = tbl.extract()
                table_md = table_to_markdown(raw_rows)
                if table_md:
                    table_texts.append(table_md)

            sections = []
            if prose_text:
                sections.append(prose_text)
            if table_texts:
                sections.append("### Extracted Tables:\n" + "\n".join(table_texts))

            content = "\n\n".join(sections).strip()
            parsed_pages.append({
                "page_number": page_num,
                "section_label": f"Page {page_num}",
                "content": content,
                "table_count": len(table_texts),
            })

    return parsed_pages


def _split_text_into_sections(full_text, target_chars=2400):
    """Splits plain text into logical sections while keeping paragraph boundaries intact."""
    paragraphs = [p.strip() for p in full_text.replace("\r\n", "\n").split("\n\n") if p.strip()]
    if not paragraphs:
        return []

    sections = []
    buf = []
    buf_len = 0
    for para in paragraphs:
        if buf and buf_len + len(para) + 2 > target_chars:
            sec_num = len(sections) + 1
            sections.append({
                "page_number": sec_num,
                "section_label": f"Section {sec_num}",
                "content": "\n\n".join(buf),
                "table_count": 0,
            })
            buf = [para]
            buf_len = len(para)
        else:
            buf.append(para)
            buf_len += len(para) + 2

    if buf:
        sec_num = len(sections) + 1
        sections.append({
            "page_number": sec_num,
            "section_label": f"Section {sec_num}",
            "content": "\n\n".join(buf),
            "table_count": 0,
        })
    return sections


def parse_docx(docx_path):
    """
    Parses a .docx file using Python stdlib (zipfile + ElementTree), preserving
    document order across paragraphs, headings, and Word tables as Markdown.
    """
    with zipfile.ZipFile(docx_path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            raise ValueError("Invalid DOCX file: word/document.xml missing.")
        xml_bytes = zf.read("word/document.xml")

    root = ET.fromstring(xml_bytes)
    body = root.find(f"{WORD_NS}body")
    if body is None:
        return []

    blocks = []
    table_count = 0

    for child in body:
        tag = child.tag
        if tag == f"{WORD_NS}p":
            texts = [t.text for t in child.iter(f"{WORD_NS}t") if t.text]
            para = "".join(texts).strip()
            if para:
                blocks.append(para)
        elif tag == f"{WORD_NS}tbl":
            rows = []
            for tr in child.findall(f"{WORD_NS}tr"):
                row_cells = []
                for tc in tr.findall(f"{WORD_NS}tc"):
                    cell_parts = []
                    for p in tc.findall(f"{WORD_NS}p"):
                        p_texts = [t.text for t in p.iter(f"{WORD_NS}t") if t.text]
                        if p_texts:
                            cell_parts.append("".join(p_texts).strip())
                    row_cells.append(" ".join(cell_parts).strip())
                if any(row_cells):
                    rows.append(row_cells)
            md_table = table_to_markdown(rows)
            if md_table:
                table_count += 1
                blocks.append(md_table.strip())

    combined = "\n\n".join(blocks).strip()
    sections = _split_text_into_sections(combined, target_chars=2400)
    if sections:
        sections[0]["table_count"] = table_count
    return sections


def parse_txt(txt_path):
    """Parses a UTF-8/Latin-1 plain-text or Markdown document into logical sections."""
    with open(txt_path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read().strip()
    return _split_text_into_sections(text, target_chars=2400)


def parse_document(file_path):
    """Unified document parser supporting PDF, DOCX, and TXT files."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".pdf":
        return parse_financial_pdf(file_path)
    if ext == ".docx":
        return parse_docx(file_path)
    if ext in {".txt", ".md"}:
        return parse_txt(file_path)
    raise ValueError(f"Unsupported file format: {ext}. Supported formats: PDF, DOCX, TXT.")
