export const acceptedExtensions = ['wav', 'wave', 'mp3', 'flac', 'm4a', 'mp4', 'webm', 'ogg', 'oga', 'opus']
export const supported = ['sitar', 'tabla', 'violin']
export const unsupported = ['veena', 'sarod', 'bansuri', 'mridangam', 'harmonium', 'tanpura', 'nadaswaram', 'shehnai', 'santoor']

export function clock(seconds) {
  const value = Math.max(0, Math.floor(seconds || 0))
  return Math.floor(value / 60) + ':' + String(value % 60).padStart(2, '0')
}

export function timestamp(seconds) {
  return Number(seconds.toFixed(2)) + ' s'
}

export function score(value) {
  return (value * 100).toFixed(1) + '%'
}

export function dateTime(value) {
  const date = new Date(value)
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date)
}
