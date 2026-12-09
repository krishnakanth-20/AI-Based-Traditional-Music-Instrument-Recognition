import { useEffect, useRef, useState } from 'react'
import { Button, Chip, IconButton, Slider } from '@mui/material'
import ArrowBackRounded from '@mui/icons-material/ArrowBackRounded'
import AudioFileOutlined from '@mui/icons-material/AudioFileOutlined'
import DeleteOutlineRounded from '@mui/icons-material/DeleteOutlineRounded'
import DownloadRounded from '@mui/icons-material/DownloadRounded'
import GraphicEqRounded from '@mui/icons-material/GraphicEqRounded'
import PauseRounded from '@mui/icons-material/PauseRounded'
import PlayArrowRounded from '@mui/icons-material/PlayArrowRounded'
import TimelineRounded from '@mui/icons-material/TimelineRounded'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import WaveSurfer from 'wavesurfer.js'
import { api, errorMessage } from './api'
import { useAudioLimits } from './audioLimits'
import { clock, dateTime, score, supported, timestamp, unsupported } from './format'
import { DeleteDialog } from './Workspace'
import { PageHeading, Pending, Problem } from './ui'
import { activeJob, stageLabel, watchPrediction } from './predictionJobs'

export function AnalysisPage() {
  const { id } = useParams()
  const location = useLocation()
  return <AnalysisDetail key={id} id={id} initial={location.state?.analysis} />
}

function AnalysisDetail({ id, initial }) {
  const { limits, error: limitsError, retry: retryLimits } = useAudioLimits()
  const [analysis, setAnalysis] = useState(initial?.id === id ? initial : null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [running, setRunning] = useState(false)
  const [pollRevision, setPollRevision] = useState(0)
  const [pollError, setPollError] = useState('')
  const [deleting, setDeleting] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const [downloadProgress, setDownloadProgress] = useState(null)
  const navigate = useNavigate()
  const job = analysis?.job
  const liveJobId = activeJob(job) ? job.id : null

  useEffect(() => {
    if (initial?.id === id && !revision) return
    const controller = new AbortController()
    setError('')
    api.get('/api/analysis/' + id, { signal: controller.signal })
      .then(({ data }) => setAnalysis(data))
      .catch((error) => { if (!controller.signal.aborted) setError(errorMessage(error)) })
    return () => controller.abort()
  }, [id, initial, revision])

  useEffect(() => {
    if (!liveJobId) return
    const controller = new AbortController()
    setPollError('')
    watchPrediction(liveJobId, controller.signal, (next) => {
      if (activeJob(next)) setAnalysis((current) => ({ ...current, job: next }))
    }, limits?.prediction_timeout_seconds).then(async (result) => {
      if (result.status === 'completed') {
        const { data } = await api.get('/api/analysis/' + id, { signal: controller.signal })
        if (!controller.signal.aborted) setAnalysis(data)
      } else {
        setAnalysis((current) => ({ ...current, job: result }))
      }
    }).catch((failure) => {
      if (!controller.signal.aborted) setPollError(errorMessage(failure))
    })
    return () => controller.abort()
  }, [id, liveJobId, pollRevision, limits?.prediction_timeout_seconds])

  async function run() {
    if (!limits) return
    setRunning(true)
    setError('')
    try {
      const { status, data } = await api.post('/api/predict', { upload_id: id, top_k: 5 }, {
        timeout: limits.prediction_timeout_seconds * 1000,
      })
      if (status === 202) setAnalysis((current) => ({ ...current, job: data }))
      else setAnalysis(data)
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setRunning(false)
    }
  }

  async function downloadReport() {
    setDownloading(true)
    setDownloadProgress(0)
    setError('')
    try {
      const response = await api.get('/api/analysis/' + id + '/report', {
        responseType: 'blob',
        timeout: 120000,
        onDownloadProgress: ({ loaded, total }) => {
          if (total) setDownloadProgress(Math.round((loaded / total) * 100))
        },
      })
      const disposition = response.headers['content-disposition'] || ''
      const match = disposition.match(/filename="([^"]+)"/i)
      const name = match ? match[1] : (analysis.filename.replace(/[^A-Za-z0-9._-]+/g, '_') || 'analysis') + '-report.pdf'
      const url = URL.createObjectURL(response.data)
      const link = document.createElement('a')
      link.href = url
      link.download = name
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (failure) {
      if (failure.response?.data instanceof Blob) {
        try { failure.response.data = JSON.parse(await failure.response.data.text()) } catch { /* keep original */ }
      }
      setError(errorMessage(failure))
    } finally {
      setDownloading(false)
      setDownloadProgress(null)
    }
  }

  if (!analysis) return error ? <Problem message={error} retry={() => setRevision(revision + 1)} />
    : <Pending message="Loading analysis…" />
  const { prediction } = analysis
  const dominant = prediction?.activity?.dominant_instrument
  return <>
    <Link className="back-link" to="/history"><ArrowBackRounded fontSize="inherit" /> Analysis history</Link>
    <PageHeading title={analysis.filename}
      description={dateTime(analysis.created_at) + ' - ' + timestamp(analysis.duration_seconds) + ' - ' + analysis.format.toUpperCase()}
      action={<div className="button-row">
        <Button variant="outlined" startIcon={<DownloadRounded />} onClick={downloadReport}
          disabled={!analysis.prediction || downloading || running}>
          {downloading ? `Downloading report${downloadProgress != null ? ` (${downloadProgress}%)` : '...'}` : 'Download PDF report'}
        </Button>
        <Button variant="outlined" color="error" startIcon={<DeleteOutlineRounded />}
          onClick={() => setDeleting(true)}>Delete</Button>
      </div>} />
    {error && <Problem message={error} />}
    {limitsError && !prediction && <Problem message={limitsError} retry={retryLimits} />}
    {pollError && <Problem message={pollError} retry={() => setPollRevision((value) => value + 1)} />}
    {job?.status === 'failed' && <Problem message={job.error || 'Analysis failed.'} />}
    {liveJobId && <Pending message={(job.status === 'queued' ? 'Queued' : 'Processing') + ' · ' + stageLabel(job)} />}
    {!prediction?.activity && !liveJobId && <div className="panel pending-analysis">
      <div><h2>{prediction ? 'Instrument timeline available' : 'Ready to analyze'}</h2>
        <p className="muted">Run the pretrained model to score instruments and calculate activity windows.</p></div>
      <Button variant="contained" onClick={run} disabled={running || !limits}>{running ? 'Analyzing…' : 'Run analysis'}</Button>
    </div>}
    {running && <Pending message="Analyzing instrument activity…" />}
    {prediction && <div className="metric-grid">
      <Metric label="Dominant instrument" icon={<GraphicEqRounded />} value={dominant?.instrument || 'Unknown'}
        help={dominant ? score(dominant.peak_score) + ' peak model score' : 'No supported activity to summarize'} />
      <Metric label="Instrument family" icon={<TimelineRounded />} value={prediction.activity?.families.map((item) => item.family).join(', ') || '-'}
        help={dominant ? timestamp(dominant.active_seconds) + ' of dominant activity' : 'Based on detected instruments'} />
      <Metric label="Model processing" icon={<AudioFileOutlined />} value={(prediction.processing_ms / 1000).toFixed(2) + ' s'}
        help={prediction.scored_windows + ' scored windows - threshold ' + prediction.threshold} />
    </div>}
    <div className="result-grid">
      <div className="result-main">
        <Playback analysis={analysis} />
        <section className="panel spectrogram-panel">
          <div className="section-heading"><h2>Mel spectrogram</h2><Chip size="small" variant="outlined" label="64 Mel bands" /></div>
          <img src={'data:image/png;base64,' + analysis.preview.mel_spectrogram_png_base64}
            alt="Mel spectrogram showing frequency energy over the trimmed audio preview" />
          <div className="axis"><span>{timestamp(analysis.preview.start_seconds)}</span><span>{timestamp(analysis.preview.end_seconds)}</span></div>
        </section>

        <FeaturesPanel features={analysis.features} />
      </div>
      <div className="result-sidebar">
        <PredictionPanel prediction={prediction} />
      </div>
    </div>
    {deleting && <DeleteDialog analysis={analysis} onClose={() => setDeleting(false)} onDeleted={() => navigate('/history', { replace: true })} />}
  </>
}

function Metric({ label, icon, value, help }) {
  return <section className="panel metric">
    <span className="metric-icon">{icon}</span>
    <div><p>{label}</p><strong>{value}</strong><small>{help}</small></div>
  </section>
}

function Playback({ analysis }) {
  const container = useRef(null)
  const player = useRef(null)
  const [seconds, setSeconds] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [ready, setReady] = useState(false)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const duration = analysis.duration_seconds
  const id = analysis.id

  useEffect(() => {
    const controller = new AbortController()
    setReady(false)
    setError('')
    setPlaying(false)
    setSeconds(0)
    const wave = WaveSurfer.create({
      container: container.current, waveColor: '#6e6094', progressColor: '#b195ff',
      cursorColor: '#5adac6', height: 96, barWidth: 2, barGap: 2, barRadius: 2, normalize: true,
    })
    player.current = wave
    wave.on('timeupdate', setSeconds)
    wave.on('play', () => setPlaying(true))
    wave.on('pause', () => setPlaying(false))
    wave.on('finish', () => setPlaying(false))
    wave.on('ready', () => setReady(true))
    api.get('/api/analysis/' + id + '/audio', { responseType: 'blob', signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return
        const preview = analysis.preview
        const fullPeaks = duration > 60 && preview?.start_seconds === 0 &&
          Math.abs(preview.end_seconds - duration) < 0.001 && preview.waveform?.length
        return fullPeaks ? wave.loadBlob(data, [preview.waveform.flat()], duration) : wave.loadBlob(data)
      })
      .catch(async (failure) => {
        if (controller.signal.aborted) return
        if (failure.response?.data instanceof Blob) {
          try { failure.response.data = JSON.parse(await failure.response.data.text()) } catch { /* Keep the original error. */ }
        }
        if (!controller.signal.aborted) setError(errorMessage(failure))
      })
    return () => {
      controller.abort()
      player.current = null
      wave.destroy()
    }
  }, [id, retry])

  function seek(value) {
    if (!ready) return
    player.current.setTime(value)
    setSeconds(value)
  }

  return <section className="panel playback-panel">
    <div className="section-heading"><div><h2>Audio activity</h2><p className="muted">Play or seek to explore detected windows.</p></div>
      <span className="wave-icon"><GraphicEqRounded /></span></div>
    <div className="waveform" ref={container} aria-hidden="true" />
    {error ? <Problem message={error} retry={() => setRetry(retry + 1)} />
      : !ready && <Pending message="Preparing private audio…" />}
    <div className="player-controls">
      <IconButton className="play-button" aria-label={playing ? 'Pause audio' : 'Play audio'} disabled={!ready}
        onClick={() => player.current.playPause().catch((failure) => setError(errorMessage(failure)))}>
        {playing ? <PauseRounded /> : <PlayArrowRounded />}
      </IconButton>
      <span className="timecode">{clock(seconds)}</span>
      <Slider aria-label="Playback position" disabled={!ready} min={0} max={duration} step={0.01}
        value={Math.min(seconds, duration)} onChange={(_, value) => seek(value)} getAriaValueText={timestamp} />
      <span className="timecode muted">{clock(duration)}</span>
    </div>
    {analysis.prediction?.activity && <Timeline activity={analysis.prediction.activity}
      duration={duration} seconds={seconds} seek={seek} ready={ready} />}
  </section>
}

function Timeline({ activity, duration, seconds, seek, ready }) {
  const [selected, setSelected] = useState(null)
  const active = selected ?? activity.segments.findLastIndex((item) => seconds >= item.start_seconds && seconds < item.end_seconds)
  const segment = activity.segments[active]
  const lanes = [...new Set(activity.timeline.map((hit) => hit.instrument))]
  return <div className="activity">
    <h3>Instrument activity timeline</h3>
    <p className="muted small">Approximate detection windows - {activity.window_seconds} s windows, {activity.stride_seconds} s stride</p>
    {!lanes.length && <p className="empty-timeline">No supported instrument activity met the threshold.</p>}
    {lanes.map((instrument) => <div className="timeline-row" key={instrument}>
      <strong className="capitalize">{instrument}</strong>
      <div className="timeline-track">
        {activity.timeline.filter((hit) => hit.instrument === instrument).map((hit) => {
          const highlighted = seconds >= hit.start_seconds && seconds < hit.end_seconds
          const label = instrument + ' from ' + timestamp(hit.start_seconds) + ' to ' + timestamp(hit.end_seconds)
          return <button type="button" key={hit.start_seconds} className={'timeline-interval' + (highlighted ? ' active' : '')}
            aria-label={label} title={label + ' - peak ' + score(hit.peak_score)}
            data-active={highlighted} disabled={!ready} onClick={() => seek(hit.start_seconds)}
            style={{ left: hit.start_seconds / duration * 100 + '%', width: (hit.end_seconds - hit.start_seconds) / duration * 100 + '%' }} />
        })}
        <span className="playhead" aria-hidden="true" style={{ left: Math.min(seconds / duration, 1) * 100 + '%' }} />
      </div>
    </div>)}
    <details className="raw-segments">
      <summary>Inspect individual windows</summary>
      <label className="segment-label">Audio window
        <select value={selected ?? 'follow'} onChange={(event) => {
          const value = event.target.value
          if (value === 'follow') setSelected(null)
          else { setSelected(Number(value)); seek(activity.segments[Number(value)].start_seconds) }
        }}>
          <option value="follow">Follow playback</option>
          {activity.segments.map((hit, index) => <option key={hit.start_seconds} value={index}>
            {timestamp(hit.start_seconds)} – {timestamp(hit.end_seconds)} - {hit.status}
          </option>)}
        </select>
      </label>
      {segment && <div className="window-readout">
        <p>{timestamp(segment.start_seconds)} – {timestamp(segment.end_seconds)} - <strong>{segment.status === 'unknown' ? 'Unknown' : segment.instruments.map((item) => item.instrument).join(', ')}</strong></p>
        {segment.target_scores.length
          ? <ScoreList items={segment.target_scores} />
          : <p className="muted">Silent window. Model scores are unavailable.</p>}
      </div>}
    </details>
  </div>
}

function ScoreList({ items }) {
  return <ul className="score-list">
    {items.map((item) => <li key={item.label}>
      <div><span>{item.label}</span><strong>{score(item.score)}</strong></div>
      <span className="score-track" aria-hidden="true"><span style={{ width: item.score * 100 + '%' }} /></span>
    </li>)}
  </ul>
}

function FeaturesPanel({ features }) {
  if (!features) return <section className="panel spectrogram-panel"><h2>Audio features</h2><p className="muted">Feature visualizations are not available for this analysis yet.</p></section>
  const cards = [
    { key: 'mel', title: 'Mel-spectrogram', item: features.mel_spectrogram, extra: `${features.mel_spectrogram.n_mels} mel bands` },
    { key: 'logmel', title: 'Log-Mel spectrogram', item: features.log_mel_spectrogram, extra: `${features.log_mel_spectrogram.n_mels} mel bands (dB)` },
    { key: 'mfcc', title: 'MFCC', item: features.mfcc, extra: `${features.mfcc.n_mfcc} coefficients` },
    { key: 'chroma', title: 'Chroma', item: features.chroma, extra: `${features.chroma.n_chroma} pitch classes` },
    { key: 'contrast', title: 'Spectral contrast', item: features.spectral_contrast, extra: `${features.spectral_contrast.bands} bands` },
  ]
  return <section className="panel spectrogram-panel">
    <div className="section-heading"><div><h2>Audio features</h2><p className="muted">Computed from the decoded audio for visualization (AST model uses its own internal features).</p></div></div>
    <div className="feature-grid">
      {cards.map((card) => <article key={card.key} className="feature-card">
        <h3>{card.title}</h3>
        <img src={'data:image/png;base64,' + card.item.image_png_base64} alt={card.title + ' visualization'} loading="lazy" />
        <div className="feature-meta"><span>{card.extra}</span><span>shape {card.item.shape.join(' x ')}</span><span>mean {card.item.mean.toFixed(3)}</span></div>
      </article>)}
    </div>
  </section>
}

function PredictionPanel({ prediction }) {
  return <>
    <section className="panel recognition-panel">
      <h2>Recognition results</h2>
      {!prediction ? <p className="muted">Run analysis to see model scores.</p> : <>
        {prediction.status === 'unknown' ? <div className="unknown">
          <strong>Unknown</strong><p>No supported instrument reached the {score(prediction.threshold)} threshold.</p>
        </div> : <div className="detected-list">{prediction.instruments.map((item) =>
          <Chip key={item.instrument} label={item.label + ' - ' + score(item.score)} color="secondary" variant="outlined" />)}</div>}
        <h3>Top model labels</h3>
        <ScoreList items={prediction.top_k} />
        {prediction.activity?.families.length > 0 && <>
          <h3>Detected families</h3>
          <ul className="family-list">{prediction.activity.families.map((item) => <li key={item.family}>
            <span className="capitalize">{item.family}</span><strong>{timestamp(item.active_seconds)}</strong>
          </li>)}</ul>
        </>}
      </>}
    </section>
    <section className="panel coverage-panel">
      <h2>Model coverage</h2>
      <h3>Direct labels</h3>
      <div className="coverage-chips">{(prediction?.supported_instruments || supported).map((name) =>
        <Chip className="capitalize" key={name} label={name} size="small" variant="outlined" />)}</div>
      <h3>Unsupported instruments</h3>
      <p className="muted">{(prediction?.unsupported_instruments || unsupported).join(', ')}.</p>
      {prediction && <details><summary>Model version</summary><p className="revision">{prediction.model}<br />{prediction.revision}
        {prediction.inference_backend && <><br />{prediction.inference_backend === 'onnx' ? 'ONNX Runtime' : 'PyTorch'}</>}
      </p></details>}
    </section>
  </>
}
