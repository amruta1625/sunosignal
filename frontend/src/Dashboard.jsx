import { useEffect, useState } from 'react'
import { Activity, ClipboardList, GitBranch, MapPin, Radio, Route, TriangleAlert } from 'lucide-react'
import { api, json } from './api'
import FieldsEditor from './FieldsEditor'
import Map from './Map'

const teams = ['Demo North Team', 'Demo South Team', 'Demo Support Team']
const time = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })
const formatTime = date => time.format(new Date(date))
const human = report => report.human_acknowledged ? 'Human request acknowledged' : 'Human assistance pending'

function CaseDetail({ report, change, busy }) {
  const [team, setTeam] = useState(report.team || '')
  const [note, setNote] = useState('')
  const fields = report.fields
  const snapshot = [
    ['People', fields.people], ['Children', fields.children], ['Injuries', fields.injuries],
    ['Danger', fields.danger == null ? null : fields.danger ? 'Yes' : 'No'],
    ['Help', fields.needs], ['Road state', fields.road_state],
  ]
  return <section className="panel detail" aria-label="Incident detail">
    <div className="eyebrow"><ClipboardList size={15} /> Incident detail</div>
    <div className="section-top"><h2>{report.id}</h2><span className="pill">{report.status}</span></div>
    <p className="detail-location">{fields.locality || 'Location unknown'}</p>
    <p className="quiet detail-time">{formatTime(report.received)} IST · {report.source === 'fixture' ? 'Fictional seed report' : 'Voice account'}</p>
    <div className="tags">
      {report.confirmation_pending && <span className="pill warning">Caller confirmation pending</span>}
      {report.human_requested && <span className={`pill ${report.human_acknowledged ? '' : 'warning'}`}>{human(report)}</span>}
      {report.team && <span className="pill">{report.team}</span>}
    </div>
    <dl className="fact-grid">{snapshot.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? 'Unknown'}</dd></div>)}</dl>
    <p className="quiet">{fields.location_confirmed ? 'Confirmed exercise point' : 'Exercise point unconfirmed'}</p>

    <h3>Caller evidence</h3>
    <div className="accounts">{report.accounts.map((account, i) => <details key={i} open={i === 0 ? true : undefined}>
      <summary>{i === 0 ? 'Original account & translation' : `Voice turn ${i + 1} · ${account.intent}`}</summary>
      <p lang={account.language}>{account.original}</p>
      <p className="quiet">{account.english}</p>
    </details>)}</div>

    <details className="detail-section"><summary>Correct structured fields</summary>
      <FieldsEditor key={report.id} fields={fields} disabled={busy} onSave={edits => change({ fields: edits })} />
    </details>

    <div className="detail-section">
      <h3>Simulated response</h3>
      {report.human_requested && !report.human_acknowledged && <button className="button" disabled={busy}
        onClick={() => change({ acknowledge_human: true })}>Acknowledge human request</button>}
      <div className="actions">
        <button className="button ghost" disabled={busy || report.status !== 'received'}
          onClick={() => change({ status: 'acknowledged' })}>Acknowledge</button>
        <button className="button ghost" disabled={busy || report.status === 'resolved'}
          onClick={() => change({ status: 'resolved' })}>Resolve</button>
      </div>
      <form className="inline-form" onSubmit={event => { event.preventDefault(); void change({ status: 'assigned', team }) }}>
        <label>Simulated team<select value={team} onChange={event => setTeam(event.target.value)} required>
          <option value="">Select team</option>{teams.map(item => <option key={item}>{item}</option>)}
        </select></label>
        <button disabled={busy || !team || report.status === 'resolved'} className="button">Assign</button>
      </form>
      <form onSubmit={async event => {
        event.preventDefault()
        if (await change({ note: note.trim() })) setNote('')
      }}>
        <label>Operator note<textarea maxLength={300} value={note} onChange={event => setNote(event.target.value)} /></label>
        <button disabled={busy || !note.trim()} className="button ghost">Save note</button>
      </form>
    </div>

    <details className="detail-section"><summary>Notes and history</summary>
      {report.notes.map((item, i) => <p key={i}><strong>{formatTime(item.at)}</strong><br />{item.text}</p>)}
      {report.history.map((event, i) => <p className="quiet" key={i}>{formatTime(event.at)} · {event.event}
        {event.phase ? ` · ${event.phase}` : ''}{event.change?.status ? ` · ${event.change.status}` : ''}
        {event.guidance ? ` · ${event.guidance.topic} ${event.guidance.version} step ${event.guidance.step}` : ''}
        {event.reply && <><br />{event.reply}</>}</p>)}
      {!report.history.length && <p className="quiet">No operator or voice updates yet.</p>}
    </details>
  </section>
}

function RoadPanel({ impact, onRoad, busy }) {
  const [road, setRoad] = useState('north_access')
  const [state, setState] = useState('clear')
  const [note, setNote] = useState('')
  return <section className="impact">
    <div className="section-top"><h3><Route size={17} /> Hospital access</h3>
      <span className={`pill ${impact.affected ? 'warning' : ''}`}>{impact.affected} of {impact.routes.length} routes affected</span></div>
    <p className="quiet">Relief staging point to fictional Lotus Hospital. An unflagged route has no active exercise flag. Exercise only. Do not use for navigation.</p>
    {impact.routes.map(route => <div className="route" key={route.roads.join('/')}>
      <strong>{route.roads.map(key => impact.roads[key].label).join(' → ')}</strong>
      {route.flags.length === 0 && <span className="quiet">No active flag</span>}
      {route.roads.map(key => {
        const item = impact.roads[key]
        if (item.state === 'unflagged' && !item.operator) return null
        return <span key={key}>{item.label} · <b>{item.state}</b>
          {item.support.length ? ` · ${item.support.map(source => `${source.id} (${source.state})`).join(', ')}` : ''}
          {item.operator?.note ? ` · Operator: ${item.operator.note}` : ''}</span>
      })}
    </div>)}
    <details><summary>Record exercise road condition</summary>
      <form className="road-form" onSubmit={async event => {
        event.preventDefault()
        if (await onRoad(road, { state: state || null, note: note.trim() })) setNote('')
      }}>
        <label>Road<select value={road} onChange={event => setRoad(event.target.value)}>
          {Object.entries(impact.roads).map(([id, item]) => <option value={id} key={id}>{item.label}</option>)}
        </select></label>
        <label>Condition<select value={state} onChange={event => setState(event.target.value)}>
          <option value="clear">Clear</option><option value="blocked">Blocked</option>
          <option value="uncertain">Uncertain</option><option value="">Return to reports</option>
        </select></label>
        <label>Required note<input required maxLength={300} value={note} onChange={event => setNote(event.target.value)} /></label>
        <button className="button" disabled={busy || !note.trim()}>Save road condition</button>
      </form>
    </details>
  </section>
}

function Evidence({ relationships, onLink, onSelect, busy }) {
  const graphHeight = Math.max(80, relationships.length * 53 + 20)
  return <section className="panel evidence">
    <div className="eyebrow"><GitBranch size={16} /> Community intelligence</div>
    <div className="evidence-grid">
      <div><h2>Evidence graph</h2>
        <p className="quiet">Dashed lines show suggestions. Solid lines show operator-confirmed links.</p>
        <svg className="graph" viewBox={`0 0 420 ${graphHeight}`} role="img" aria-label="Relationships between exercise reports">
          {relationships.map((edge, i) => {
            const y = 35 + i * 53
            return <g key={`${edge.left}-${edge.right}`}>
              <path d={`M167 ${y} H253`} stroke="#557968" strokeWidth="2" strokeDasharray={edge.confirmed ? undefined : '5 5'} />
              <rect x="18" y={y - 17} width="149" height="34" rx="10" fill="#e8f0e6" />
              <rect x="253" y={y - 17} width="149" height="34" rx="10" fill="#e8f0e6" />
              <text x="92" y={y + 5} textAnchor="middle">{edge.left}</text>
              <text x="328" y={y + 5} textAnchor="middle">{edge.right}</text>
            </g>
          })}
        </svg>
      </div>
      <div><h2>Suggested relationships</h2><p className="quiet">Accounts and counts stay separate when linked.</p>
        {relationships.length === 0 && <p>No qualifying relationships.</p>}
        {relationships.map(edge => <div className="relationship" key={`${edge.left}-${edge.right}`}>
          <div className="actions"><button className="case-link" onClick={() => onSelect(edge.left)}>{edge.left}</button>
            <span>↔</span><button className="case-link" onClick={() => onSelect(edge.right)}>{edge.right}</button></div>
          <p className="quiet">{edge.distance == null ? 'Distance unknown' : `${edge.distance} m apart`}
            {edge.conflicts.length ? ` · Conflicting ${edge.conflicts.map(key => key.replace('_', ' ')).join(', ')}` : ''}</p>
          {edge.confirmed ? <span className="pill">Link confirmed</span>
            : <button className="button ghost compact" disabled={busy} onClick={() => onLink(edge)}>Confirm link</button>}
        </div>)}
      </div>
    </div>
  </section>
}

export default function Dashboard({ onExpired }) {
  const [data, setData] = useState(null)
  const [selected, setSelected] = useState('')
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState('all')
  const [category, setCategory] = useState('all')
  const [issue, setIssue] = useState('')
  const [busy, setBusy] = useState(false)

  function fail(error) {
    if (error.status === 401) onExpired()
    else setIssue(error.message)
  }

  useEffect(() => {
    let active = true
    const refresh = () => api('/reports').then(result => {
      if (active) setData(result)
    }).catch(error => { if (active) fail(error) })
    void refresh()
    const timer = setInterval(refresh, 5000)
    return () => { active = false; clearInterval(timer) }
  }, [])

  async function mutate(path, method, body) {
    setBusy(true)
    setIssue('')
    try {
      await api(path, json(method, body))
      setData(await api('/reports'))
      return true
    } catch (error) {
      fail(error)
      return false
    } finally {
      setBusy(false)
    }
  }

  if (!data) return <main className="shell state-page"><h1>Control room</h1>
    {issue ? <p role="alert">{issue}</p> : <p role="status">Loading exercise reports…</p>}</main>
  const { reports, impact, relationships } = data
  const shown = reports.filter(item => (status === 'all' || item.status === status)
    && (category === 'all' || item.fields.category === category)
    && JSON.stringify([item.id, item.fields, item.accounts]).toLowerCase().includes(query.trim().toLowerCase()))
  const selectedReport = reports.find(item => item.id === selected) || shown[0] || reports[0]
  const stats = [
    ['Total reports', reports.length, ClipboardList], ['Active incidents', reports.filter(r => r.status !== 'resolved').length, Activity],
    ['Human requests pending', reports.filter(r => r.human_requested && !r.human_acknowledged).length, Radio],
    ['Routes affected', impact.affected, TriangleAlert],
  ]

  return <main className="shell dashboard">
    <div className="dashboard-heading"><div className="eyebrow"><Radio size={16} /> Exercise response desk</div><h1>Control room</h1>
      <p>Review community accounts, coordinate simulated responses and check reported access disruptions.</p></div>
    <div className="stats">{stats.map(([label, count, Icon]) => <div className="stat panel" key={label}>
      <Icon size={20} /><div><b>{count}</b><span>{label}</span></div>
    </div>)}</div>
    {issue && <p className="error" role="alert">{issue}</p>}
    <div className="dashboard-grid">
      <section className="panel queue">
        <div className="eyebrow"><ClipboardList size={15} /> Incident queue</div>
        <h2>Reports <span className="pill">{shown.length}</span></h2>
        <label>Search reports<input type="search" placeholder="Case ID, place or account" value={query} onChange={event => setQuery(event.target.value)} /></label>
        <div className="queue-filters">
          <label>Status<select value={status} onChange={event => setStatus(event.target.value)}>
            {['all', 'received', 'acknowledged', 'assigned', 'resolved'].map(item => <option value={item} key={item}>{item === 'all' ? 'All statuses' : item}</option>)}
          </select></label>
          <label>Type<select value={category} onChange={event => setCategory(event.target.value)}>
            <option value="all">All types</option>{[...new Set(reports.map(r => r.fields.category).filter(Boolean))].map(item => <option key={item}>{item}</option>)}
          </select></label>
        </div>
        <ul>{shown.map(item => <li key={item.id}><button className="queue-item" aria-pressed={selectedReport?.id === item.id}
          onClick={() => setSelected(item.id)}>
          <span className="section-top"><strong>{item.id}</strong><span className="pill">{item.status}</span></span>
          <span className="queue-location">{item.fields.locality || 'Location unknown'}</span>
          <span className="quiet">{item.fields.category || 'Type unknown'}</span>
          {item.confirmation_pending && <span className="pill warning">Caller confirmation pending</span>}
          {item.human_requested && !item.human_acknowledged && <span className="pill warning">Human request pending</span>}
        </button></li>)}</ul>
        {!shown.length && <p className="quiet">No matching reports.</p>}
      </section>
      <div className="panel map-panel">
        <div className="eyebrow"><MapPin size={15} /> Exercise map</div>
        <h2>Incident locations</h2>
        <Map reports={reports} impact={impact} selected={selectedReport?.id} onSelect={setSelected} />
        <RoadPanel impact={impact} busy={busy}
          onRoad={(road, body) => mutate(`/roads/${road}`, 'PUT', body)} />
      </div>
      {selectedReport && <CaseDetail key={selectedReport.id} report={selectedReport} busy={busy}
        change={body => mutate(`/reports/${selectedReport.id}`, 'PATCH', body)} />}
    </div>
    <Evidence relationships={relationships} onSelect={setSelected} busy={busy}
      onLink={edge => mutate('/links', 'POST', { left: edge.left, right: edge.right })} />
  </main>
}
