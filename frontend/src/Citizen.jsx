import { useEffect, useRef, useState } from 'react'
import { AudioLines, CircleAlert, Headphones, RotateCcw, Volume2 } from 'lucide-react'
import { api, conversationKey } from './api'
import { playReply, stopPlayback, unlockPlayback } from './playback'
import VoiceInput from './VoiceInput'

const wave = [10, 22, 34, 15, 46, 68, 31, 56, 90, 65, 38, 108, 148, 81, 60, 129, 174, 106, 52,
  94, 140, 195, 149, 87, 116, 153, 84, 120, 72, 45, 93, 118, 68, 47, 73, 42, 52, 24, 35, 19, 10]

export default function Citizen({ services, onExpired }) {
  const [consent, setConsent] = useState(false)
  const [recordingLanguage, setRecordingLanguage] = useState('')
  const consentGranted = useRef(false)
  const [conversation, setConversation] = useState(null)
  const [caseData, setCaseData] = useState(null)
  const [error, setError] = useState('')
  const [playError, setPlayError] = useState('')
  const [retry, setRetry] = useState(null)
  const [busy, setBusy] = useState(false)
  const [restoring, setRestoring] = useState(true)
  const mounted = useRef(false)
  const current = useRef(null)
  const ready = services?.recognition && services?.ai && services?.speech

  function failed(problem) {
    if (problem.status === 401) onExpired()
    else if (mounted.current) setError(problem.message)
  }

  useEffect(() => {
    mounted.current = true
    const saved = localStorage.getItem(conversationKey)
    if (saved) {
      api(`/conversations/${saved}`).then(data => {
        if (!mounted.current) return
        setConversation(data)
        if (data.pending) setRetry({ id: data.pending.id })
      }).catch(problem => {
        if (problem.status === 404) localStorage.removeItem(conversationKey)
        else failed(problem)
      }).finally(() => { if (mounted.current) setRestoring(false) })
    } else setRestoring(false)
    return () => {
      mounted.current = false
      current.current?.abort()
      stopPlayback()
    }
  }, [])

  const caseId = conversation?.case_id
  useEffect(() => {
    setCaseData(null)
    if (!caseId) return
    let cancelled = false
    async function refresh() {
      try {
        const data = await api(`/reports/${caseId}`)
        if (!cancelled) setCaseData(data)
      } catch (problem) {
        if (!cancelled && problem.status === 401) onExpired()
      }
    }
    refresh()
    const timer = setInterval(refresh, 3500)
    return () => { cancelled = true; clearInterval(timer) }
  }, [caseId, conversation?.messages.length])

  async function speak(cid, reply) {
    setPlayError('')
    try {
      await playReply(cid, reply.index, services?.browser_speech ? reply : null)
    } catch (problem) {
      if (mounted.current) setPlayError('Playback failed. The reply is saved below and can be played again.')
      if (problem.status === 401) onExpired()
    }
  }

  async function submit(turn) {
    if (!consentGranted.current) {
      setError('Audio processing was declined. No recording was sent.')
      return
    }
    setError('')
    setPlayError('')
    setBusy(true)
    const request = new AbortController()
    current.current = request
    let cid = conversation?.id
    try {
      if (!cid) {
        const data = await api('/conversations', { method: 'POST', signal: request.signal })
        if (!mounted.current) return
        cid = data.id
        localStorage.setItem(conversationKey, cid)
        setConversation(data)
      }
      const result = await api(`/conversations/${cid}/turns/${turn.id}`, {
        method: 'POST', body: turn.wav, signal: request.signal,
        headers: {
          'Content-Type': 'audio/wav',
          ...(turn.language ? { 'X-Recording-Language': turn.language } : {}),
        },
      })
      if (!mounted.current) return
      setConversation(result.conversation)
      setRetry(null)
      setBusy(false)
      void speak(cid, result.conversation.messages[result.reply.index])
    } catch (problem) {
      if (!mounted.current || problem.name === 'AbortError') return
      if ([0, 409, 429, 502, 503].includes(problem.status)) {
        setRetry(turn)
        if (cid) {
          const saved = await api(`/conversations/${cid}`, { signal: request.signal }).catch(() => null)
          if (!mounted.current) return
          if (saved?.pending) {
            setConversation(saved)
            setRetry({ id: saved.pending.id })
          }
        }
      } else setRetry(null)
      failed(problem)
    } finally {
      if (mounted.current) setBusy(false)
      if (current.current === request) current.current = null
    }
  }

  function newConversation() {
    localStorage.removeItem(conversationKey)
    stopPlayback()
    setConversation(null)
    setRetry(null)
    setError('')
    setPlayError('')
  }

  const latest = conversation?.messages.at(-1)
  const guidance = conversation?.phase === 'aid_step' ? conversation?.reply?.guidance : null

  return (
    <main className="shell citizen">
      <section className="intro">
        <div className="intro-inner">
          <div className="eyebrow intro-label"><AudioLines size={18} /> Community voice desk</div>
          <h1>One button.<br /><span>Every voice.</span></h1>
          <p>When something happens, tell us what you see, in the language you speak. SunoSignal listens and asks one question at a time.</p>
        </div>
        <div className="wave" aria-hidden="true">
          {wave.map((height, i) => <i key={i} style={{ '--height': height, '--fade': 0.24 + height / 270 }} />)}
        </div>
        <div className="intro-foot"><span className="live-dot" /> Voice-only reporting <span className="intro-divider" /> India disaster exercise</div>
      </section>

      <section className="citizen-card" aria-labelledby="citizen-heading">
        <div className="eyebrow"><Headphones size={16} /> Community report</div>
        <h2 id="citizen-heading">We are listening.</h2>
        <p className="citizen-lede">Describe what happened. We’ll ask about the location, who is affected and what help is needed.</p>

        {services && !ready && <div className="notice" role="status"><CircleAlert size={19} /><div>
          <strong>Voice setup required</strong><span>Configure recognition, AI and speech on the server to enable recording. The Control room is available with fictional reports.</span>
        </div></div>}

        {services?.browser_speech && <label>
          <span>Recording language</span>
          <select value={recordingLanguage} disabled={busy || !!retry}
            onChange={event => setRecordingLanguage(event.target.value)}>
            <option value="">Detect automatically</option>
            <option value="te">Telugu (తెలుగు)</option>
            <option value="en">English</option>
            <option value="hi">Hindi (हिन्दी)</option>
            <option value="ta">Tamil (தமிழ்)</option>
            <option value="bn">Bengali (বাংলা)</option>
            <option value="ne">Nepali (नेपाली)</option>
            <option value="ml">Malayalam (മലയാളം)</option>
            <option value="kn">Kannada (ಕನ್ನಡ)</option>
            <option value="mr">Marathi (मराठी)</option>
            <option value="gu">Gujarati (ગુજરાતી)</option>
            <option value="as">Assamese (অসমীয়া)</option>
          </select>
        </label>}
        <VoiceInput disabled={!ready || !consent || !!retry || busy || restoring}
          reason={restoring ? 'Restoring conversation…' : retry ? 'Retry the saved recording below'
            : busy ? 'Processing recording…' : !ready ? 'Recording unavailable' : 'Agree to audio processing to begin'}
          clearError={() => setError('')} onError={setError}
          onRecording={wav => submit({ id: crypto.randomUUID(), wav, language: recordingLanguage })} />

        <label className="consent"><input type="checkbox" checked={consent} onChange={event => {
          consentGranted.current = event.target.checked
          setConsent(event.target.checked)
        }} disabled={busy} />
          <span>{services?.browser_speech
            ? 'I agree to send exercise audio and transcripts to Groq for transcription and interpretation. My browser reads the replies aloud.'
            : 'I agree to send exercise audio to Wispr or OpenAI for recognition and the transcript to OpenAI for interpretation and spoken replies.'}</span></label>
        {error && <p className="error" role="alert">{error}</p>}
        {retry && <button className="button" disabled={busy || !consent || !ready}
          onClick={() => { unlockPlayback(); void submit(retry) }}><RotateCcw size={16} /> Retry saved recording</button>}
        {conversation?.pending && retry && <p className="quiet">Saved transcript <span lang={conversation.pending.language}>{conversation.pending.text}</span></p>}

        {latest && <section className="conversation" aria-label="Conversation transcript">
          <div className="section-top"><div className="eyebrow">Latest reply</div>
            <button className="button ghost compact" onClick={() => { unlockPlayback(); void speak(conversation.id, latest) }}>
              <Volume2 size={16} /> Play reply
            </button>
          </div>
          <p lang={latest.language} className="latest" aria-live="polite">{latest.text}</p>
          {playError && <p role="status" className="quiet">{playError}</p>}
          {guidance && <p className="guidance">Step {guidance.step} of {guidance.total} · {guidance.version} · Unapproved demo script · <a href={guidance.source} target="_blank" rel="noreferrer">Source</a></p>}
          <details><summary>Read conversation transcript</summary>
            <ol className="transcript">{conversation.messages.map((line, i) => <li key={i}>
              <strong>{line.role === 'caller' ? 'You' : 'SunoSignal'}</strong>
              <span lang={line.language}>{line.original || line.text}</span>
            </li>)}</ol>
          </details>
        </section>}

        {caseId && <div className="case-strip">
          <strong>{caseId}</strong><span className="pill">{caseData?.status || 'Loading status'}</span>
          {caseData?.confirmation_pending && <span>Caller confirmation pending</span>}
          {caseData?.team && <span>{caseData.team}</span>}
          {caseData?.human_requested && <span>{caseData.human_acknowledged ? 'Simulated operator acknowledged' : 'Simulated human assistance pending'}</span>}
        </div>}
        {!!conversation?.messages.length && <button className="button ghost" onClick={newConversation} disabled={busy || !!retry}>Start a new conversation</button>}
      </section>
    </main>
  )
}
