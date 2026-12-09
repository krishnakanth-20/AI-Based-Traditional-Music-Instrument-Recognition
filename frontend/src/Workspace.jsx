import { useCallback, useEffect, useRef, useState } from 'react'
import { Button, Chip, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle, IconButton, LinearProgress } from '@mui/material'
import ArrowForwardRounded from '@mui/icons-material/ArrowForwardRounded'
import AudioFileOutlined from '@mui/icons-material/AudioFileOutlined'
import CloudUploadOutlined from '@mui/icons-material/CloudUploadOutlined'
import GraphicEqRounded from '@mui/icons-material/GraphicEqRounded'
import HistoryOutlined from '@mui/icons-material/HistoryOutlined'
import MicNoneRounded from '@mui/icons-material/MicNoneRounded'
import StopRounded from '@mui/icons-material/StopRounded'
import DeleteOutlineRounded from '@mui/icons-material/DeleteOutlineRounded'
import { Link, useNavigate } from 'react-router-dom'
import { api, errorMessage } from './api'
import { GraphicMotif } from './Account'
import { acceptedExtensions, clock, dateTime, supported } from './format'
import { uploadLimitText, useAudioLimits } from './audioLimits'
import { useRecorder } from './useRecorder'
import { stageLabel, watchPrediction } from './predictionJobs'
import { PageHeading, Pending, Problem } from './ui'

const MAX_BATCH = 10
const MAX_CONCURRENT = 2

function newItem(file) {
  return { id: `${Date.now()}-${Math.random().toString(36).slice(2)}`, file, status: 'ready', progress: null, message: '', analysisId: null, error: '' }
}

function validateFile(chosen, limits) {
  const extension = (chosen.name.split('.').pop() || '').toLowerCase()
  if (!acceptedExtensions.includes(extension)) return 'Unsupported format. Use WAV, MP3, FLAC, M4A, MP4, WebM or Ogg.'
  if (!chosen.size) return 'The selected audio file is empty.'
  if (chosen.size > limits.max_bytes) return `File exceeds the ${limits.max_bytes / (1024 ** 2)} MiB limit.`
  return ''
}

export function Dashboard() {
  const navigate = useNavigate()
  const input = useRef(null)
  const [items, setItems] = useState([])
  const [drag, setDrag] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { limits, error: limitsError, retry: retryLimits } = useAudioLimits()

  function addFiles(list) {
    if (!limits) return
    setError('')
    const files = Array.from(list || [])
    if (!files.length) return
    setItems((current) => {
      const next = [...current]
      for (const file of files) {
        if (next.length >= MAX_BATCH) { setError(`Batch limit is ${MAX_BATCH} files. Some files were not added.`); break }
        const problem = validateFile(file, limits)
        next.push(problem ? { ...newItem(file), status: 'failed', error: problem, message: 'Validation failed' } : newItem(file))
      }
      return next
    })
  }

  const recorder = useRecorder((file) => addFiles([file]), setError, limits)
  const locked = !limits || busy || recorder.state !== 'idle'

  const update = useCallback((id, patch) => {
    setItems((current) => current.map((item) => item.id === id ? { ...item, ...patch } : item))
  }, [])

  async function processOne(item) {
    let analysisId = item.analysisId
    try {
      if (!analysisId) {
        update(item.id, { status: 'uploading', progress: 0, error: '', message: 'Uploading...' })
        const form = new FormData()
        form.append('file', item.file)
        const response = await api.post('/api/audio/upload', form, {
          timeout: limits.upload_timeout_seconds * 1000,
          onUploadProgress: ({ progress }) => update(item.id, { progress: progress == null ? null : progress * 100 }),
        })
        analysisId = response.data.id
        update(item.id, { analysisId, progress: 100 })
      }
      update(item.id, { status: 'predicting', progress: null, error: '', message: 'Analyzing...' })
      const response = await api.post('/api/predict', { upload_id: analysisId, top_k: 5 }, {
        timeout: limits.prediction_timeout_seconds * 1000,
      })
      if (response.status === 202) {
        const job = response.data
        update(item.id, { jobId: job.id, status: job.status, message: stageLabel(job), analysisId })
        return { ok: false, analysisId }
      }
      update(item.id, { status: 'done', jobId: null, progress: null, message: 'Analysis complete', analysisId })
      return { ok: true, analysisId }
    } catch (failure) {
      update(item.id, { status: 'failed', progress: null, error: errorMessage(failure), message: 'Failed', analysisId })
      return { ok: false, analysisId }
    }
  }

  async function analyzeAll() {
    if (locked) return
    const queue = items.filter((item) => ['ready', 'failed', 'unconfirmed'].includes(item.status) &&
      (item.analysisId || !validateFile(item.file, limits)))
    if (!queue.length) return
    setBusy(true)
    setError('')
    let cursor = 0
    let lastSuccess = null
    async function worker() {
      while (cursor < queue.length) {
        const item = queue[cursor++]
        const result = await processOne(item)
        if (result.ok) lastSuccess = result.analysisId
      }
    }
    const workers = Array.from({ length: Math.min(MAX_CONCURRENT, queue.length) }, () => worker())
    await Promise.all(workers)
    setBusy(false)
    if (items.length === 1 && lastSuccess) navigate('/analyses/' + lastSuccess)
  }

  function removeItem(id) { if (!busy) setItems((current) => current.filter((i) => i.id !== id)) }
  function clearFinished() { if (!busy) setItems((current) => current.filter((i) => !['done', 'failed'].includes(i.status))) }

  const readyCount = limits ? items.filter((i) => ['ready', 'failed', 'unconfirmed'].includes(i.status) &&
    (i.analysisId || !validateFile(i.file, limits))).length : 0
  const doneCount = items.filter((i) => i.status === 'done').length

  return <>
    <section className="hero">
      <div className="hero-ring hero-ring-one" aria-hidden="true" />
      <div className="hero-ring hero-ring-two" aria-hidden="true" />
      <GraphicMotif />
      <div className="hero-copy">
        <span className="eyebrow"><GraphicEqRounded fontSize="inherit" /> Instrument recognition</span>
        <h1>Listen closer.</h1>
        <p>Analyze Indian instruments in recordings and see when the model detects them.</p>
      </div>
    </section>
    <div className="workspace-grid">
      <section className="panel upload-panel" aria-labelledby="upload-heading">
        <h2 id="upload-heading">New analysis</h2>
        <p className="muted">Upload one or more files, or record from your microphone. Each file is validated and analyzed independently.</p>
        <input ref={input} type="file" hidden multiple accept={acceptedExtensions.map((extension) => '.' + extension).join(',')}
          onChange={(event) => { addFiles(event.target.files); event.target.value = '' }} />
        <button type="button" className={'dropzone' + (drag ? ' dragging' : '')} disabled={locked}
          onClick={() => input.current.click()}
          onDragOver={(event) => { event.preventDefault(); if (!locked) setDrag(true) }}
          onDragLeave={() => setDrag(false)}
          onDrop={(event) => { event.preventDefault(); setDrag(false); if (!locked) addFiles(event.dataTransfer.files) }}>
          <span className="upload-icon"><CloudUploadOutlined /></span>
          <strong>{items.length ? `${items.length} file(s) selected` : 'Drop audio here or browse'}</strong>
          <span>WAV, MP3, FLAC, M4A, MP4, WebM or Ogg - up to {MAX_BATCH} files</span>
        </button>
        {limitsError ? <Problem message={limitsError} retry={retryLimits} /> :
          <p className="file-limits">{limits ? `Up to ${uploadLimitText(limits)} per recording.` : 'Loading upload limits…'} Batch limit: {MAX_BATCH} files, {MAX_CONCURRENT} concurrent submissions.</p>}
        <div className="button-row upload-actions">
          {recorder.state === 'recording'
            ? <Button variant="outlined" startIcon={<StopRounded />} onClick={recorder.stop}>Stop recording - {clock(recorder.seconds)}</Button>
            : <Button variant="outlined" startIcon={<MicNoneRounded />} disabled={locked || !recorder.supported}
              onClick={() => { setError(''); recorder.start() }}>
              {recorder.state === 'requesting' ? 'Waiting for permission' : recorder.state === 'finishing' ? 'Preparing recording' : 'Record audio'}
            </Button>}
          <Button variant="contained" endIcon={<ArrowForwardRounded />} disabled={!readyCount || locked} onClick={analyzeAll}>
            {busy ? 'Analyzing batch...' : `Analyze ${readyCount || ''} file${readyCount === 1 ? '' : 's'}`.trim()}
          </Button>
          {items.some((i) => ['done','failed'].includes(i.status)) && !busy && <Button variant="text" onClick={clearFinished}>Clear finished</Button>}
        </div>
        {!recorder.supported && <p className="muted small">Microphone recording requires HTTPS or localhost and a compatible browser.</p>}
        {items.length > 0 && <ul className="batch-list" aria-label="Batch upload items">
          {items.map((item) => <li key={item.id} className={`batch-item batch-${item.status}`}>
            {item.jobId && ['queued', 'processing'].includes(item.status) &&
              <BatchWatcher itemId={item.id} jobId={item.jobId} update={update} timeout={limits?.prediction_timeout_seconds} />}
            <div className="batch-item-main">
              <div className="batch-file"><AudioFileOutlined fontSize="small" /><span className="batch-name">{item.file.name}</span><span className="muted small">{(item.file.size / (1024 * 1024)).toFixed(2)} MiB</span></div>
              <div className="batch-meta">
                <Chip size="small" label={item.status} variant={item.status === 'done' ? 'filled' : 'outlined'} color={item.status === 'done' ? 'success' : item.status === 'failed' ? 'error' : 'default'} />
                {item.analysisId && <Link className="inline-link" to={'/analyses/' + item.analysisId}>Open</Link>}
                {!busy && item.status !== 'uploading' && item.status !== 'predicting' && <IconButton size="small" aria-label={`Remove ${item.file.name}`} onClick={() => removeItem(item.id)}><DeleteOutlineRounded fontSize="small" /></IconButton>}
              </div>
            </div>
            {['uploading', 'predicting', 'queued', 'processing'].includes(item.status) && <div className="batch-progress">
              <span className="muted small">{item.message}</span>
              <LinearProgress variant={item.status === 'uploading' && item.progress != null ? 'determinate' : 'indeterminate'} value={item.progress || 0} />
            </div>}
            {item.error && <p className="error-text small">{item.error}</p>}
          </li>)}
        </ul>}
        {busy && <p className="muted small" role="status">Processing batch: {doneCount}/{items.length} complete. Partial failures do not affect successful files.</p>}
        {error && <Problem message={error} />}
      </section>
      <aside className="panel model-panel">
        <div className="model-icon"><GraphicEqRounded /></div>
        <h2>Model coverage</h2>
        <p className="muted">The pretrained AudioSet model has direct labels for three instruments.</p>
        <div className="coverage-chips">{supported.map((name) => <Chip key={name} label={name} size="small" className="capitalize" />)}</div>
        <div className="model-foot"><span className="teal-dot" /> Distil AST AudioSet</div>
      </aside>
    </div>
    <section className="recent-section">
      <div className="section-heading"><h2>Recent analyses</h2><Button component={Link} to="/history" endIcon={<ArrowForwardRounded />}>View history</Button></div>
      <HistoryList compact />
    </section>
  </>
}

function BatchWatcher({ itemId, jobId, update, timeout }) {
  useEffect(() => {
    const controller = new AbortController()
    watchPrediction(jobId, controller.signal, (job) => {
      update(itemId, {
        status: job.status === 'completed' ? 'done' : job.status,
        message: stageLabel(job), error: job.error || '',
      })
    }, timeout).catch((error) => {
      if (!controller.signal.aborted) update(itemId, { status: 'unconfirmed', error: errorMessage(error) })
    })
    return () => controller.abort()
  }, [itemId, jobId, update, timeout])
  return null
}

export function DeleteDialog({ analysis, onClose, onDeleted }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function remove() {
    setBusy(true)
    setError('')
    try {
      await api.delete('/api/analysis/' + analysis.id)
      onDeleted()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <Dialog open onClose={busy ? undefined : onClose} aria-labelledby="delete-title">
    <DialogTitle id="delete-title">Delete analysis?</DialogTitle>
    <DialogContent>
      <DialogContentText>This permanently deletes {analysis.filename} and its saved results.</DialogContentText>
      {error && <Problem message={error} />}
    </DialogContent>
    <DialogActions>
      <Button onClick={onClose} disabled={busy} autoFocus>Cancel</Button>
      <Button color="error" variant="contained" disabled={busy} onClick={remove}>{busy ? 'Deleting...' : 'Delete analysis'}</Button>
    </DialogActions>
  </Dialog>
}

export function HistoryPage() {
  return <>
    <PageHeading title="Analysis history" description="Revisit your recordings and their saved instrument activity."
      action={<Button component={Link} to="/" variant="contained">New analysis</Button>} />
    <HistoryList />
  </>
}

function HistoryList({ compact = false }) {
  const [items, setItems] = useState(null)
  const [error, setError] = useState('')
  const [offset, setOffset] = useState(0)
  const [reload, setReload] = useState(0)
  const [selected, setSelected] = useState(null)
  const limit = compact ? 3 : 20

  useEffect(() => {
    const controller = new AbortController()
    setItems(null)
    setError('')
    api.get('/api/analysis/history', { params: { limit, offset }, signal: controller.signal })
      .then(({ data }) => setItems(data))
      .catch((failure) => { if (!controller.signal.aborted) setError(errorMessage(failure)) })
    return () => controller.abort()
  }, [limit, offset, reload])

  if (error) return <Problem message={error} retry={() => setReload(reload + 1)} />
  if (!items) return <Pending message="Loading analyses..." />
  if (!items.length && !offset) return <div className="panel empty-state">
    <HistoryOutlined /><div><strong>No analyses yet</strong><p>Your recordings will appear here after upload.</p></div>
  </div>
  return <>
    <ul className="panel history-list">
      {items.map((item) => <li key={item.id}>
        <Link className="history-link" to={'/analyses/' + item.id}>
          <span className="file-icon"><AudioFileOutlined /></span>
          <span className="history-name"><strong>{item.filename}</strong><small>{dateTime(item.created_at)} - {clock(item.duration_seconds)}</small></span>
          <Chip size="small" label={item.predicted_at ? 'Analyzed' : 'Ready to analyze'} variant="outlined" />
        </Link>
        {!compact && <IconButton aria-label={'Delete ' + item.filename} onClick={() => setSelected(item)}><DeleteOutlineRounded /></IconButton>}
      </li>)}
    </ul>
    {!compact && (offset > 0 || items.length === limit) && <div className="pagination">
      <Button disabled={!offset} onClick={() => setOffset(offset - limit)}>Previous</Button>
      <Button disabled={items.length < limit} onClick={() => setOffset(offset + limit)}>Next</Button>
    </div>}
    {selected && <DeleteDialog analysis={selected} onClose={() => setSelected(null)}
      onDeleted={() => { setSelected(null); if (items.length === 1 && offset) setOffset(offset - limit); else setReload(reload + 1) }} />}
  </>
}
