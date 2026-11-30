import { api } from './api'

let context
let active
let request

export function unlockPlayback() {
  const Audio = window.AudioContext || window.webkitAudioContext
  if (!Audio) return
  context ||= new Audio()
  if (context.state !== 'running') context.resume().catch(() => {})
}

export function stopPlayback() {
  request?.abort()
  request = undefined
  if (active) {
    try { active.stop() } catch { /* The source may already have ended. */ }
    active.disconnect()
    active = undefined
  }
}

export async function playReply(conversation, index) {
  stopPlayback()
  if (!context) throw new Error('This browser cannot play the reply automatically.')
  const current = new AbortController()
  request = current
  try {
    const encoded = await api(`/conversations/${conversation}/speech/${index}`, {
      audio: true, signal: current.signal,
    })
    if (current.signal.aborted) return
    const buffer = await context.decodeAudioData(encoded)
    if (current.signal.aborted) return
    if (context.state !== 'running') throw new Error('Tap Play reply to hear the saved response.')
    const source = context.createBufferSource()
    active = source
    source.buffer = buffer
    source.connect(context.destination)
    source.onended = () => {
      if (active === source) {
        source.disconnect()
        active = undefined
      }
    }
    source.start()
  } catch (error) {
    if (!current.signal.aborted) throw error
  } finally {
    if (request === current) request = undefined
  }
}
