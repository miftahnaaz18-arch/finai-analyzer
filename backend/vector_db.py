# -*- coding: utf-8 -*-
import os
import json
import re
import math
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "vector_db.json")

STOPWORDS = {
    "what", "was", "were", "the", "for", "in", "of", "and", "a", "to", "is", "on", "that",
    "this", "by", "with", "as", "are", "it", "from", "at", "an", "be", "or", "how",
    "which", "who", "whom", "whose", "why", "where", "when", "does", "do", "did", "has",
    "have", "had", "can", "could", "would", "should", "about", "into", "tell", "me", "give",
    "show", "please", "compare", "between", "document", "report", "filing", "pdf",
}

FINANCIAL_SYNONYMS = {
    "revenue": ["sales", "revenues", "turnover", "topline"],
    "sales": ["revenue", "revenues", "net"],
    "profit": ["income", "earnings", "margin", "profitability"],
    "profitability": ["profit", "margin", "income", "earnings"],
    "earnings": ["income", "profit", "eps"],
    "income": ["earnings", "profit", "net"],
    "margin": ["gross", "operating", "profitability"],
    "cash": ["liquidity", "equivalents", "flow", "fcf"],
    "liquidity": ["cash", "equivalents", "working", "capital"],
    "debt": ["borrowings", "notes", "liabilities", "leverage", "credit"],
    "leverage": ["debt", "borrowings", "liabilities"],
    "risk": ["risks", "headwinds", "uncertainty", "challenges", "litigation"],
    "headwinds": ["risk", "risks", "challenges", "decline"],
    "tax": ["taxes", "effective", "provision"],
    "shares": ["stock", "common", "securities", "equity", "units"],
    "sell": ["sold", "sale", "selling", "proposed"],
    "seller": ["account", "person", "signature", "officer"],
    "acquired": ["acquisition", "restricted", "grant", "date"],
}


def _tokenize(text):
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


def _expand_query_tokens(tokens):
    """Returns list of (token, weight) pairs including financial synonyms."""
    weighted = [(t, 1.0) for t in tokens]
    seen = set(tokens)
    for t in tokens:
        for syn in FINANCIAL_SYNONYMS.get(t, []):
            if syn not in seen:
                weighted.append((syn, 0.55))
                seen.add(syn)
    return weighted


def _split_markdown_blocks(text):
    """Splits page content into prose blocks and intact Markdown table blocks."""
    lines = text.splitlines()
    blocks = []
    current = []
    in_table = False

    for line in lines:
        is_table_line = line.strip().startswith("|") and "|" in line.strip()[1:]
        if is_table_line:
            if not in_table and current:
                prose = "\n".join(current).strip()
                if prose:
                    blocks.append(("prose", prose))
                current = []
            in_table = True
            current.append(line)
        else:
            if in_table:
                tbl = "\n".join(current).strip()
                if tbl:
                    blocks.append(("table", tbl))
                current = []
                in_table = False
            current.append(line)

    if current:
        tail = "\n".join(current).strip()
        if tail:
            blocks.append(("table" if in_table else "prose", tail))

    return blocks


def _split_large_table(table_text, max_chars=1400):
    """Splits oversized Markdown tables by rows while repeating headers on every slice."""
    lines = [ln for ln in table_text.splitlines() if ln.strip()]
    if len(lines) <= 3 or len(table_text) <= max_chars:
        return [table_text]

    header_block = lines[:2]
    header_prefix = "\n".join(header_block)
    chunks = []
    current_rows = list(header_block)
    current_len = len(header_prefix)

    for row in lines[2:]:
        if current_len + len(row) + 1 > max_chars and len(current_rows) > 2:
            chunks.append("\n".join(current_rows))
            current_rows = list(header_block)
            current_len = len(header_prefix)
        current_rows.append(row)
        current_len += len(row) + 1

    if len(current_rows) > 2 or not chunks:
        chunks.append("\n".join(current_rows))
    return chunks


class SimpleVectorDB:
    """
    Local persistent document store & BM25 + financial-synonym retrieval engine.
    Preserves Markdown table boundaries, cross-page table context, and SHA-256 doc metadata.
    """

    def __init__(self, storage_path=DB_FILE):
        self.storage_path = storage_path
        self.data = {}  # doc_id -> {"meta": {...}, "chunks": [...]} or legacy list
        self.load()

    def load(self):
        """Loads indexed chunks and metadata from local JSON file if it exists."""
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
                print(f"Loaded database from disk. Documents indexed: {list(self.data.keys())}")
            except Exception as e:
                print(f"Error loading database: {e}. Starting fresh.")
                self.data = {}

    def save(self):
        """Persists indexed chunks and metadata to disk as JSON."""
        try:
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            print("Saved database to disk.")
        except Exception as e:
            print(f"Error saving database: {e}")

    def _get_chunks(self, doc_id):
        entry = self.data.get(doc_id)
        if isinstance(entry, list):
            return entry
        if isinstance(entry, dict):
            return entry.get("chunks", [])
        return []

    def get_document_meta(self, doc_id):
        entry = self.data.get(doc_id)
        if isinstance(entry, dict):
            return entry.get("meta", {"doc_id": doc_id})
        if isinstance(entry, list):
            pages = sorted({c.get("page", 1) for c in entry})
            return {
                "doc_id": doc_id,
                "filename": doc_id,
                "total_pages": max(pages) if pages else 0,
                "doc_type": "Financial Document",
                "chart_data": [],
                "currency": "USD",
                "summary": "",
                "extracted_fields": {"names": [], "dates": [], "amounts": [], "clauses": []},
            }
        return None

    def find_by_hash(self, file_hash):
        """Returns cached document entry if a matching SHA-256 hash is already indexed."""
        if not file_hash:
            return None
        for doc_id, entry in self.data.items():
            if isinstance(entry, dict):
                meta = entry.get("meta", {})
                if meta.get("file_hash") == file_hash:
                    return doc_id, meta
        return None

    def list_documents(self):
        """Returns metadata summaries for all indexed documents, newest first."""
        docs = []
        for doc_id in self.data.keys():
            meta = self.get_document_meta(doc_id)
            if meta:
                docs.append({
                    "doc_id": doc_id,
                    "filename": meta.get("filename", doc_id),
                    "total_pages": meta.get("total_pages", 0),
                    "doc_type": meta.get("doc_type", "Financial Document"),
                    "chart_data": meta.get("chart_data", []),
                    "currency": meta.get("currency", "USD"),
                    "highlights": meta.get("highlights", []),
                    "summary": meta.get("summary", ""),
                    "extracted_fields": meta.get("extracted_fields", {"names": [], "dates": [], "amounts": [], "clauses": []}),
                    "suggested_questions": meta.get("suggested_questions", []),
                    "indexed_at": meta.get("indexed_at", ""),
                    "chunk_count": len(self._get_chunks(doc_id)),
                })
        docs.sort(key=lambda d: d.get("indexed_at", ""), reverse=True)
        return docs

    def get_document_overview(self, doc_id, max_chars=9000):
        """Returns concatenated representative chunks for cross-document comparison."""
        chunks = self._get_chunks(doc_id)
        parts = []
        total = 0
        for item in chunks:
            label = item.get("section_label") or f"Page {item.get('page', 1)}"
            block = f"[{label}]\n{item['chunk']}"
            if total + len(block) > max_chars and parts:
                break
            parts.append(block)
            total += len(block)
        return "\n\n".join(parts)

    def _chunk_pages(self, parsed_pages, max_chars=1400):
        """
        Creates table-aware chunks while linking trailing table headers across page boundaries.
        """
        chunks = []
        last_table_header = None
        last_table_page = None

        for page in parsed_pages:
            content = (page.get("content") or "").strip()
            page_num = page["page_number"]
            section_label = page.get("section_label") or f"Page {page_num}"
            if not content:
                continue

            blocks = _split_markdown_blocks(content)
            expanded_units = []
            for kind, block_text in blocks:
                if kind == "table":
                    for slice_text in _split_large_table(block_text, max_chars=max_chars):
                        expanded_units.append(("table", slice_text))
                else:
                    if len(block_text) <= max_chars:
                        expanded_units.append(("prose", block_text))
                    else:
                        start = 0
                        while start < len(block_text):
                            part = block_text[start:start + max_chars].strip()
                            if part:
                                expanded_units.append(("prose", part))
                            start += max_chars - 200

            # Preserve header context when a table splits across consecutive pages
            if last_table_header and last_table_page == page_num - 1 and expanded_units:
                first_kind, first_text = expanded_units[0]
                if first_kind == "table" or first_text.lstrip().startswith("#"):
                    expanded_units[0] = (
                        first_kind,
                        f"[Continued from Page {last_table_page} table columns: {last_table_header}]\n{first_text}",
                    )

            buffer = ""
            for _, unit_text in expanded_units:
                if not buffer:
                    buffer = unit_text
                elif len(buffer) + len(unit_text) + 2 <= max_chars:
                    buffer = f"{buffer}\n\n{unit_text}"
                else:
                    chunks.append({"chunk": buffer.strip(), "page": page_num, "section_label": section_label})
                    buffer = unit_text

            if buffer.strip():
                chunks.append({"chunk": buffer.strip(), "page": page_num, "section_label": section_label})

            # Track trailing table header on this page in case next page continues it
            table_blocks = [b for k, b in blocks if k == "table"]
            if table_blocks:
                header_line = table_blocks[-1].splitlines()[0].strip()
                last_table_header = header_line
                last_table_page = page_num
            else:
                last_table_header = None
                last_table_page = None

        return chunks

    def add_document(self, doc_id, parsed_pages, meta=None):
        """
        Chunks pages using table-aware boundaries and persists chunks + metadata.
        """
        chunks = self._chunk_pages(parsed_pages)
        if not chunks:
            print("No text content found to index.")
            return

        print(f"Indexing {len(chunks)} table-aware chunks locally...")
        doc_meta = dict(meta or {})
        doc_meta.setdefault("doc_id", doc_id)
        doc_meta.setdefault("total_pages", len(parsed_pages))
        doc_meta.setdefault("indexed_at", datetime.now(timezone.utc).isoformat())

        self.data[doc_id] = {
            "meta": doc_meta,
            "chunks": chunks,
        }
        self.save()
        print("Indexing complete!")

    def update_document_meta(self, doc_id, updates):
        entry = self.data.get(doc_id)
        if isinstance(entry, dict):
            entry.setdefault("meta", {}).update(updates)
            self.save()

    def query(self, doc_id, query_text, n_results=5):
        """Wrapper around query_multi for single-document retrieval."""
        return self.query_multi([doc_id], query_text, n_results=n_results)

    def query_multi(self, doc_ids, query_text, n_results=5):
        """
        Performs BM25 + financial synonym matching across one or more indexed documents.
        Falls back to opening chunks only when a query has zero lexical overlap (e.g. 'summarize').
        """
        corpus = []
        for did in doc_ids:
            doc_meta = self.get_document_meta(did) or {}
            fname = doc_meta.get("filename", did)
            for item in self._get_chunks(did):
                corpus.append({
                    "doc_id": did,
                    "filename": fname,
                    "chunk": item["chunk"],
                    "page": item["page"],
                    "section_label": item.get("section_label") or f"Page {item['page']}",
                })

        N = len(corpus)
        if N == 0:
            return []

        df = {}
        doc_tfs = []
        doc_lens = []
        for item in corpus:
            tokens = _tokenize(item["chunk"])
            tf = {}
            for t in tokens:
                tf[t] = tf.get(t, 0) + 1
            doc_tfs.append(tf)
            doc_lens.append(len(tokens))
            for term in tf.keys():
                df[term] = df.get(term, 0) + 1

        avg_dl = sum(doc_lens) / max(1, N)
        weighted_query = _expand_query_tokens(_tokenize(query_text))

        k1 = 1.5
        b = 0.75
        scored = []

        for idx, item in enumerate(corpus):
            dl = doc_lens[idx]
            if dl == 0:
                continue
            tf = doc_tfs[idx]
            score = 0.0

            for term, weight in weighted_query:
                freq = tf.get(term, 0)
                if freq == 0:
                    continue
                idf = math.log(1 + (N - df[term] + 0.5) / (df[term] + 0.5))
                denom = freq + k1 * (1 - b + b * (dl / max(1.0, avg_dl)))
                score += weight * idf * ((freq * (k1 + 1)) / denom)

            if score > 0:
                scored.append({
                    **item,
                    "score": round(score, 4),
                })

        if scored:
            scored.sort(key=lambda x: x["score"], reverse=True)
            top = scored[:n_results]
            print(f"Top BM25 score: {top[0]['score']:.4f} (Page {top[0]['page']})")
            return top

        # High-level queries like "Summarize this filing" may have zero keyword hits;
        # return leading overview chunks instead of failing empty.
        return [
            {**item, "score": 0.0}
            for item in corpus[:min(3, n_results)]
        ]
