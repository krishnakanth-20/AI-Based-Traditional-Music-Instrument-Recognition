import { useEffect, useState } from 'react'
import { Button, Checkbox, Dialog, DialogActions, DialogContent, DialogTitle, FormControlLabel, TextField } from '@mui/material'
import { api, errorMessage } from './api'
import { acceptedExtensions, dateTime, supported, unsupported, timestamp } from './format'
import { uploadLimitText, useAudioLimits } from './audioLimits'
import { PageHeading, Pending, Problem } from './ui'
import { ActionDialog, DataState, OperationsTable, OptionSelect, PAGE, PageControls, StateLabel, useOperations } from './operations-ui'

const instruments = [...supported, ...unsupported].sort()
const choices = instruments.map((instrument) => [instrument, instrument[0].toUpperCase() + instrument.slice(1)])
const types = [['solo', 'Solo'], ['ensemble', 'Ensemble']]
const licenses = ['CC0', 'Public Domain', 'CC BY 3.0', 'CC BY 4.0', 'CC BY-SA 3.0', 'CC BY-SA 4.0']
const statusOptions = [['', 'All statuses'], ['pending', 'Pending'], ['approved', 'Approved'], ['rejected', 'Rejected']]
const mine = '/api/contributor/submissions'
const dataset = '/api/admin/dataset'

function SampleDetails({ item }) {
  return <dl className="ops-details">
    <div><dt>Recording</dt><dd className="capitalize">{item.instrument} - {item.recording_type} - {timestamp(item.duration_seconds)}</dd></div>
    <div><dt>Artist</dt><dd>{item.artist}</dd></div>
    <div><dt>License</dt><dd>{item.license}</dd></div>
    <div><dt>Source</dt><dd><a href={item.source_url} target="_blank" rel="noreferrer">Open submitted source</a></dd></div>
    <div><dt>Description</dt><dd>{item.description}</dd></div>
    {item.review && <div><dt>Review feedback</dt><dd>{item.review.feedback || 'No additional feedback.'}</dd></div>}
  </dl>
}

function PrivateSample({ id }) {
  const [state, setState] = useState({})
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let url
    const controller = new AbortController()
    setState({})
    api.get(mine + '/' + id + '/audio', { responseType: 'blob', signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) {
          url = URL.createObjectURL(data)
          setState({ url })
        }
      }).catch(async (error) => {
        if (error.response?.data instanceof Blob) {
          try { error.response.data = JSON.parse(await error.response.data.text()) } catch { /* Use the HTTP error. */ }
        }
        if (!controller.signal.aborted) setState({ error: errorMessage(error) })
      })
    return () => {
      controller.abort()
      if (url) URL.revokeObjectURL(url)
    }
  }, [id, attempt])
  if (state.error) return <Problem message={state.error} retry={() => setAttempt(attempt + 1)} />
  return state.url ? <audio className="ops-audio" controls preload="metadata" aria-label="Submission audio" src={state.url} />
    : <Pending message="Loading private audio..." />
}

function SampleDialog({ item, close, afterReview, admin }) {
  const [license, setLicense] = useState(false)
  const [attribution, setAttribution] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [decision, setDecision] = useState(null)
  const canReview = admin && item.status === 'pending'
  if (decision) return <ActionDialog
    title={(decision === 'approved' ? 'Approve' : 'Reject') + ' submission?'}
    onClose={() => setDecision(null)} color={decision === 'rejected' ? 'error' : 'primary'}
    confirmLabel={decision === 'approved' ? 'Confirm approval' : 'Confirm rejection'}
    onConfirm={async () => {
      await api.post(dataset + '/' + item.id + '/review', {
        decision, license_verified: license, attribution_verified: attribution, feedback,
      })
      afterReview()
    }}>
    <p className="muted">{decision === 'approved'
      ? 'This recording will become eligible for approved dataset metadata exports.'
      : 'The recording will remain private and the contributor will see your feedback.'}</p>
    <strong>{item.filename}</strong>
  </ActionDialog>
  return <Dialog open onClose={close} maxWidth="sm" fullWidth>
    <DialogTitle>{admin ? 'Dataset submission' : 'Your submission'}</DialogTitle>
    <DialogContent className="ops-dialog">
      <strong>{item.filename}</strong>
      <SampleDetails item={item} />
      <PrivateSample id={item.id} />
      {canReview && <div className="review-form">
        <p className="muted">Check the submitted source and compare the license and creator credit before approving.</p>
        <FormControlLabel control={<Checkbox checked={license} onChange={(_, value) => setLicense(value)} />} label="License verified" />
        <FormControlLabel control={<Checkbox checked={attribution} onChange={(_, value) => setAttribution(value)} />} label="Attribution verified" />
        <TextField label="Review feedback" fullWidth multiline minRows={2} value={feedback}
          onChange={(event) => setFeedback(event.target.value)} helperText="Required for rejection"
          slotProps={{ htmlInput: { maxLength: 2000 } }} />
      </div>}
    </DialogContent>
    <DialogActions>
      <Button onClick={close}>Close</Button>
      {canReview && <>
        <Button color="error" disabled={!feedback.trim()} onClick={() => setDecision('rejected')}>Reject</Button>
        <Button variant="contained" disabled={!license || !attribution} onClick={() => setDecision('approved')}>Approve</Button>
      </>}
    </DialogActions>
  </Dialog>
}

function SubmissionRows({ rows, onOpen, admin }) {
  return <OperationsTable label={admin ? 'Dataset submissions' : 'Your submissions'}
    headers={['Recording', ...(admin ? ['Contributor'] : []), 'Review status', 'Uploaded', 'Action']}>
    {rows.map((row) => <tr key={row.id}>
      <td><strong>{row.filename}</strong><small className="capitalize">{row.instrument} - {row.recording_type} - {timestamp(row.duration_seconds)}</small></td>
      {admin && <td>{row.contributor.name}<small>{row.contributor.email}</small></td>}
      <td><StateLabel value={row.status} />{!admin && row.review?.feedback && <small>{row.review.feedback}</small>}</td>
      <td>{dateTime(row.created_at)}</td>
      <td><Button onClick={() => onOpen(row)} aria-label={(admin ? 'Review ' : 'View ') + row.filename}>
        {admin ? 'Open review' : 'View submission'}
      </Button></td>
    </tr>)}
  </OperationsTable>
}

export function ContributorDashboard() {
  const { limits, error: limitsError, retry: retryLimits } = useAudioLimits()
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState(null)
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const resource = useOperations(mine + '?limit=' + PAGE + '&offset=' + offset)

  async function submit(event) {
    event.preventDefault()
    setNotice('')
    setError('')
    if (!limits) return
    if (!file || !file.size) return setError('Choose a non-empty audio file.')
    if (file.size > limits.max_bytes) return setError(`Upload exceeds the ${limits.max_bytes / (1024 ** 2)} MiB limit.`)
    const form = event.currentTarget
    const metadata = Object.fromEntries(new FormData(form))
    const body = new FormData()
    body.append('file', file)
    body.append('metadata', JSON.stringify(metadata))
    setBusy(true)
    try {
      await api.post(mine, body, { timeout: limits.upload_timeout_seconds * 1000 })
      form.reset()
      setFile(null)
      setNotice('Submission uploaded. An administrator will review its source and license.')
      if (offset) setOffset(0)
      else resource.reload()
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setBusy(false)
    }
  }

  return <>
    <PageHeading eyebrow="Dataset contributions" title="Contributor workspace"
      description="Submit documented recordings and track review decisions." />
    <form className="panel ops-card contributor-form" onSubmit={submit}>
      <h2>Submit a recording</h2>
      {limitsError ? <Problem message={limitsError} retry={retryLimits} /> :
        <p className="muted">{limits ? `WAV, MP3, FLAC, M4A, MP4, WebM or Ogg - up to ${uploadLimitText(limits)}.` : 'Loading upload limits…'}</p>}
      <div className="ops-form-grid">
        <OptionSelect label="Instrument" name="instrument" options={choices} />
        <OptionSelect label="Recording type" name="recording_type" options={types} />
        <TextField name="artist" label="Artist or credited creator" size="small" required
          slotProps={{ htmlInput: { maxLength: 160 } }} />
        <OptionSelect label="License" name="license" options={licenses.map((value) => [value, value])} />
        <TextField className="ops-wide-field" name="source_url" label="Public source URL" type="url" size="small" required />
        <TextField className="ops-wide-field" name="description" label="Recording description" size="small"
          required multiline minRows={2} slotProps={{ htmlInput: { maxLength: 2000 } }} />
      </div>
      <div className="ops-upload-row">
        <Button component="label" variant="outlined" disabled={busy || !limits}>Choose audio
          <input type="file" aria-label="Choose audio file" className="ops-file" required
            accept={acceptedExtensions.map((extension) => '.' + extension).join(',')}
            onChange={(event) => setFile(event.target.files[0] || null)} />
        </Button>
        <span className="muted">{file?.name || 'No file selected'}</span>
        <Button variant="contained" type="submit" disabled={busy || !limits}>{busy ? 'Validating upload...' : 'Submit recording'}</Button>
      </div>
      {notice && <p role="status" className="ops-success">{notice}</p>}
      {error && <Problem message={error} />}
    </form>
    <h2 className="ops-section-title">Your submissions</h2>
    <DataState resource={resource}>{(rows) => <>
      {rows.length ? <SubmissionRows rows={rows} onOpen={setSelected} />
        : <div className="panel empty-state">No submissions on this page.</div>}
      <PageControls offset={offset} setOffset={setOffset} length={rows.length} />
    </>}</DataState>
    {selected && <SampleDialog item={selected} close={() => setSelected(null)} />}
  </>
}

export function DatasetManagement() {
  const [filters, setFilters] = useState({ instrument: '', contributor: '', recording_type: '', status: '' })
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')
  const [exporting, setExporting] = useState(false)
  const query = new URLSearchParams({ limit: PAGE, offset })
  Object.entries(filters).forEach(([key, value]) => { if (value) query.set(key, value.trim()) })
  const resource = useOperations(dataset + '?' + query)
  function setFilter(key, value) {
    setOffset(0)
    setFilters({ ...filters, [key]: value })
  }
  async function exportApproved() {
    setExporting(true)
    setError('')
    try {
      const { data } = await api.get(dataset + '/export', { responseType: 'blob' })
      const url = URL.createObjectURL(data)
      const link = document.createElement('a')
      link.href = url
      link.download = 'raga-approved-dataset.csv'
      link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) {
      setError(errorMessage(error))
    } finally {
      setExporting(false)
    }
  }
  return <>
    <div className="ops-heading-row">
      <div><h2>Dataset submissions</h2><p className="muted">Review audio and verify its license and attribution.</p></div>
      <Button variant="outlined" onClick={exportApproved} disabled={exporting}>Export approved CSV</Button>
    </div>
    <div className="ops-filters">
      <OptionSelect label="Instrument" value={filters.instrument} options={ [['', 'All instruments'], ...choices] }
        onChange={(event) => setFilter('instrument', event.target.value)} />
      <OptionSelect label="Recording type" value={filters.recording_type} options={ [['', 'All types'], ...types] }
        onChange={(event) => setFilter('recording_type', event.target.value)} />
      <OptionSelect label="Review status" value={filters.status} options={statusOptions}
        onChange={(event) => setFilter('status', event.target.value)} />
      <form onSubmit={(event) => {
        event.preventDefault()
        setFilter('contributor', new FormData(event.currentTarget).get('contributor'))
      }}>
        <TextField key={filters.contributor} name="contributor" label="Contributor ID" size="small" defaultValue={filters.contributor}
          slotProps={{ htmlInput: { pattern: '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}' } }} />
        <Button type="submit">Filter</Button>
        {filters.contributor && <Button onClick={() => setFilter('contributor', '')}>Clear</Button>}
      </form>
    </div>
    {error && <Problem message={error} />}
    <DataState resource={resource}>{(rows) => <>
      {rows.length ? <SubmissionRows rows={rows} onOpen={setSelected} admin />
        : <div className="panel empty-state">No dataset submissions match these filters.</div>}
      <PageControls offset={offset} setOffset={setOffset} length={rows.length} />
    </>}</DataState>
    {selected && <SampleDialog item={selected} close={() => setSelected(null)}
      afterReview={() => { setSelected(null); resource.reload() }} admin />}
  </>
}
