// -*- coding: utf-8 -*-
import React, { useState, useRef } from 'react';
import { 
  Upload, FileText, Send, RefreshCw, X, ShieldAlert,
  HelpCircle, MessageSquare, BarChart2, TrendingUp, DollarSign, Percent
} from 'lucide-react';
import { 
  LineChart, Line, XAxis, YAxis, CartesianGrid, 
  Tooltip, ResponsiveContainer, Legend 
} from 'recharts';
import './App.css';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export default function App() {
  // File Upload State
  const [selectedFile, setSelectedFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadedDocId, setUploadedDocId] = useState(null);
  const [uploadedFilename, setUploadedFilename] = useState('');
  const [totalPages, setTotalPages] = useState(0);
  const [chartData, setChartData] = useState([]);
  
  // Chat Q&A State
  const [question, setQuestion] = useState('');
  const [isQuerying, setIsQuerying] = useState(false);
  const [messages, setMessages] = useState([]);
  const [error, setError] = useState('');
  
  const fileInputRef = useRef(null);

  // Financial Number Formatter Helper (e.g. $12.5B or $450.0M)
  const formatCurrency = (val) => {
    if (val === undefined || val === null || isNaN(val)) return '$0';
    const num = Number(val);
    if (Math.abs(num) >= 1e9) {
      return `$${(num / 1e9).toFixed(1)}B`;
    }
    if (Math.abs(num) >= 1e6) {
      return `$${(num / 1e6).toFixed(1)}M`;
    }
    if (Math.abs(num) >= 1e3) {
      return `$${(num / 1e3).toFixed(1)}K`;
    }
    return `$${num}`;
  };

  // Drag & Drop Handler
  const handleDragOver = (e) => e.preventDefault();
  const handleDrop = (e) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      if (file.type === "application/pdf") {
        uploadFile(file);
      } else {
        setError("Only PDF files are supported.");
      }
    }
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      uploadFile(e.target.files[0]);
    }
  };

  // Upload File API Call
  const uploadFile = async (file) => {
    setSelectedFile(file);
    setIsUploading(true);
    setError('');
    setUploadedDocId(null);
    setChartData([]);
    setMessages([]);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch(`${API_URL}/upload`, {
        method: 'POST',
        body: formData,
      });

      if (!res.ok) {
        const detail = await res.json();
        throw new Error(detail.detail || 'Upload failed');
      }

      const data = await res.json();
      setUploadedDocId(data.doc_id);
      setUploadedFilename(data.filename);
      setTotalPages(data.total_pages);
      setChartData(data.chart_data || []);
      
      setMessages([
        {
          sender: 'bot',
          text: `Successfully parsed and indexed **${data.filename}** (${data.total_pages} pages). I have built a custom vector index. What would you like to analyze about this report?`
        }
      ]);
    } catch (err) {
      setError(err.message || 'Failed to upload and parse report.');
      setSelectedFile(null);
    } finally {
      setIsUploading(false);
    }
  };

  // Reset Document State
  const handleReset = () => {
    setSelectedFile(null);
    setUploadedDocId(null);
    setUploadedFilename('');
    setTotalPages(0);
    setChartData([]);
    setMessages([]);
    setError('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  // Ask Question API Call
  const handleSendQuery = async (e) => {
    e.preventDefault();
    if (!question.trim() || !uploadedDocId || isQuerying) return;

    const userMessage = { sender: 'user', text: question };
    setMessages((prev) => [...prev, userMessage]);
    setQuestion('');
    setIsQuerying(true);
    setError('');

    try {
      const res = await fetch(`${API_URL}/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          doc_id: uploadedDocId,
          question: userMessage.text
        })
      });

      if (!res.ok) {
        const detail = await res.json();
        throw new Error(detail.detail || 'Query failed');
      }

      const data = await res.json();
      setMessages((prev) => [
        ...prev,
        {
          sender: 'bot',
          text: data.answer,
          sources: data.sources || []
        }
      ]);
    } catch (err) {
      setError(err.message || 'Failed to query the AI assistant.');
    } finally {
      setIsQuerying(false);
    }
  };

  // Calculate Key metrics dynamically
  const getLatestKPIs = () => {
    if (!chartData || chartData.length === 0) return null;
    const latest = chartData[chartData.length - 1];
    const previous = chartData.length >= 2 ? chartData[chartData.length - 2] : null;

    const rev = latest.revenue;
    const inc = latest.net_income;
    const margin = rev ? ((inc / rev) * 100).toFixed(1) : 0;

    let revGrowth = null;
    if (previous && previous.revenue) {
      revGrowth = (((rev - previous.revenue) / previous.revenue) * 100).toFixed(1);
    }

    let incGrowth = null;
    if (previous && previous.net_income) {
      incGrowth = (((inc - previous.net_income) / previous.net_income) * 100).toFixed(1);
    }

    return {
      revenue: rev,
      income: inc,
      margin,
      revGrowth,
      incGrowth
    };
  };

  const kpis = getLatestKPIs();

  return (
    <div className="terminal-layout">
      {/* LEFT SIDEBAR: File Upload & Financial Chart */}
      <div className="sidebar-panel">
        <div className="terminal-header">
          <div className="terminal-title">
            <BarChart2 size={24} color="#10b981" />
            <h1>FinAI Terminal</h1>
          </div>
          <div className="pulse-dot"></div>
        </div>

        {/* Upload box (if no file loaded) */}
        {!selectedFile && (
          <div 
            className="upload-container"
            onDragOver={handleDragOver}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current.click()}
          >
            <Upload className="upload-icon" size={38} />
            <div className="upload-title">Import Financial PDF</div>
            <div className="upload-subtitle">Drag-and-drop or click to browse</div>
            <input 
              type="file" 
              ref={fileInputRef} 
              onChange={handleFileChange} 
              accept=".pdf" 
              style={{ display: 'none' }} 
            />
          </div>
        )}

        {/* Loader during PDF analysis */}
        {isUploading && (
          <div className="upload-container">
            <RefreshCw className="upload-icon loader-spinner" size={32} />
            <div className="upload-title">Indexing & Parsing Statement...</div>
            <div className="upload-subtitle">Generating Markdown tables and vector hashes</div>
          </div>
        )}

        {/* Display Error Message */}
        {error && (
          <div className="error-banner">
            <ShieldAlert size={18} style={{ marginRight: '6px', display: 'inline' }} />
            {error}
          </div>
        )}

        {/* Active Loaded File Card */}
        {uploadedDocId && (
          <div className="active-file-card">
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px', overflow: 'hidden' }}>
              <FileText size={20} color="#10b981" style={{ flexShrink: 0 }} />
              <div className="file-info">
                <div className="file-name">{uploadedFilename}</div>
                <div className="file-meta">{totalPages} Pages Active</div>
              </div>
            </div>
            <button className="reset-button" onClick={handleReset}>
              <X size={18} />
            </button>
          </div>
        )}

        {/* Dashboard Glowing KPI Cards */}
        <div className="kpi-grid">
          <div className="kpi-card revenue">
            <span className="kpi-label">Revenue</span>
            <span className="kpi-value">{kpis ? formatCurrency(kpis.revenue) : '$ --'}</span>
            <span className={`kpi-trend ${kpis && kpis.revGrowth >= 0 ? 'up' : 'down'}`}>
              {kpis && kpis.revGrowth ? (
                <>
                  <TrendingUp size={10} style={{ display: 'inline' }} /> 
                  {kpis.revGrowth >= 0 ? '+' : ''}{kpis.revGrowth}% YoY
                </>
              ) : '--'}
            </span>
          </div>
          
          <div className="kpi-card income">
            <span className="kpi-label">Net Income</span>
            <span className="kpi-value">{kpis ? formatCurrency(kpis.income) : '$ --'}</span>
            <span className={`kpi-trend ${kpis && kpis.incGrowth >= 0 ? 'up' : 'down'}`}>
              {kpis && kpis.incGrowth ? (
                <>
                  <TrendingUp size={10} style={{ display: 'inline' }} />
                  {kpis.incGrowth >= 0 ? '+' : ''}{kpis.incGrowth}% YoY
                </>
              ) : '--'}
            </span>
          </div>

          <div className="kpi-card margin">
            <span className="kpi-label">Margin</span>
            <span className="kpi-value">{kpis ? `${kpis.margin}%` : '-- %'}</span>
            <span className="kpi-trend up" style={{ color: '#f59e0b' }}>
              {kpis ? (kpis.margin > 15 ? 'Highly Profitable' : 'Stable') : '--'}
            </span>
          </div>
        </div>

        {/* Animated Recharts Line Chart */}
        {uploadedDocId && chartData.length > 0 && (
          <div className="dashboard-card">
            <div className="dashboard-title">
              <span>Historical Trend</span>
              <div className="chart-legend">
                <div className="legend-item">
                  <div className="legend-color" style={{ backgroundColor: '#10b981' }}></div>
                  <span>Revenue</span>
                </div>
                <div className="legend-item">
                  <div className="legend-color" style={{ backgroundColor: '#6366f1' }}></div>
                  <span>Income</span>
                </div>
              </div>
            </div>
            
            <div style={{ width: '100%', height: 210 }}>
              <ResponsiveContainer>
                <LineChart data={chartData} margin={{ top: 5, right: 5, left: -25, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1f2430" vertical={false} />
                  <XAxis dataKey="year" stroke="#64748b" fontSize={10} tickLine={false} />
                  <YAxis 
                    stroke="#64748b" 
                    fontSize={10} 
                    tickLine={false} 
                    tickFormatter={formatCurrency} 
                  />
                  <Tooltip 
                    contentStyle={{ backgroundColor: '#0d111b', borderColor: 'rgba(255,255,255,0.05)', borderRadius: '8px' }}
                    labelStyle={{ color: '#64748b', fontSize: '11px', fontWeight: 'bold' }}
                    itemStyle={{ fontSize: '12px' }}
                    formatter={(value) => [formatCurrency(value), null]}
                  />
                  <Line 
                    name="Revenue"
                    type="monotone" 
                    dataKey="revenue" 
                    stroke="#10b981" 
                    strokeWidth={2.5}
                    activeDot={{ r: 6 }} 
                    dot={{ r: 4 }}
                  />
                  <Line 
                    name="Net Income"
                    type="monotone" 
                    dataKey="net_income" 
                    stroke="#6366f1" 
                    strokeWidth={2.5}
                    activeDot={{ r: 6 }} 
                    dot={{ r: 4 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </div>

      {/* RIGHT PANEL: Chat Terminal Q&A */}
      <div className="chat-panel">
        <div className="chat-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <MessageSquare size={20} color="#3b82f6" />
            <span style={{ fontSize: '0.95rem', fontWeight: 700, letterSpacing: '0.5px' }}>Financial Analyst Terminal</span>
          </div>
          {uploadedDocId && (
            <div className="chat-subtitle">
              SYS_STATUS: ACTIVE // {uploadedDocId}
            </div>
          )}
        </div>

        <div className="messages-container">
          {messages.length === 0 ? (
            <div className="empty-state">
              <HelpCircle className="empty-state-icon" size={72} />
              <h3>Financial Statement Analyzer</h3>
              <p>
                Import a corporate financial document (10-K, 10-Q, or PDF statement) to initialize the vector database engine. 
                You can then perform table-aware queries with zero hallucination.
              </p>
            </div>
          ) : (
            messages.map((msg, idx) => (
              <div key={idx} className={`message-row ${msg.sender}`}>
                <div className="message-bubble">
                  <div style={{ whiteSpace: 'pre-line' }}>{msg.text}</div>
                  
                  {/* Citing Sources / Pages */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="sources-container">
                      <span>Citations:</span>
                      {msg.sources.map((src, sIdx) => (
                        <span key={sIdx} className="source-badge">Page {src}</span>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
          
          {/* Query Loading placeholder */}
          {isQuerying && (
            <div className="message-row bot">
              <div className="message-bubble" style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                <RefreshCw className="loader-spinner" size={16} />
                <span>Scanning vectors & generating report...</span>
              </div>
            </div>
          )}
        </div>

        {/* Q&A Input Panel */}
        <div className="input-panel">
          <form onSubmit={handleSendQuery} className="input-container">
            <input 
              type="text" 
              className="chat-input"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder={uploadedDocId ? "Ask a financial question (e.g. Compare the operating margins)..." : "Please import a statement first"}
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
