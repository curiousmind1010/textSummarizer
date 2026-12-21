import React, { useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

function App() {
  const [file, setFile] = useState(null)
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [elapsed, setElapsed] = useState(null)
  const [dragging, setDragging] = useState(false)
  const [model, setModel] = useState('OpenRouter')
  const [usedModel, setUsedModel] = useState('')
  const [promptType, setPromptType] = useState('meeting')

  React.useEffect(() => { fetch('/api/config').then(r => r.json()).then(d => setModel(d.model)).catch(() => {}) }, [])

  function selectFile(candidate) {
    if (!candidate) return
    const ext = candidate.name.toLowerCase().split('.').pop()
    if (!['txt', 'pdf'].includes(ext)) {
      setError('Choose a .txt or .pdf file.')
      return
    }
    setFile(candidate)
    setNotes('')
    setError('')
  }

  async function submit(event) {
    event.preventDefault()
    setError('')
    setNotes('')
    if (!file) return setError('Choose a transcript file first.')
    setBusy(true)
    const startedAt = Date.now()
    setElapsed(0)
    const timer = window.setInterval(() => setElapsed((Date.now() - startedAt) / 1000), 100)
    try {
      const body = new FormData()
      body.append('file', file)
      body.append('prompt_type', promptType)
      const response = await fetch('/api/notes/file', { method: 'POST', body })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Could not process the transcript.')
      setNotes(data.notes)
      setUsedModel(data.model || model)
    } catch (err) {
      setError(err.message || 'Something went wrong. Please try again.')
    } finally {
      window.clearInterval(timer)
      setElapsed((Date.now() - startedAt) / 1000)
      setBusy(false)
    }
  }

  async function copyNotes() {
    try { await navigator.clipboard.writeText(notes) } catch { setError('Could not access the clipboard.') }
  }

  function downloadNotes() {
    const url = URL.createObjectURL(new Blob([notes], { type: 'text/markdown;charset=utf-8' }))
    const a = document.createElement('a')
    a.href = url
    a.download = 'meeting-notes.md'
    a.click()
    URL.revokeObjectURL(url)
  }

  function downloadPdf() {
    const escaped = notes.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    const w = window.open('', '_blank')
    if (!w) return setError('Allow pop-ups to export the PDF.')
    w.document.write(`<html><head><title>Meeting notes</title><style>body{font:14px Arial,sans-serif;line-height:1.55;margin:40px;color:#26332d;white-space:pre-wrap}h1{font-size:20px}</style></head><body><h1>Meeting notes</h1>${escaped}</body></html>`)
    w.document.close()
    w.focus()
    w.print()
  }

  return <main className="shell">
    <header className="topbar"><a className="brand" href="#"><span className="brand-mark">T</span> Summarizer</a><span className="local-pill"><span /> Model: {model}</span></header>
    <section className="hero">
      <h1>Turn texts <em>into clear notes.</em></h1>
      <p className="subhead">Upload text, select context (e.g., Meeting or Learning) to get a detailed summary of the text.</p>
    </section>

    <section className="workspace">
      <form className="upload-card" onSubmit={submit}>
        <div className="card-heading"><div><span className="step">01</span><h2>Add the file to summarize</h2></div><span className="format-tag">TXT or PDF</span></div>
        <label className="prompt-select-label" htmlFor="prompt-type">Summary type</label>
        <select id="prompt-type" className="prompt-select" value={promptType} onChange={e => setPromptType(e.target.value)}>
          <option value="meeting">Meeting summary</option>
          <option value="learning">Learning / video summary</option>
        </select>
        <label className={`dropzone ${file ? 'has-file' : ''} ${dragging ? 'dragging' : ''}`} htmlFor="file-upload"
          onDragOver={e => { e.preventDefault(); setDragging(true) }}
          onDragLeave={() => setDragging(false)}
          onDrop={e => { e.preventDefault(); setDragging(false); selectFile(e.dataTransfer.files?.[0]) }}>
          <input id="file-upload" type="file" accept=".txt,.pdf,text/plain,application/pdf" onChange={e => selectFile(e.target.files?.[0])} />
          <span className="upload-icon">{file ? '✓' : '↑'}</span>
          <strong>{file ? file.name : 'Choose a file or drop it here'}</strong>
          <span className="file-hint">{file ? `${(file.size / 1024 / 1024).toFixed(2)} MB · Ready to process` : 'Text-based PDF or plain text'}</span>
          {!file && <span className="browse-button">Browse files</span>}
        </label>
        <button className="primary-button" type="submit" disabled={busy || !file}>{busy ? <><span className="spinner" /> Creating summary…</> : <>Summarize the text <span>↗</span></>}</button>
        {error && <div className="error-box" role="alert"><span>!</span>{error}</div>}
        {elapsed !== null && <p className="privacy-note">{busy ? 'Generating summary' : error ? 'Summary failed' : 'Summary created'} · {elapsed.toFixed(1)}s</p>}
      </form>

      <section className={`result-card ${notes ? 'ready' : ''}`} aria-live="polite">
        <div className="card-heading"><div><span className="step">02</span><h2>Your {promptType === 'learning' ? 'learning notes' : 'meeting notes'}</h2></div>{notes && <div className="result-actions"><span className="used-model">Model: {usedModel}</span><button onClick={copyNotes} title="Copy notes">Copy</button><button onClick={downloadNotes} title="Download notes">↓ .md</button><button onClick={downloadPdf} title="Export PDF">↓ PDF</button></div>}</div>
        {notes ? <article className="notes"><Markdown text={notes} /></article> : <div className="empty-result"><div className="document-icon"><span /><span /><span /></div><strong>Your summary will appear here</strong></div>}
      </section>
    </section>
    <footer><span>Summarized by AI</span><span className="footer-status">OpenRouter model: {model}</span></footer>
  </main>
}

function Markdown({ text }) {
  const safeInline = value => value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
  return <div>{text.split('\n').map((line, i) => {
    if (line.startsWith('## ')) return <h3 key={i}>{line.slice(3)}</h3>
    if (line.startsWith('- ')) return <p className="note-bullet" key={i}><span>•</span><span dangerouslySetInnerHTML={{ __html: safeInline(line.slice(2)) }} /></p>
    return line.trim() ? <p key={i}>{line}</p> : <div className="note-gap" key={i} />
  })}</div>
}

createRoot(document.getElementById('root')).render(<App />)
