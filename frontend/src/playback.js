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
  if (window.speechSynthesis?.speaking || window.speechSynthesis?.pending) {
    window.speechSynthesis.cancel()
  }
  if (active) {
    try { active.stop() } catch { /* The source may already have ended. */ }
    active.disconnect()
    active = undefined
  }
}

export async function playReply(conversation, index, browserReply) {
  stopPlayback()
  if (browserReply) {
    if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
      throw new Error('This browser does not support spoken replies.')
    }
    const utterance = new SpeechSynthesisUtterance(browserReply.text)
    utterance.lang = browserReply.language || 'en'
    utterance.rate = browserReply.speed || 1
    return new Promise((resolve, reject) => {
      utterance.onend = resolve
      utterance.onerror = ({ error }) => {
        if (error === 'canceled' || error === 'interrupted') resolve()
        else reject(new Error('The browser could not read the reply aloud.'))
      }
      window.speechSynthesis.speak(utterance)
    })
  }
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
