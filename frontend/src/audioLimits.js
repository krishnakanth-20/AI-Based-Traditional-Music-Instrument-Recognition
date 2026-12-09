import { useEffect, useState } from 'react'
import { errorMessage, publicApi } from './api'

export function useAudioLimits() {
  const [limits, setLimits] = useState(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    publicApi.get('/api/audio/limits', { signal: controller.signal })
      .then(({ data }) => setLimits(data))
      .catch((failure) => { if (!controller.signal.aborted) setError(errorMessage(failure)) })
    return () => controller.abort()
  }, [revision])
  function retry() {
    setError('')
    setRevision((value) => value + 1)
  }
  return { limits, error, retry }
}

export function uploadLimitText(limits) {
  return `${limits.max_bytes / (1024 ** 2)} MiB and ${limits.max_duration_seconds} seconds`
}
