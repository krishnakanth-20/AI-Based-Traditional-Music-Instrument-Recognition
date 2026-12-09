import { api } from './api'

export const activeJob = (job) => ['queued', 'processing'].includes(job?.status)

export function stageLabel(job) {
  return {
    waiting: 'Waiting for a worker', retry_wait: 'Waiting to retry',
    decoding: 'Decoding audio', inference: 'Scoring instrument activity',
    saving: 'Saving analysis', completed: 'Analysis complete', failed: 'Analysis failed',
  }[job.stage] || job.status
}

function pause(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal.aborted) return reject(signal.reason)
    const timer = setTimeout(() => {
      signal.removeEventListener('abort', abort)
      resolve()
    }, ms)
    function abort() {
      clearTimeout(timer)
      reject(signal.reason)
    }
    signal.addEventListener('abort', abort, { once: true })
  })
}

export async function watchPrediction(id, signal, onUpdate, processingTimeoutSeconds = 990) {
  let deadline = Date.now() + 30 * 60 * 1000
  let status
  let interval = 2000
  while (Date.now() < deadline) {
    await pause(interval, signal)
    try {
      const { data } = await api.get('/api/jobs/' + id, { signal, timeout: 6000 })
      if (status !== data.status && data.status === 'processing') {
        deadline = Date.now() + processingTimeoutSeconds * 1000
      } else if (status === 'processing' && data.status === 'queued') {
        deadline = Date.now() + 30 * 60 * 1000
      }
      status = data.status
      onUpdate(data)
      if (!activeJob(data)) return data
    } catch (error) {
      if (signal.aborted || (error.response && ![429, 502, 503, 504].includes(error.response.status))) throw error
    }
    interval = Math.min(12000, Math.round(interval * 1.4))
  }
  throw new Error('Status checks paused. The analysis may still be running.')
}
