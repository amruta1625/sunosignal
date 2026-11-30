import { useState } from 'react'

const panels = [
  ['category', 'Incident type', ['flood', 'road blockage', 'power outage', 'fire', 'medical', 'crowd incident', 'other']],
  ['locality', 'Locality', 'text'], ['people', 'People affected', 'number'],
  ['children', 'Children', 'number'], ['injuries', 'Injuries', 'number'],
  ['danger', 'Immediate danger', ['Yes', 'No']], ['needs', 'Requested help', 'text'],
  ['road_id', 'Exercise road', { school_link: 'School link', north_access: 'School Road',
    market_link: 'Market link', south_access: 'Market Road' }],
  ['road_state', 'Reported road state', ['blocked', 'clear', 'uncertain']],
  ['latitude', 'Latitude', 'number'], ['longitude', 'Longitude', 'number'],
  ['location_confirmed', 'Point confirmed', ['Yes', 'No']],
]

function display(value) {
  return value == null ? '' : typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value)
}

export default function FieldsEditor({ fields, onSave, disabled }) {
  const [changes, setChanges] = useState({})
  async function save(event) {
    event.preventDefault()
    const edits = {}
    for (const [key, , type] of panels) {
      if (!(key in changes)) continue
      const value = changes[key].trim()
      edits[key] = !value ? null : type === 'number' ? Number(value)
        : ['danger', 'location_confirmed'].includes(key) ? value === 'Yes' : value
    }
    if (await onSave(edits)) setChanges({})
  }

  return <form className="field-editor" onSubmit={save}>
    {panels.map(([key, label, type]) => {
      const props = { value: changes[key] ?? display(fields[key]),
        onChange: event => setChanges(previous => ({ ...previous, [key]: event.target.value })) }
      const coords = ['latitude', 'longitude'].includes(key)
      const options = Array.isArray(type) ? type.map(value => [value, value]) : Object.entries(type)
      return <label key={key}>{label}
        {typeof type === 'string'
          ? <input type={type} maxLength={300} step={coords ? 'any' : 1}
              min={type === 'number' ? (coords ? (key === 'latitude' ? -90 : -180) : 0) : undefined}
              max={type === 'number' ? (coords ? (key === 'latitude' ? 90 : 180) : 100000) : undefined}
              placeholder="Unknown" {...props} />
          : <select {...props}>
            {key !== 'location_confirmed' && <option value="">Unknown</option>}
            {options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
          </select>}
      </label>
    })}
    <button className="button" disabled={disabled || !Object.keys(changes).length}>Save corrections</button>
  </form>
}
