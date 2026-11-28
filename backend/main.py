# -*- coding: utf-8 -*-
import asyncio
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from typing import List, Optional
import requests
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pdf_parser import parse_document
from sample_datasets import SAMPLE_CATALOG, ensure_sample_pdfs
from vector_db import SimpleVectorDB

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Load local .env file if it exists
env_path = os.path.join(BASE_DIR, ".env")
if os.path.exists(env_path):
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip().strip('"').strip("'")

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
DEFAULT_GEMINI_MODELS = [
    "gemini-3-flash-preview",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite-preview",
    "gemini-3.1-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
]
TRANSIENT_STATUS_CODES = {429, 500, 502, 503, 504}
REUSABLE_SESSION = requests.Session()

# Initialize FastAPI app
app = FastAPI(title="FinAI API", description="AI-powered financial document RAG analyzer")

# Enable CORS so the React frontend can talk to us
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for easy local/production connection
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure folders exist
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Initialize our custom Vector DB
db = SimpleVectorDB(storage_path=os.path.join(BASE_DIR, "vector_db.json"))


class ChatTurn(BaseModel):
    sender: str
    text: str


class QueryRequest(BaseModel):
    doc_id: str
    doc_ids: Optional[List[str]] = None
    question: str
    history: List[ChatTurn] = Field(default_factory=list)


def _get_model_chain():
    """Returns ordered Gemini model candidates, honoring GEMINI_MODEL if configured."""
    preferred = os.environ.get("GEMINI_MODEL", "").strip()
    if preferred:
        return [preferred] + [m for m in DEFAULT_GEMINI_MODELS if m != preferred]
    return list(DEFAULT_GEMINI_MODELS)


def _extract_gemini_text(result):
    """Safely extracts generated text from a Gemini generateContent JSON payload."""
    if not isinstance(result, dict):
        return ""
    candidates = result.get("candidates")
    if not candidates or not isinstance(candidates, list):
        return ""
    content = candidates[0].get("content", {}) if isinstance(candidates[0], dict) else {}
    parts = content.get("parts") if isinstance(content, dict) else None
    if not parts or not isinstance(parts, list):
        return ""
    texts = [p.get("text", "") for p in parts if isinstance(p, dict) and p.get("text")]
    return "\n".join(texts).strip()


def call_gemini(prompt: str, *, json_mode: bool = False, temperature: float = 0.1):
    """
    Calls Gemini generateContent using the x-goog-api-key header (never query params),
    with automatic retries and model fallback on transient 429/5xx errors.
    """
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured on the server.")

    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }
    generation_config = {"temperature": temperature}
    if json_mode:
        generation_config["responseMimeType"] = "application/json"

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": generation_config,
    }

    last_error = "Gemini service is temporarily unavailable."
    last_status = 503

    for model_name in _get_model_chain():
        url = f"{GEMINI_BASE_URL}/{model_name}:generateContent"
        for attempt in range(2):
            try:
                response = REUSABLE_SESSION.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=(10, 45),
                )
                if response.status_code == 200:
                    text = _extract_gemini_text(response.json() if response.content else {})
                    if text:
                        return text, model_name
                    last_error = f"Empty response from {model_name}."
                    last_status = 502
                    break

                last_status = response.status_code
                if response.status_code in TRANSIENT_STATUS_CODES:
                    last_error = f"Model {model_name} returned HTTP {response.status_code}."
                    if attempt == 0:
                        time.sleep(0.8)
                        continue
                    break  # Move to next fallback model

                if response.status_code == 404:
                    last_error = f"Model {model_name} unavailable (HTTP 404)."
                    break  # Move to next fallback model

                # Non-retryable client error (e.g. 400/401/403)
                raise HTTPException(
                    status_code=502 if response.status_code >= 500 else response.status_code,
                    detail=f"Gemini API error (HTTP {response.status_code}) on {model_name}.",
                )
            except HTTPException:
                raise
            except requests.RequestException as exc:
                last_status = 503
                last_error = f"Network error reaching {model_name}: {type(exc).__name__}"
                if attempt == 0:
                    time.sleep(0.8)
                    continue

    raise HTTPException(
        status_code=503 if last_status in TRANSIENT_STATUS_CODES else 502,
        detail=f"AI service temporarily unavailable after retries ({last_error}). Please try again in a moment.",
    )


async def call_gemini_async(prompt: str, *, json_mode: bool = False, temperature: float = 0.1):
    """Non-blocking wrapper so Gemini HTTP calls do not stall the FastAPI event loop."""
    return await asyncio.to_thread(
        call_gemini,
        prompt,
        json_mode=json_mode,
        temperature=temperature,
    )


def detect_document_metadata(parsed_pages, filename=""):
    """
    Detects the SEC/financial filing type and extracts non-chart highlights
    so non-income-statement filings (like Form 144) still display rich context.
    """
    sample_text = "\n".join(p.get("content", "") for p in parsed_pages[:5])
    lower = sample_text.lower()
    total_tables = sum(p.get("table_count", 0) for p in parsed_pages)

    if "form 144" in lower or "notice of proposed sale of securities" in lower:
        doc_type = "SEC Form 144 (Insider Sale Notice)"
    elif "form 10-k" in lower or "annual report pursuant to section 13" in lower:
        doc_type = "SEC Form 10-K (Annual Report)"
    elif "form 10-q" in lower or "quarterly report pursuant to section 13" in lower:
        doc_type = "SEC Form 10-Q (Quarterly Report)"
    elif "form 8-k" in lower:
        doc_type = "SEC Form 8-K (Current Report)"
    elif "earnings release" in lower or "financial results" in lower:
        doc_type = "Earnings Release"
    elif "consolidated statements of operations" in lower or "income statement" in lower:
        doc_type = "Financial Statement"
    else:
        doc_type = "Financial Document"

    currency = "USD"
    if "₹" in sample_text or "crore" in lower or "inr" in lower:
        currency = "INR"
    elif "€" in sample_text or "eur" in lower:
        currency = "EUR"
    elif "£" in sample_text or "gbp" in lower:
        currency = "GBP"

    highlights = [
        f"Type: {doc_type}",
        f"Pages: {len(parsed_pages)}",
        f"Tables Parsed: {total_tables}",
    ]
    return doc_type, currency, highlights


def find_income_statement_pages(pages, top_k=2):
    """
    Scans pages to find the top candidate Consolidated Income Statement pages.
    Scoring uses financial keywords and requires a minimum confidence threshold.
    """
    scored = []
    keywords = [
        "statement of operations", "statement of income", "income statement",
        "consolidated statements of operations", "operating income", "net income",
        "net earnings", "revenues", "total net sales"
    ]

    for page in pages:
        content_lower = page["content"].lower()
        score = sum(content_lower.count(kw) for kw in keywords)

        if "revenue" in content_lower and ("net income" in content_lower or "net earnings" in content_lower):
            score += 15
        if "table of contents" in content_lower:
            score -= 10
        if "cash flows" in content_lower:
            score -= 5
        if "assets" in content_lower and "liabilities" in content_lower:
            score -= 5

        if score >= 4:
            scored.append((score, page))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [p for _, p in scored[:top_k]]


class CompareRequest(BaseModel):
    doc_ids: List[str]


def _regex_fallback_extraction(parsed_pages):
    """Lightweight deterministic extraction if LLM is unconfigured or unavailable."""
    full_text = "\n".join(p.get("content", "") for p in parsed_pages[:6])
    dates = sorted(set(re.findall(r"\b(?:\d{1,2}/\d{1,2}/\d{2,4}|FY\d{4}|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},\s+\d{4})\b", full_text)))[:10]
    amounts = sorted(set(re.findall(r"(?:[$₹€£]\s?\d[\d,.]*(?:\s?(?:million|billion|thousand|M|B|K|Crore))?)", full_text, re.IGNORECASE)))[:12]
    first_lines = [ln.strip() for ln in full_text.splitlines() if len(ln.strip()) > 30][:2]
    summary = " ".join(first_lines)[:360] if first_lines else "Document parsed and indexed for Q&A."
    return {
        "summary": summary,
        "extracted_fields": {
            "names": [],
            "dates": dates,
            "amounts": amounts,
            "clauses": [],
        },
        "chart_data": [],
    }


def extract_document_intelligence(parsed_pages, is_pages, filename, doc_type):
    """
    Runs a single structured Gemini JSON call to extract:
    - Executive summary
    - Key entities & clauses (names, dates, amounts, clauses)
    - 3-year historical Revenue & Net Income chart_data (if applicable)
    """
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        return _regex_fallback_extraction(parsed_pages)

    seen_pages = set()
    excerpt_parts = []
    for p in list(parsed_pages[:3]) + list(is_pages or []):
        pnum = p["page_number"]
        if pnum in seen_pages:
            continue
        seen_pages.add(pnum)
        label = p.get("section_label") or f"Page {pnum}"
        excerpt_parts.append(f"[{label}]\n{p['content'][:4000]}")

    combined_excerpt = "\n\n---\n\n".join(excerpt_parts)[:16000]

    prompt = f"""
    Analyze this document ({filename}, detected type: {doc_type}) and extract structured intelligence.
    Return ONLY a valid JSON object matching this exact schema:
    {{
      "summary": "2-4 sentence factual executive summary grounded only in the text.",
      "names": ["Person, company, issuer, broker, or organization names (max 8)"],
      "dates": ["Important dates, fiscal periods, filing/maturity dates with brief context (max 8)"],
      "amounts": ["Key monetary amounts, share counts, percentages, or financial figures with labels (max 10)"],
      "clauses": ["Key contractual clauses, risk factors, covenants, obligations, or regulatory representations with Page/Section reference (max 6)"],
      "chart_data": [
        {{"year": "2024", "revenue": 120000000, "net_income": 25000000}}
      ]
    }}

    Rules:
    1. Only include facts explicitly stated in the excerpt. Never invent names, dates, amounts, or clauses.
    2. For chart_data: ONLY populate if an Income Statement / Revenue & Net Income table is present; convert Millions/Thousands to full numeric values (e.g. $100 Million -> 100000000). Otherwise return [].
    3. Respond with ONLY valid JSON.

    Document Excerpt:
    {combined_excerpt}
    """

    try:
        text, _ = call_gemini(prompt, json_mode=True, temperature=0.0)
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)

        raw = json.loads(text)
        if not isinstance(raw, dict):
            return _regex_fallback_extraction(parsed_pages)

        def _clean_list(val, limit=10):
            if not isinstance(val, list):
                return []
            return [str(x).strip() for x in val if str(x).strip()][:limit]

        chart_data = []
        raw_chart = raw.get("chart_data", [])
        if isinstance(raw_chart, list):
            for row in raw_chart:
                if not isinstance(row, dict) or "year" not in row:
                    continue
                try:
                    rev = float(row.get("revenue", 0))
                    inc = float(row.get("net_income", 0))
                except (TypeError, ValueError):
                    continue
                chart_data.append({
                    "year": str(row["year"]),
                    "revenue": rev,
                    "net_income": inc,
                })
            chart_data.sort(key=lambda x: x["year"])

        return {
            "summary": str(raw.get("summary") or "").strip() or _regex_fallback_extraction(parsed_pages)["summary"],
            "extracted_fields": {
                "names": _clean_list(raw.get("names"), 8),
                "dates": _clean_list(raw.get("dates"), 8),
                "amounts": _clean_list(raw.get("amounts"), 10),
                "clauses": _clean_list(raw.get("clauses"), 6),
            },
            "chart_data": chart_data,
        }
    except Exception as e:
        print(f"Error extracting document intelligence with Gemini: {e}")
        return _regex_fallback_extraction(parsed_pages)


def evaluate_answer_grounding(answer_text, matches):
    """
    Evaluates answer absence, retrieval strength, and lexical/numeric grounding
    against the retrieved source chunks.
    """
    lower = (answer_text or "").lower()
    absence_markers = [
        "cannot find this information",
        "not mentioned in the",
        "not provided in the",
        "does not contain",
        "no information in the",
        "not present in the uploaded",
    ]
    absent = any(marker in lower for marker in absence_markers)
    top_score = max((float(m.get("score", 0.0)) for m in matches), default=0.0)

    if absent:
        return {
            "absent": True,
            "grounding_score": 100,
            "grounding_label": "Absent in Document (Safely Refused)",
            "top_retrieval_score": round(top_score, 2),
        }

    context_combined = " ".join(m.get("chunk", "").lower() for m in matches)
    answer_nums = re.findall(r"\b\d[\d,.]*\b", lower)
    if answer_nums:
        norm_ctx = context_combined.replace(",", "")
        matched_nums = sum(1 for n in answer_nums if n.replace(",", "") in norm_ctx)
        num_ratio = matched_nums / len(answer_nums)
    else:
        num_ratio = 1.0

    content_words = [w for w in re.findall(r"[a-z]{4,}", lower) if w not in {"source", "page", "section", "based", "document", "provided", "context"}]
    if content_words:
        matched_words = sum(1 for w in content_words if w in context_combined)
        word_ratio = matched_words / len(content_words)
    else:
        word_ratio = 0.8

    score_pct = int(round(min(100, max(25, (0.55 * num_ratio + 0.45 * word_ratio) * 100))))
    label = "Verified" if score_pct >= 70 else "Partial Grounding"
    return {
        "absent": False,
        "grounding_score": score_pct,
        "grounding_label": label,
        "top_retrieval_score": round(top_score, 2),
    }


SAMPLE_DOC_ID = "sample_novatech_fy2025_10k"
ensure_sample_pdfs()


@app.get("/health")
def health_check():
    """Verifies backend is running and Gemini API Key is loaded."""
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    return {
        "status": "healthy",
        "gemini_configured": len(api_key) > 0,
        "models": _get_model_chain(),
        "indexed_count": len(db.data),
    }


@app.get("/documents")
def list_documents():
    """Lists all locally indexed documents with metadata for switching or comparing."""
    return {"documents": db.list_documents()}


@app.get("/samples")
def list_sample_datasets():
    """Lists all built-in multi-domain PDF sample datasets and their reliable questions."""
    samples = []
    for sample_id, item in SAMPLE_CATALOG.items():
        samples.append({
            "sample_id": sample_id,
            "doc_id": item["doc_id"],
            "filename": item["filename"],
            "title": item["title"],
            "category": item["category"],
            "doc_type": item["doc_type"],
            "total_pages": len(item["parsed_pages"]),
            "suggested_questions": item["suggested_questions"],
        })
    return {"samples": samples}


def _index_sample_by_id(sample_id: str):
    item = SAMPLE_CATALOG.get(sample_id)
    if not item:
        raise HTTPException(status_code=404, detail=f"Unknown sample dataset: {sample_id}")

    meta = {
        "doc_id": item["doc_id"],
        "filename": item["filename"],
        "total_pages": len(item["parsed_pages"]),
        "doc_type": item["doc_type"],
        "currency": item["currency"],
        "chart_data": item["chart_data"],
        "summary": item["summary"],
        "extracted_fields": item["extracted_fields"],
        "highlights": item["highlights"],
        "suggested_questions": item["suggested_questions"],
    }
    db.add_document(item["doc_id"], item["parsed_pages"], meta=meta)
    return {
        "success": True,
        "cached": False,
        "sample_id": sample_id,
        **meta,
    }


@app.post("/load-sample")
def load_sample_document():
    """Loads the default built-in Form 10-K sample report instantaneously."""
    return _index_sample_by_id("novatech_fy2025_10k")


@app.post("/load-sample/{sample_id}")
def load_specific_sample(sample_id: str):
    """Loads any built-in dataset from SAMPLE_CATALOG by sample_id."""
    return _index_sample_by_id(sample_id)


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """
    Endpoint to upload PDF, DOCX, or TXT files.
    Uses SHA-256 caching to return repeat uploads instantaneously, otherwise
    extracts text/tables, generates summary + names/dates/amounts/clauses, and indexes chunks.
    """
    allowed_exts = (".pdf", ".docx", ".txt")
    if not file.filename or not file.filename.lower().endswith(allowed_exts):
        raise HTTPException(status_code=400, detail="Supported formats: PDF, DOCX, and TXT.")

    safe_name = f"{uuid.uuid4().hex}_{os.path.basename(file.filename)}"
    file_path = os.path.join(UPLOAD_DIR, safe_name)

    try:
        hasher = hashlib.sha256()
        with open(file_path, "wb") as buffer:
            while chunk := file.file.read(1024 * 1024):
                hasher.update(chunk)
                buffer.write(chunk)
        file_hash = hasher.hexdigest()

        cached = db.find_by_hash(file_hash)
        if cached:
            cached_id, cached_meta = cached
            if cached_meta.get("summary") and cached_meta.get("extracted_fields"):
                print(f"Cache hit for {file.filename} ({file_hash[:10]}...)")
                return {
                    "success": True,
                    "cached": True,
                    "doc_id": cached_id,
                    "filename": cached_meta.get("filename", file.filename),
                    "total_pages": cached_meta.get("total_pages", 0),
                    "doc_type": cached_meta.get("doc_type", "Financial Document"),
                    "currency": cached_meta.get("currency", "USD"),
                    "chart_data": cached_meta.get("chart_data", []),
                    "highlights": cached_meta.get("highlights", []),
                    "summary": cached_meta.get("summary", ""),
                    "extracted_fields": cached_meta.get("extracted_fields", {}),
                }

        doc_id = f"{re.sub(r'[^a-zA-Z0-9_]', '_', file.filename)}_{file_hash[:6]}"
        print(f"File saved: {file_path}. Commencing parse...")

        # 1. Parse PDF/DOCX/TXT off the event loop
        parsed_pages = await asyncio.to_thread(parse_document, file_path)
        print(f"Parsed {len(parsed_pages)} sections/pages.")

        doc_type, currency, highlights = detect_document_metadata(parsed_pages, file.filename)

        # 2. Extract summary, names/dates/amounts/clauses, and chart data in one structured pass
        is_pages = find_income_statement_pages(parsed_pages, top_k=2)
        intel = await asyncio.to_thread(
            extract_document_intelligence,
            parsed_pages,
            is_pages,
            file.filename,
            doc_type,
        )

        meta = {
            "doc_id": doc_id,
            "filename": file.filename,
            "file_hash": file_hash,
            "total_pages": len(parsed_pages),
            "doc_type": doc_type,
            "currency": currency,
            "chart_data": intel.get("chart_data", []),
            "summary": intel.get("summary", ""),
            "extracted_fields": intel.get("extracted_fields", {"names": [], "dates": [], "amounts": [], "clauses": []}),
            "highlights": highlights,
        }

        # 3. Persist chunks & metadata
        await asyncio.to_thread(db.add_document, doc_id, parsed_pages, meta)

        return {
            "success": True,
            "cached": False,
            **meta,
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Upload error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process document: {type(e).__name__}")
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)


@app.post("/compare")
async def compare_documents(request: CompareRequest):
    """
    Compares two or more indexed documents and highlights key differences
    across metrics, dates, entities, clauses, and risks.
    """
    doc_ids = [d for d in request.doc_ids if d]
    if len(doc_ids) < 2:
        raise HTTPException(status_code=400, detail="Select at least 2 documents to compare.")
    if not os.environ.get("GEMINI_API_KEY", "").strip():
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured on the server.")

    doc_blocks = []
    compared_names = []
    for did in doc_ids[:3]:
        meta = db.get_document_meta(did)
        if not meta:
            continue
        fname = meta.get("filename", did)
        compared_names.append(fname)
        overview = db.get_document_overview(did, max_chars=7500)
        fields = meta.get("extracted_fields", {})
        doc_blocks.append(
            f"=== DOCUMENT: {fname} ({meta.get('doc_type', 'Document')}) ===\n"
            f"Summary: {meta.get('summary', 'N/A')}\n"
            f"Extracted Fields: {json.dumps(fields)}\n"
            f"Excerpts:\n{overview}"
        )

    if len(doc_blocks) < 2:
        raise HTTPException(status_code=404, detail="Could not load at least 2 indexed documents.")

    prompt = f"""
    Compare the following documents and highlight their key differences clearly.
    Use Markdown headings, bullet points, and a concise **Side-by-Side Comparison Table** covering:
    1. Document Purpose & Entities (Names/Organizations)
    2. Key Amounts, Financial Metrics & Dates (with exact deltas where comparable)
    3. Clauses, Risks, & Notable Differences
    Cite document filenames and Page/Section numbers for every claim. Rely ONLY on the provided texts.

    {chr(10).join(doc_blocks)}
    """

    comparison_text, model_used = await call_gemini_async(prompt, temperature=0.1)
    return {
        "comparison": comparison_text,
        "documents": compared_names,
        "model_used": model_used,
    }


@app.post("/query")
async def query_pdf(request: QueryRequest):
    """
    RAG Endpoint. Searches one or more documents using BM25 + financial synonyms,
    includes recent conversation turns, and returns verifiable citations.
    """
    target_ids = [d for d in (request.doc_ids or [request.doc_id]) if d]
    question = request.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if not target_ids:
        raise HTTPException(status_code=400, detail="No document selected.")

    if not os.environ.get("GEMINI_API_KEY", "").strip():
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured on the server.")

    try:
        matches = await asyncio.to_thread(db.query_multi, target_ids, question, 6)

        if not matches:
            return {
                "answer": "I cannot find this information in the uploaded document.",
                "sources": [],
                "citations": [],
                "absent": True,
                "grounding_score": 100,
                "grounding_label": "Absent in Document (Safely Refused)",
                "top_retrieval_score": 0.0,
            }

        context_blocks = []
        sources = []
        citations = []
        multi_doc = len(target_ids) > 1

        for match in matches:
            fname = match.get("filename", match.get("doc_id", "Document"))
            sec_label = match.get("section_label") or f"Page {match['page']}"
            label = f"{fname} - {sec_label}" if multi_doc else f"Source {sec_label}"
            context_blocks.append(f"[{label}]:\n{match['chunk']}")
            sources.append(match["page"])
            citations.append({
                "doc_id": match.get("doc_id", request.doc_id),
                "filename": fname,
                "page": match["page"],
                "section_label": sec_label,
                "score": match.get("score", 0.0),
                "snippet": match["chunk"][:650],
            })

        context_text = "\n---\n".join(context_blocks)

        history_lines = []
        for turn in request.history[-6:]:
            role = "Analyst" if turn.sender == "user" else "FinAI"
            history_lines.append(f"{role}: {turn.text[:500]}")
        history_block = "\n".join(history_lines) if history_lines else "None"

        prompt = f"""
        You are a highly detailed and precise financial analyst agent.
        Answer the user's question based ONLY on the provided context below.
        If the context does not contain the answer, reply: "I cannot find this information in the uploaded document."
        Format key figures clearly using Markdown (bold numbers, bullet points, or Markdown tables when comparing metrics or years).
        Cite the page number(s) you got the information from (e.g. "Source Page 12") at the end of your answer.

        Rules:
        1. Rely ONLY on the numbers in the context. Do not invent figures; if performing derived arithmetic (ratios, totals, YoY % change), show the exact numbers used.
        2. If comparing years, documents, or rows, verify table column alignment carefully.

        Recent Conversation:
        {history_block}

        Context:
        {context_text}

        Question: {question}
        Answer:
        """

        answer_text, model_used = await call_gemini_async(prompt, temperature=0.1)
        if not answer_text:
            answer_text = "No answer returned from model."

        grounding = evaluate_answer_grounding(answer_text, matches)

        return {
            "answer": answer_text,
            "sources": [] if grounding["absent"] else sorted(list(set(sources))),
            "citations": [] if grounding["absent"] else citations,
            "model_used": model_used,
            **grounding,
        }

    except HTTPException:
        raise
    except Exception as e:
        print(f"Query error: {type(e).__name__}: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to query model: {type(e).__name__}")
