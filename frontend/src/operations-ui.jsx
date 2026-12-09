import { useEffect, useState } from 'react'
import { Button, Dialog, DialogActions, DialogContent, DialogTitle } from '@mui/material'
import { api, errorMessage } from './api'
import { Pending, Problem } from './ui'
import './operations.css'

export const PAGE = 20
export const countNumber = new Intl.NumberFormat()

export function useOperations(url) {
  const [result, setResult] = useState({})
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setResult({ url, revision })
    api.get(url, { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setResult({ url, revision, data })
    }).catch((error) => {
      if (!controller.signal.aborted) setResult({ url, revision, error: errorMessage(error) })
    })
    return () => controller.abort()
  }, [url, revision])
  return {
    ...(result.url === url && result.revision === revision ? result : {}),
    reload: () => setRevision((value) => value + 1),
  }
}

export function DataState({ resource, children }) {
  if (resource.error) return <Problem message={resource.error} retry={resource.reload} />
  return resource.data == null ? <Pending message="Loading records..." /> : children(resource.data)
}

export function PageControls({ offset, setOffset, length }) {
  return (offset > 0 || length === PAGE) && <div className="pagination">
    <Button disabled={!offset} onClick={() => setOffset(offset - PAGE)}>Previous</Button>
    <Button disabled={length !== PAGE} onClick={() => setOffset(offset + PAGE)}>Next</Button>
  </div>
}

export function OptionSelect({ label, options, ...props }) {
  return <label className="ops-select"><span>{label}</span>
    <select {...props}>{options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select>
  </label>
}

export function OperationsTable({ headers, children, label }) {
  return <div className="panel ops-table-wrap" tabIndex={0} role="region" aria-label={label}>
    <table className="ops-table">
      <thead><tr>{headers.map((item) => <th key={item} scope="col">{item}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table>
  </div>
}

export function StateLabel({ value }) {
  return <span className={'ops-state ops-state-' + value}>{value}</span>
}

export function ActionDialog({ title, children, onClose, onConfirm, confirmLabel = 'Confirm', color = 'primary', disabled }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function confirm() {
    setError('')
    setBusy(true)
    try {
      await onConfirm()
      onClose()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }
  return <Dialog open onClose={busy ? undefined : onClose} fullWidth maxWidth="sm">
    <DialogTitle>{title}</DialogTitle>
    <DialogContent className="ops-dialog">{children}{error && <Problem message={error} />}</DialogContent>
    <DialogActions>
      <Button onClick={onClose} disabled={busy}>Cancel</Button>
      <Button onClick={confirm} disabled={busy || disabled} variant="contained" color={color}>
        {busy ? 'Saving...' : confirmLabel}
      </Button>
    </DialogActions>
  </Dialog>
}
