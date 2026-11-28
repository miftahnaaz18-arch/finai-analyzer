// -*- coding: utf-8 -*-
import React, { useState, useRef, useEffect } from 'react';
import {
  Upload, FileText, Send, RefreshCw, X, ShieldAlert,
  HelpCircle, MessageSquare, BarChart2, TrendingUp, TrendingDown,
  Sparkles, Download, Layers, ChevronDown, ChevronUp, Database,
  CheckCircle2, AlertTriangle, GitCompare
} from 'lucide-react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer
} from 'recharts';
import MarkdownMessage from './MarkdownMessage';
import './App.css';

const API_URL = import.meta.env.VITE_API_URL || `http://${window.location.hostname || '127.0.0.1'}:8000`;

const CURRENCY_SYMBOLS = {
  USD: '$',
  INR: '₹',
  EUR: '€',
  GBP: '£',
};

const EMPTY_FIELDS = { names: [], dates: [], amounts: [], clauses: [] };

export default function App() {
  // Backend Health & Document Library State
  const [health, setHealth] = useState({ status: 'checking', gemini_configured: false, models: [] });
  const [savedDocs, setSavedDocs] = useState([]);
  const [sampleCatalog, setSampleCatalog] = useState([]);
  const [compareMode, setCompareMode] = useState(false);
  const [compareDocIds, setCompareDocIds] = useState([]);

  // Active Document State
  const [selectedFile, setSelectedFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadedDocId, setUploadedDocId] = useState(null);
  const [uploadedFilename, setUploadedFilename] = useState('');
  const [docType, setDocType] = useState('');
  const [currency, setCurrency] = useState('USD');
  const [highlights, setHighlights] = useState([]);
  const [docSummary, setDocSummary] = useState('');
  const [extractedFields, setExtractedFields] = useState(EMPTY_FIELDS);
  const [suggestedQuestions, setSuggestedQuestions] = useState([]);
  const [activeFieldTab, setActiveFieldTab] = useState('amounts');
  const [totalPages, setTotalPages] = useState(0);
  const [chartData, setChartData] = useState([]);

  // Chat Q&A State
  const [question, setQuestion] = useState('');
  const [isQuerying, setIsQuerying] = useState(false);
  const [messages, setMessages] = useState([]);
  const [expandedCitationKey, setExpandedCitationKey] = useState(null);
  const [error, setError] = useState('');

  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);

  const fetchHealthAndDocs = async () => {
    try {
      const [hRes, dRes, sRes] = await Promise.all([
        fetch(`${API_URL}/health`),
        fetch(`${API_URL}/documents`),
        fetch(`${API_URL}/samples`),
      ]);
      if (hRes.ok) {
        const hData = await hRes.json();
        setHealth(hData);
      } else {
        setHealth({ status: 'offline', gemini_configured: false, models: [] });
      }
      if (dRes.ok) {
        const dData = await dRes.json();
        setSavedDocs(dData.documents || []);
      }
      if (sRes.ok) {
        const sData = await sRes.json();
        setSampleCatalog(sData.samples || []);
      }
    } catch {
      setHealth({ status: 'offline', gemini_configured: false, models: [] });
    }
  };

  useEffect(() => {
    fetchHealthAndDocs();
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isQuerying]);

  const formatCurrency = (val) => {
    if (val === undefined || val === null || isNaN(val)) return '--';
    const num = Number(val);
    const sign = num < 0 ? '-' : '';
    const abs = Math.abs(num);
    const sym = CURRENCY_SYMBOLS[currency] || '$';
    if (abs >= 1e9) return `${sign}${sym}${(abs / 1e9).toFixed(2)}B`;
    if (abs >= 1e6) return `${sign}${sym}${(abs / 1e6).toFixed(1)}M`;
    if (abs >= 1e3) return `${sign}${sym}${(abs / 1e3).toFixed(1)}K`;
    return `${sign}${sym}${abs.toFixed(0)}`;
  };

  const activateDocument = (doc, introNote) => {
    setSelectedFile({ name: doc.filename });
    setUploadedDocId(doc.doc_id);
    setUploadedFilename(doc.filename);
    setTotalPages(doc.total_pages || 0);
    setDocType(doc.doc_type || 'Financial Document');
    setCurrency(doc.currency || 'USD');
    setHighlights(doc.highlights || []);
    setDocSummary(doc.summary || '');
    setExtractedFields(doc.extracted_fields || EMPTY_FIELDS);
    setSuggestedQuestions(doc.suggested_questions || []);
    setChartData(doc.chart_data || []);
    setCompareDocIds((prev) => (prev.includes(doc.doc_id) ? prev : [doc.doc_id, ...prev.slice(0, 2)]));
    setExpandedCitationKey(null);
    setError('');
    setMessages([{ sender: 'bot', text: introNote }]);
  };

  const handleDragOver = (e) => e.preventDefault();
  const handleDrop = (e) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      const lower = file.name.toLowerCase();
      if (lower.endsWith('.pdf') || lower.endsWith('.docx') || lower.endsWith('.txt')) {
        uploadFile(file);
      } else {
        setError('Supported formats: PDF, DOCX, and TXT.');
      }
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      uploadFile(e.target.files[0]);
    }
  };

  const uploadFile = async (file) => {
    setSelectedFile(file);
    setIsUploading(true);
    setError('');
    setUploadedDocId(null);
    setChartData([]);
    setDocSummary('');
    setExtractedFields(EMPTY_FIELDS);
    setMessages([]);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch(`${API_URL}/upload`, {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new Error(detail.detail || 'Upload failed');
      }

      const data = await res.json();
      const cacheTag = data.cached ? ' *(loaded from SHA-256 cache)*' : '';
      activateDocument(
        data,
        `Indexed **${data.filename}** (${data.total_pages} pages/sections · ${data.doc_type || 'Document'})${cacheTag}.\n\n**Executive Summary:** ${data.summary || 'Ready for grounded Q&A.'}`
      );
      fetchHealthAndDocs();
    } catch (err) {
      setError(err.message || 'Failed to upload and parse document.');
      setSelectedFile(null);
    } finally {
      setIsUploading(false);
    }
  };

  const handleLoadSample = async (sampleId = 'novatech_fy2025_10k') => {
    setIsUploading(true);
    setError('');
    try {
      const res = await fetch(`${API_URL}/load-sample/${sampleId}`, { method: 'POST' });
      if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new Error(detail.detail || 'Failed to load sample dataset');
      }
      const data = await res.json();
      setCompareMode(false);
      activateDocument(
        data,
        `Loaded dataset **${data.filename}** (${data.total_pages} pages · ${data.doc_type}).\n\n**Executive Summary:** ${data.summary}`
      );
      fetchHealthAndDocs();
    } catch (err) {
      setError(err.message || 'Could not load sample dataset.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleLoadCompareDemo = async () => {
    setIsUploading(true);
    setError('');
    try {
      const [r24, r25] = await Promise.all([
        fetch(`${API_URL}/load-sample/novatech_fy2024_10k`, { method: 'POST' }),
        fetch(`${API_URL}/load-sample/novatech_fy2025_10k`, { method: 'POST' }),
      ]);
      if (!r24.ok || !r25.ok) throw new Error('Failed to load comparison datasets');
      const d24 = await r24.json();
      const d25 = await r25.json();
      activateDocument(
        d25,
        `Loaded **${d24.filename}** and **${d25.filename}** into Compare Mode. Click **Highlight Differences (2 Docs)** in the sidebar or use the comparison prompts below!`
      );
      setCompareMode(true);
      setCompareDocIds([d24.doc_id, d25.doc_id]);
      fetchHealthAndDocs();
    } catch (err) {
      setError(err.message || 'Could not load comparison pair.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleSelectSavedDoc = (doc) => {
    if (compareMode) {
      setCompareDocIds((prev) =>
        prev.includes(doc.doc_id)
          ? prev.filter((id) => id !== doc.doc_id)
          : [...prev, doc.doc_id]
      );
      return;
    }
    activateDocument(
      doc,
      `Switched active workspace to **${doc.filename}** (${doc.total_pages} pages/sections · ${doc.doc_type || 'Document'}).${doc.summary ? `\n\n**Executive Summary:** ${doc.summary}` : ''}`
    );
  };

  const handleCompareDocuments = async () => {
    if (compareDocIds.length < 2 || isQuerying) return;
    setMessages((prev) => [
      ...prev,
      { sender: 'user', text: `Compare ${compareDocIds.length} selected documents and highlight key differences.` },
    ]);
    setIsQuerying(true);
    setError('');
    try {
      const res = await fetch(`${API_URL}/compare`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ doc_ids: compareDocIds }),
      });
      if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new Error(detail.detail || 'Document comparison failed');
      }
      const data = await res.json();
      setMessages((prev) => [
        ...prev,
        {
          sender: 'bot',
          text: data.comparison,
          modelUsed: data.model_used || '',
          groundingLabel: `Compared ${data.documents?.length || 2} Documents`,
          groundingScore: 100,
          absent: false,
        },
      ]);
    } catch (err) {
      setError(err.message || 'Failed to compare documents.');
    } finally {
      setIsQuerying(false);
    }
  };

  const handleReset = () => {
    setSelectedFile(null);
    setUploadedDocId(null);
    setUploadedFilename('');
    setDocType('');
    setHighlights([]);
    setDocSummary('');
    setExtractedFields(EMPTY_FIELDS);
    setTotalPages(0);
    setChartData([]);
    setMessages([]);
    setCompareMode(false);
    setError('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const submitQuestion = async (promptText) => {
    const trimmed = promptText.trim();
    const activeIds = compareMode && compareDocIds.length > 0 ? compareDocIds : [uploadedDocId];
    if (!trimmed || !activeIds[0] || isQuerying) return;

    const userMessage = { sender: 'user', text: trimmed };
    const nextHistory = messages.slice(-6).map((m) => ({ sender: m.sender, text: m.text }));
    setMessages((prev) => [...prev, userMessage]);
    setQuestion('');
    setIsQuerying(true);
    setError('');

    try {
      const res = await fetch(`${API_URL}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          doc_id: uploadedDocId || activeIds[0],
          doc_ids: activeIds,
          question: trimmed,
          history: nextHistory,
        }),
      });

      if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new Error(detail.detail || 'Query failed');
      }

      const data = await res.json();
      setMessages((prev) => [
        ...prev,
        {
          sender: 'bot',
          text: data.answer,
          sources: data.sources || [],
          citations: data.citations || [],
          modelUsed: data.model_used || '',
          absent: Boolean(data.absent),
          groundingScore: data.grounding_score,
          groundingLabel: data.grounding_label || '',
          topRetrievalScore: data.top_retrieval_score,
        },
      ]);
    } catch (err) {
      setError(err.message || 'Failed to query the AI assistant.');
    } finally {
      setIsQuerying(false);
    }
  };

  const handleSendQuery = (e) => {
    e.preventDefault();
    submitQuestion(question);
  };

  // Export Complete Document Intelligence Report (Summary + Extracted Fields + KPIs + Q&A)
  const handleExportReport = () => {
    if (!uploadedDocId && messages.length === 0) return;

    const formatList = (arr) => (arr && arr.length > 0 ? arr.map((x) => `- ${x}`).join('\n') : '- None extracted');
    const lines = [
      `# FinAI Terminal — Document Intelligence Report`,
      `**Document:** ${uploadedFilename || 'Multiple Documents'}`,
      `**Detected Type:** ${docType || 'Financial Document'}`,
      `**Pages / Sections:** ${totalPages}`,
      '',
      `## Executive Summary`,
      docSummary || '_No summary available._',
      '',
      `## Extracted Key Information`,
      `### Names & Organizations`,
      formatList(extractedFields.names),
      '',
      `### Key Dates`,
      formatList(extractedFields.dates),
      '',
      `### Key Amounts & Metrics`,
      formatList(extractedFields.amounts),
      '',
      `### Key Clauses & Risk Factors`,
      formatList(extractedFields.clauses),
      '',
    ];

    if (chartData && chartData.length > 0) {
      lines.push(`## Financial Trend Data`);
      lines.push(`| Year | Revenue | Net Income |`);
      lines.push(`| --- | --- | --- |`);
      chartData.forEach((row) => {
        lines.push(`| ${row.year} | ${formatCurrency(row.revenue)} | ${formatCurrency(row.net_income)} |`);
      });
      lines.push('');
    }

    if (messages.length > 0) {
      lines.push(`## Grounded Q&A & Citations`);
      messages.forEach((m) => {
        if (m.sender === 'user') {
          lines.push(`### Q: ${m.text}\n`);
        } else {
          lines.push(`${m.text}\n`);
          if (m.groundingLabel) {
            lines.push(`*Grounding: ${m.groundingLabel}${m.groundingScore !== undefined ? ` (${m.groundingScore}%)` : ''}*`);
          }
          if (m.citations?.length) {
            lines.push(`*References: ${m.citations.map((c) => `${c.section_label || `Page ${c.page}`} (BM25 ${c.score})`).join(', ')}*`);
          }
          lines.push('');
        }
      });
    }

    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${(uploadedDocId || 'finai_report')}_intelligence_report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const getLatestKPIs = () => {
    if (!chartData || chartData.length === 0) return null;
    const latest = chartData[chartData.length - 1];
    const previous = chartData.length >= 2 ? chartData[chartData.length - 2] : null;

    const rev = Number(latest.revenue);
    const inc = Number(latest.net_income);
    const marginNum = rev ? (inc / rev) * 100 : 0;

    let revGrowth = null;
    if (previous && Number(previous.revenue) !== 0) {
      revGrowth = ((rev - Number(previous.revenue)) / Math.abs(Number(previous.revenue))) * 100;
    }

    let incGrowth = null;
    if (previous && Number(previous.net_income) !== 0) {
      incGrowth = ((inc - Number(previous.net_income)) / Math.abs(Number(previous.net_income))) * 100;
    }

    return { revenue: rev, income: inc, margin: marginNum, revGrowth, incGrowth };
  };

  const kpis = getLatestKPIs();

  const getQuickPrompts = () => {
    if (compareMode && compareDocIds.length > 1) {
      return [
        'Compare revenue, net income, margins, and debt across selected documents',
        'Highlight the biggest numerical, date, and risk-factor differences',
      ];
    }
    if (suggestedQuestions && suggestedQuestions.length > 0) {
      return suggestedQuestions;
    }
    if (docType.toLowerCase().includes('144')) {
      return [
        'Who is selling shares, how many shares, and what is the market value?',
        'When were the shares acquired and in what exact amounts?',
        'Were any securities sold during the past 3 months?',
        'What was Apple total annual revenue in this filing? (Absence Test)',
      ];
    }
    return [
      'Summarize revenue, operating income, and net income in a table',
      'List all key names, dates, amounts, and major clauses/risks',
      'Analyze cash flow, liquidity, and long-term debt maturities',
      'What is the CEO personal home address? (Absence Test)',
    ];
  };

  const dotClass =
    health.status === 'healthy' && health.gemini_configured
      ? 'online'
      : health.status === 'healthy'
      ? 'warn'
      : 'offline';

  const currentTabItems = extractedFields?.[activeFieldTab] || [];

  return (
    <div className="terminal-layout">
      {/* LEFT SIDEBAR: Upload, Summary, Extracted Entities, KPIs & Library */}
      <div className="sidebar-panel">
        <div className="terminal-header">
          <div className="terminal-title">
            <BarChart2 size={24} color="#10b981" />
            <h1>FinAI Terminal</h1>
          </div>
          <div
            className={`pulse-dot ${dotClass}`}
            title={
              dotClass === 'online'
                ? `Connected (${health.models?.[0] || 'Gemini ready'})`
                : dotClass === 'warn'
                ? 'Backend online, GEMINI_API_KEY missing'
                : 'Backend offline'
            }
          />
        </div>

        {/* Upload box */}
        {!selectedFile && (
          <div className="upload-stack">
            <div
              className="upload-container"
              onDragOver={handleDragOver}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current.click()}
            >
              <Upload className="upload-icon" size={38} />
              <div className="upload-title">Import Document (PDF / DOCX / TXT)</div>
              <div className="upload-subtitle">10-K, 10-Q, Form 144, Contracts, or Policies</div>
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleFileChange}
                accept=".pdf,.docx,.txt"
                style={{ display: 'none' }}
              />
            </div>
            <div className="sample-catalog">
              <div className="sample-catalog-title">Sample PDF Datasets ({sampleCatalog.length || 5})</div>
              <div className="sample-catalog-list">
                {sampleCatalog.map((s) => (
                  <button
                    key={s.sample_id}
                    type="button"
                    className="sample-item-btn"
                    onClick={() => handleLoadSample(s.sample_id)}
                    disabled={isUploading}
                  >
                    <span className="sample-item-title">{s.title}</span>
                    <span className="sample-item-cat">{s.category}</span>
                  </button>
                ))}
              </div>
              <button type="button" className="sample-button" onClick={handleLoadCompareDemo} disabled={isUploading}>
                <GitCompare size={15} />
                <span>Load FY24 vs FY25 10-Ks (Compare Demo)</span>
              </button>
            </div>
          </div>
        )}

        {isUploading && (
          <div className="upload-container">
            <RefreshCw className="upload-icon loader-spinner" size={32} />
            <div className="upload-title">Extracting Text, Summary & Entities...</div>
            <div className="upload-subtitle">Parsing tables, names, dates, amounts & clauses</div>
          </div>
        )}

        {error && (
          <div className="error-banner">
            <ShieldAlert size={18} style={{ flexShrink: 0 }} />
            <span>{error}</span>
          </div>
        )}

        {uploadedDocId && (
          <div className="active-file-card">
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', overflow: 'hidden' }}>
              <FileText size={20} color="#10b981" style={{ flexShrink: 0 }} />
              <div className="file-info">
                <div className="file-name">{uploadedFilename}</div>
                <div className="file-meta">
                  {totalPages} Sections · {docType || 'Document'}
                </div>
              </div>
            </div>
            <button className="reset-button" onClick={handleReset} title="Close active document">
              <X size={18} />
            </button>
          </div>
        )}

        {/* Executive Summary Card */}
        {uploadedDocId && docSummary && (
          <div className="filing-summary-card">
            <div className="filing-summary-title">Executive Summary</div>
            <p className="filing-note" style={{ color: '#e2e8f0' }}>{docSummary}</p>
          </div>
        )}

        {/* Extracted Fields Panel: Names, Dates, Amounts, Clauses */}
        {uploadedDocId && (
          <div className="intel-card">
            <div className="intel-tabs">
              {[
                { key: 'amounts', label: 'Amounts' },
                { key: 'names', label: 'Names' },
                { key: 'dates', label: 'Dates' },
                { key: 'clauses', label: 'Clauses' },
              ].map((tab) => (
                <button
                  key={tab.key}
                  type="button"
                  className={`intel-tab ${activeFieldTab === tab.key ? 'active' : ''}`}
                  onClick={() => setActiveFieldTab(tab.key)}
                >
                  {tab.label} ({(extractedFields?.[tab.key] || []).length})
                </button>
              ))}
            </div>
            <div className="intel-list">
              {currentTabItems.length > 0 ? (
                currentTabItems.map((item, i) => (
                  <div key={i} className="intel-item">{item}</div>
                ))
              ) : (
                <div className="intel-empty">No {activeFieldTab} extracted from this document.</div>
              )}
            </div>
          </div>
        )}

        {/* Adaptive KPI Grid OR Telemetry */}
        {uploadedDocId && !kpis ? (
          <div className="filing-summary-card">
            <div className="filing-summary-title">Filing Telemetry</div>
            <div className="filing-chips">
              {(highlights.length > 0 ? highlights : [`Sections: ${totalPages}`]).map((h, idx) => (
                <span key={idx} className="filing-chip">{h}</span>
              ))}
            </div>
          </div>
        ) : (
          <div className="kpi-grid">
            <div className="kpi-card revenue">
              <span className="kpi-label">Revenue</span>
              <span className="kpi-value">{kpis ? formatCurrency(kpis.revenue) : '$ --'}</span>
              <span className={`kpi-trend ${kpis && kpis.revGrowth !== null && kpis.revGrowth < 0 ? 'down' : 'up'}`}>
                {kpis && kpis.revGrowth !== null ? (
                  <>
                    {kpis.revGrowth >= 0 ? <TrendingUp size={11} /> : <TrendingDown size={11} />}
                    {kpis.revGrowth >= 0 ? '+' : ''}{kpis.revGrowth.toFixed(1)}% YoY
                  </>
                ) : '--'}
              </span>
            </div>

            <div className="kpi-card income">
              <span className="kpi-label">Net Income</span>
              <span className="kpi-value">{kpis ? formatCurrency(kpis.income) : '$ --'}</span>
              <span className={`kpi-trend ${kpis && kpis.incGrowth !== null && kpis.incGrowth < 0 ? 'down' : 'up'}`}>
                {kpis && kpis.incGrowth !== null ? (
                  <>
                    {kpis.incGrowth >= 0 ? <TrendingUp size={11} /> : <TrendingDown size={11} />}
                    {kpis.incGrowth >= 0 ? '+' : ''}{kpis.incGrowth.toFixed(1)}% YoY
                  </>
                ) : '--'}
              </span>
            </div>

            <div className="kpi-card margin">
              <span className="kpi-label">Margin</span>
              <span className="kpi-value">{kpis ? `${kpis.margin.toFixed(1)}%` : '-- %'}</span>
              <span
                className={`kpi-trend ${kpis && kpis.margin < 0 ? 'down' : 'up'}`}
                style={{ color: kpis && kpis.margin >= 0 ? '#f59e0b' : undefined }}
              >
                {kpis
                  ? kpis.margin >= 15
                    ? 'High Margin'
                    : kpis.margin >= 0
                    ? 'Profitable'
                    : 'Net Loss'
                  : '--'}
              </span>
            </div>
          </div>
        )}

        {/* Historical Recharts Line Chart */}
        {uploadedDocId && chartData.length > 0 && (
          <div className="dashboard-card">
            <div className="dashboard-title">
              <span>Historical Trend</span>
              <div className="chart-legend">
                <div className="legend-item">
                  <div className="legend-color" style={{ backgroundColor: '#10b981' }} />
                  <span>Revenue</span>
                </div>
                <div className="legend-item">
                  <div className="legend-color" style={{ backgroundColor: '#6366f1' }} />
                  <span>Income</span>
                </div>
              </div>
            </div>

            <div style={{ width: '100%', height: 195 }}>
              <ResponsiveContainer>
                <LineChart data={chartData} margin={{ top: 5, right: 5, left: -15, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2430" vertical={false} />
                  <XAxis dataKey="year" stroke="#64748b" fontSize={10} tickLine={false} />
                  <YAxis stroke="#64748b" fontSize={10} tickLine={false} tickFormatter={formatCurrency} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#0d111b',
                      borderColor: 'rgba(255,255,255,0.08)',
                      borderRadius: '8px',
                    }}
                    labelStyle={{ color: '#94a3b8', fontSize: '11px', fontWeight: 'bold' }}
                    itemStyle={{ fontSize: '12px' }}
                    formatter={(value) => [formatCurrency(value), null]}
                  />
                  <Line name="Revenue" type="monotone" dataKey="revenue" stroke="#10b981" strokeWidth={2.5} activeDot={{ r: 6 }} dot={{ r: 4 }} />
                  <Line name="Net Income" type="monotone" dataKey="net_income" stroke="#6366f1" strokeWidth={2.5} activeDot={{ r: 6 }} dot={{ r: 4 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}

        {/* Indexed Document Library & 2-Doc Compare */}
        {savedDocs.length > 0 && (
          <div className="doc-library">
            <div className="doc-library-header">
              <span style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <Database size={13} /> Library ({savedDocs.length})
              </span>
              {savedDocs.length >= 2 && (
                <button
                  className={`compare-toggle ${compareMode ? 'active' : ''}`}
                  onClick={() => setCompareMode((v) => !v)}
                >
                  <Layers size={12} />
                  <span>{compareMode ? `Compare (${compareDocIds.length})` : 'Compare'}</span>
                </button>
              )}
            </div>
            <div className="doc-list">
              {savedDocs.map((doc) => {
                const isSelected = compareMode
                  ? compareDocIds.includes(doc.doc_id)
                  : uploadedDocId === doc.doc_id;
                return (
                  <button
                    key={doc.doc_id}
                    className={`doc-pill ${isSelected ? 'active' : ''}`}
                    onClick={() => handleSelectSavedDoc(doc)}
                  >
                    <span className="doc-pill-name">{doc.filename}</span>
                    <span className="doc-pill-meta">{doc.total_pages}p</span>
                  </button>
                );
              })}
            </div>
            {compareMode && (
              <button
                type="button"
                className="sample-button"
                disabled={compareDocIds.length < 2 || isQuerying}
                onClick={handleCompareDocuments}
              >
                <GitCompare size={14} />
                <span>
                  {compareDocIds.length >= 2
                    ? `Highlight Differences (${compareDocIds.length} Docs)`
                    : 'Select 2+ Docs Above'}
                </span>
              </button>
            )}
          </div>
        )}
      </div>

      {/* RIGHT PANEL: Chat Terminal Q&A */}
      <div className="chat-panel">
        <div className="chat-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <MessageSquare size={20} color="#3b82f6" />
            <span style={{ fontSize: '0.95rem', fontWeight: 700, letterSpacing: '0.5px' }}>
              Document Intelligence Terminal
            </span>
          </div>
          <div className="chat-header-actions">
            {uploadedDocId && (
              <div className="chat-subtitle">
                {compareMode && compareDocIds.length > 1
                  ? `COMPARE_MODE // ${compareDocIds.length} DOCS`
                  : `SYS_STATUS: ACTIVE // ${uploadedDocId}`}
              </div>
            )}
            {(uploadedDocId || messages.length > 0) && (
              <button className="export-button" onClick={handleExportReport} title="Export Summary, Extracted Fields & Q&A Report">
                <Download size={14} />
                <span>Export Report</span>
              </button>
            )}
          </div>
        </div>

        <div className="messages-container">
          {messages.length === 0 ? (
            <div className="empty-state">
              <HelpCircle className="empty-state-icon" size={72} />
              <h3>Intelligent Document Analyzer</h3>
              <p>
                Upload any PDF, DOCX, or TXT document to extract summaries, names, dates, amounts, and clauses—and ask
                questions grounded with page/section citations and supporting excerpts.
              </p>
              <button className="sample-button inline-sample" onClick={() => handleLoadSample('novatech_fy2025_10k')} disabled={isUploading}>
                <Sparkles size={15} />
                <span>Load Sample FY2025 10-K</span>
              </button>
              <button className="sample-button inline-sample" onClick={() => handleLoadSample('apex_msa_agreement')} disabled={isUploading}>
                <FileText size={15} />
                <span>Load Sample Legal Agreement</span>
              </button>
            </div>
          ) : (
            messages.map((msg, idx) => (
              <div key={idx} className={`message-row ${msg.sender}`}>
                <div className="message-bubble">
                  {msg.sender === 'bot' ? (
                    <MarkdownMessage text={msg.text} />
                  ) : (
                    <div style={{ whiteSpace: 'pre-line' }}>{msg.text}</div>
                  )}

                  {/* Grounding Evaluation + Clickable Source Citations */}
                  {msg.sender === 'bot' && (msg.groundingLabel || msg.citations?.length > 0 || msg.sources?.length > 0) && (
                    <div className="sources-block">
                      <div className="sources-container">
                        {msg.groundingLabel && (
                          <span className={`grounding-pill ${msg.absent ? 'absent' : msg.groundingScore >= 70 ? 'verified' : 'partial'}`}>
                            {msg.absent ? <AlertTriangle size={11} /> : <CheckCircle2 size={11} />}
                            <span>
                              {msg.groundingLabel}
                              {!msg.absent && msg.groundingScore !== undefined ? ` (${msg.groundingScore}%)` : ''}
                            </span>
                          </span>
                        )}

                        {!msg.absent &&
                          (msg.citations && msg.citations.length > 0
                            ? msg.citations
                            : (msg.sources || []).map((s) => ({ page: s, section_label: `Page ${s}`, snippet: '' }))
                          ).map((cit, cIdx) => {
                            const citKey = `${idx}-${cIdx}`;
                            const isOpen = expandedCitationKey === citKey;
                            const loc = cit.section_label || `Page ${cit.page}`;
                            return (
                              <button
                                key={cIdx}
                                type="button"
                                className={`source-badge ${isOpen ? 'open' : ''}`}
                                onClick={() => setExpandedCitationKey(isOpen ? null : citKey)}
                                title={cit.snippet ? 'Click to inspect supporting excerpt' : ''}
                              >
                                <span>{compareMode && cit.filename ? `${cit.filename} · ${loc}` : loc}</span>
                                {cit.snippet && (isOpen ? <ChevronUp size={11} /> : <ChevronDown size={11} />)}
                              </button>
                            );
                          })}

                        {msg.modelUsed && <span className="model-tag">{msg.modelUsed}</span>}
                      </div>

                      {!msg.absent &&
                        msg.citations?.map((cit, cIdx) => {
                          const citKey = `${idx}-${cIdx}`;
                          if (expandedCitationKey !== citKey || !cit.snippet) return null;
                          return (
                            <div key={citKey} className="citation-drawer">
                              <div className="citation-drawer-head">
                                <span>{cit.filename} — {cit.section_label || `Page ${cit.page}`}</span>
                                <span>BM25 Relevance: {cit.score}</span>
                              </div>
                              <pre className="citation-snippet">{cit.snippet}</pre>
                            </div>
                          );
                        })}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {isQuerying && (
            <div className="message-row bot">
              <div className="message-bubble" style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <RefreshCw className="loader-spinner" size={16} />
                <span>Retrieving passages & verifying grounding...</span>
              </div>
            </div>
          )}
          <div ref={messagesEndRef} />
        </div>

        {uploadedDocId && (
          <div className="prompt-chips">
            {getQuickPrompts().map((qp, idx) => {
              const isAbsence = qp.toLowerCase().includes('absence');
              return (
                <button
                  key={idx}
                  type="button"
                  className={`prompt-chip ${isAbsence ? 'absence' : ''}`}
                  disabled={isQuerying}
                  onClick={() => submitQuestion(qp)}
                >
                  {qp}
                </button>
              );
            })}
          </div>
        )}

        <div className="input-panel">
          <form onSubmit={handleSendQuery} className="input-container">
            <input
              type="text"
              className="chat-input"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={
                uploadedDocId
                  ? 'Ask a question grounded in the document...'
                  : 'Import a PDF/DOCX/TXT or click Load Sample 10-K Demo'
              }
              disabled={!uploadedDocId || isQuerying}
            />
            <button
              type="submit"
              className="send-button"
              disabled={!question.trim() || !uploadedDocId || isQuerying}
            >
              <Send size={16} />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
