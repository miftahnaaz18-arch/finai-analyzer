# -*- coding: utf-8 -*-
import pdfplumber

def table_to_markdown(table):
    """
    Converts a raw table list-of-lists extracted by pdfplumber into a clean Markdown table.
    Ensures that empty cells don't break columns and formats spacing.
    """
    if not table or not table[0]:
        return ""
        
    # Clean rows and remove completely empty rows
    clean_rows = []
    for row in table:
        cleaned_row = [str(cell or "").replace("\n", " ").strip() for cell in row]
        # Only keep row if it has at least one non-empty cell
        if any(cleaned_row):
            clean_rows.append(cleaned_row)
            
    if not clean_rows:
        return ""
        
    # Create the markdown table header
    markdown = "\n"
    markdown += "| " + " | ".join(clean_rows[0]) + " |\n"
    markdown += "| " + " | ".join(["---" for _ in clean_rows[0]]) + " |\n"
    
    # Add body rows
    for row in clean_rows[1:]:
        # Ensure row length matches header length by padding or cutting
        padded_row = row + [""] * (len(clean_rows[0]) - len(row))
        padded_row = padded_row[:len(clean_rows[0])]
        markdown += "| " + " | ".join(padded_row) + " |\n"
        
    markdown += "\n"
    return markdown

def parse_financial_pdf(pdf_path):
    """
    Parses a PDF page-by-page, extracting text and converting tabular grids
    into Markdown tables to preserve structures for Vector search.
    """
    parsed_pages = []
    
    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            text = page.extract_text() or ""
            
            # Extract tables on this page
            tables = page.extract_tables()
            
            # If tables are found, format and append them to the text block
            if tables:
                table_texts = []
                for table in tables:
                    table_md = table_to_markdown(table)
                    if table_md:
                        table_texts.append(table_md)
                        
                if table_texts:
                    text += "\n\n### Extracted Tables:\n" + "\n".join(table_texts)
            
            parsed_pages.append({
                "page_number": page_num,
                "content": text
            })
            
    return parsed_pages
