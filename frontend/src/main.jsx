import { useEffect, useRef, useState } from 'react'
import { AudioLines, BookOpen, CircleAlert, Play, Radio, RotateCcw, Share2, ShieldCheck, Trash2, X } from 'lucide-react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/manrope'
import '@fontsource-variable/dm-sans'
import Citizen from './Citizen'
import Dashboard from './Dashboard'
import { api, clearWorkspace, conversationKey, workspace } from './api'
import './style.css'

const DEMO_VIDEO_ID = 'zpZ7d4wiOus'

function Service({ label, configured }) {
  return <span className="service"><i className={configured ? 'configured' : ''} />
    {label} <b>{configured == null ? 'unknown' : configured ? 'configured' : 'not configured'}</b></span>
}

function App() {
  const [page, setPage] = useState(location.hash === '#control-room' ? 'dashboard' : 'citizen')
  const [services, setServices] = useState(null)
  const [ready, setReady] = useState(false)
  const [version, setVersion] = useState(0)
  const [notice, setNotice] = useState('')
  const [dialog, setDialog] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const modal = useRef(null)

  useEffect(() => {
    const navigate = () => setPage(location.hash === '#control-room' ? 'dashboard' : 'citizen')
    window.addEventListener('hashchange', navigate)
    api('/services').then(setServices).catch(error => setNotice(error.message))
    void open()
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  useEffect(() => {
    if (dialog) modal.current.showModal()
    else if (modal.current.open) modal.current.close()
  }, [dialog])

  async function open() {
    try {
      await workspace()
      setReady(true)
    } catch (error) {
      setNotice(error.message)
    }
  }

  function expire() {
    clearWorkspace()
    setReady(false)
    setVersion(current => current + 1)
    setNotice('This workspace expired or was deleted. Start a new workspace to continue.')
  }

  async function share() {
    const url = new URL('/', location.origin).href
    try {
      if (navigator.share) await navigator.share({ title: 'SunoSignal', url })
      else {
        await navigator.clipboard.writeText(url)
        setNotice('Demo link copied. Each browser gets its own workspace.')
      }
    } catch (error) {
      if (error.name !== 'AbortError') setDialog('share')
    }
  }

  async function runDataAction() {
    setDeleting(true)
    try {
      if (dialog === 'delete') {
        await api('/workspaces/current', { method: 'DELETE' })
        clearWorkspace()
        setReady(false)
        setNotice('Workspace deleted.')
      } else {
        await api('/workspaces/reset', { method: 'POST' })
        localStorage.removeItem(conversationKey)
        setNotice('Exercise reset. The five fictional accounts have been restored.')
      }
      setVersion(current => current + 1)
      setDialog(null)
    } catch (error) {
      if (error.status === 401) { expire(); setDialog(null) }
      else setNotice(error.message)
    } finally {
      setDeleting(false)
    }
  }

  return <>
    <header className="header">
      <div className="shell header-inner">
        <a href="#community" className="identity"><span className="brand-mark"><AudioLines size={23} /></span><span>SunoSignal</span></a>
        <nav aria-label="Main navigation">
          <a href="#community" aria-current={page === 'citizen' ? 'page' : undefined}>Community</a>
          <a href="#control-room" aria-current={page === 'dashboard' ? 'page' : undefined}><Radio size={16} /> Control room</a>
        </nav>
        <div className="header-actions">
          <button className="button ghost" onClick={() => setDialog('video')}><Play size={16} /> Watch demo</button>
          <button className="button ghost" onClick={() => setDialog('guide')}><BookOpen size={16} /> Demo guide</button>
          <button className="button dark" onClick={share}><Share2 size={16} /> Share demo</button>
        </div>
      </div>
    </header>

    <div className="exercise-strip"><div className="shell strip-inner">
      <div><ShieldCheck size={16} /><strong>Fictional prototype</strong><span className="strip-dot">·</span><span>Exercise only. No live emergency services.</span></div>
      <div className="services"><Service label="Recognition" configured={services?.recognition} />
        <Service label="AI" configured={services?.ai} /><Service label="Speech" configured={services?.speech} /></div>
    </div></div>

    {notice && <div className="shell global-notice" role="status"><p>{notice}</p><button aria-label="Dismiss message" className="icon-button" onClick={() => setNotice('')}><X size={18} /></button></div>}
    {ready ? (page === 'citizen' ? <Citizen key={version} services={services} onExpired={expire} />
      : <Dashboard key={version} onExpired={expire} />)
      : <main className="shell state-page"><h1>SunoSignal exercise</h1><button className="button dark" onClick={open}>Start a workspace</button></main>}

    <footer className="footer"><div className="shell footer-inner">
      <span><AudioLines size={17} /> <strong>SunoSignal</strong><span className="footer-divider" /> Fictional disaster-assistance exercise</span>
      <div><button className="footer-button" disabled={!ready} onClick={() => setDialog('reset')}><RotateCcw size={15} /> Reset exercise</button>
        <button className="footer-button" disabled={!ready} onClick={() => setDialog('delete')}><Trash2 size={15} /> Delete my data</button></div>
    </div></footer>

    <dialog ref={modal} className={dialog === 'video' ? 'video-dialog' : undefined}
      aria-labelledby="dialog-title" onClose={() => setDialog(null)}
      onCancel={event => { if (deleting) event.preventDefault() }}>
      <div className="section-top"><h2 id="dialog-title">{dialog === 'video' ? 'Watch the SunoSignal demo'
        : dialog === 'guide' ? 'Demo guide' : dialog === 'share' ? 'Share demo'
        : dialog === 'reset' ? 'Reset this exercise?' : 'Delete this workspace?'}</h2>
      <button className="icon-button" aria-label="Close dialog" disabled={deleting} onClick={() => setDialog(null)}><X size={20} /></button></div>
      {dialog === 'video' ? <>
        <a className="video-preview" href={`https://youtu.be/${DEMO_VIDEO_ID}`} target="_blank" rel="noopener noreferrer">
          <img src={`https://i.ytimg.com/vi/${DEMO_VIDEO_ID}/hqdefault.jpg`} alt="" />
          <span><Play size={24} aria-hidden="true" /> Watch on YouTube</span>
        </a>
      </> : dialog === 'guide' ? <>
        <p><strong>Community.</strong> Agree to audio processing, record a fictional report and answer each spoken question. At the final review, say yes to confirm or say what needs correcting. Ask for status to hear the stored case update.</p>
        <p><strong>Control room.</strong> Review original accounts, compare related reports, record exercise road conditions and assign a simulated team.</p>
        <div className="notice"><CircleAlert size={18} /><div><strong>Fictional exercise only</strong><span>Use invented details. Operator responses are simulated. First-aid scripts have no clinical or translation sign-off.</span></div></div>
      </> : dialog === 'share' ? <p><a href={new URL('/', location.origin).href}>{new URL('/', location.origin).href}</a>. Share this address with another visitor to start their separate workspace.</p>
        : <><p>{dialog === 'reset' ? 'Your conversations, operator edits and links will be removed. The five fictional reports will be restored.'
          : 'Your reports, conversations, notes and exercise settings will be removed from this application.'}</p>
          <div className="actions"><button className="button ghost" disabled={deleting} onClick={() => setDialog(null)}>Cancel</button>
            <button className="button dark" disabled={deleting} onClick={runDataAction}>{deleting ? 'Working…' : dialog === 'reset' ? 'Reset exercise' : 'Delete my data'}</button></div></>}
    </dialog>
  </>
}

createRoot(document.getElementById('root')).render(<App />)
