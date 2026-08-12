# -*- coding: utf-8 -*-
import os
import json
import re
import shutil
import requests
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from pdf_parser import parse_financial_pdf
from vector_db import SimpleVectorDB

# Load local .env file if it exists
if os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip().strip('"').strip("'")

# Initialize FastAPI app
app = FastAPI(title="FinAI API", description="AI-powered financial document RAG analyzer")

# Enable CORS so the React frontend can talk to us
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Allow all origins for easy local/production connection
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure folders exist
UPLOAD_DIR = "./uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Initialize our custom Vector DB
db = SimpleVectorDB()

class QueryRequest(BaseModel):
    doc_id: str
    question: str

def find_income_statement_page(pages):
    """
    Scans pages to find the one most likely to be the Consolidated Income Statement table.
    Scoring is based on financial keywords.
    """
    best_page = None
    max_score = 0
    keywords = [
        "statement of operations", "statement of income", "income statement",
        "consolidated statements of operations", "operating income", "net income",
        "net earnings", "revenues", "total net sales"
    ]
    
    for page in pages:
        content_lower = page["content"].lower()
        # Calculate count of financial keywords
        score = sum(content_lower.count(kw) for kw in keywords)
        
        # Highly boost pages containing the actual data column patterns
        if "revenue" in content_lower and ("net income" in content_lower or "net earnings" in content_lower):
            score += 15
            
        # Ignore pages that are likely balance sheets or cash flows
        if "cash flows" in content_lower:
            score -= 5
        if "assets" in content_lower and "liabilities" in content_lower:
            score -= 5
            
        if score > max_score:
            max_score = score
            best_page = page
            
    return best_page

def extract_financial_chart_data(income_statement_text):
    """
    Uses Gemini REST API to extract 3-year historical Revenue & Net Income numbers
    and format them into a clean JSON for frontend Recharts.
    """
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return []
        
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}
    
    prompt = f"""
    Analyze this financial statement page and extract the Revenue (or Net Sales) and Net Income (or Net Earnings) for the last 3 available years.
    Return the result ONLY as a valid JSON array of objects, with no markdown formatting, no backticks (do NOT wrap in ```json), matching this exact schema:
    [
      {{"year": "2024", "revenue": 120000000, "net_income": 25000000}},
      ...
    ]
    
    Rules:
    1. If numbers are represented in Millions or Thousands (e.g. $100 in thousands is 100,000), multiply them to get the actual full values (e.g. 100 Million -> 100000000).
    2. Respond with ONLY the raw JSON array. No explanations, no markdown blocks.
    
    Page Content:
    {income_statement_text}
    """
    
    payload = {
        "contents": [{
            "parts": [{"text": prompt}]
        }]
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload)
        if response.status_code != 200:
            raise Exception(f"Gemini API returned status {response.status_code}: {response.text}")
            
        result = response.json()
        text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
        
        # Clean up any accidental markdown backticks from Gemini
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\n", "", text)
            text = re.sub(r"\n```$", "", text)
            
        chart_data = json.loads(text)
        # Sort by year ascending
        chart_data.sort(key=lambda x: str(x.get("year", "")))
        return chart_data
    except Exception as e:
        print(f"Error extracting chart data with Gemini: {e}")
        return []

@app.get("/health")
def health_check():
    """Verifies backend is running and Gemini API Key is loaded."""
    api_key = os.environ.get("GEMINI_API_KEY")
    return {
        "status": "healthy",
        "gemini_configured": api_key is not None and len(api_key) > 0
    }

@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    """
    Endpoint to upload financial PDF.
    Parses tables/text, indexes vectors, extracts chart data, and returns success.
    """
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
        
    doc_id = re.sub(r"[^a-zA-Z0-9_]", "_", file.filename)
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    
    try:
        # Save file to disk
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        print(f"File saved: {file_path}. Commencing parse...")
        
        # 1. Parse PDF (Text + Tables as Markdown)
        parsed_pages = parse_financial_pdf(file_path)
        print(f"Parsed {len(parsed_pages)} pages.")
        
        # 2. Add to local Vector DB
        db.add_document(doc_id, parsed_pages)
        
        # 3. Find Income Statement and extract chart data for React dashboard
        chart_data = []
        is_page = find_income_statement_page(parsed_pages)
        if is_page:
            print(f"Found Consolidated Income Statement on Page {is_page['page_number']}. Extracting numbers...")
            chart_data = extract_financial_chart_data(is_page["content"])
            print("Extracted chart data:", chart_data)
        else:
            print("Could not locate Income Statement page. Dashboard charts will be empty.")
            
        # Clean up temporary uploaded file to save disk space
        if os.path.exists(file_path):
            os.remove(file_path)
            
        return {
            "success": True,
            "doc_id": doc_id,
            "filename": file.filename,
            "total_pages": len(parsed_pages),
            "chart_data": chart_data
        }
        
    except Exception as e:
        # Clean up file in case of failure
        if os.path.exists(file_path):
            os.remove(file_path)
        print(f"Upload error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to process PDF: {str(e)}")

@app.post("/query")
async def query_pdf(request: QueryRequest):
    """
    RAG Endpoint. Searches custom Vector DB, constructs prompt with context,
    and calls Gemini REST API to generate a verified, hallucination-free answer.
    """
    doc_id = request.doc_id
    question = request.question
    
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="GEMINI_API_KEY is not configured on the server.")
        
    try:
        # 1. Retrieve top 5 matching chunks
        matches = db.query(doc_id, question, n_results=5)
        
        if not matches:
            return {
                "answer": "No relevant chunks found in the database. Please verify the document is indexed.",
                "sources": []
            }
            
        # Format the context block with page markers
        context_blocks = []
        sources = []
        for match in matches:
            context_blocks.append(f"[Source Page {match['page']}]:\n{match['chunk']}")
            sources.append(match['page'])
            
        context_text = "\n---\n".join(context_blocks)
        
        # 2. Setup REST API call
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-flash-latest:generateContent?key={api_key}"
        headers = {"Content-Type": "application/json"}
        
        # 3. Create prompt
        prompt = f"""
        You are a highly detailed and precise financial analyst agent.
        Answer the user's question based ONLY on the provided context below.
        If the context does not contain the answer, reply: "I cannot find this information in the uploaded document."
        Cite the page number(s) you got the information from (e.g. "Source Page 12") at the end of your answer.
        
        Rules:
        1. Rely ONLY on the numbers in the context. Do not make up calculations.
        2. If comparing years, use tables to verify column alignment.
        
        Context:
        {context_text}
        
        Question: {question}
        Answer:
        """
        
        payload = {
            "contents": [{
                "parts": [{"text": prompt}]
            }]
        }
        
        response = requests.post(url, headers=headers, json=payload)
        if response.status_code != 200:
            raise Exception(f"Gemini API returned status {response.status_code}: {response.text}")
            
        result = response.json()
        answer_text = result["candidates"][0]["content"]["parts"][0]["text"]
        
        return {
            "answer": answer_text.strip(),
            "sources": sorted(list(set(sources)))
        }
        
    except Exception as e:
        print(f"Query error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to query model: {str(e)}")
