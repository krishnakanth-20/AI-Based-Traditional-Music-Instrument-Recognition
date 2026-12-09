import { useState } from 'react'
import { Button } from '@mui/material'
import { useSearchParams } from 'react-router-dom'
import { api } from './api'
import { useAuth } from './auth'
import { DatasetManagement } from './Dataset'
import { dateTime } from './format'
import { PageHeading } from './ui'
import { stageLabel } from './predictionJobs'
import { ActionDialog, countNumber, DataState, OperationsTable, OptionSelect, PAGE, PageControls, StateLabel, useOperations } from './operations-ui'

const admin = '/api/admin'
const tabs = [['overview', 'Overview'], ['dataset', 'Dataset'], ['users', 'Users'], ['models', 'Model registry'], ['jobs', 'Prediction jobs'], ['audit', 'Audit log']]
const roles = [['user', 'User'], ['contributor', 'Contributor'], ['admin', 'Admin']]
const millis = (value) => value == null ? '—' : countNumber.format(Math.round(value)) + ' ms'

export function AdminDashboard() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('view') || 'overview'
  const content = { overview: Overview, dataset: DatasetManagement, users: Users, models: Models, jobs: PredictionQueue, audit: Audit }
  const active = Object.hasOwn(content, tab) ? tab : 'overview'
  const ActiveTab = content[active]
  return <>
    <PageHeading eyebrow="Workspace administration" title="Admin dashboard"
      description="Monitor real activity, manage access and review dataset contributions." />
    <nav className="ops-tabs" aria-label="Admin sections">
      {tabs.map(([id, label]) => <Button key={id} variant={id === active ? 'contained' : 'text'}
        aria-pressed={id === active} onClick={() => setParams(id === 'overview' ? {} : { view: id })}>{label}</Button>)}
    </nav>
    <ActiveTab />
  </>
}

function Stat({ label, value, detail }) {
  return <section className="panel ops-stat">
    <h2>{label}</h2><strong>{typeof value === 'number' ? countNumber.format(value) : value}</strong>
    {detail && <small>{detail}</small>}
  </section>
}

function TrendChart({ title, series }) {
  const peak = Math.max(1, ...series.map((entry) => entry.count))
  const total = series.reduce((sum, row) => sum + row.count, 0)
  return <section className="panel ops-card">
    <div className="ops-heading-row">
      <div><h2>{title}</h2><p className="muted small">Last 30 days - UTC</p></div>
      <strong>{countNumber.format(total)}</strong>
    </div>
    <div className="trend-chart" role="img" aria-label={title + ', daily counts: ' + series.map((row) => row.date + ': ' + row.count).join(', ')}>
      {series.map((row) => <span key={row.date} title={row.date + ' - ' + row.count}
        style={{ height: Math.max(2, row.count / peak * 100) + '%' }} data-empty={!row.count} />)}
    </div>
    <div className="chart-axis"><span>{series[0]?.date}</span><span>{series.at(-1)?.date}</span></div>
    {!total && <p className="muted small">No activity in this period.</p>}
  </section>
}

function Distribution({ title, rows, dataset }) {
  const peak = Math.max(1, ...rows.map((row) => dataset ? row.approved + row.pending + row.rejected : row.count))
  return <section className="panel ops-card">
    <h2>{title}</h2>
    <p className="muted small">{dataset ? 'Every submission, by review state' : 'Saved detections, one count per instrument per analysis'}</p>
    {!rows.length && <p className="ops-chart-empty">No records to chart yet.</p>}
    {dataset && rows.length > 0 && <div className="ops-chart-legend">
      {['approved', 'pending', 'rejected'].map((value) => <StateLabel key={value} value={value} />)}
    </div>}
    <ul className="ops-bar-list">
      {rows.map((row) => {
        const values = dataset ? [row.approved, row.pending, row.rejected] : [row.count]
        return <li key={row.instrument} title={dataset ? values.join(' approved / pending / rejected: ') : undefined}>
          <span className="capitalize">{row.instrument}</span>
          <span className="ops-bar" aria-hidden="true">
            {values.map((value, index) => <i key={index} style={{ width: value / peak * 100 + '%' }} />)}
          </span>
          <strong aria-label={dataset ? row.approved + ' approved, ' + row.pending + ' pending, ' + row.rejected + ' rejected' : undefined}>
            {values.reduce((sum, value) => sum + value, 0)}
          </strong>
        </li>
      })}
    </ul>
  </section>
}

function Overview() {
  const resource = useOperations(admin + '/overview')
  return <DataState resource={resource}>{(overview) => <>
    <div className="ops-stat-grid">
      <Stat label="Total users" value={overview.total_users} detail="Registered accounts" />
      <Stat label="Active users" value={overview.active_users} detail="Enabled accounts" />
      <Stat label="Contributors" value={overview.contributors} detail="Accounts with contributor role" />
      <Stat label="Audio analyses" value={overview.total_analyses} detail="Saved uploads" />
      <Stat label="Detected predictions" value={overview.detected_predictions} />
      <Stat label="Unknown predictions" value={overview.unknown_predictions} />
      <Stat label="Quiz attempts" value={overview.quiz_attempts} />
      <Stat label="Dataset submissions" value={overview.dataset_submissions} />
      <Stat label="Average processing" value={millis(overview.average_processing_ms)}
        detail={countNumber.format(overview.timed_predictions) + ' saved timings'} />
    </div>
    <div className="panel ops-card processing-states">
      <div><h2>Analysis processing</h2><p className="muted small">Synchronous processing - status of saved uploads</p></div>
      <div className="processing-counts">{Object.entries(overview.processing).map(([state, count]) =>
        <div key={state}><StateLabel value={state} /> <strong>{countNumber.format(count)}</strong></div>)}</div>
    </div>
    <div className="ops-chart-grid">
      <TrendChart title="Daily analysis activity" series={overview.daily_analyses} />
      <TrendChart title="User registration trends" series={overview.daily_registrations} />
      <Distribution title="Instrument detections" rows={overview.detections} />
      <Distribution title="Dataset class distribution" rows={overview.dataset_classes} dataset />
    </div>
  </>}</DataState>
}

function Users() {
  const [offset, setOffset] = useState(0)
  const [edit, setEdit] = useState(null)
  const [role, setRole] = useState('')
  const { user, reloadProfile } = useAuth()
  const resource = useOperations(admin + '/users?limit=' + PAGE + '&offset=' + offset)

  return <>
    <div className="ops-heading-row"><div><h2>Users and access</h2>
      <p className="muted">Manage account roles and access status.</p></div></div>
    <DataState resource={resource}>{(rows) => <>
      {rows.length ? <OperationsTable label="User accounts" headers={['Account', 'Role', 'Status', 'Actions']}>
        {rows.map((row) => <tr key={row.id}>
          <td><strong>{row.full_name}</strong><small>{row.email}</small><small className="ops-id">{row.id}</small></td>
          <td className="capitalize">{row.role}</td>
          <td><StateLabel value={row.is_active ? 'active' : 'inactive'} /></td>
          <td className="ops-account-actions">
            <Button onClick={() => { setRole(row.role); setEdit({ row, kind: 'role' }) }}>Change role</Button>
            <Button color={row.is_active ? 'error' : 'primary'} onClick={() => setEdit({ row, kind: 'status' })}>
              {row.is_active ? 'Deactivate' : 'Activate'}
            </Button>
          </td>
        </tr>)}
      </OperationsTable> : <div className="panel empty-state">No user accounts on this page.</div>}
      <PageControls offset={offset} setOffset={setOffset} length={rows.length} />
    </>}</DataState>
    {edit && <ActionDialog
      title={edit.kind === 'role' ? 'Change account role?' : (edit.row.is_active ? 'Deactivate' : 'Activate') + ' account?'}
      confirmLabel="Apply change" onClose={() => setEdit(null)}
      disabled={edit.kind === 'role' && edit.row.role === role}
      onConfirm={async () => {
        const { row, kind } = edit
        await api.patch(admin + '/users/' + row.id + '/' + kind, kind === 'role' ? { role } : { is_active: !row.is_active })
        if (row.id === user.id) await reloadProfile().catch(() => {})
        else resource.reload()
      }}>
      <p className="muted">{edit.row.full_name} - {edit.row.email}</p>
      {edit.kind === 'role' ? <OptionSelect label="New role" value={role} options={roles} onChange={(event) => setRole(event.target.value)} />
        : <p>{edit.row.is_active ? 'This revokes the account\'s sessions and prevents sign-in.' : 'This restores the account\'s ability to sign in.'}</p>}
    </ActionDialog>}
  </>
}

function Models() {
  const resource = useOperations(admin + '/models')
  return <>
    <div className="ops-heading-row"><div><h2>Model registry</h2>
      <p className="muted">Checkpoint metadata and measured inference timing.</p></div></div>
    <DataState resource={resource}>{(rows) => rows.length ? <div className="ops-model-grid">
      {rows.map((row) => <section key={row.version} className="panel ops-card">
        <div className="ops-heading-row"><h2>{row.model_name}</h2><StateLabel value={row.stage} /></div>
        <dl className="ops-details">
          <div><dt>Version</dt><dd>{row.version}</dd></div>
          <div><dt>Architecture</dt><dd>{row.architecture}</dd></div>
          <div><dt>Checkpoint revision</dt><dd className="ops-id">{row.checkpoint_revision}</dd></div>
          <div><dt>Threshold</dt><dd>{row.threshold}</dd></div>
          <div><dt>Supported</dt><dd>{row.supported_instruments.join(', ')}</dd></div>
          <div><dt>Unsupported targets</dt><dd>{row.unsupported_instruments.join(', ')}</dd></div>
          <div><dt>Recorded predictions</dt><dd>{row.metrics.timed_predictions} with timings</dd></div>
          <div><dt>Average processing</dt><dd>{millis(row.metrics.average_processing_ms)}</dd></div>
        </dl>
        <p className="muted small">Instrument recognition accuracy on the target collection is unmeasured.</p>
      </section>)}
    </div> : <div className="panel empty-state">No model versions are registered.</div>}</DataState>
  </>
}

const eventNames = {
  'user.role_changed': 'Changed role', 'user.status_changed': 'Changed account status',
  'dataset.approved': 'Approved dataset submission', 'dataset.rejected': 'Rejected dataset submission',
  'dataset.metadata_exported': 'Exported approved metadata',
  'prediction.retried': 'Retried prediction job',
}

function PredictionQueue() {
  const resource = useOperations(admin + '/jobs')
  const [retry, setRetry] = useState(null)
  const availability = {
    disabled: 'Background predictions disabled', broker_unavailable: 'Redis unavailable',
    no_response: 'No prediction worker responded', responding: 'Prediction workers responding',
  }
  return <>
    <div className="ops-heading-row">
      <div><h2>Prediction jobs</h2><p className="muted">Saved queue states and live worker replies.</p></div>
      <Button onClick={resource.reload}>Refresh</Button>
    </div>
    <DataState resource={resource}>{(data) => <>
      <div className="ops-stat-grid">
        {Object.entries(data.counts).map(([key, value]) =>
          <Stat key={key} label={key[0].toUpperCase() + key.slice(1)} value={value} />)}
        <Stat label="Average completed duration" value={millis(data.average_processing_ms)}
          detail={data.measured_completed_jobs + ' measured jobs'} />
        <Stat label="Worker availability" value={availability[data.worker_availability.state]}
          detail={data.worker_availability.workers.join(', ')} />
      </div>
      {data.jobs.length ? <OperationsTable label="Recent prediction jobs" headers={['Analysis', 'Status', 'Stage', 'Attempt', 'Duration', 'Action']}>
        {data.jobs.map((job) => <tr key={job.id}>
          <td>{job.filename}<small className="ops-id">{job.id}</small></td>
          <td><StateLabel value={job.status} /></td>
          <td>{stageLabel(job)}{job.error && <small>{job.error}</small>}</td>
          <td>{job.attempt} / {job.max_attempts}</td>
          <td>{millis(job.processing_ms)}</td>
          <td>{job.status === 'failed' && data.worker_availability.state !== 'disabled' &&
            <Button onClick={() => setRetry(job)}>Retry</Button>}</td>
        </tr>)}
      </OperationsTable> : <div className="panel empty-state ops-section-title">No background prediction jobs yet.</div>}
    </>}</DataState>
    {retry && <ActionDialog title="Retry failed prediction?" confirmLabel="Queue retry" onClose={() => setRetry(null)}
      onConfirm={async () => { await api.post(admin + '/jobs/' + retry.id + '/retry'); resource.reload() }}>
      <p>Queue a new prediction for {retry.filename}.</p>
    </ActionDialog>}
  </>
}

function Audit() {
  const [offset, setOffset] = useState(0)
  const resource = useOperations(admin + '/audit?limit=' + PAGE + '&offset=' + offset)
  return <>
    <div className="ops-heading-row"><div><h2>Admin audit log</h2><p className="muted">Recorded access changes, dataset reviews and CSV exports.</p></div></div>
    <DataState resource={resource}>{(rows) => <>
      {rows.length ? <OperationsTable label="Admin audit events" headers={['When', 'Administrator', 'Action', 'Details']}>
        {rows.map((event) => <tr key={event.id}>
          <td>{dateTime(event.created_at)}</td><td>{event.actor_name}</td>
          <td>{eventNames[event.action] || event.action}</td>
          <td>{Object.entries(event.details).map(([key, value]) =>
            <small key={key}>{key.replaceAll('_', ' ')}: {String(value)}</small>)}
            {event.target_id && <small className="ops-id">{event.target_id}</small>}</td>
        </tr>)}
      </OperationsTable> : <div className="panel empty-state">No audit events on this page.</div>}
      <PageControls offset={offset} setOffset={setOffset} length={rows.length} />
    </>}</DataState>
  </>
}
