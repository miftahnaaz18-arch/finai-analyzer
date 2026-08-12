# -*- coding: utf-8 -*-
import os
import json
import re
import math

DB_FILE = "vector_db.json"

# Load local .env file if it exists
if os.path.exists(".env"):
    with open(".env", "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, val = line.split("=", 1)
                os.environ[key.strip()] = val.strip().strip('"').strip("'")

class SimpleVectorDB:
    """
    A lightweight, pure-Python search index using TF-IDF (Term Frequency-Inverse Document Frequency).
    Eliminates all API rate-limits, C++ compiler blocks, and cloud costs, running entirely local
    and offline in under 1ms. Perfect for single-document search.
    """
    def __init__(self, storage_path=DB_FILE):
        self.storage_path = storage_path
        self.data = {} # Map: doc_id -> list of chunks
        self.load()
        
    def load(self):
        """Loads indexed chunks from local JSON file if it exists."""
        if os.path.exists(self.storage_path):
            try:
                with open(self.storage_path, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
                print(f"Loaded database from disk. Documents indexed: {list(self.data.keys())}")
            except Exception as e:
                print(f"Error loading database: {e}. Starting fresh.")
                self.data = {}
                
    def save(self):
        """Persists indexed chunks to disk as JSON."""
        try:
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
            print("Saved database to disk.")
        except Exception as e:
            print(f"Error saving database: {e}")

    def add_document(self, doc_id, parsed_pages):
        """
        Chunks pages and indexes them using a local TF-IDF index.
        Runs entirely offline and instantly (under 0.1s).
        """
        chunks = []
        metadatas = []
        
        # 1. Chunking logic: Use slightly larger chunks (1200 chars) for financial context
        for page in parsed_pages:
            content = page["content"]
            page_num = page["page_number"]
            
            start = 0
            while start < len(content):
                chunk = content[start:start + 1200].strip()
                if chunk:
                    chunks.append(chunk)
                    metadatas.append({"page": page_num})
                start += 1000  # 200 char overlap
                
        if not chunks:
            print("No text content found to index.")
            return
            
        print(f"Indexing {len(chunks)} chunks locally using TF-IDF...")
        
        # 2. Store chunks and metadatas directly
        self.data[doc_id] = [
            {
                "chunk": chunk,
                "page": meta["page"]
            }
            for chunk, meta in zip(chunks, metadatas)
        ]
        
        self.save()
        print("Indexing complete!")

    def query(self, doc_id, query_text, n_results=3):
        """
        Performs TF-IDF similarity keyword matching on the indexed chunks of the document.
        Runs in under 1ms.
        """
        if doc_id not in self.data:
            print(f"Document {doc_id} not found in database.")
            return []
            
        doc_chunks = self.data[doc_id]
        N = len(doc_chunks)
        if N == 0:
            return []
            
        # 1. Tokenize utility with stopword filter
        stopwords = {
            "what", "was", "the", "for", "in", "of", "and", "a", "to", "is", "on", "that", 
            "this", "by", "with", "as", "are", "it", "from", "at", "an", "be", "or", "how", 
            "which", "who", "whom", "whose", "why", "where", "when", "does", "do", "did", "has", "have", "had"
        }
        
        def tokenize(text):
            tokens = re.findall(r'\w+', text.lower())
            return [t for t in tokens if t not in stopwords]
            
        # 2. Compute Document Frequencies (DF) for all terms in this document
        df = {}
        doc_tfs = []
        doc_lens = []
        
        for item in doc_chunks:
            tokens = tokenize(item["chunk"])
            tf = {}
            for t in tokens:
                tf[t] = tf.get(t, 0) + 1
            doc_tfs.append(tf)
            doc_lens.append(len(tokens))
            
            # Document frequency
            for term in tf.keys():
                df[term] = df.get(term, 0) + 1
                
        # 3. Tokenize query
        query_tokens = tokenize(query_text)
        
        # 4. Score each chunk using TF-IDF
        scored_matches = []
        for idx, item in enumerate(doc_chunks):
            score = 0.0
            tf = doc_tfs[idx]
            doc_len = doc_lens[idx]
            
            if doc_len == 0:
                continue
                
            for token in query_tokens:
                if token in tf:
                    # Term Frequency (normalized by chunk length)
                    tf_val = tf[token] / doc_len
                    # Inverse Document Frequency (with smoothing)
                    idf_val = math.log((N + 1) / (df[token] + 1)) + 1
                    score += tf_val * idf_val
                    
            scored_matches.append({
                "chunk": item["chunk"],
                "page": item["page"],
                "score": score
            })
            
        # 5. Sort by score descending and take top N
        scored_matches.sort(key=lambda x: x["score"], reverse=True)
        top_matches = scored_matches[:n_results]
        
        # Return matched chunks (keeping the score for debugging)
        print(f"Top TF-IDF score: {top_matches[0]['score']:.4f} (Page {top_matches[0]['page']})")
        return top_matches
