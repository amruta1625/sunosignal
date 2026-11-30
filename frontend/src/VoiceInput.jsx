import { useEffect, useRef, useState } from 'react'
import { Mic, Square } from 'lucide-react'
import { stopPlayback, unlockPlayback } from './playback'

const RATE = 16000
const MAX_SECONDS = 85
const MIN_RMS = 0.005

export async function encodeWav(blob) {
  const Decoder = window.AudioContext || window.webkitAudioContext
  const context = new Decoder()
  let decoded
  try {
    decoded = await context.decodeAudioData(await blob.arrayBuffer())
  } finally {
    await context.close()
  }
  if (decoded.duration < 0.3) throw new Error('Record for at least 0.3 seconds.')
  if (decoded.duration > 90) throw new Error('The recording exceeded 90 seconds.')
  const offline = new OfflineAudioContext(1, Math.ceil(decoded.duration * RATE), RATE)
  const source = offline.createBufferSource()
  source.buffer = decoded
  source.connect(offline.destination)
  source.start()
  const samples = (await offline.startRendering()).getChannelData(0)
  const buffer = new ArrayBuffer(44 + samples.length * 2)
  const view = new DataView(buffer)
  const word = (offset, value) => [...value].forEach((char, i) => view.setUint8(offset + i, char.charCodeAt(0)))
  word(0, 'RIFF')
  view.setUint32(4, buffer.byteLength - 8, true)
  word(8, 'WAVEfmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, RATE, true)
  view.setUint32(28, RATE * 2, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  word(36, 'data')
  view.setUint32(40, samples.length * 2, true)
  let squareSum = 0
  for (let i = 0; i < samples.length; i++) {
    const sample = Math.max(-1, Math.min(1, samples[i]))
    squareSum += sample * sample
    view.setInt16(44 + i * 2, sample * (sample < 0 ? 32768 : 32767), true)
  }
  if (Math.sqrt(squareSum / samples.length) < MIN_RMS) throw new Error('The recording was too quiet. Please speak closer to the microphone.')
  return new Blob([buffer], { type: 'audio/wav' })
}

function release(stream) {
  stream?.getTracks().forEach(track => track.stop())
}

export default function VoiceInput({ disabled, reason, onRecording, clearError, onError }) {
  const [state, setState] = useState('idle')
  const [elapsed, setElapsed] = useState(0)
  const current = useRef(null)
  const mounted = useRef(false)

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      const capture = current.current
      current.current = null
      if (capture) {
        clearInterval(capture.timer)
        if (capture.recorder?.state === 'recording') capture.recorder.stop()
        release(capture.stream)
      }
    }
  }, [])

  function stop(capture) {
    if (capture.recorder?.state === 'recording') {
      setState('processing')
      clearInterval(capture.timer)
      capture.recorder.stop()
      release(capture.stream)
    }
  }

  async function start() {
    if (current.current?.recorder?.state === 'recording') {
      stop(current.current)
      return
    }
    if (disabled || current.current) return
    stopPlayback()
    unlockPlayback()
    clearError()
    const capture = {}
    current.current = capture
    setState('permission')
    try {
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
        throw new Error('Microphone recording requires a supported browser and HTTPS or localhost.')
      }
      capture.stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      })
      if (current.current !== capture || !mounted.current) {
        release(capture.stream)
        return
      }
      const recorder = new MediaRecorder(capture.stream)
      capture.recorder = recorder
      const chunks = []
      recorder.ondataavailable = ({ data }) => { if (data.size) chunks.push(data) }
      recorder.onerror = () => {
        if (current.current !== capture) return
        stop(capture)
        current.current = null
        setState('idle')
        onError('The browser could not record this audio. Try the microphone again.')
      }
      recorder.onstop = async () => {
        release(capture.stream)
        clearInterval(capture.timer)
        if (current.current !== capture) return
        try {
          const wav = await encodeWav(new Blob(chunks, { type: recorder.mimeType }))
          if (current.current === capture) await onRecording(wav)
        } catch (error) {
          if (current.current === capture) onError(error.name === 'EncodingError' ? 'The recording could not be decoded.' : error.message)
        } finally {
          if (current.current === capture) {
            current.current = null
            setState('idle')
          }
        }
      }
      recorder.start()
      const started = performance.now()
      capture.timer = setInterval(() => {
        const seconds = Math.floor((performance.now() - started) / 1000)
        setElapsed(seconds)
        if (seconds >= MAX_SECONDS) stop(capture)
      }, 100)
      setElapsed(0)
      setState('recording')
    } catch (error) {
      release(capture.stream)
      if (current.current !== capture) return
      current.current = null
      setState('idle')
      onError(error.name === 'NotAllowedError' ? 'Microphone permission was denied. Allow access in your browser and try again.'
        : error.name === 'NotFoundError' ? 'No microphone was found.' : error.message)
    }
  }

  const recording = state === 'recording'
  const busy = state === 'processing' || state === 'permission'
  const label = recording ? 'Stop recording' : 'Start recording'
  return (
    <div className="recording-control">
      <div className={`mic-ring ${recording ? 'is-recording' : ''}`}>
        <button type="button" className="mic" aria-label={label} onClick={start}
          disabled={busy || (disabled && !recording)}>
          {recording ? <Square size={33} fill="currentColor" /> : <Mic size={36} />}
        </button>
      </div>
      <strong aria-live="polite">{recording ? `Recording · ${elapsed}s / 85s`
        : state === 'permission' ? 'Waiting for microphone' : state === 'processing' ? 'Processing recording…'
          : disabled ? reason : 'Tap to start recording'}</strong>
      <span className="quiet">{recording ? 'Tap again when you finish.' : 'Speak naturally in your own language.'}</span>
    </div>
  )
}
