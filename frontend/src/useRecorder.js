import { useEffect, useRef, useState } from 'react'

const candidates = [
  ['audio/webm;codecs=opus', 'webm'], ['audio/ogg;codecs=opus', 'ogg'],
  ['audio/mp4', 'm4a'], ['audio/webm', 'webm'],
]

export function useRecorder(onFile, onError, limits) {
  const [state, setState] = useState('idle')
  const [seconds, setSeconds] = useState(0)
  const active = useRef(null)
  const generation = useRef(0)
  const supported = Boolean(window.MediaRecorder && navigator.mediaDevices?.getUserMedia)

  function release(recording) {
    clearInterval(recording.ticker)
    clearTimeout(recording.timer)
    recording.stream.getTracks().forEach((track) => track.stop())
  }

  useEffect(() => () => {
    generation.current += 1
    const recording = active.current
    if (recording) {
      active.current = null
      if (recording.recorder.state !== 'inactive') recording.recorder.stop()
      release(recording)
    }
  }, [])

  function stop() {
    const recording = active.current
    if (recording?.recorder.state === 'recording') {
      setState('finishing')
      recording.recorder.stop()
    }
  }

  async function start() {
    if (!supported || !limits || state !== 'idle') return
    const attempt = ++generation.current
    let stream
    setSeconds(0)
    setState('requesting')
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (generation.current !== attempt) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      const selected = candidates.find(([mime]) => MediaRecorder.isTypeSupported(mime))
      const recorder = new MediaRecorder(stream, selected ? { mimeType: selected[0] } : undefined)
      const recording = { recorder, stream, chunks: [], size: 0, oversized: false }
      active.current = recording
      recorder.ondataavailable = (event) => {
        if (!event.data.size || recording.oversized) return
        recording.size += event.data.size
        if (recording.size > limits.max_bytes) {
          recording.oversized = true
          stop()
        } else {
          recording.chunks.push(event.data)
        }
      }
      function finish() {
        release(recording)
        if (generation.current !== attempt || active.current !== recording) return false
        active.current = null
        setState('idle')
        return true
      }
      recorder.onerror = () => {
        if (finish()) onError('Microphone recording failed. Try recording again.')
      }
      recorder.onstop = () => {
        if (!finish()) return
        if (recording.oversized) {
          onError('Microphone recording exceeded the upload size limit. Try a shorter recording.')
          return
        }
        const mime = recorder.mimeType || recording.chunks[0]?.type || ''
        const accepted = candidates.find(([type]) => mime.split(';')[0] === type.split(';')[0])
        const extension = accepted?.[1] || (mime.startsWith('audio/wav') ? 'wav' : null)
        if (!extension || !recording.chunks.length) {
          onError('The browser did not produce a supported recording.')
          return
        }
        onFile(new File(recording.chunks, 'microphone-recording.' + extension, { type: mime }))
      }
      const started = performance.now()
      recorder.start(250)
      recording.ticker = setInterval(() => setSeconds((performance.now() - started) / 1000), 200)
      recording.timer = setTimeout(stop, Math.max(250, limits.max_duration_seconds * 1000 - 1000))
      setState('recording')
    } catch (error) {
      if (active.current && active.current.stream === stream) {
        release(active.current)
        active.current = null
      } else {
        stream?.getTracks().forEach((track) => track.stop())
      }
      if (generation.current === attempt) {
        setState('idle')
        onError(error.name === 'NotAllowedError'
          ? 'Microphone permission was denied. You can still upload an audio file.'
          : 'No microphone is available for recording.')
      }
    }
  }

  return { state, seconds, supported, start, stop }
}
