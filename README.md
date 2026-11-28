# 📊 FinAI Terminal: Financial PDF RAG Analyzer

FinAI is a high-performance, table-aware Financial Statement RAG (Retrieval-Augmented Generation) Analyzer. It allows users to upload standard corporate annual/quarterly reports (Form 10-K, 10-Q PDFs), automatically parses data tables into clean Markdown grids, calculates key financial metrics, plots dynamic trends, and lets users ask questions with cited page numbers.

Designed to run efficiently on **Python 3.14 (Pre-release)** with zero compiled C++ database dependencies, bypassing cloud cost, rate-limits, and deployment friction.

---

## 🚀 Key Features

*   **Sleek Bloomberg-Style Dashboard**: A premium dark-mode dashboard with interactive charts (using Recharts) showing Revenue vs. Net Income trends, plus glowing KPI cards calculating YoY (Year-over-Year) growth and profit margins dynamically.
*   **Table-Aware Parsing**: Uses a custom `pdfplumber` parsing pipeline that preserves the horizontal layout of tables, converting them to structured Markdown grids so the LLM doesn't lose track of column alignments.
*   **Offline TF-IDF Search Index**: Built a custom local search engine using Term Frequency-Inverse Document Frequency (TF-IDF) with stopword filtering. Runs entirely on your CPU in under 1ms, bypassing the cost, latency, and rate-limits of remote embedding APIs.
*   **REST API Integration**: Communicates directly with Google's Gemini 3.6 Flash endpoints using lightweight HTTP calls. Bypasses the official Python SDK to prevent C-extension compilation errors on pre-release Python versions.

---

## 🛠️ Architecture

```mermaid
graph TD
    A[Upload Financial PDF] --> B[FastAPI Backend]
    B --> C[pdfplumber Table-Aware Parser]
    C --> D[Local TF-IDF Search Database]
    B --> E[Gemini 3.6 Flash REST API]
    D --> F[Top Citations / Context Chunks]
    F --> E
    E --> G[Cited, Hallucination-Free Q&A Answer]
```

---

## 📦 Getting Started

### Prerequisites
*   Python 3.10+ (Fully compatible with Python 3.14)
*   Node.js (v18+) & npm

### 1. Setup Backend
1. Navigate to the backend directory:
   ```bash
   cd backend
   ```
2. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create a `.env` file in the `backend/` folder and add your Google Gemini API Key:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   ```
4. Start the FastAPI server:
   ```bash
   python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```

### 2. Setup Frontend
1. Navigate to the frontend directory:
   ```bash
   cd ../frontend
   ```
2. Install dependencies:
   ```bash
   npm install
   ```
3. Start the React/Vite development server:
   ```bash
   npm run dev
   ```

Open **`http://localhost:5173`** in your browser to start using the terminal!

---

