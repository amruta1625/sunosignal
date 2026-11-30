import { useEffect, useRef, useState } from 'react'
import { Mic, Square } from 'lucide-react'
import { stopPlayback, unlockPlayback } from './playback'
import captureModule from './microphone-processor.js?url&no-inline'

const RATE = 16000
const MAX_SECONDS = 85
const MIN_RMS = 0.005
async function encodeWav(chunks, sampleRate) {
  const frames = chunks.reduce((total, chunk) => total + chunk.length, 0)
  const duration = frames / sampleRate
  if (duration < 0.3) throw new Error('Record for at least 0.3 seconds.')
  if (duration > 90) throw new Error('The recording exceeded 90 seconds.')
  const OfflineAudio = window.OfflineAudioContext || window.webkitOfflineAudioContext
  const offline = new OfflineAudio(1, Math.ceil(duration * RATE), RATE)
  const audio = offline.createBuffer(1, frames, sampleRate)
  const input = audio.getChannelData(0)
  let offset = 0
  for (const chunk of chunks) {
    input.set(chunk, offset)
    offset += chunk.length
  }
  const source = offline.createBufferSource()
  source.buffer = audio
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

function release(capture) {
  clearInterval(capture.timer)
  capture.node?.port.close()
  capture.stream?.getTracks().forEach(track => track.stop())
  if (capture.context && capture.context.state !== 'closed') {
    capture.context.close().catch(() => {})
  }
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
      if (capture) release(capture)
    }
  }, [])

  async function stop(capture) {
    capture.recording = false
    setState('processing')
    release(capture)
    try {
      const wav = await encodeWav(capture.chunks, capture.context.sampleRate)
      if (current.current === capture) await onRecording(wav)
    } catch (error) {
      if (current.current === capture) onError(error.message)
    } finally {
      if (current.current === capture) {
        current.current = null
        setState('idle')
      }
    }
  }

  async function start() {
    if (current.current?.recording) {
      await stop(current.current)
      return
    }
    if (disabled || current.current) return
    stopPlayback()
    unlockPlayback()
    clearError()
    const capture = { chunks: [] }
    current.current = capture
    setState('permission')
    try {
      const Audio = window.AudioContext || window.webkitAudioContext
      if (!navigator.mediaDevices?.getUserMedia || !Audio || !window.AudioWorkletNode) {
        throw new Error('Microphone recording requires a supported browser and HTTPS or localhost.')
      }
      capture.context = new Audio()
      const ready = capture.context.resume()
      ready.catch(() => {})
      capture.stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      })
      if (current.current !== capture || !mounted.current) {
        release(capture)
        return
      }
      await ready
      await capture.context.audioWorklet.addModule(captureModule)
      if (current.current !== capture) return
      const source = capture.context.createMediaStreamSource(capture.stream)
      capture.node = new AudioWorkletNode(capture.context, 'microphone-processor')
      capture.node.port.onmessage = ({ data }) => capture.chunks.push(data)
      source.connect(capture.node).connect(capture.context.destination)
      capture.recording = true
      const started = performance.now()
      capture.timer = setInterval(() => {
        const seconds = Math.floor((performance.now() - started) / 1000)
        setElapsed(seconds)
        if (seconds >= MAX_SECONDS) stop(capture)
      }, 100)
      setElapsed(0)
      setState('recording')
    } catch (error) {
      release(capture)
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
